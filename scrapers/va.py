"""Salisbury VA (W.G. "Bill" Hefner VA Medical Center) job listings, from the USAJOBS Search API.

Federal jobs are posted on USAJOBS, whose Search API is public and documented (developer.usajobs.gov). It needs a
free API key, and each request must say who's calling: per USAJOBS, the User-Agent "should be the email address
used when requesting the API Key". Both come from the environment (the dashboard's "Refresh jobs" workflow passes
its secrets in): USAJOBS_KEY, and the email inside KDASH_CONTACT (Brad registered with that address, Dec. 9, 2026),
or USAJOBS_EMAIL if set. One request a day: every Department of Veterans Affairs opening (agency code VA) located
in Salisbury, N.C. (nationwide remote postings are left out). Each links to its official announcement on USAJOBS, where people apply.
"""

import os
import re

import requests

from .base import BaseScraper, Job, page_ok

API_URL = "https://data.usajobs.gov/api/search"
PARAMS = {"Organization": "VA", "LocationName": "Salisbury, North Carolina", "ResultsPerPage": 500}
# USAJOBS position schedule codes (its codelist/positionscheduletypes): 1 full-time, 2 part-time
SCHEDULES = {"1": "Full-time", "2": "Part-time"}
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def _clean(text: str) -> str:
    """Collapse whitespace and trim."""
    return re.sub(r"\s+", " ", text or "").strip()


def _credentials() -> tuple[str, str]:
    key = os.environ.get("USAJOBS_KEY", "").strip()
    email = os.environ.get("USAJOBS_EMAIL", "").strip()
    if not email:
        m = EMAIL.search(os.environ.get("KDASH_CONTACT", ""))
        email = m.group(0) if m else ""
    if not key or not email:
        raise RuntimeError("USAJOBS_KEY and the registered email (in KDASH_CONTACT or USAJOBS_EMAIL) are needed")
    return key, email


class VAScraper(BaseScraper):
    @property
    def name(self) -> str:
        return "Salisbury VA Medical Center"

    @property
    def slug(self) -> str:
        return "va"

    def fetch(self, keyword: str = "") -> list[Job]:
        """Page through VA openings in Salisbury (500 a page; one request in practice)."""
        key, email = _credentials()
        headers = {"Host": "data.usajobs.gov", "User-Agent": email, "Authorization-Key": key, "Accept": "application/json"}
        results: list[Job] = []
        seen: set[str] = set()
        print("  Fetching Salisbury VA job listings (USAJOBS)...")
        for page in range(1, 21):
            resp = requests.get(API_URL, params={**PARAMS, "Page": page}, headers=headers, timeout=30)
            if not page_ok(resp, first=page == 1):
                break
            sr = resp.json().get("SearchResult") or {}
            items = sr.get("SearchResultItems") or []
            for it in items:
                d = it.get("MatchedObjectDescriptor") or {}
                title = _clean(d.get("PositionTitle"))
                url = d.get("PositionURI") or ""
                places = [_clean(loc.get("LocationName")) for loc in d.get("PositionLocation") or []]
                here = next((p for p in places if p.lower().startswith("salisbury, north carolina")), "")
                if not title or not url or not here or url in seen:
                    continue
                seen.add(url)
                codes = {str(s.get("Code")) for s in d.get("PositionSchedule") or []}  # names come back blank; codes don't
                url = url.replace("https://www.usajobs.gov:443/", "https://www.usajobs.gov/")
                where = "Salisbury, NC" if len(places) == 1 else f"Salisbury, NC (one of {len(places)} locations)"
                results.append(Job(
                    title=title,
                    company="Salisbury VA Medical Center",
                    location=where,
                    url=url,
                    source="USAJOBS",
                    schedule=SCHEDULES.get(min(codes), "") if len(codes) == 1 else "",
                ))
                print(f"  {title}  |  {here}")
            total = int(sr.get("SearchResultCountAll") or 0)
            if page * PARAMS["ResultsPerPage"] >= total or not items:
                break
        print(f"  Found {len(results)} job(s).")
        return results
