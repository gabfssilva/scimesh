"""Europe PMC provider: PubMed, PMC, preprints and their citation network."""

from __future__ import annotations

import html
import re
from collections.abc import AsyncIterator
from datetime import date
from typing import Literal, NotRequired, TypedDict

from scimesh.models import Author, Paper
from scimesh.providers.base import Provider
from scimesh.query.combinators import And, CitationRange, Field, Not, Or, Query, YearRange


class EuropePMC(Provider):
    """Europe PMC search over PubMed, PMC, preprints and other sources. Keyless.

    The default search covers every source, preprints (source ``PPR``) included;
    a preprint's server, e.g. bioRxiv, is its ``journal``. ``extras["europepmc_id"]``
    holds the record's ``SOURCE/ID``, e.g. ``MED/22253597`` or ``PPR/PPR1396041``.
    """

    name = "europepmc"
    supports_get = True
    supports_citations = True
    BASE_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest"
    # The API allows 1000 per page, but pages of full records that large are slow and often stall.
    PAGE_SIZE = 100
    MAX_RESULTS = 10_000

    def _load_from_env(self) -> str | None:
        return None

    async def search(self, query: Query) -> AsyncIterator[Paper]:
        """Search Europe PMC and yield papers."""
        async for paper in self._search(translate(query), self.MAX_RESULTS):
            yield paper

    async def get(self, paper_id: str) -> Paper | None:
        """Fetch a paper by DOI, PMID, PMCID or Europe PMC ``SOURCE/ID``.

        Returns:
            Paper if found, None otherwise, including for ids of other kinds.
        """
        record = await self._lookup(paper_id)
        return _parse(record) if record else None

    async def citations(
        self,
        paper_id: str,
        direction: Literal["in", "out", "both"] = "both",
        max_results: int = 100,
    ) -> AsyncIterator[Paper]:
        """Papers citing this paper (in) or cited by it (out), as full records.

        The ``CITES``/``REFFED_BY`` search fields return the same papers as the
        citations and references endpoints, but with DOIs and abstracts.
        """
        record = await self._lookup(paper_id)
        if record is None:
            return

        target = f"{record['id']}_{record['source']}"
        fields = {"in": ["CITES"], "out": ["REFFED_BY"], "both": ["CITES", "REFFED_BY"]}
        remaining = max_results
        for field in fields[direction]:
            if remaining <= 0:
                return
            async for paper in self._search(f"{field}:{target}", remaining):
                remaining -= 1
                yield paper

    async def _search(self, query: str, limit: int) -> AsyncIterator[Paper]:
        """Up to ``limit`` papers matching a native query, paging by cursor."""
        size = min(self.PAGE_SIZE, limit)
        cursor = "*"
        yielded = 0
        while True:
            page = await self._fetch(query, cursor, size)
            records = page.get("resultList", {}).get("result", [])
            for paper in filter(None, map(_parse, records)):
                yield paper
                yielded += 1
                if yielded >= limit:
                    return

            next_cursor = page.get("nextCursorMark")
            if len(records) < size or next_cursor is None:
                return
            cursor = next_cursor

    async def _lookup(self, paper_id: str) -> _Record | None:
        def id_query(value: str) -> str | None:
            if doi := _DOI.match(value):
                return f'DOI:"{doi.group(1)}"'
            if _PMCID.match(value):
                return f"PMCID:{value.upper()}"
            if _PMID.match(value):
                return f"EXT_ID:{value} AND SRC:MED"
            if source_id := _SOURCE_ID.match(value):
                source, record_id = source_id.groups()
                return f"EXT_ID:{record_id} AND SRC:{source}"
            return None

        query = id_query(paper_id.strip())
        if query is None:
            return None
        records = (await self._fetch(query, "*", 1)).get("resultList", {}).get("result", [])
        return records[0] if records else None

    async def _fetch(self, query: str, cursor: str, size: int) -> _SearchResponse:
        if self._client is None:
            raise RuntimeError("Provider not initialized. Use 'async with provider:'")

        response = await self._client.get(
            f"{self.BASE_URL}/search",
            params={
                "query": query,
                "resultType": "core",
                "format": "json",
                "pageSize": size,
                "cursorMark": cursor,
            },
        )
        response.raise_for_status()
        return response.json()


def translate(query: Query) -> str:
    """Europe PMC query syntax for a query; every node has a native form.

    Example:
        >>> translate(Field("title", "crispr") & YearRange(2020, None))
        'TITLE:(crispr) AND PUB_YEAR:[2020 TO *]'
    """

    def value(field: Field) -> str:
        return field.term if field.phrase else f"({field.value})"

    def group(node: Query) -> str:
        # Lucene reads "a OR NOT b" as "a AND NOT b"; a bare NOT must be parenthesized.
        text = translate(node)
        return f"({text})" if isinstance(node, And | Or | Not) else text

    def bound(limit: int | None) -> str:
        return "*" if limit is None else str(limit)

    match query:
        case Or(Field("title") as a, Field("abstract") as b) | Or(
            Field("abstract") as a, Field("title") as b
        ) if (a.value, a.phrase) == (b.value, b.phrase):
            return f"TITLE_ABS:{value(a)}"
        case Field("doi", doi):
            return f'DOI:"{doi}"'
        case Field("fulltext") as field:
            return value(field)
        case Field(name) as field if name in _FIELDS:
            return f"{_FIELDS[name]}:{value(field)}"
        case And(left, right):
            return f"{group(left)} AND {group(right)}"
        case Or(left, right):
            return f"{group(left)} OR {group(right)}"
        case Not(operand):
            return f"NOT {group(operand)}"
        case YearRange(start, end):
            return f"PUB_YEAR:[{bound(start)} TO {bound(end)}]"
        case CitationRange(low, high):
            return f"CITED:[{bound(low)} TO {bound(high)}]"
        case _:
            raise ValueError(f"Unsupported query node: {query}")


def _parse(record: _Record) -> Paper | None:
    """A paper from a ``core`` search result, or None when it has no title."""

    def plain(text: str) -> str:
        # Some records escape their markup, so tags are only recognizable once unescaped.
        return " ".join(_TAG.sub("", _BLOCK_TAG.sub(" ", html.unescape(text))).split())

    def author(entry: _Author) -> Author | None:
        first, last = entry.get("firstName"), entry.get("lastName")
        name = f"{first} {last}" if first and last else entry.get("fullName")
        name = name or entry.get("collectiveName")
        if not name:
            return None
        affiliations = entry.get("authorAffiliationDetailsList", {}).get("authorAffiliation", [])
        author_id = entry.get("authorId", {})
        return Author(
            name=name,
            affiliation=next(filter(None, (a.get("affiliation") for a in affiliations)), None),
            orcid=author_id.get("value") if author_id.get("type") == "ORCID" else None,
        )

    def pdf_url() -> str | None:
        links = record.get("fullTextUrlList", {}).get("fullTextUrl", [])
        free_pdfs = (
            link.get("url")
            for link in links
            if link.get("documentStyle") == "pdf" and link.get("availabilityCode") in _FREE
        )
        return next(filter(None, free_pdfs), None)

    def topics() -> tuple[str, ...]:
        keywords = record.get("keywordList", {}).get("keyword", [])
        headings = record.get("meshHeadingList", {}).get("meshHeading", [])
        mesh = (heading.get("descriptorName") for heading in headings)
        return tuple(dict.fromkeys(filter(None, [*keywords, *mesh])))

    # MEDLINE ends every title with a period; other providers don't.
    title = plain(record.get("title", "")).removesuffix(".")
    if not title:
        return None

    published = record.get("firstPublicationDate")
    publication_date = date.fromisoformat(published) if published else None
    year = record.get("pubYear")
    source, record_id = record["source"], record["id"]
    journal = record.get("journalInfo", {}).get("journal", {}).get("title")

    return Paper(
        title=title,
        authors=tuple(filter(None, map(author, record.get("authorList", {}).get("author", [])))),
        year=int(year) if year else (publication_date.year if publication_date else 0),
        source="europepmc",
        abstract=plain(record.get("abstractText", "")) or None,
        doi=record.get("doi"),
        url=f"https://europepmc.org/article/{source}/{record_id}",
        topics=topics(),
        citations_count=record.get("citedByCount"),
        publication_date=publication_date,
        journal=journal or record.get("bookOrReportDetails", {}).get("publisher"),
        pdf_url=pdf_url(),
        open_access=record.get("isOpenAccess") == "Y",
        extras={"europepmc_id": f"{source}/{record_id}"},
    )


_FIELDS = {"title": "TITLE", "abstract": "ABSTRACT", "author": "AUTH", "keyword": "KW"}

_FREE = frozenset({"OA", "F"})

_DOI = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:)?(10\.\d{4,9}/\S+)$", re.IGNORECASE)
_PMCID = re.compile(r"^PMC\d+$", re.IGNORECASE)
_PMID = re.compile(r"^\d+$")
_SOURCE_ID = re.compile(r"^([A-Za-z]{3})/(\S+)$")

# Abstracts hold section headings and inline markup, but also bare "<" as in "p < 0.05".
_BLOCK_TAG = re.compile(r"</?(?:h[1-6]|p|br|div|li|ul|ol)\b[^<>]*>", re.IGNORECASE)
_TAG = re.compile(r"</?[a-zA-Z][\w:.-]*(?:\s[^<>]*)?/?>")


class _Affiliation(TypedDict, total=False):
    affiliation: str


class _Affiliations(TypedDict, total=False):
    authorAffiliation: list[_Affiliation]


class _AuthorId(TypedDict, total=False):
    type: str
    value: str


class _Author(TypedDict, total=False):
    firstName: str
    lastName: str
    fullName: str
    collectiveName: str
    authorId: _AuthorId
    authorAffiliationDetailsList: _Affiliations


class _Authors(TypedDict, total=False):
    author: list[_Author]


class _Journal(TypedDict, total=False):
    title: str


class _JournalInfo(TypedDict, total=False):
    journal: _Journal


class _BookOrReport(TypedDict, total=False):
    publisher: str


class _FullTextUrl(TypedDict, total=False):
    availabilityCode: str
    documentStyle: str
    url: str


class _FullTextUrls(TypedDict, total=False):
    fullTextUrl: list[_FullTextUrl]


class _Keywords(TypedDict, total=False):
    keyword: list[str]


class _MeshHeading(TypedDict, total=False):
    descriptorName: str


class _MeshHeadings(TypedDict, total=False):
    meshHeading: list[_MeshHeading]


class _Record(TypedDict):
    id: str
    source: str
    title: NotRequired[str]
    doi: NotRequired[str]
    pubYear: NotRequired[str]
    abstractText: NotRequired[str]
    firstPublicationDate: NotRequired[str]
    citedByCount: NotRequired[int]
    isOpenAccess: NotRequired[str]
    authorList: NotRequired[_Authors]
    journalInfo: NotRequired[_JournalInfo]
    bookOrReportDetails: NotRequired[_BookOrReport]
    fullTextUrlList: NotRequired[_FullTextUrls]
    keywordList: NotRequired[_Keywords]
    meshHeadingList: NotRequired[_MeshHeadings]


class _ResultList(TypedDict, total=False):
    result: list[_Record]


class _SearchResponse(TypedDict, total=False):
    nextCursorMark: str
    resultList: _ResultList
