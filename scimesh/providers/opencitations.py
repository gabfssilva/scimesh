from __future__ import annotations

import asyncio
import logging
import os
import re
import time
from collections.abc import AsyncIterator, Mapping, Sequence
from datetime import date
from typing import Literal, TypedDict
from urllib.parse import quote

import httpx

from scimesh.models import Author, Paper
from scimesh.providers.base import Provider

logger = logging.getLogger(__name__)


class OpenCitations(Provider):
    """OpenCitations citation graph, open under CC0.

    The Index lists the identifiers of the works citing or cited by a work; their
    metadata comes from Meta, asked in batches. Works Meta has no title for are
    dropped. A token is optional: OpenCitations uses it to count users, and its
    docs tie no higher rate limit to it.
    """

    name = "opencitations"
    supports_search = False
    supports_get = True
    supports_citations = True
    INDEX_URL = "https://api.opencitations.net/index/v2"
    META_URL = "https://api.opencitations.net/meta/v1"
    # Meta rejects request lines over 4094 bytes, about 175 OMIDs.
    BATCH_SIZE = 100
    RATE_LIMIT_DELAY = 60 / 180
    # The Index does not page: a work cited ~200k times takes ~50 s to its first byte.
    TIMEOUT = 120.0

    def __init__(self, api_key: str | None = None) -> None:
        super().__init__(api_key)
        self._next_slot = 0.0

    def _load_from_env(self) -> str | None:
        return os.getenv("OPENCITATIONS_ACCESS_TOKEN")

    def _auth_headers(self) -> dict[str, str]:
        return {"authorization": self._api_key} if self._api_key else {}

    async def get(self, paper_id: str) -> Paper | None:
        """Fetch a work from OpenCitations Meta.

        Args:
            paper_id: DOI, bare or as a ``doi:`` or ``https://doi.org/`` reference,
                or OMID (``omid:br/...``).

        Returns:
            Paper if Meta knows the work and has its title, None otherwise.
        """
        pid = _pid(paper_id)
        if pid is None:
            return None
        papers = await self._metadata([pid])
        return papers[0] if papers else None

    async def citations(
        self,
        paper_id: str,
        direction: Literal["in", "out", "both"] = "both",
        max_results: int = 100,
    ) -> AsyncIterator[Paper]:
        """Get papers citing this paper (in) or cited by this paper (out).

        Args:
            paper_id: DOI or OMID (``omid:br/...``).
            direction: "in" for papers citing this one, "out" for papers cited
                by this one, "both" for citing papers first, then cited ones.
            max_results: Maximum number of results to return, across directions.

        Yields:
            Paper instances, in the Index's order.
        """
        pid = _pid(paper_id)
        if pid is None:
            return

        links = {
            "in": (("citations", "citing"),),
            "out": (("references", "cited"),),
            "both": (("citations", "citing"), ("references", "cited")),
        }[direction]
        remaining = max_results
        for operation, side in links:
            if remaining <= 0:
                return
            async for paper in self._linked(pid, operation, side, remaining):
                yield paper
                remaining -= 1

    async def _linked(
        self, pid: str, operation: str, side: str, limit: int
    ) -> AsyncIterator[Paper]:
        """Works on ``side`` of each Index ``operation`` row, up to ``limit`` resolved.

        Meta is asked for only as many works as are still missing, so a work it
        cannot resolve costs a smaller follow-up batch rather than over-fetching.
        """
        response = await self._get(f"{self.INDEX_URL}/{operation}/{quote(pid, safe='/:')}")
        rows: list[Mapping[str, str]] = response.json()
        omids = [omid for row in rows if (omid := _identifier(row[side], "omid"))]

        start = 0
        while limit > 0 and start < len(omids):
            batch = omids[start : start + min(limit, self.BATCH_SIZE)]
            start += len(batch)
            resolved = await self._metadata([f"omid:{omid}" for omid in batch])
            # Meta answers in its own order and repeats a work once per venue linked
            # to it; reversing keeps the first row, as get() does.
            found = {paper.extras["omid"]: paper for paper in reversed(resolved)}
            papers = [found[omid] for omid in batch if omid in found]
            logger.debug("Meta resolved %d of %d %s", len(papers), len(batch), operation)
            for paper in papers:
                yield paper
            limit -= len(papers)

    async def _metadata(self, pids: Sequence[str]) -> list[Paper]:
        ids = "__".join(quote(pid, safe="/:") for pid in pids)
        response = await self._get(f"{self.META_URL}/metadata/{ids}")
        records: list[_MetaRecord] = response.json()
        return [paper for record in records if (paper := _parse(record))]

    async def _get(self, url: str) -> httpx.Response:
        if self._client is None:
            raise RuntimeError("Provider not initialized. Use 'async with provider:'")

        # Booking the slot before sleeping keeps concurrent lookups sharing this
        # provider under the per-IP limit together, not each on its own.
        now = time.monotonic()
        start = max(now, self._next_slot)
        self._next_slot = start + self.RATE_LIMIT_DELAY
        await asyncio.sleep(start - now)

        logger.debug("Requesting: %s", url)
        response = await self._client.get(url, timeout=self.TIMEOUT)
        response.raise_for_status()
        return response


_DOI_PREFIX = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:)", re.IGNORECASE)


class _MetaRecord(TypedDict):
    id: str
    title: str
    author: str
    pub_date: str
    venue: str


def _pid(paper_id: str) -> str | None:
    """The Index and Meta identifier for a DOI or OMID, None for any other id."""
    value = paper_id.strip()
    if value.startswith("omid:"):
        return value
    doi = _DOI_PREFIX.sub("", value)
    return f"doi:{doi}" if doi.startswith("10.") else None


def _identifier(ids: str, scheme: str) -> str | None:
    """Value of the first ``scheme:value`` in a space-separated identifier list."""
    prefix = f"{scheme}:"
    return next((i.removeprefix(prefix) for i in ids.split() if i.startswith(prefix)), None)


def _parse(record: _MetaRecord) -> Paper | None:
    """Paper for a Meta record, or None when it has no title."""

    def named(text: str) -> tuple[str, str]:
        name, _, ids = text.partition(" [")
        return name.strip(), ids.removesuffix("]")

    def author(entry: str) -> Author:
        name, ids = named(entry)
        surname, _, given = name.partition(",")
        full = f"{given.strip()} {surname.strip()}".strip()
        return Author(name=full, orcid=_identifier(ids, "orcid"))

    def published(pub_date: str) -> date | None:
        try:
            return date.fromisoformat(pub_date)
        except ValueError:
            return None

    omid = _identifier(record["id"], "omid")
    if not record["title"] or omid is None:
        return None

    doi = _identifier(record["id"], "doi")
    year = record["pub_date"][:4]
    return Paper(
        title=record["title"],
        authors=tuple(author(entry) for entry in record["author"].split("; ") if entry),
        year=int(year) if year.isdigit() else 0,
        source="opencitations",
        doi=doi,
        url=f"https://doi.org/{doi}" if doi else f"https://w3id.org/oc/meta/{omid}",
        publication_date=published(record["pub_date"]),
        journal=named(record["venue"])[0] or None,
        extras={"omid": omid},
    )
