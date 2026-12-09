"""Target job listings at the Concord store (T2169, 6150 Bayfield Pkwy), read from corporate.target.com's job search.

The search page fills in its results with JavaScript, so it's opened in a browser. `jobAddress` is the page's own
"Nearby Target Locations" filter. Each title ends with the store's number, "(T2169)", which is dropped.

Keywords are ignored: this module always returns every current posting at the store.
"""

import re
from urllib.parse import quote, urlencode

from playwright.sync_api import sync_playwright

from .base import BaseScraper, Job
from .identity import USER_AGENT  # noqa: F401  (also makes plain requests calls identify themselves)

BASE_URL = "https://corporate.target.com"
ADDRESS = "6150 Bayfield Pkwy, Concord, NC"
MAX_PAGES = 10

CARDS_JS = """els => els.map(el => {
    const a = el.querySelector("a.search-results--title-link");
    return {title: a?.textContent || "", href: a?.getAttribute("href") || "",
            meta: [...el.querySelectorAll(".search-results--meta-item")].map(m => m.textContent.trim())};
})"""


def _page_url(page: int) -> str:
    """The search page for the store's openings, as a visitor would filter it."""
    params = {"currentPage": page, "lat": "35.49108", "lon": "-80.58092",
              "location": "28083 Kannapolis, NC", "jobAddress": ADDRESS}
    return f"{BASE_URL}/careers/job-search?{urlencode(params, quote_via=quote)}"


def _title(text: str) -> str:
    """Collapse whitespace, close up stray spaces before commas and drop the trailing store number."""
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s*\(T\d{4}\)$", "", text)
    return re.sub(r"\s+([,)])", r"\1", text)


class TargetScraper(BaseScraper):
    @property
    def name(self) -> str:
        return "Target"

    @property
    def slug(self) -> str:
        return "target"

    def fetch(self, keyword: str = "") -> list[Job]:
        """Page through the store's search results until as many postings are read as the page says there are."""
        results: list[Job] = []
        seen: set[str] = set()
        total = 0

        print("  Loading Target search results...")
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page(user_agent=USER_AGENT)
                for n in range(1, MAX_PAGES + 1):
                    resp = page.goto(_page_url(n), wait_until="domcontentloaded", timeout=45000)
                    if resp is None or resp.status != 200:
                        raise RuntimeError(f"HTTP {resp.status if resp else '?'} from corporate.target.com")
                    # The count is filled in with the results; without it (a block, a new layout) this times out and raises.
                    count = page.wait_for_function(
                        r"() => document.querySelector('.pagination--count')?.textContent.match(/([\d,]+)\s+results?/i)?.[1]",
                        timeout=30000).json_value()
                    total = int(count.replace(",", ""))

                    new_count = 0
                    for card in page.eval_on_selector_all(".search-results--job-item", CARDS_JS):
                        title, url = _title(card["title"]), BASE_URL + card["href"]
                        if not title or not card["href"] or url in seen:
                            continue
                        seen.add(url)
                        new_count += 1
                        if ADDRESS not in card["meta"]:
                            continue
                        schedule = next((m for m in card["meta"] if re.fullmatch(r"(?:full|part)[\s-]*time", m, re.IGNORECASE)), "")
                        print(f"  {title}  |  {ADDRESS}  |  {schedule}")
                        results.append(Job(
                            title=title,
                            company="Target",
                            location=ADDRESS,
                            url=url,
                            source="Target",
                            schedule=schedule,
                        ))
                    if len(seen) >= total or not new_count:
                        break
            finally:
                browser.close()

        if len(seen) < total:
            raise RuntimeError(f"read {len(seen)} of Target's {total} openings; has the page changed?")
        print(f"  Found {len(results)} job(s).")
        return results
