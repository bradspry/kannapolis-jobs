"""State of North Carolina jobs in Cabarrus and Rowan counties, from the State's Workday careers site.

The State posts its openings on Workday (nc.wd108.myworkdayjobs.com/NC_Careers; robots.txt allows /NC_Careers/).
Like the Crown Bioscience reader, the careers page is opened once in a headless browser, filtered to Cabarrus and
Rowan counties the way a person would filter it (Brad's choice, Dec. 9, 2026), and the posting list the page loads
for itself is read from that visit; when there's more than one page, the page's own Next button is pressed, the way
a person would, with a pause between pages. Each posting gives its title, location, agency and job number.

Many postings are one ad open across the state ("102 Locations"); each is kept, labeled with how many places it
lists, so the ones posted only here are plain to see.
"""

import json
import re

from playwright.sync_api import sync_playwright

from .base import BaseScraper, Job
from .identity import USER_AGENT

SITE = "https://nc.wd108.myworkdayjobs.com"
COUNTIES = {  # Workday location ids, from the careers site's own filter
    "Cabarrus County, NC": "4c5533ba0a0210014f33d7ca91ee0000",
    "Rowan County, NC": "4c5533ba0a0210014f369a9851710000",
}
LISTING_URL = f"{SITE}/en-US/NC_Careers?" + "&".join(f"locations={i}" for i in COUNTIES.values())
LIST_DATA = "/wday/cxs/nc/NC_Careers/jobs"  # what the page itself loads to draw the list
MAX_PAGES = 10
PAUSE_MS = 3000


def _clean(text) -> str:
    """Collapse whitespace and trim."""
    return re.sub(r"\s+", " ", str(text or "")).strip()


class StateJobsScraper(BaseScraper):
    @property
    def name(self) -> str:
        return "State Jobs Nearby"

    @property
    def slug(self) -> str:
        return "statejobs"

    def fetch(self, keyword: str = "") -> list[Job]:
        """Open the filtered careers page and page through it with its own Next button."""
        postings: list[dict] = []
        total = None
        with sync_playwright() as p:
            print("  Launching browser...")
            browser = p.chromium.launch(headless=True)
            page = browser.new_context(user_agent=USER_AGENT).new_page()
            is_list = lambda r: LIST_DATA in r.url and r.request.method == "POST"  # noqa: E731
            print("  Loading State of North Carolina job listings (Cabarrus and Rowan)...")
            try:
                with page.expect_response(is_list, timeout=60000) as info:
                    page.goto(LISTING_URL, wait_until="domcontentloaded", timeout=60000)
                for n in range(MAX_PAGES):
                    resp = info.value
                    if resp.status != 200:
                        raise RuntimeError(f"HTTP {resp.status} from {SITE}")
                    data = resp.json()
                    if total is None:
                        total = int(data.get("total") or 0)
                    postings += data.get("jobPostings") or []
                    if len(postings) >= total:
                        break
                    nxt = page.locator("button[aria-label='next']")
                    nxt.wait_for(timeout=20000)
                    page.wait_for_timeout(PAUSE_MS)
                    with page.expect_response(is_list, timeout=60000) as info:
                        nxt.click()
            finally:
                browser.close()

        results: list[Job] = []
        seen: set[str] = set()
        for j in postings:
            title, path = _clean(j.get("title")), j.get("externalPath") or ""
            if not title or not path or path in seen:
                continue
            seen.add(path)
            bullets = [_clean(b) for b in j.get("bulletFields") or []]
            agency = next((b for b in bullets if b and not re.match(r"^(JR-\d+|\d{4}-\d{2}-\d{2})$", b)), "")
            where = _clean(j.get("locationsText"))
            m = re.match(r"(\d+) Locations", where)
            if m:  # an ad open in many places; the filter guarantees Cabarrus or Rowan is one, but not which
                where = f"{int(m.group(1)):,} locations, including Cabarrus or Rowan County"
            results.append(Job(title=title, company=agency or "State of North Carolina", location=where,
                               url=f"{SITE}/en-US/NC_Careers{path}", source="State of North Carolina", department=agency))
            print(f"  {title}  |  {agency}  |  {where}")
        print(f"  Found {len(results)} job(s) ({total} listed for Cabarrus and Rowan).")
        return results
