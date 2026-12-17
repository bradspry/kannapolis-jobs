"""Crown Bioscience job listings in Kannapolis, from its Workday careers page.

Crown Bioscience (preclinical cancer research; a lab at the N.C. Research Campus in Kannapolis) posts its openings
on its parent JSR's Workday site. Like the Gordon Food Service reader, the careers page is opened in a headless
browser, like a person would see it; the posting list that page loads for itself is read from that one visit
(no clicks, no extra requests; one second visit if the first times out). Only postings in Kannapolis are kept, so the widget stays hidden while there are
none. A posting open in several places shows "N Locations" in the list; those are kept only if the page's own
search for "Kannapolis" returned them, which is the search this visit makes.
"""

import json
import re

from playwright.sync_api import TimeoutError as PlaywrightTimeout, sync_playwright

from .base import BaseScraper, Job
from .identity import USER_AGENT

SITE = "https://jsrglobal.wd1.myworkdayjobs.com"
LISTING_URL = f"{SITE}/en-US/CrownBio?q=Kannapolis"
LIST_DATA = "/wday/cxs/jsrglobal/CrownBio/jobs"  # what the page itself loads to draw the list


def _clean(text: str) -> str:
    """Collapse whitespace and trim."""
    return re.sub(r"\s+", " ", text or "").strip()


class CrownBioScraper(BaseScraper):
    @property
    def name(self) -> str:
        return "Crown Bioscience"

    @property
    def slug(self) -> str:
        return "crownbio"

    def fetch(self, keyword: str = "") -> list[Job]:
        """Open the careers page once, searched for Kannapolis, and keep the Kannapolis postings it lists."""
        with sync_playwright() as p:
            print("  Launching browser...")
            browser = p.chromium.launch(headless=True)
            try:
                # Workday is sometimes slow to answer GitHub's servers (timeouts on about half the runs, Dec. 11-17,
                # 2026, while the same visit from elsewhere took seconds): one more visit before calling it a failure.
                for attempt in (1, 2):
                    page = browser.new_context(user_agent=USER_AGENT).new_page()
                    print("  Loading Crown Bioscience job listings..." if attempt == 1 else "  Timed out; trying once more...")
                    try:
                        with page.expect_response(lambda r: LIST_DATA in r.url and r.request.method == "POST", timeout=60000) as info:
                            page.goto(LISTING_URL, wait_until="domcontentloaded", timeout=60000)
                        break
                    except PlaywrightTimeout:
                        page.context.close()
                        if attempt == 2:
                            raise
                resp = info.value
                if resp.status != 200:
                    raise RuntimeError(f"HTTP {resp.status} from {SITE}")
                body = json.loads(resp.request.post_data or "{}")
                data = resp.json()
            finally:
                browser.close()

        searched = "kannapolis" in (body.get("searchText") or "").lower()
        postings = data.get("jobPostings") or []
        results: list[Job] = []
        for j in postings:
            title = _clean(j.get("title") or "")
            location = _clean(j.get("locationsText") or "")
            path = j.get("externalPath") or ""
            here = "kannapolis" in location.lower() or (searched and re.match(r"\d+ Locations", location))
            if not title or not path or not here:
                continue
            print(f"  {title}  |  {location}")
            results.append(Job(title=title, company="Crown Bioscience", location=location if "annapolis" in location else "Kannapolis, NC",
                               url=f"{SITE}/en-US/CrownBio{path}", source="Crown Bioscience"))
        print(f"  Found {len(results)} job(s) ({data.get('total', len(postings))} listed for the search).")
        return results
