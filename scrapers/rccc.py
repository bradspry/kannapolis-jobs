"""Rowan-Cabarrus Community College job postings, from its careers site on SchoolJobs (NEOGOV).

The college moved its postings from PeopleAdmin (rcccjobs.com, whose Atom feed this read until Dec. 2026) to
schooljobs.com/careers/rccc around Dec. 6, 2026; rccc.edu/jobs now redirects there. The old board still loads with
"Search Postings (0)", so the old reader found nothing and said nothing. This one reads the list the careers page
loads for itself (the same request its own pager makes), page by page, with a pause between pages. schooljobs.com
has no robots.txt (404, checked Dec. 30, 2026). A page that doesn't come back, or a first page with no listings,
raises, so an empty or moved board is reported rather than read as "no openings"."""

import html
import re
import time

import requests

from .base import BaseScraper, Job, page_ok
from .identity import USER_AGENT

CAREERS_URL = "https://www.schooljobs.com/careers/rccc"
LIST_URL = "https://www.schooljobs.com/careers/home/index"
BASE_URL = "https://www.schooljobs.com"
MAX_PAGES = 30


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text or ""))).strip()


def _items(page: str) -> list[dict]:
    """Each posting on a page of the list: title, link, department, campus and schedule."""
    out = []
    for m in re.finditer(r'<li class="list-item" data-job-id="(\d+)">(.*?)<div class="list-published">', page, re.S):
        body = m.group(2)
        link = re.search(r'<a[^>]*class="item-details-link"[^>]*data-department-name="([^"]*)"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', body, re.S)
        if not link:
            continue
        meta = [_clean(x) for x in re.findall(r"<li>(.*?)</li>", re.search(r'<ul class="list-meta">(.*?)</ul>', body, re.S).group(1), re.S)] \
            if '<ul class="list-meta">' in body else []
        kind = next((x for x in meta if re.search(r"Full-time|Part-time|Adjunct|Temporary", x, re.I)), "")
        campus = next((x for x in meta if x and x is not kind and not x.startswith("Department:")), "")
        out.append({
            "id": m.group(1),
            "title": _clean(link.group(3)),
            "url": BASE_URL + html.unescape(link.group(2)),
            "department": re.sub(r"^UG\s*-\s*", "", _clean(link.group(1))),  # the site files every department under "UG - "
            "campus": campus,
            "schedule": "Part-time" if re.search(r"Part-time|Adjunct|\(PT\)", kind + " " + _clean(link.group(3)), re.I)
                        else "Full-time" if re.search(r"Full-time", kind, re.I) else "",
        })
    return out


class RCCCScraper(BaseScraper):
    @property
    def name(self) -> str:
        return "RCCC"

    @property
    def slug(self) -> str:
        return "rccc"

    def fetch(self, keyword: str = "") -> list[Job]:
        print("  Fetching RCCC postings (SchoolJobs)...")
        headers = {"User-Agent": USER_AGENT, "X-Requested-With": "XMLHttpRequest", "Referer": CAREERS_URL}
        kw, seen, results = keyword.lower(), set(), []
        for n in range(1, MAX_PAGES + 1):
            resp = requests.get(LIST_URL, params={"agency": "rccc", "sort": "PositionTitle", "isDescendingSort": "false", "page": n},
                                headers=headers, timeout=60)
            if not page_ok(resp, n == 1):
                break
            items = [x for x in _items(resp.text) if x["id"] not in seen]
            if not items:
                if n == 1:
                    raise RuntimeError("RCCC's careers page listed no postings (did it move again?)")
                break
            for x in items:
                seen.add(x["id"])
                if kw and kw not in x["title"].lower():
                    continue
                campus = x["campus"].removesuffix(", NC")
                print(f"  {x['title']}  |  {campus}")
                results.append(Job(title=x["title"], company="RCCC", location=f"RCCC {campus}" if campus else "Rowan & Cabarrus counties, NC",
                                   url=x["url"], source="RCCC", department=x["department"], schedule=x["schedule"]))
            if "PagedList-skipToNext disabled" in resp.text or "PagedList-skipToNext" not in resp.text:
                break
            time.sleep(1.5)
        print(f"  Found {len(results)} job(s).")
        return results
