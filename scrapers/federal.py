"""Federal jobs within commuting distance of Kannapolis, from the USAJOBS Search API.

The same documented API, key and caller identity as the Salisbury VA reader (scrapers/va.py). One request a day:
every federal opening, any agency, with a work location within 25 miles of Kannapolis. 25 miles is the commuting
widget's own break (Census LEHD OnTheMap, 2024): about 73% of working Kannapolis residents work in Kannapolis or
in places within 25 miles (Charlotte, 22 miles, is the biggest), and going out to 40 miles adds only 3 points.

Left out: nationwide remote postings, and the VA openings in Salisbury, which have their own widget. Many postings
are one ad open in hundreds of places (the FAA's direct-hire engineers list 1,176); each is kept, labeled with the
nearest place within 25 miles and how many places it lists, so the local ones are plain to see.
"""

import math
import re

import requests

from .base import BaseScraper, Job, page_ok
from .va import API_URL, SCHEDULES, _credentials

HOME = (35.487, -80.6262)  # Kannapolis, as the commuting widget places it
RADIUS_MI = 25
PARAMS = {"LocationName": "Kannapolis, North Carolina", "Radius": RADIUS_MI, "ResultsPerPage": 500}


def _clean(text) -> str:
    """Collapse whitespace and trim."""
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _miles(lat, lon) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (HOME[0], HOME[1], float(lat), float(lon)))
    a = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 3958.8 * math.asin(math.sqrt(a))


def _place(name: str) -> str:
    """'Concord, North Carolina' -> 'Concord, NC'."""
    return re.sub(r",\s*North Carolina$", ", NC", name)


class FederalScraper(BaseScraper):
    @property
    def name(self) -> str:
        return "Federal Jobs Nearby"

    @property
    def slug(self) -> str:
        return "federal"

    def fetch(self, keyword: str = "") -> list[Job]:
        key, email = _credentials()
        headers = {"Host": "data.usajobs.gov", "User-Agent": email, "Authorization-Key": key, "Accept": "application/json"}
        results: list[Job] = []
        seen: set[str] = set()
        print("  Fetching federal job listings near Kannapolis (USAJOBS)...")
        for page in range(1, 21):
            resp = requests.get(API_URL, params={**PARAMS, "Page": page}, headers=headers, timeout=30)
            if not page_ok(resp, first=page == 1):
                break
            sr = resp.json().get("SearchResult") or {}
            items = sr.get("SearchResultItems") or []
            for it in items:
                d = it.get("MatchedObjectDescriptor") or {}
                title, url = _clean(d.get("PositionTitle")), _clean(d.get("PositionURI"))
                locs = d.get("PositionLocation") or []
                near = []
                for loc in locs:
                    try:
                        m = _miles(loc.get("Latitude"), loc.get("Longitude"))
                    except (TypeError, ValueError):
                        continue
                    if m <= RADIUS_MI:
                        near.append((m, _place(_clean(loc.get("LocationName")))))
                if not title or not url or not near or url in seen:
                    continue
                dept = _clean(d.get("DepartmentName"))
                if dept == "Department of Veterans Affairs" and any(p.startswith("Salisbury, NC") for _, p in near):
                    continue  # the Salisbury VA widget has it
                seen.add(url)
                near.sort()
                where = near[0][1] if len(locs) == 1 else f"{near[0][1]} (one of {len(locs):,} locations)"
                codes = {str(s.get("Code")) for s in d.get("PositionSchedule") or []}
                agency = "Veterans Affairs" if dept == "Department of Veterans Affairs" else _clean(d.get("OrganizationName"))
                results.append(Job(
                    title=title,
                    company=agency,
                    location=where,
                    url=url.replace("https://www.usajobs.gov:443/", "https://www.usajobs.gov/"),
                    source="USAJOBS",
                    department=agency,
                    schedule=SCHEDULES.get(min(codes), "") if len(codes) == 1 else "",
                ))
                print(f"  {title}  |  {agency}  |  {where}")
            total = int(sr.get("SearchResultCountAll") or 0)
            if page * PARAMS["ResultsPerPage"] >= total or not items:
                break
        print(f"  Found {len(results)} job(s).")
        return results
