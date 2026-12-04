"""Shared data model and interface that every scraper module implements."""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class Job:
    """A single normalized job listing produced by any scraper."""
    title: str
    company: str
    location: str
    url: str
    source: str
    department: str = ""  # when the source names one
    schedule: str = ""  # "Part-time" or "Full-time", when the source says


class BaseScraper(ABC):
    """Common interface for a job source. Subclass and implement `name` and `fetch`."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable source name, used in console output and report headers."""
        ...

    @property
    def slug(self) -> str:
        """Short lowercase CLI identifier used with --modules. Defaults to name.lower()."""
        return self.name.lower()

    @abstractmethod
    def fetch(self, keyword: str = "") -> list[Job]:
        """Fetch current listings, optionally filtered by keyword, as a list of Job."""
        ...


def page_ok(resp, first: bool) -> bool:
    """True if a page of listings came back. A refusal or an error raises, so it's never mistaken for "no openings"
    (Monarch's 429s, Dec. 2026) or for the end of the list; only a 404 after the first page means there are no more."""
    if resp.status_code == 200:
        return True
    if resp.status_code == 404 and not first:
        return False
    raise RuntimeError(f"HTTP {resp.status_code} from {resp.url.split('/')[2]}")
