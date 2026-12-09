"""Lowes Foods job listings from its iCIMS careers site, filtered to Kannapolis, NC.

lowesfoods.com/careers links to careers-lowesfoods.icims.com ("See all openings"). Its search pages are plain
HTML (with `in_iframe=1`, which the site's own wrapper page uses) and take a location from the search form's
list. A town is in that list only while it has openings, so no Kannapolis there means no openings.
(Until Dec. 2026 this read Appcast's landing-page API, which is gone.)

Keywords are ignored: this module always returns every current Kannapolis posting.
"""

import html
import re

import requests

from .base import BaseScraper, Job, page_ok
from .identity import USER_AGENT  # noqa: F401  (also makes plain requests calls identify themselves)

BASE_URL = "https://careers-lowesfoods.icims.com"
SEARCH_URL = f"{BASE_URL}/jobs/search"
LOCATION_ID = "12781-12817-Kannapolis"
TARGET_LOCATION = "us-nc-kannapolis"
MAX_PAGES = 10

HEADERS = {"User-Agent": USER_AGENT}

CARD_RE = re.compile(r'<li class="iCIMS_JobCardItem">(.*?)</li>', re.DOTALL)
LOCATION_RE = re.compile(r"Job Locations</span>\s*<span\s*>(.*?)</span>", re.DOTALL)
LINK_RE = re.compile(r'<a href="([^"?]+/jobs/\d+/[^"?]*)[^"]*" class="iCIMS_Anchor".*?<h3[^>]*>(.*?)</h3>', re.DOTALL)
ADDRESS_RE = re.compile(r'>Address</span>\s*</dt>\s*<dd[^>]*>\s*<span\s*>(.*?)</span>', re.DOTALL)
PAGES_RE = re.compile(r"Page\s+\d+\s+of\s+(\d+)", re.IGNORECASE)


def _clean(text: str) -> str:
    """Drop tags and entities, collapse whitespace and trim."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text or ""))).strip()


class LowesFoodsScraper(BaseScraper):
    @property
    def name(self) -> str:
        return "Lowes Foods"

    @property
    def slug(self) -> str:
        return "lowesfoods"

    def fetch(self, keyword: str = "") -> list[Job]:
        """Page through the Kannapolis search results."""
        results: list[Job] = []
        seen: set[str] = set()

        print("  Fetching Lowes Foods job listings...")
        for page in range(MAX_PAGES):
            params = {"ss": 1, "searchLocation": LOCATION_ID, "in_iframe": 1, "pr": page}
            resp = requests.get(SEARCH_URL, params=params, headers=HEADERS, timeout=20)
            if not page_ok(resp, first=page == 0):
                break
            if 'value="12781-' not in resp.text:
                raise RuntimeError("no location list on the Lowes Foods search page; has it changed?")
            if f'value="{LOCATION_ID}"' not in resp.text:
                break  # no openings in Kannapolis

            cards = CARD_RE.findall(resp.text)
            if page == 0 and not cards:
                raise RuntimeError("Kannapolis is listed but no openings were found; has the page changed?")
            for card in cards:
                loc, link, addr = LOCATION_RE.search(card), LINK_RE.search(card), ADDRESS_RE.search(card)
                if not loc or not link or TARGET_LOCATION not in _clean(loc.group(1)).lower():
                    continue
                url, title = link.group(1), _clean(link.group(2))
                if not title or url in seen:
                    continue
                seen.add(url)

                street = _clean(addr.group(1)) if addr else ""
                location = f"{street}, Kannapolis, NC" if street else "Kannapolis, NC"
                print(f"  {title}  |  {location}")
                results.append(Job(
                    title=title,
                    company="Lowes Foods",
                    location=location,
                    url=url,
                    source="Lowes Foods",
                ))

            pages = PAGES_RE.search(resp.text)
            if page + 1 >= (int(pages.group(1)) if pages else 1):
                break

        print(f"  Found {len(results)} job(s).")
        return results
