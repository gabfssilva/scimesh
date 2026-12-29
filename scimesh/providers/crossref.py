from __future__ import annotations

import asyncio
import html
import logging
import os
import re
import time
import unicodedata
from collections.abc import AsyncIterator, Iterable, Iterator, Mapping, Sequence
from datetime import date
from itertools import batched
from typing import Literal, NotRequired, Required, TypedDict
from urllib.parse import quote

import httpx

from scimesh.cache import key_to_doi, normalize_key
from scimesh.models import Author, Paper
from scimesh.providers.base import USER_AGENT, Provider
from scimesh.query.combinators import And, CitationRange, Field, Not, Or, Query, YearRange

logger = logging.getLogger(__name__)


class Crossref(Provider):
    """Crossref REST API provider: search, DOI lookup and reference lists.

    Crossref has no boolean operators: words inside a field query are ORed and
    ranked by relevance, and separate field queries must all match. The query is
    therefore split into its top-level AND groups and each group is sent as the
    words of one field query, for recall, while the whole query is re-checked
    client-side on every work, for precision.

    - Native: a group of title fields goes to ``query.title``, of author fields
      to ``query.author``, and any other group (abstract, keyword, full text or
      mixed fields) to the free-form ``query``. A group of DOIs becomes ``doi``
      filters, and a top-level year range ``from-pub-date``/``until-pub-date``.
    - Client-side: AND between words and groups, phrases, OR across fields, NOT,
      citation ranges, and year ranges nested under OR or NOT. Words match at the
      start of a word, ignoring case and accents, so ``network`` also matches
      ``networks``. Keyword and full-text terms are checked against the title,
      abstract and subjects, as Crossref holds neither keywords nor full text.
    - Not honoured: Crossref does not search abstracts or full text, so a work
      whose abstract alone mentions a term is never returned, and abstract terms
      only match works whose publisher deposited the abstract. A DOI ORed with
      other fields only matches when the other terms bring that work back.

    A query with no searchable term, such as a year or citation range alone,
    yields nothing. Results stop after ``MAX_RESULTS`` scanned works. Peer reviews
    and components (figures, supplements), which Crossref registers as works of
    their own, are left out.

    Crossref's polite pool takes a contact address, sent in the User-Agent so it
    stays out of request URLs and cached response keys. It never takes a key.

    Args:
        mailto: Contact address for the polite pool. Defaults to the
            ``CROSSREF_MAILTO`` environment variable.
    """

    name = "crossref"
    supports_get = True
    supports_citations = True
    BASE_URL = "https://api.crossref.org/works"
    PAGE_SIZE = 200
    MAX_RESULTS = 2000
    DOI_BATCH_SIZE = 100
    RATE_LIMIT_DELAY = 1.0
    """Seconds from one list response to the next request.

    The public pool allows one list request per second, one at a time.
    """

    def __init__(self, mailto: str | None = None) -> None:
        super().__init__()
        self._mailto = mailto or os.getenv("CROSSREF_MAILTO")
        self._list_lock = asyncio.Lock()
        self._next_list_at = 0.0

    def _load_from_env(self) -> str | None:
        return None

    def _auth_headers(self) -> dict[str, str]:
        return {"User-Agent": f"{USER_AGENT} (mailto:{self._mailto})"} if self._mailto else {}

    async def search(self, query: Query) -> AsyncIterator[Paper]:
        """Search Crossref works and yield those matching the whole query."""
        self._require_client()
        params = _params(query)
        if not params:
            logger.debug("Nothing in %s is searchable on Crossref", query)
            return

        cursor: str | None = "*"
        scanned = 0
        while cursor is not None and scanned < self.MAX_RESULTS:
            # Without an explicit sort, cursor pages come in index order, not by relevance.
            page = await self._list(
                {**params, "rows": self.PAGE_SIZE, "cursor": cursor, "sort": "relevance"}
            )
            items = page["items"]
            scanned += len(items)
            for paper in _papers(item for item in items if item["type"] not in _NOT_PAPERS):
                if _satisfies(paper, query):
                    yield paper
            cursor = page.get("next-cursor") if len(items) == self.PAGE_SIZE else None

    async def get(self, paper_id: str) -> Paper | None:
        """Fetch a work by DOI, or None when Crossref does not know it."""
        work = await self._work(paper_id)
        return _parse(work) if work is not None else None

    async def citations(
        self,
        paper_id: str,
        direction: Literal["in", "out", "both"] = "both",
        max_results: int = 100,
    ) -> AsyncIterator[Paper]:
        """Works in the paper's deposited reference list, in reference order.

        Cited-by data is for Crossref members only, so ``in`` yields nothing and
        ``both`` yields the references. References without a DOI, or with one
        Crossref did not register, are skipped.
        """
        if direction == "in" or max_results <= 0:
            return

        work = await self._work(paper_id)
        if work is None:
            return

        # A comma would split the DOI into two filters.
        dois = list(
            dict.fromkeys(
                cited.lower()
                for ref in work.get("reference", [])
                if (cited := ref.get("DOI")) and "," not in cited
            )
        )

        count = 0
        for batch in batched(dois, self.DOI_BATCH_SIZE):
            page = await self._list(
                {"filter": ",".join(f"doi:{doi}" for doi in batch), "rows": len(batch)}
            )
            found = {paper.doi: paper for paper in _papers(page["items"])}
            for doi in batch:
                if doi in found:
                    yield found[doi]
                    count += 1
                    if count == max_results:
                        return

    def _require_client(self) -> httpx.AsyncClient:
        if self._client is None:
            raise RuntimeError("Provider not initialized. Use 'async with provider:'")
        return self._client

    async def _work(self, paper_id: str) -> _Work | None:
        client = self._require_client()
        doi = key_to_doi(normalize_key(paper_id))
        if doi is None:
            return None

        url = f"{self.BASE_URL}/{quote(doi, safe='/')}"
        logger.debug("Fetching: %s", url)
        response = await client.get(url)
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return response.json()["message"]

    async def _list(self, params: Mapping[str, str | int]) -> _Page:
        client = self._require_client()

        # The delay counts from the previous response: spacing request starts by
        # exactly one second still draws 429s, as network jitter brings them closer.
        async with self._list_lock:
            await asyncio.sleep(self._next_list_at - time.monotonic())
            logger.debug("Requesting %s with %s", self.BASE_URL, params)
            response = await client.get(self.BASE_URL, params={**params, "select": _SELECT})
            self._next_list_at = time.monotonic() + self.RATE_LIMIT_DELAY

        response.raise_for_status()
        return response.json()["message"]


_DateParts = TypedDict("_DateParts", {"date-parts": list[list[int | None]]})


class _Affiliation(TypedDict, total=False):
    name: str


class _Author(TypedDict, total=False):
    given: str
    family: str
    name: str
    ORCID: str
    affiliation: list[_Affiliation]


_License = TypedDict(
    "_License", {"URL": str, "start": NotRequired[_DateParts], "content-version": str}
)
_Link = TypedDict("_Link", {"URL": str, "content-type": str, "content-version": str})


class _Reference(TypedDict, total=False):
    DOI: str


_Work = TypedDict(
    "_Work",
    {
        "DOI": Required[str],
        "URL": Required[str],
        "type": Required[str],
        "issued": Required[_DateParts],
        "title": list[str],
        "subtitle": list[str],
        "author": list[_Author],
        "abstract": str,
        "published": _DateParts,
        "container-title": list[str],
        "link": list[_Link],
        "license": list[_License],
        "is-referenced-by-count": int,
        "references-count": int,
        "subject": list[str],
        "reference": list[_Reference],
    },
    total=False,
)
_Page = TypedDict("_Page", {"items": Required[list[_Work]], "next-cursor": str}, total=False)

_SELECT = ",".join(
    (
        "DOI",
        "title",
        "subtitle",
        "author",
        "abstract",
        "published",
        "issued",
        "container-title",
        "URL",
        "link",
        "license",
        "is-referenced-by-count",
        "references-count",
        "subject",
        "type",
    )
)
_FIELD_QUERIES = {frozenset({"title"}): "query.title", frozenset({"author"}): "query.author"}
_OPEN_VERSIONS = frozenset({"vor", "unspecified"})
_NOT_PAPERS = frozenset({"component", "peer-review"})
_BLOCK = re.compile(r"</?(?:[\w.-]+:)?(?:p|sec|title|list-item)(?=[\s/>])[^>]*>")
_TAG = re.compile(r"<[^>]+>")
_NON_WORD = re.compile(r"[\W_]+")


def _params(query: Query) -> dict[str, str]:
    """Crossref query parameters for a query, empty when nothing in it is searchable."""

    def conjuncts(node: Query) -> list[Query]:
        match node:
            case And(left=left, right=right):
                return conjuncts(left) + conjuncts(right)
            case _:
                return [node]

    def fields(node: Query) -> list[Field]:
        match node:
            case Field():
                return [node]
            case And(left=left, right=right) | Or(left=left, right=right):
                return fields(left) + fields(right)
            case _:
                return []

    def field_query(group: Sequence[Field]) -> str:
        return _FIELD_QUERIES.get(frozenset(f.field for f in group), "query")

    parts = conjuncts(query)
    groups = [group for part in parts if (group := fields(part))]
    years = [
        f"{bound}-pub-date:{year}"
        for part in parts
        if isinstance(part, YearRange)
        for bound, year in (("from", part.start), ("until", part.end))
        if year is not None
    ]
    dois = [
        doi
        for group in groups
        if all(f.field == "doi" for f in group)
        for f in group
        if (doi := key_to_doi(normalize_key(f.value))) is not None and "," not in doi
    ]
    terms = [
        (field_query(text), f.value)
        for group in groups
        if (text := [f for f in group if f.field != "doi"])
        for f in text
    ]

    if not terms and not dois:
        return {}

    queries = {
        name: " ".join(dict.fromkeys(value for other, value in terms if other == name))
        for name in dict.fromkeys(name for name, _ in terms)
    }
    filters = [*years, *(f"doi:{doi}" for doi in dois)]
    return {**queries, "filter": ",".join(filters)} if filters else queries


def _satisfies(paper: Paper, query: Query) -> bool:
    """Whether a paper matches the whole query, as Crossref cannot evaluate it."""
    match query:
        case And(left=left, right=right):
            return _satisfies(paper, left) and _satisfies(paper, right)
        case Or(left=left, right=right):
            return _satisfies(paper, left) or _satisfies(paper, right)
        case Not(operand=operand):
            return not _satisfies(paper, operand)
        case YearRange(start=start, end=end):
            return (start is None or paper.year >= start) and (end is None or paper.year <= end)
        case CitationRange(min=low, max=high):
            count = paper.citations_count
            return (
                count is not None
                and (low is None or count >= low)
                and (high is None or count <= high)
            )
        case Field(field="title"):
            return _matches(paper.title, query)
        case Field(field="abstract"):
            return _matches(paper.abstract or "", query)
        case Field(field="author"):
            return any(_matches(author.name, query) for author in paper.authors)
        case Field(field="doi", value=value):
            return paper.doi is not None and key_to_doi(normalize_key(value)) == paper.doi
        case Field():
            return _matches(" ".join((paper.title, paper.abstract or "", *paper.topics)), query)
        case _:
            raise ValueError(f"Unsupported query node: {query}")


def _matches(text: str, field: Field) -> bool:
    value = _normalize(field.value)
    terms = [value] if field.phrase else value.split()
    haystack = f" {_normalize(text)}"
    return all(f" {term}" in haystack for term in terms)


def _normalize(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text.casefold())
    bare = "".join(char for char in folded if not unicodedata.combining(char))
    return " ".join(_NON_WORD.sub(" ", bare).split())


def _papers(items: Iterable[_Work]) -> Iterator[Paper]:
    return (paper for item in items if (paper := _parse(item)) is not None)


def _parse(work: _Work) -> Paper | None:
    titles = work.get("title") or []
    title = _inline(titles[0]) if titles else ""
    if not title:
        return None

    subtitles = work.get("subtitle") or []
    if subtitles:
        title = f"{title}: {_inline(subtitles[0])}"

    year, published = _date(work.get("published") or work["issued"])
    abstract = work.get("abstract")
    containers = work.get("container-title") or []
    open_access = any(_is_open(lic) for lic in work.get("license", []))
    pdf_url = (
        next(
            (
                link["URL"]
                for link in work.get("link", [])
                if link["content-type"] == "application/pdf"
                and link["content-version"] in _OPEN_VERSIONS
            ),
            None,
        )
        if open_access
        else None
    )

    return Paper(
        title=title,
        authors=tuple(
            author for entry in work.get("author", []) if (author := _author(entry)) is not None
        ),
        year=year,
        source="crossref",
        abstract=(_plain(abstract) or None) if abstract else None,
        doi=work["DOI"].lower(),
        url=work["URL"],
        topics=tuple(work.get("subject", [])),
        citations_count=work.get("is-referenced-by-count"),
        publication_date=published,
        journal=_inline(containers[0]) if containers else None,
        pdf_url=pdf_url,
        open_access=open_access,
        references_count=work.get("references-count"),
    )


def _author(entry: _Author) -> Author | None:
    parts = filter(None, (entry.get("given"), entry.get("family")))
    name = _inline(" ".join(parts) or entry.get("name", ""))
    if not name:
        return None
    affiliations = (_inline(a.get("name", "")) for a in entry.get("affiliation") or [])
    orcid = entry.get("ORCID")
    return Author(
        name=name,
        affiliation=next(filter(None, affiliations), None),
        orcid=orcid.rsplit("/", 1)[-1] if orcid else None,
    )


def _date(value: _DateParts | None) -> tuple[int, date | None]:
    """Year and full date of a Crossref date, 0 and None for the parts it lacks."""
    match value["date-parts"] if value else None:
        case [[int(year), int(month), int(day), *_], *_]:
            try:
                return year, date(year, month, day)
            except ValueError:
                return year, None
        case [[int(year), *_], *_]:
            return year, None
        case _:
            return 0, None


def _is_open(lic: _License) -> bool:
    """A Creative Commons licence on the published version, once any embargo is over."""
    _, start = _date(lic.get("start"))
    return (
        "creativecommons.org/" in lic["URL"]
        and lic["content-version"] in _OPEN_VERSIONS
        and (start is None or start <= date.today())
    )


def _plain(markup: str) -> str:
    """Plain text of a JATS abstract, one line per paragraph or heading."""
    lines = [line for chunk in _BLOCK.split(markup) if (line := _inline(chunk))]
    if lines and lines[0].casefold() == "abstract":
        lines = lines[1:]
    return "\n".join(lines)


def _inline(markup: str) -> str:
    return " ".join(html.unescape(_TAG.sub("", markup)).split())
