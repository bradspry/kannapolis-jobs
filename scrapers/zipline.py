"""Zipline job listings in North Carolina, from Greenhouse's public Job Board API.

Zipline (drone delivery; on the City of Kannapolis's list of the area's significant employers) posts its openings
on Greenhouse, whose Job Board API is public and documented (developers.greenhouse.io/job-board.html): one request
returns every posting with its location and link. Most are in California, Texas, Africa and elsewhere; only
postings in North Carolina are kept, so the widget stays hidden while there are none.
"""

import re

import requests

from .base import BaseScraper, Job, page_ok
from .identity import USER_AGENT

API_URL = "https://boards-api.greenhouse.io/v1/boards/flyzipline/jobs"
NC = re.compile(r"\bNorth Carolina\b|,\s*NC\b|\bKannapolis\b")


def _clean(text: str) -> str:
    """Collapse whitespace and trim."""
    return re.sub(r"\s+", " ", text or "").strip()


class ZiplineScraper(BaseScraper):
    @property
    def name(self) -> str:
        return "Zipline"

    @property
    def slug(self) -> str:
        return "zipline"

    def fetch(self, keyword: str = "") -> list[Job]:
        """One request for the whole board; keep North Carolina postings."""
        print("  Fetching Zipline job listings...")
        resp = requests.get(API_URL, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}, timeout=30)
        if not page_ok(resp, first=True):
            return []
        postings = resp.json().get("jobs") or []
        results: list[Job] = []
        for j in postings:
            title = _clean(j.get("title") or "")
            location = _clean((j.get("location") or {}).get("name") or "")
            url = j.get("absolute_url") or ""
            if not title or not url or not NC.search(location):
                continue
            # A posting open in several cities lists them all; show just the North Carolina ones.
            here = "; ".join(p.strip() for p in location.split(";") if NC.search(p)) or location
            print(f"  {title}  |  {here}")
            results.append(Job(title=title, company="Zipline", location=here, url=url, source="Zipline"))
        print(f"  Found {len(results)} job(s) ({len(postings)} on the whole board).")
        return results
