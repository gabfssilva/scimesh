"""dblp computer science bibliography provider."""

from __future__ import annotations

import asyncio
import html
import logging
import re
import time
import unicodedata
import xml.etree.ElementTree as ET
from collections.abc import AsyncIterator, Sequence
from datetime import date
from typing import TypedDict
from urllib.parse import quote

import httpx

from scimesh._version import __version__
from scimesh.models import Author, Paper
from scimesh.providers.base import Provider
from scimesh.query.combinators import And, Field, Not, Or, Query, YearRange

logger = logging.getLogger(__name__)

type Clause = tuple[str, ...]


class Dblp(Provider):
    """dblp, the computer science bibliography, searched without a key.

    dblp records titles, authors, venues and years, with no abstracts and no
    citation counts. Its search matches each word as a prefix of a word in the
    title, an author's name or the venue, ignoring case and diacritics.

    Title, author and keyword words are sent to dblp, every word required; OR
    becomes dblp's ``|``, distributed over the words of each side. A year range
    the whole query requires narrows the search too, as dblp year facets, when it
    has a start year.

    dblp cannot search phrases, negations or one field alone, so results are
    filtered here: title and author terms are checked against the record
    (phrases as written), NOT is applied to them, and the year range to the year.
    A keyword term has no field to check, so a negated keyword is not applied.

    Not honoured: abstract, full-text and DOI terms (dblp indexes none of them)
    and citation ranges. They are dropped, and a query left without a title,
    author or keyword term yields nothing.
    """

    name = "dblp"
    supports_get = True
    BASE_URL = "https://api.dblp.org/v1"
    APP = f"scimesh_{__version__}"
    """Sent as dblp's ``app`` parameter: identified clients get a higher rate limit."""
    PAGE_SIZE = 100
    MAX_RESULTS = 1000
    RATE_LIMIT_DELAY = 1.0

    def __init__(self, api_key: str | None = None) -> None:
        super().__init__(api_key)
        self._next_request = 0.0

    def _load_from_env(self) -> str | None:
        return None

    async def search(self, query: Query) -> AsyncIterator[Paper]:
        """Search dblp and yield papers."""
        q = self._translate_query(query)
        searchable = _searchable(query)
        if q is None or searchable is None:
            logger.debug("dblp can search no part of %s", query)
            return
        logger.debug("Translated query: %s", q)

        offset = 0
        while offset < min(self.MAX_RESULTS, _MAX_OFFSET):
            response = await self._request(
                "search/publ/api", q=q, format="json", h=self.PAGE_SIZE, f=offset, c=0
            )
            response.raise_for_status()
            hits = response.json()["result"]["hits"]
            page: list[_Hit] = _as_list(hits.get("hit"))

            for hit in page:
                paper = _parse_hit(hit["info"])
                if paper is not None and _matches(searchable, paper) is not False:
                    yield paper

            offset += self.PAGE_SIZE
            if len(page) < self.PAGE_SIZE or offset >= int(hits["@total"]):
                return

    async def get(self, paper_id: str) -> Paper | None:
        """Fetch a paper by DOI or dblp key.

        Args:
            paper_id: DOI (``10.1145/362384.362685``, also as a doi.org URL) or
                dblp key (``conf/nips/VaswaniSPUJGKP17``, also prefixed ``dblp:``).

        Returns:
            Paper if dblp has it, None otherwise.
        """
        identifier = paper_id.strip()
        doi = _DOI_PREFIX.sub("", identifier)
        key = identifier.removeprefix("dblp:")
        if _DOI.match(doi):
            path, declared = f"doi/{quote(doi)}", doi
        elif _KEY.match(key):
            path, declared = f"rec/{quote(key)}.xml", None
        else:
            return None

        response = await self._request(path)
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return _parse_record(response.content, declared)

    def _translate_query(self, query: Query) -> str | None:
        """dblp query string for the query, or None when no part of it can be searched."""
        searchable = _searchable(query)
        if searchable is None:
            return None
        clauses = _clauses(searchable)
        if not clauses:
            return None
        years = _year_facets(searchable)
        return " ".join(["|".join(clause) for clause in clauses] + ([years] if years else []))

    async def _request(self, path: str, **params: str | int) -> httpx.Response:
        if self._client is None:
            raise RuntimeError("Provider not initialized. Use 'async with provider:'")

        # Concurrent callers take consecutive slots, so the provider as a whole
        # stays within the rate dblp asks for.
        now = time.monotonic()
        slot = max(now, self._next_request)
        self._next_request = slot + self.RATE_LIMIT_DELAY
        await asyncio.sleep(slot - now)

        return await self._client.get(
            f"{self.BASE_URL}/{path}",
            params={**params, "app": self.APP},
            follow_redirects=True,
        )


class _Author(TypedDict):
    text: str


class _Authors(TypedDict):
    author: _Author | list[_Author]


class _Info(TypedDict, total=False):
    key: str
    title: str
    authors: _Authors
    venue: str | list[str]
    year: str
    type: str
    access: str
    doi: str
    ee: str | list[str]


class _Hit(TypedDict):
    info: _Info


_MAX_OFFSET = 10000
_MAX_CLAUSES = 16

_DOI_PREFIX = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:)", re.IGNORECASE)
_DOI = re.compile(r"^10\.\d{4,9}/\S+$")
_KEY = re.compile(r"^[a-z]+/\S+$")
_HOMONYM = re.compile(r" \d{4}$")
_WORD = re.compile(r"[^\W_]+")
_UMLAUT = re.compile(r"([aou])e")
_LETTERS = str.maketrans({"ł": "l", "ø": "o", "ð": "d"})

_PUBLTYPES = {
    "informal": "Informal and Other Publications",
    "encyclopedia": "Reference Works",
    "withdrawn": "Withdrawn Items",
}
_RECORD_TYPES = {
    "article": "Journal Articles",
    "inproceedings": "Conference and Workshop Papers",
    "proceedings": "Editorship",
    "book": "Books and Theses",
    "phdthesis": "Books and Theses",
    "mastersthesis": "Books and Theses",
    "incollection": "Parts in Books or Collections",
    "data": "Data and Artifacts",
}


def _searchable(query: Query) -> Query | None:
    """The query without the parts dblp cannot search, or None when nothing is left."""
    match query:
        case Field(field="title" | "author" | "keyword") | YearRange():
            return query
        case And(left=l, right=r) | Or(left=l, right=r):
            left, right = _searchable(l), _searchable(r)
            if left is None or right is None:
                return left or right
            return And(left, right) if isinstance(query, And) else Or(left, right)
        case Not(operand=o):
            operand = _searchable(o)
            return None if operand is None else Not(operand)
        case _:
            return None


def _clauses(query: Query) -> list[Clause]:
    """The query's words in conjunctive form: every clause required, any word of one."""
    match query:
        case Field(value=v):
            return [(word,) for word in dict.fromkeys(_words(v))]
        case And(left=l, right=r):
            return _absorb([*_clauses(l), *_clauses(r)])
        case Or(left=l, right=r):
            left, right = _clauses(l), _clauses(r)
            if not left or not right:
                return []
            # Distributing multiplies the clauses. Past the limit, one clause with
            # every word keeps the query short and still holds every match.
            if len(left) * len(right) > _MAX_CLAUSES:
                return [tuple(dict.fromkeys(word for clause in (*left, *right) for word in clause))]
            return _absorb([tuple(dict.fromkeys((*a, *b))) for a in left for b in right])
        case _:
            return []


def _absorb(clauses: Sequence[Clause]) -> list[Clause]:
    """Clauses without repeats and without those implied by a smaller one."""
    sets = [frozenset(clause) for clause in clauses]
    return [
        clause
        for i, clause in enumerate(clauses)
        if not any(other < sets[i] or (other == sets[i] and j < i) for j, other in enumerate(sets))
    ]


def _year_facets(query: Query) -> str | None:
    """dblp year facets for a year range the whole query requires, when it has a start."""
    match query:
        case YearRange(start=int() as start, end=end):
            # dblp files some journal issues under the coming year.
            last = end if end is not None else date.today().year + 1
            return "|".join(f"year:{year}:" for year in range(start, last + 1)) or None
        case And(left=l, right=r):
            return _year_facets(l) or _year_facets(r)
        case _:
            return None


def _matches(query: Query, paper: Paper) -> bool | None:
    """Whether the paper satisfies the query, or None where its record cannot tell."""
    match query:
        case Field(field="title", value=v, phrase=p):
            return _contains(paper.title, v, p)
        case Field(field="author", value=v, phrase=p):
            return any(_contains(author.name, v, p) for author in paper.authors)
        case YearRange(start=s, end=e):
            return (s is None or paper.year >= s) and (e is None or paper.year <= e)
        case And(left=l, right=r):
            left, right = _matches(l, paper), _matches(r, paper)
            if left is False or right is False:
                return False
            return None if left is None or right is None else True
        case Or(left=l, right=r):
            left, right = _matches(l, paper), _matches(r, paper)
            if left or right:
                return True
            return None if left is None or right is None else False
        case Not(operand=o):
            result = _matches(o, paper)
            return None if result is None else not result
        case _:
            return None


def _contains(text: str, value: str, phrase: bool) -> bool:
    haystack, needle = _fold(text), _fold(value)
    return needle in haystack if phrase else all(word in haystack for word in needle.split())


def _words(text: str) -> list[str]:
    return _WORD.findall(text.casefold())


def _fold(text: str) -> str:
    """Words as dblp matches them: no case, no diacritics, and ``ue`` read as ``u``."""
    decomposed = unicodedata.normalize("NFKD", text.casefold()).translate(_LETTERS)
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(_words(_UMLAUT.sub(r"\1", plain)))


def _parse_hit(info: _Info) -> Paper | None:
    """Paper from a search hit, whose text fields carry HTML entities."""
    key, title = info.get("key"), info.get("title")
    if not key or not title:
        return None

    authors = info.get("authors")
    return _paper(
        key=key,
        title=html.unescape(title),
        authors=tuple(
            _author(html.unescape(a["text"]))
            for a in _as_list(authors["author"] if authors else None)
        ),
        year=info.get("year"),
        venue=next((html.unescape(v) for v in _as_list(info.get("venue"))), None),
        ees=_as_list(info.get("ee")),
        doi=info.get("doi"),
        kind=info.get("type"),
        open_access=info.get("access") == "open",
    )


def _parse_record(content: bytes, doi: str | None) -> Paper | None:
    """Paper from a record in dblp's XML, which has no DOI field but its links."""
    record = next(iter(ET.fromstring(content)), None)
    if record is None:
        return None
    key, title = record.get("key"), record.find("title")
    if key is None or title is None:
        return None

    links = record.findall("ee")
    venues = (record.findtext(tag) for tag in ("journal", "booktitle", "series"))
    return _paper(
        key=key,
        title="".join(title.itertext()),
        authors=tuple(
            _author("".join(person.itertext()), person.get("orcid"))
            for person in record.findall("author") or record.findall("editor")
        ),
        year=record.findtext("year"),
        venue=next((venue for venue in venues if venue), None),
        ees=[link.text for link in links if link.text],
        doi=doi,
        kind=_PUBLTYPES.get(record.get("publtype", "")) or _RECORD_TYPES.get(record.tag),
        open_access=any(link.get("type") == "oa" for link in links),
    )


def _paper(
    *,
    key: str,
    title: str,
    authors: tuple[Author, ...],
    year: str | None,
    venue: str | None,
    ees: Sequence[str],
    doi: str | None,
    kind: str | None,
    open_access: bool,
) -> Paper:
    return Paper(
        # dblp ends every title with a period, unless it ends with ? or !.
        title=title.removesuffix("."),
        authors=authors,
        year=int(year) if year and year.isdigit() else 0,
        source="dblp",
        doi=_doi(doi, ees),
        url=ees[0] if ees else f"https://dblp.org/rec/{key}",
        journal=venue or None,
        open_access=open_access,
        extras={"dblp_key": key} | ({"dblp_type": kind} if kind else {}),
    )


def _author(name: str, orcid: str | None = None) -> Author:
    """Author without dblp's homonym number, as in "Wei Wang 0001"."""
    return Author(name=_HOMONYM.sub("", name), orcid=orcid)


def _doi(declared: str | None, ees: Sequence[str]) -> str | None:
    """The DOI as registered: dblp upper-cases its ``doi`` field, not its doi.org links."""
    linked = [_DOI_PREFIX.sub("", ee) for ee in ees if _DOI_PREFIX.match(ee)]
    if declared is None:
        return linked[0] if linked else None
    return next((d for d in linked if d.casefold() == declared.casefold()), declared)


def _as_list[T](value: T | list[T] | None) -> list[T]:
    """dblp's JSON gives a list of one as its element alone."""
    if value is None:
        return []
    return value if isinstance(value, list) else [value]
