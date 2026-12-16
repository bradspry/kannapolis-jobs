"""Gordon Food Service job listings near Kannapolis (its Concord distribution center), from its Workday careers site.

Like the Crown Bioscience reader, the careers page is opened once in a headless browser, already filtered to the
Concord location (the page's own "Concord, North Carolina" location filter), and the posting list that page loads for
itself is read from that one visit (no clicks, no extra requests). Workday answers a plain request to that list with
an HTML page, so the browser is needed.

Until Dec. 16, 2026 this read the drawn page of every North Carolina opening, waiting for the network to go quiet:
it timed out some days, and since the page shows 20 at a time, Concord's openings could fall past the first page
(Dec. 14: "0 openings found"). Filtered to Concord, the list is the location's own (4 that day).
"""

import json
import re

from playwright.sync_api import sync_playwright

from .base import BaseScraper, Job
from .identity import USER_AGENT

SITE = "https://gfs.wd5.myworkdayjobs.com"
CONCORD = "8af9f8995a670100b54bb7368f130000"  # the careers page's location filter "Concord, North Carolina"
LISTING_URL = f"{SITE}/en-US/usjobs-gen-gfs/jobs?locations={CONCORD}"
LIST_DATA = "/wday/cxs/gfs/usjobs-gen-gfs/jobs"  # what the page itself loads to draw the list


def _clean(text: str) -> str:
    """Collapse whitespace and trim."""
    return re.sub(r"\s+", " ", text or "").strip()


class GFSScraper(BaseScraper):
    @property
    def name(self) -> str:
        return "Gordon Food Service"

    @property
    def slug(self) -> str:
        return "gfs"

    def fetch(self, keyword: str = "") -> list[Job]:
        """Open the careers page once, filtered to Concord, and keep the postings it lists."""
        with sync_playwright() as p:
            print("  Launching browser...")
            browser = p.chromium.launch(headless=True)
            page = browser.new_context(user_agent=USER_AGENT).new_page()
            print("  Loading Gordon Food Service job listings...")
            try:
                with page.expect_response(lambda r: LIST_DATA in r.url and r.request.method == "POST", timeout=60000) as info:
                    page.goto(LISTING_URL, wait_until="domcontentloaded", timeout=60000)
                resp = info.value
                if resp.status != 200:
                    raise RuntimeError(f"HTTP {resp.status} from {SITE}")
                body = json.loads(resp.request.post_data or "{}")
                data = resp.json()
            finally:
                browser.close()

        if CONCORD not in ((body.get("appliedFacets") or {}).get("locations") or []):
            raise RuntimeError("the page didn't apply the Concord location filter")
        postings = data.get("jobPostings") or []
        results: list[Job] = []
        for j in postings:
            title = _clean(j.get("title") or "")
            path = j.get("externalPath") or ""
            if not title or not path:
                continue
            location = _clean(j.get("locationsText") or "")
            location = location if "concord" in location.lower() else "Concord, North Carolina"  # "2 Locations": Concord is one
            print(f"  {title}  |  {location}")
            results.append(Job(title=title, company="Gordon Food Service", location=location,
                               url=f"{SITE}/en-US/usjobs-gen-gfs{path}", source="Gordon Food Service"))
        total = data.get("total") or len(postings)
        if total > len(postings):
            print(f"  Note: {total} listed, only the first {len(postings)} read")
        print(f"  Found {len(results)} job(s).")
        return results
