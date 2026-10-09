"""Papers published on PMLR (Proceedings of Machine Learning Research).

PMLR assigns no DOIs, so a paper is keyed by its volume and slug, as in
``pmlr:v9/glorot10a``. AISTATS papers that reach scimesh without a usable DOI
are found by title in the bibliography PMLR publishes for each volume.
"""

from __future__ import annotations

import asyncio
import re
import unicodedata

import httpx

BASE_URL = "https://proceedings.mlr.press"

_URL = re.compile(
    r"^https?://proceedings\.mlr\.press/([vr]\d+)/([\w-]+?)(?:\.html|/[\w-]+\.pdf)$",
    re.IGNORECASE,
)
_KEY = re.compile(r"^pmlr:([vr]\d+)/([\w-]+)$")
_VOLUME = re.compile(r'<a href="([vr]\d+)"><b>Volume \w+</b></a>([^<]*)</li>')
_YEAR = re.compile(r"\d{4}")
_FIELD = re.compile(r"^\s*(title|url)\s*=\s*\{(.*)\},?\s*$", re.MULTILINE)


def key_from_url(url: str) -> str | None:
    """Key for a PMLR paper page or PDF URL, or None for any other URL.

    Example:
        >>> key_from_url("https://proceedings.mlr.press/v9/glorot10a/glorot10a.pdf")
        'pmlr:v9/glorot10a'
    """
    match = _URL.match(url.strip())
    if match is None:
        return None
    return f"pmlr:{match.group(1).lower()}/{match.group(2).lower()}"


def parse_key(key: str) -> tuple[str, str] | None:
    """Volume and slug of a PMLR key, or None when the key is not one."""
    match = _KEY.match(key)
    return (match.group(1), match.group(2)) if match else None


def _normalize_title(title: str) -> str:
    """Lowercase letters and digits only, so LaTeX markup and accents compare equal."""
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", title).lower())


class AistatsIndex:
    """Finds AISTATS papers on PMLR by title.

    The volume list and each volume's bibliography are fetched once per
    instance; pass a client with a caching transport to keep them across runs.

    Args:
        client: Client for proceedings.mlr.press.
    """

    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client
        self._lock = asyncio.Lock()
        self._volumes: dict[int, str] | None = None
        self._titles: dict[str, dict[str, str]] = {}

    async def find(self, title: str, year: int) -> str | None:
        """Key of the AISTATS paper with this title, searching the volumes nearest ``year`` first.

        No volume is ruled out by year: metadata dates some papers by their
        preprint, workshop version or repository copy, two years off or more.
        """
        wanted = _normalize_title(title)
        # Concurrent lookups would otherwise download the same volumes in parallel.
        async with self._lock:
            volumes = await self._volumes_by_year()
            for volume_year in sorted(volumes, key=lambda y: abs(y - year)):
                volume = volumes[volume_year]
                if volume not in self._titles:
                    self._titles[volume] = await self._load_titles(volume)
                key = self._titles[volume].get(wanted)
                if key is not None:
                    return key
        return None

    async def _volumes_by_year(self) -> dict[int, str]:
        if self._volumes is None:
            response = await self._client.get(f"{BASE_URL}/")
            response.raise_for_status()
            volumes: dict[int, str] = {}
            for volume, name in _VOLUME.findall(response.text):
                year = _YEAR.search(name)
                if "AISTATS" in name and year:
                    volumes[int(year.group())] = volume
            self._volumes = volumes
        return self._volumes

    async def _load_titles(self, volume: str) -> dict[str, str]:
        response = await self._client.get(f"{BASE_URL}/{volume}/assets/bib/bibliography.bib")
        response.raise_for_status()
        titles: dict[str, str] = {}
        for entry in response.text.split("\n@"):
            fields = dict(_FIELD.findall(entry))
            key = key_from_url(fields.get("url", ""))
            if key and "title" in fields:
                titles[_normalize_title(fields["title"])] = key
        return titles


__all__ = ["AistatsIndex", "BASE_URL", "key_from_url", "parse_key"]
