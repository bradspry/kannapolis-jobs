#!/usr/bin/env python3
"""
Kannapolis Job Pipeline
Runs all configured job scrapers and produces a unified report.

Usage:
    python run.py                            # all jobs, all modules
    python run.py warehouse                  # keyword search (modules that support it)
    python run.py --modules dhl              # run a specific module
    python run.py warehouse --modules indeed dhl kcs
    python run.py --part-time                # only part-time jobs ("part time" or "PT")
    python run.py --title-match "mechanic|automotive|diesel"   # filter titles by regex
    python run.py --clean                    # delete previous *_part{N}.txt output and exit

Licensed under the GNU General Public License v3.0 — see LICENSE.
"""

import argparse
import os
import re
import sys
from collections import Counter
from datetime import datetime

from scrapers.indeed import IndeedScraper
from scrapers.indeedremote import IndeedRemoteScraper
from scrapers.dhl import DHLScraper
from scrapers.kcs import KCSScraper
from scrapers.city import CityOfKannapolisScraper
from scrapers.cfasupply import CFASupplyScraper
from scrapers.momentec import MomentecScraper
from scrapers.gfs import GFSScraper
from scrapers.shoeshow import ShoeShowScraper
from scrapers.target import TargetScraper
from scrapers.uncc import UNCCScraper
from scrapers.rccc import RCCCScraper
from scrapers.unc import UNCScraper
from scrapers.ncstate import NCStateScraper
from scrapers.appstate import AppStateScraper
from scrapers.uncg import UNCGScraper
from scrapers.standardprocess import StandardProcessScraper
from scrapers.lilly import LillyScraper
from scrapers.cabarrus import CabarrusCountyScraper
from scrapers.cabarrusschools import CabarrusCountySchoolsScraper
from scrapers.rowancounty import RowanCountyGovernmentScraper
from scrapers.rowanschools import RowanCountySchoolsScraper
from scrapers.speedwaymotorsports import SpeedwayMotorsportsScraper
from scrapers.cabarrushealthalliance import CabarrusHealthAllianceScraper
from scrapers.monarch import MonarchScraper
from scrapers.rebel import RebelScraper
from scrapers.corning import CorningScraper
from scrapers.chewy import ChewyScraper
from scrapers.sysco import SyscoScraper
from scrapers.macys import MacysScraper
from scrapers.westrockcoffee import WestrockCoffeeScraper
from scrapers.lowesfoods import LowesFoodsScraper
from scrapers.atrium import AtriumScraper
from scrapers.foodlion import FoodLionScraper
from scrapers.base import Job

ALL_SCRAPERS = [IndeedScraper(), IndeedRemoteScraper(), DHLScraper(), KCSScraper(), CityOfKannapolisScraper(), CFASupplyScraper(), MomentecScraper(), GFSScraper(), ShoeShowScraper(), UNCCScraper(), RCCCScraper(), UNCScraper(), NCStateScraper(), AppStateScraper(), UNCGScraper(), StandardProcessScraper(), LillyScraper(), CabarrusCountyScraper(), CabarrusCountySchoolsScraper(), RowanCountyGovernmentScraper(), RowanCountySchoolsScraper(), SpeedwayMotorsportsScraper(), CabarrusHealthAllianceScraper(), MonarchScraper(), RebelScraper(), CorningScraper(), ChewyScraper(), SyscoScraper(), MacysScraper(), WestrockCoffeeScraper(), LowesFoodsScraper(), AtriumScraper(), FoodLionScraper(), TargetScraper()]

MAX_LINES = 99
SEP  = "=" * 10
DASH = "-" * 10

# Part-time work, as employers actually write it in a title. Retail and
# municipal postings frequently use the abbreviation instead of the words
# ("Deli Clerk PT", "PT LIBRARY PAGE I", "P/T Multilingual Learner Teacher"),
# which is why the spelled-out form alone is not enough.
#
# Both alternatives are anchored at the start and do their work in a lookahead,
# so the pattern tests the whole title rather than one position in it. That is
# what lets the abbreviation branch refuse a title that mentions therapy: in
# healthcare "PT" is a physical therapist, and a lookbehind cannot see the
# "Physical Therapist" part of "Physical Therapist (PT)" from the "PT" itself.
# The paired form "PT/OT" is ruled out at the abbreviation itself, since such a
# title need not mention therapy anywhere ("PT/OT Aide"). A genuinely part-time
# therapy job is still kept, because spelling out "part time" matches on the
# first branch regardless.
#
# The abbreviation is matched case-sensitively, via the scoped (?-i:) flag:
# every real use is uppercase, and matching a lowercase "pt" would cost more in
# false positives than it could gain.
PART_TIME_RE = re.compile(
    r"^(?=.*part[\s-]*time)"
    r"|^(?!.*therap)(?=.*(?<![A-Za-z])(?<!OT/)(?-i:P/?T)(?!/OT)(?![A-Za-z]))",
    re.IGNORECASE,
)

# Evening/second-shift work, as employers actually write it in a title.
# The final alternative catches clock times ("4PM-9PM", "5:00pm"), which the
# leading word-boundary alternative cannot: a digit is a word character, so
# "\b" refuses to match between "4" and "PM".
EVENING_RE = re.compile(
    r"(?<!\w)(?:evenings?|nights?|overnight|twilight"
    r"|swing\s*shift|closing\s*shift"
    r"|(?:2nd|second|3rd|third)\s*shift"
    r"|after[\s-]*school"
    r"|pm)(?!\w)"
    r"|\d\s*(?::\d{2})?\s*pm(?!\w)",
    re.IGNORECASE,
)

# The school districts, which are the only employers that run school buses.
# --school-bus narrows to these unless --modules says otherwise, which is what
# lets SCHOOL_BUS_RE be broad: a bare "bus" is safe here, where board-wide it
# would pull in restaurant "Bus Person" postings.
# Also the order results are reported in: Kannapolis first, since this is a
# Kannapolis community group, then the two neighbouring county districts.
SCHOOL_BUS_MODULES = ("kcs", "ccs", "rss")

# Every shape the three districts currently use: "System-Wide Bus Driver",
# "TEACHER ASSISTANT/BUS DRIVER", "Field Trip Bus Driver", "EC Lead Bus Driver",
# "Part-Time Transportation Assistant (AM)", "EC Transportation Safety
# Assistant", "Substitute Van Driver".
SCHOOL_BUS_RE = re.compile(
    r"(?<!\w)(?:bus(?:es|ing)?|van\s*driver|transportation|cdl)(?!\w)",
    re.IGNORECASE,
)

# Bus-adjacent roles that are not driving jobs, dropped from --school-bus:
# monitors and attendants ride along rather than drive, and mechanics are garage
# work. Matched narrowly on the attendant job titles the districts actually use
# ("Part-Time Transportation Assistant", "EC Transportation Safety Assistant")
# rather than on "assistant" alone, which would take Rowan-Salisbury's
# "TEACHER ASSISTANT/BUS DRIVER" — a driving job.
SCHOOL_BUS_EXCLUDE_RE = re.compile(
    r"(?<!\w)(?:monitors?|mechanics?|(?:safety|transportation)\s*assistants?)(?!\w)",
    re.IGNORECASE,
)

# A --title-match value made only of these characters is a plain term list,
# not a regex, so it gets word boundaries applied automatically.
PLAIN_TERMS_RE = re.compile(r"^[\w\s&/'|-]+$")


def compile_title_pattern(pattern: str) -> re.Pattern:
    """Compile a --title-match value into a case-insensitive pattern.

    Plain words separated by "|" are matched as whole words (plus an optional
    plural "s"), so "car" hits "Car Wash" and "Used Cars" but not "Carolina",
    "Homecare", or "Care". Anything containing regex syntax is compiled
    verbatim, so full regexes keep working unchanged.
    """
    if PLAIN_TERMS_RE.match(pattern):
        terms = [t.strip() for t in pattern.split("|") if t.strip()]
        if terms:
            body = "|".join(re.escape(t) for t in terms)
            return re.compile(rf"(?<!\w)(?:{body})s?(?!\w)", re.IGNORECASE)
    return re.compile(pattern, re.IGNORECASE)


def title_matches(job: Job, patterns: list[re.Pattern], excludes: list[re.Pattern] = []) -> bool:
    """True if the job's title matches every filter and none of the exclusions."""
    title = job.title or ""
    if any(p.search(title) for p in excludes):
        return False
    return all(p.search(title) for p in patterns)


def filename_tag(pattern: str) -> str:
    """Condense a title-match pattern into a short filename-safe tag."""
    return re.sub(r"[^\w]+", "_", pattern).strip("_").lower()[:40]


def print_employer_summary(counts: Counter, order: dict[str, int]) -> None:
    """Print a per-employer tally of the school bus jobs that survived filtering.

    Counts come from Job.company rather than the scraper name, because the two
    differ: the KCS module is named "KCS" but posts jobs as "Kannapolis City
    Schools", which is the name that appears in the output files.
    """
    print("\nSchool Bus Driver Jobs \U0001F68C\n")

    if not counts:
        print("None found.")
        return

    width = max(len(e) for e in counts)
    for employer, n in sorted(counts.items(), key=lambda kv: order.get(kv[0], len(order))):
        print(f"{employer.ljust(width)}  {n}")
    print("-" * 11)
    print(f"Total {sum(counts.values())}")


def build_posts(jobs: list[Job], label: str = "KANNAPOLIS") -> list[list[str]]:
    """Format jobs into Facebook-post-sized text chunks, splitting when a chunk would exceed MAX_LINES."""
    date_str = datetime.now().strftime("%m-%d-%y")
    header = [SEP, f"{label} JOB LISTINGS: {date_str}", SEP]

    posts: list[list[str]] = []
    chunk: list[str] = list(header)
    jobs_in_chunk = 0

    for job in jobs:
        jl = [
            f"Job Title : {job.title    or 'N/A'}",
            f"Company   : {job.company  or 'N/A'}",
            f"Location  : {job.location or 'N/A'}",
            *([f"Department: {job.department}"] if job.department else []),
            f"Link      : {job.url      or 'N/A'}",
        ]
        candidate = ([DASH] if jobs_in_chunk > 0 else []) + jl

        if len(chunk) + len(candidate) > MAX_LINES:
            posts.append(chunk)
            chunk = list(jl)
            jobs_in_chunk = 1
        else:
            chunk.extend(candidate)
            jobs_in_chunk += 1

    if chunk:
        posts.append(chunk)

    return posts


# Output files written by write_posts(), in either naming scheme: combined
# ("jobs_..._part3.txt") or --split ("kcs-jobs_..._part3.txt"). Anchored on both
# ends so --clean never touches README.md, requirements.txt, or any other .txt.
OUTPUT_FILE_RE = re.compile(r"^(?:[a-z0-9]+-)?jobs_.+_part\d+\.txt$")


def clean_previous_output(directory: str = ".") -> int:
    """Delete earlier run output (*_part{N}.txt) from directory; return the count removed."""
    removed = 0
    for name in sorted(os.listdir(directory)):
        path = os.path.join(directory, name)
        if OUTPUT_FILE_RE.match(name) and os.path.isfile(path):
            os.remove(path)
            removed += 1
    print(f"Cleaned up {removed} previous output file(s).")
    return removed


def write_posts(posts: list[list[str]], filename_prefix: str) -> None:
    """Write each post chunk to its own numbered .txt file and print a summary."""
    for i, lines in enumerate(posts, 1):
        filename = f"{filename_prefix}_part{i}.txt"
        text = "\n".join(lines)
        with open(filename, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
        print(text)
        print()
    print("=" * 40)
    for i, lines in enumerate(posts, 1):
        filename = f"{filename_prefix}_part{i}.txt"
        print(f"  Saved: {filename}  ({len(lines)} lines)")
    print("=" * 40)


def main() -> None:
    """Parse CLI args, run the selected scrapers, dedupe results, and write the output post(s)."""
    parser = argparse.ArgumentParser(description="Kannapolis job pipeline")
    parser.add_argument(
        "keyword", nargs="?", default="",
        help="Search keyword passed to modules that support it (default: all jobs)",
    )
    parser.add_argument(
        "--modules", nargs="+", metavar="MODULE",
        help=f"Run only these module(s). Available: {[s.slug for s in ALL_SCRAPERS]}",
    )
    parser.add_argument(
        "--split", action="store_true",
        help="Write a separate file set per source instead of one combined output",
    )
    parser.add_argument(
        "--part-time", action="store_true", dest="part_time",
        help="Only include jobs whose title mentions 'part time' (applies across all modules)",
    )
    parser.add_argument(
        "--evening", action="store_true",
        help="Only include jobs whose title indicates an evening/PM or second shift "
             "(applies across all modules)",
    )
    parser.add_argument(
        "--school-bus", action="store_true", dest="school_bus",
        help="Only school bus jobs (drivers, transportation assistants). Narrows "
             f"to the school districts {'/'.join(SCHOOL_BUS_MODULES)} unless "
             "--modules is given",
    )
    parser.add_argument(
        "--title-match", metavar="TERMS", dest="title_match",
        help="Only include jobs whose title matches these terms, e.g. "
             "'mechanic|automotive|car'. Plain words are matched as whole words, "
             "so 'car' skips 'Carolina' and 'Care'. A value containing regex "
             "syntax is used as a regex instead. Applies across all modules.",
    )
    parser.add_argument(
        "--clean", action="store_true",
        help="Delete previous output files (jobs_*_part{N}.txt and "
             "{slug}-jobs_*_part{N}.txt) from the current directory, then exit "
             "without running any modules",
    )
    args = parser.parse_args()

    if args.clean:
        clean_previous_output()
        return

    title_filters: list[re.Pattern] = []
    title_excludes: list[re.Pattern] = []
    tag_parts: list[str] = []
    if args.part_time:
        title_filters.append(PART_TIME_RE)
        tag_parts.append("parttime")
    if args.evening:
        title_filters.append(EVENING_RE)
        tag_parts.append("evening")
    if args.school_bus:
        title_filters.append(SCHOOL_BUS_RE)
        title_excludes.append(SCHOOL_BUS_EXCLUDE_RE)
        tag_parts.append("schoolbus")
    if args.title_match:
        try:
            title_filters.append(compile_title_pattern(args.title_match))
        except re.error as e:
            sys.exit(f"Invalid --title-match pattern {args.title_match!r}: {e}")
        tag_parts.append(filename_tag(args.title_match))
    filter_tag = "".join(f"_{t}" for t in tag_parts if t)

    scrapers = ALL_SCRAPERS
    if args.school_bus and not args.modules:
        # Ordered by SCHOOL_BUS_MODULES, not by position in ALL_SCRAPERS, so the
        # reporting order is stated in one place rather than being incidental.
        by_slug = {s.slug: s for s in ALL_SCRAPERS}
        scrapers = [by_slug[m] for m in SCHOOL_BUS_MODULES if m in by_slug]
    if args.modules:
        names = {m.lower() for m in args.modules}
        scrapers = [s for s in ALL_SCRAPERS if s.slug in names]
        if not scrapers:
            sys.exit(
                f"No modules matched: {args.modules}\n"
                f"Available: {[s.slug for s in ALL_SCRAPERS]}"
            )

    all_jobs: list[Job] = []
    seen_urls: set[str] = set()
    employer_counts: Counter[str] = Counter()
    # Employer -> the order its module ran in, so --school-bus output follows
    # SCHOOL_BUS_MODULES instead of falling back to alphabetical by company.
    employer_order: dict[str, int] = {}
    ts      = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_kw = re.sub(r"[^\w]+", "_", args.keyword).strip("_") if args.keyword else "all"

    for scraper in scrapers:
        print(f"\n{'=' * 40}")
        print(f"  {scraper.name}")
        print(f"{'=' * 40}")
        try:
            jobs = scraper.fetch(keyword=args.keyword)
            if title_filters or title_excludes:
                jobs = [j for j in jobs if title_matches(j, title_filters, title_excludes)]
            new_jobs = []
            for job in jobs:
                # Record each URL as it is accepted, not in a batch afterwards,
                # so repeats within this scraper's own results are caught too.
                if job.url:
                    if job.url in seen_urls:
                        continue
                    seen_urls.add(job.url)
                new_jobs.append(job)
            print(f"  {len(new_jobs)} unique job(s) added.")
            employer_counts.update(j.company or "Unknown" for j in new_jobs)
            for job in new_jobs:
                employer_order.setdefault(job.company or "Unknown", len(employer_order))

            if args.split and new_jobs:
                new_jobs.sort(key=lambda j: j.title.lower())
                label  = scraper.name.upper()
                posts  = build_posts(new_jobs, label=label)
                prefix = f"{scraper.slug}-jobs_{safe_kw}_{ts}{filter_tag}"
                write_posts(posts, prefix)
            else:
                all_jobs.extend(new_jobs)
        except Exception as e:
            print(f"  ERROR in {scraper.name}: {e}")

    if args.split:
        if args.school_bus:
            print_employer_summary(employer_counts, employer_order)
        return

    print(f"\n{'=' * 40}")
    print(f"  Total: {len(all_jobs)} unique job(s) across all modules")
    print(f"{'=' * 40}\n")

    if not all_jobs:
        print("Nothing to write.")
        if args.school_bus:
            print_employer_summary(employer_counts, employer_order)
        return

    if args.school_bus:
        all_jobs.sort(key=lambda j: (employer_order.get(j.company, len(employer_order)),
                                     j.title.lower()))
    else:
        all_jobs.sort(key=lambda j: (j.company.lower(), j.title.lower()))
    mod_tag = "_".join(m.lower() for m in args.modules) if args.modules else ""
    suffix  = f"_{mod_tag}" if mod_tag else ""
    suffix += filter_tag
    label   = scrapers[0].name.upper() if len(scrapers) == 1 else "KANNAPOLIS"
    posts   = build_posts(all_jobs, label=label)
    write_posts(posts, f"jobs_{safe_kw}_{ts}{suffix}")

    if args.school_bus:
        print_employer_summary(employer_counts, employer_order)


if __name__ == "__main__":
    main()
