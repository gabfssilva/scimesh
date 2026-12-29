"""CORE, the aggregator of open access papers from repositories and journals."""

from __future__ import annotations

import asyncio
import logging
import os
import re
import time
from collections.abc import AsyncIterator
from datetime import date
from typing import Required, TypedDict
from urllib.parse import quote, urlencode

import httpx

from scimesh.cache import key_to_doi, normalize_key
from scimesh.models import Author, Paper
from scimesh.providers.base import Provider
from scimesh.query.combinators import And, CitationRange, Field, Not, Or, Query, YearRange

logger = logging.getLogger(__name__)


class Core(Provider):
    """CORE works search (API v3), keyless or with a ``CORE_API_KEY``.

    Sent to CORE: title, abstract, author, DOI, AND, OR, and year ranges that
    sit beside plain field terms. Every word of a field must match; a phrase is
    sent as its words.

    Filtered on each result, because CORE gets them wrong or lacks them:

    - NOT: CORE does not exclude what a negated group matches.
    - Phrase order in titles and abstracts: CORE matches abstract phrases by any
      of their words, and some title phrases too.
    - Year ranges in queries with an OR group: next to one, CORE matches the
      group's words with OR.
    - Citation ranges: CORE's counts come from the retired Microsoft Academic
      Graph and are 0 for most works, so works without a count are dropped.

    Not honoured:

    - Keyword and full text match CORE's free text over all metadata fields: works
      have no keyword field, and CORE rejects full text queries from keyless clients.
    - Phrase order for authors, whose names come as "Last, First", and negated
      keyword or full text terms, which a result cannot be checked against.
    - A query whose sendable part is empty, such as one that is only negations,
      or an OR with a negated side, finds nothing.
    """

    name = "core"
    supports_get = True
    supports_citations = False
    BASE_URL = "https://api.core.ac.uk/v3"
    PAGE_SIZE = 100
    MAX_RESULTS = 10_000
    RATE_LIMIT_DELAY = 6.0
    """Seconds between requests: CORE allows keyless clients 10 a minute."""

    def __init__(self, api_key: str | None = None) -> None:
        super().__init__(api_key)
        self._pacing = asyncio.Lock()
        self._next_request = 0.0

    async def search(self, query: Query) -> AsyncIterator[Paper]:
        """Search CORE works and yield the papers matching ``query``."""
        text = self._translate_query(query)
        if text is None:
            logger.debug("No part of %s can be sent to CORE", query)
            return

        offset = 0
        while offset < self.MAX_RESULTS:
            limit = min(self.PAGE_SIZE, self.MAX_RESULTS - offset)
            page = await self._search_works(text, offset, limit)
            works = page.get("results") or []
            for work in works:
                paper = self._parse_work(work)
                if paper is not None and _matches(query, paper) is not False:
                    yield paper

            offset += limit
            if len(works) < limit or offset >= page.get("totalHits", 0):
                return

    async def get(self, paper_id: str) -> Paper | None:
        """Fetch a work by DOI or by CORE work id.

        Args:
            paper_id: DOI (e.g. "10.1038/nature14539", optionally as a doi.org URL)
                or CORE work id prefixed with ``core:`` (e.g. "core:17221819"); bare
                numbers are not taken, since PubMed ids look the same.

        Returns:
            Paper if found, None otherwise.
        """
        if found := _CORE_ID.fullmatch(paper_id.strip()):
            response = await self._fetch(f"{self.BASE_URL}/works/{found.group(1)}")
            if response.status_code == 404:
                return None
            response.raise_for_status()
            return self._parse_work(response.json())

        doi = key_to_doi(normalize_key(paper_id))
        if doi is None:
            return None

        page = await self._search_works(f'doi:"{_unquoted(doi)}"', 0, 10)
        matches = [w for w in page.get("results") or [] if (w.get("doi") or "").lower() == doi]
        # Repositories wrongly attach DOIs to theses that cite them, so several
        # works can share one; the work Crossref feeds is the DOI's own.
        canonical = next(
            (w for w in matches if any(p["id"] == _CROSSREF for p in w.get("dataProviders") or [])),
            matches[0] if matches else None,
        )
        return self._parse_work(canonical) if canonical is not None else None

    def _load_from_env(self) -> str | None:
        return os.getenv("CORE_API_KEY")

    def _auth_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}

    def _translate_query(self, query: Query) -> str | None:
        """CORE query matching a superset of ``query``, or None when no part can be sent."""

        def terms(value: str, field: str | None) -> str | None:
            words = " AND ".join(f'"{word}"' for word in _unquoted(value).split())
            if not words:
                return None
            return f"{field}:({words})" if field else f"({words})"

        def native(node: Query) -> str | None:
            match node:
                case Field(field="doi", value=v):
                    return f'doi:"{_unquoted(v)}"'
                case Field(field="title" | "abstract" | "author" as field, value=v):
                    return terms(v, _FIELDS[field])
                case Field(field="keyword" | "fulltext", value=v):
                    return terms(v, None)
                case And(left=l, right=r):
                    return " AND ".join(part for part in (native(l), native(r)) if part) or None
                case Or(left=l, right=r):
                    left, right = native(l), native(r)
                    if left is None or right is None:
                        return None
                    left = f"({left})" if isinstance(l, And) else left
                    right = f"({right})" if isinstance(r, And) else right
                    return f"({left} OR {right})"
                case Not() | YearRange() | CitationRange():
                    return None
                case _:
                    raise ValueError(f"Unsupported query node: {node}")

        def conjuncts(node: Query) -> list[Query]:
            if isinstance(node, And):
                return conjuncts(node.left) + conjuncts(node.right)
            return [node]

        def years(node: YearRange) -> list[str]:
            bounds = ((">=", node.start), ("<=", node.end))
            return [f"yearPublished{op}{bound}" for op, bound in bounds if bound is not None]

        parts = [(node, native(node)) for node in conjuncts(query)]
        sent = [text for _, text in parts if text]
        if not sent:
            return None
        if any(isinstance(node, Or) for node, text in parts if text):
            return " AND ".join(sent)
        ranges = [
            clause for node, _ in parts if isinstance(node, YearRange) for clause in years(node)
        ]
        return " AND ".join([*sent, *ranges])

    async def _search_works(self, text: str, offset: int, limit: int) -> _SearchPage:
        params = urlencode({"q": text, "offset": offset, "limit": limit}, quote_via=quote)
        # Without the trailing slash CORE answers with a redirect to it.
        response = await self._fetch(f"{self.BASE_URL}/search/works/?{params}")
        response.raise_for_status()
        return response.json()

    async def _fetch(self, url: str) -> httpx.Response:
        """GET a URL once its turn under ``RATE_LIMIT_DELAY`` comes."""
        if self._client is None:
            raise RuntimeError("Provider not initialized. Use 'async with provider:'")

        async with self._pacing:
            wait = self._next_request - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            self._next_request = time.monotonic() + self.RATE_LIMIT_DELAY

        logger.debug("Requesting: %s", url)
        return await self._client.get(url)

    def _parse_work(self, work: _Work) -> Paper | None:
        title = " ".join((work.get("title") or "").split())
        if not title:
            return None

        published = None
        if published_text := work.get("publishedDate"):
            try:
                published = date.fromisoformat(published_text[:10])
            except ValueError:
                pass

        core_id = str(work["id"])
        arxiv_id = work.get("arxivId") or next(
            (i["identifier"] for i in work.get("identifiers") or [] if i["type"] == "arxiv_id"),
            None,
        )
        download_url = work.get("downloadUrl") or None

        return Paper(
            title=title,
            authors=tuple(
                Author(name=" ".join(name.split()))
                for author in work.get("authors") or []
                if (name := author.get("name"))
            ),
            year=work.get("yearPublished") or (published.year if published else 0),
            source=self.name,
            abstract=" ".join((work.get("abstract") or "").split()) or None,
            doi=work.get("doi") or None,
            url=f"https://core.ac.uk/works/{core_id}",
            # CORE stopped updating these counts and reports 0 for most works.
            citations_count=work.get("citationCount") or None,
            publication_date=published,
            journal=next((j["title"] for j in work.get("journals") or [] if j["title"]), None),
            pdf_url=download_url,
            open_access=download_url is not None,
            extras={"core_id": core_id} | ({"arxiv_id": arxiv_id} if arxiv_id else {}),
        )


_FIELDS = {"title": "title", "abstract": "abstract", "author": "authors"}

_CORE_ID = re.compile(r"core:(\d+)", re.IGNORECASE)

_CROSSREF = 4786
"""CORE's data provider id for Crossref."""


class _Author(TypedDict):
    name: str | None


class _Identifier(TypedDict):
    identifier: str
    type: str


class _Journal(TypedDict):
    title: str | None


class _DataProvider(TypedDict):
    id: int


class _Work(TypedDict, total=False):
    id: Required[int]
    title: str | None
    authors: list[_Author]
    abstract: str | None
    doi: str | None
    arxivId: str | None
    identifiers: list[_Identifier]
    yearPublished: int | None
    publishedDate: str | None
    journals: list[_Journal]
    downloadUrl: str | None
    citationCount: int | None
    dataProviders: list[_DataProvider]


class _SearchPage(TypedDict, total=False):
    totalHits: int
    results: list[_Work]


def _matches(query: Query, paper: Paper) -> bool | None:
    """Whether ``paper`` matches ``query``, or None when its record cannot tell.

    Words count as present only when written as in the query, so a missing word
    says nothing: CORE stems them. A phrase must appear as written.
    """
    match query:
        case Field(field="title" | "abstract" as field, value=v, phrase=True):
            text = paper.title if field == "title" else paper.abstract
            return text is not None and f" {_normalized(v)} " in f" {_normalized(text)} "
        case Field(field="title" | "abstract" | "author" as field, value=v):
            texts = {
                "title": paper.title,
                "abstract": paper.abstract or "",
                "author": " ".join(a.name for a in paper.authors),
            }
            text = _normalized(texts[field])
            return True if all(word in text for word in _normalized(v).split()) else None
        case Field(field="doi", value=v):
            return paper.doi is not None and paper.doi.lower() == v.lower()
        case Field():
            return None
        case And(left=l, right=r):
            left, right = _matches(l, paper), _matches(r, paper)
            if left is False or right is False:
                return False
            return True if left and right else None
        case Or(left=l, right=r):
            left, right = _matches(l, paper), _matches(r, paper)
            if left or right:
                return True
            return None if left is None or right is None else False
        case Not(operand=o):
            matched = _matches(o, paper)
            return None if matched is None else not matched
        case YearRange(start=start, end=end):
            if not paper.year:
                return None
            return (start is None or paper.year >= start) and (end is None or paper.year <= end)
        case CitationRange(min=low, max=high):
            count = paper.citations_count
            if count is None:
                return False
            return (low is None or count >= low) and (high is None or count <= high)
        case _:
            raise ValueError(f"Unsupported query node: {query}")


def _normalized(text: str) -> str:
    """Lowercase words of ``text``, separated by single spaces."""
    return " ".join(re.findall(r"\w+", text.lower()))


def _unquoted(text: str) -> str:
    """``text`` without the characters that would end a CORE quoted term."""
    return re.sub(r'["\\]', "", text)


__all__ = ["Core"]
