"""Wayne Brothers job listings from its Viewpoint careers page, North Carolina postings only.

Wayne Brothers (concrete, sitework and geotechnical construction; headquartered in Davidson, with an office in
downtown Kannapolis) lists its openings on a Viewpoint for Cloud careers page that is built in the browser. It's
opened once in a headless browser, like a person would see it, and the posting list that page loads for itself
(title, city, state, date and each posting's id) is read from that one visit: no clicks, no extra requests. Each
posting's own page is /careers/jobdetails/<id>. The list also carries postings in Georgia, South Carolina and
Tennessee; only North Carolina ones are kept.

Gentle by design (Brad, Dec. 9, 2026): an earlier version clicked through every posting, reloading the list each
time, and the site began answering with errors. One visit per run.
"""

import re

from playwright.sync_api import sync_playwright

from .base import BaseScraper, Job
from .identity import USER_AGENT

SITE = "https://waynebrothersinc-hff.viewpointforcloud.com"
LISTING_URL = f"{SITE}/careers/BrowseJobs"
LIST_DATA = "/Careers/GetJobReqSearchExternal"  # what the page itself loads to draw the list


def _clean(text: str) -> str:
    """Collapse whitespace and trim."""
    return re.sub(r"\s+", " ", text or "").strip()


class WayneBrothersScraper(BaseScraper):
    @property
    def name(self) -> str:
        return "Wayne Brothers"

    @property
    def slug(self) -> str:
        return "waynebrothers"

    def fetch(self, keyword: str = "") -> list[Job]:
        """Open the careers page once and keep the North Carolina postings it lists."""
        with sync_playwright() as p:
            print("  Launching browser...")
            browser = p.chromium.launch(headless=True)
            page = browser.new_context(user_agent=USER_AGENT).new_page()
            print("  Loading Wayne Brothers job listings...")
            try:
                with page.expect_response(lambda r: LIST_DATA in r.url, timeout=60000) as info:
                    page.goto(LISTING_URL, wait_until="domcontentloaded", timeout=60000)
                resp = info.value
                if resp.status != 200:
                    raise RuntimeError(f"HTTP {resp.status} from {LISTING_URL}")
                postings = resp.json()
            finally:
                browser.close()

        results: list[Job] = []
        seen: set[str] = set()
        for j in postings:
            title, city, state, rid = (_clean(str(j.get(k) or "")) for k in ("PositionTitle", "City", "State", "ReqID"))
            if state != "NC" or not title or not rid or rid in seen:
                continue
            seen.add(rid)
            location = f"{city}, NC" if city else "North Carolina"
            print(f"  {title}  |  {location}")
            results.append(Job(
                title=title,
                company="Wayne Brothers",
                location=location,
                url=f"{SITE}/careers/jobdetails/{rid}",
                source="Wayne Brothers",
            ))
        print(f"  Found {len(results)} job(s) ({len(postings)} listed in all states).")
        return results
