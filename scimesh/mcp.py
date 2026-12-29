"""MCP server exposing search, metadata, citations and paper text over stdio."""

from __future__ import annotations

import os
import sqlite3
from collections.abc import AsyncIterator, Iterator, Sequence
from contextlib import asynccontextmanager, contextmanager
from typing import Annotated, Literal, NotRequired, TypedDict

import httpx
import streamish as st
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from scimesh._version import __version__
from scimesh.api import Direction, Scimesh
from scimesh.cache import Cache, key_to_doi, paper_key
from scimesh.exceptions import SciMeshError
from scimesh.models import Paper

ProviderName = Literal[
    "arxiv",
    "core",
    "crossref",
    "dblp",
    "europepmc",
    "openalex",
    "opencitations",
    "scopus",
    "semantic_scholar",
]
Count = Annotated[int, Field(ge=1)]

DEFAULT_PAGE_CHARS = 40_000

INSTRUCTIONS = (
    "Search scientific papers on arXiv, CORE, Crossref, dblp, Europe PMC, OpenAlex, "
    "Scopus and Semantic Scholar, walk their citation graph (OpenCitations too) "
    "and read their full text. API responses, PDFs "
    "and extracted text are cached locally, so repeating a call is cheap."
)

_REMOTE = ToolAnnotations(read_only_hint=True, open_world_hint=True)
_LOCAL = ToolAnnotations(read_only_hint=True, open_world_hint=False)


class PaperInfo(TypedDict):
    """A paper as returned by search, lookup and citation tools."""

    title: str
    authors: list[str]
    year: int
    source: str
    open_access: bool
    doi: NotRequired[str]
    url: NotRequired[str]
    journal: NotRequired[str]
    citations_count: NotRequired[int]
    abstract: NotRequired[str]


class Papers(TypedDict):
    papers: list[PaperInfo]


class CachedMatch(TypedDict):
    key: str
    snippet: str


class CachedMatches(TypedDict):
    matches: list[CachedMatch]


def create_server(
    cache: Cache | None = None,
    scihub: bool = False,
    host_concurrency: str | None = None,
) -> MCPServer[None]:
    """Build the MCP server.

    One ``Scimesh`` lives as long as the server, so the cache connection, the
    downloaders and the AISTATS index are opened once and shared by every call.

    Args:
        cache: Cache to use; one at ``~/.scimesh`` when omitted.
        scihub: Enable the Sci-Hub fallback for downloads.
        host_concurrency: ``"3"`` or ``"arxiv.org=2,api.unpaywall.org=3"``.
    """
    fetcher = Scimesh([], cache=cache, scihub=scihub, host_concurrency=host_concurrency)

    @asynccontextmanager
    async def lifespan(_: MCPServer[None]) -> AsyncIterator[None]:
        async with fetcher:
            yield

    server: MCPServer[None] = MCPServer(
        "scimesh",
        instructions=INSTRUCTIONS,
        version=__version__,
        log_level="WARNING",
        lifespan=lifespan,
    )

    def lookup(providers: Sequence[ProviderName]) -> Scimesh:
        # A failing provider fails the call: the caller cannot see a logged warning.
        return Scimesh(providers, cache=fetcher.cache, on_error="fail")

    @server.tool(annotations=_REMOTE)
    async def search_papers(
        query: str,
        providers: list[ProviderName] = ["openalex"],
        max_results: Count = 20,
        abstracts: bool = True,
    ) -> Papers:
        """Search scientific papers.

        The query uses Scopus syntax. Plain text searches title and abstract.
        Double quotes make a phrase.
        Fields: TITLE(...), ABS(...), KEY(...), TITLE-ABS(...), TITLE-ABS-KEY(...),
        AUTHOR(...), DOI(...), ALL(...). Filters: PUBYEAR and CITEDBY with
        =, >, <, >=, <=. Combine with AND, OR, AND NOT and parentheses.
        Example: (TITLE(transformer) OR TITLE(attention)) AND PUBYEAR >= 2017 AND CITEDBY >= 100

        Args:
            query: Scopus-style query.
            providers: Databases to search, queried in parallel and deduplicated.
                scopus needs SCOPUS_API_KEY; arxiv has no citation counts;
                europepmc covers biomedicine and preprints (bioRxiv, medRxiv);
                dblp covers computer science, without abstracts; crossref has
                no abstract search; opencitations cannot search.
            max_results: Maximum number of papers.
            abstracts: Include abstracts. Turn off to list more papers in less space.
        """
        with _tool_errors():
            async with lookup(providers) as sm:
                found = [paper async for paper in st.take(max_results, sm.search(query))]
        return {"papers": [_info(paper, abstracts) for paper in found]}

    @server.tool(annotations=_REMOTE)
    async def get_paper(
        paper_id: str,
        providers: list[ProviderName] = ["openalex"],
    ) -> PaperInfo:
        """Metadata and abstract of one paper.

        Args:
            paper_id: DOI, arXiv id or provider-specific id.
            providers: Databases to ask. With several, their answers are merged:
                longest abstract, longest author list, highest citation count.
        """
        with _tool_errors():
            async with lookup(providers) as sm:
                paper = await sm.get(paper_id)
        if paper is None:
            raise ToolError(f"Paper not found: {paper_id}")
        return _info(paper, abstract=True)

    @server.tool(annotations=_REMOTE)
    async def get_citations(
        paper_id: str,
        direction: Direction = "both",
        providers: list[ProviderName] = ["openalex"],
        max_results: Count = 20,
        abstracts: bool = True,
    ) -> Papers:
        """Papers citing a paper, or cited by it.

        Args:
            paper_id: DOI or provider-specific id.
            direction: "in" for papers citing it, "out" for papers it cites, "both".
            providers: Databases to ask. arxiv, core and dblp have no citation
                graph; scopus only "in"; crossref only "out".
            max_results: Maximum number of papers.
            abstracts: Include abstracts. Turn off to list more papers in less space.
        """
        with _tool_errors():
            async with lookup(providers) as sm:
                stream = sm.citations(paper_id, direction=direction, max_results=max_results)
                found = [paper async for paper in stream]
        return {"papers": [_info(paper, abstracts) for paper in found]}

    @server.tool(annotations=_REMOTE, structured_output=False)
    async def read_paper(
        paper_id: str | None = None,
        title: str | None = None,
        year: int | None = None,
        offset: Annotated[int, Field(ge=0)] = 0,
        max_chars: Count = DEFAULT_PAGE_CHARS,
    ) -> str:
        """Full text of a paper as markdown, one page at a time.

        The PDF is downloaded and its text extracted on the first call, then
        served from the cache. A page that does not reach the end of the paper
        ends with a note giving the offset of the next one.

        Args:
            paper_id: DOI, arXiv id or PMLR URL.
            title: Title of the paper. With year, finds papers in the AISTATS
                proceedings on PMLR, which have no DOI. Use it when the paper
                has no DOI or its DOI yields no PDF.
            year: Publication year, used with title.
            offset: Character to start from.
            max_chars: Maximum characters to return.
        """
        target = _target(paper_id, title, year)
        with _tool_errors():
            text = await fetcher.text(target)
        if text is None:
            raise _no_pdf(target)

        end = min(offset + max_chars, len(text))
        page = text[offset:end]
        if end < len(text):
            page += (
                f"\n\n[Characters {offset}-{end} of {len(text)}. "
                f"Call read_paper again with offset={end} to continue.]"
            )
        return page

    @server.tool(annotations=_REMOTE, structured_output=False)
    async def download_paper(
        paper_id: str | None = None,
        title: str | None = None,
        year: int | None = None,
    ) -> str:
        """Download a paper's PDF and return its path on this machine.

        Args:
            paper_id: DOI, arXiv id or PMLR URL.
            title: Title of the paper. With year, finds papers in the AISTATS
                proceedings on PMLR, which have no DOI. Use it when the paper
                has no DOI or its DOI yields no PDF.
            year: Publication year, used with title.
        """
        target = _target(paper_id, title, year)
        with _tool_errors():
            path = await fetcher.pdf(target)
        if path is None:
            raise _no_pdf(target)
        return str(path)

    @server.tool(annotations=_LOCAL)
    async def search_cached_text(term: str, max_results: Count = 20) -> CachedMatches:
        """Search the full text of papers already read or downloaded.

        Only papers whose text is in the local cache are searched. Returns, best
        match first, each paper's key and the passage that matched; pass the key
        to read_paper to read the paper.

        Args:
            term: SQLite FTS5 query, e.g. attention AND "layer normalization".
            max_results: Maximum number of papers.
        """
        try:
            matches = fetcher.search_text(term, limit=max_results)
        except sqlite3.OperationalError as e:
            raise ToolError(f"Invalid FTS5 query: {e}") from e
        return {"matches": [{"key": m.key, "snippet": m.snippet} for m in matches]}

    return server


@contextmanager
def _tool_errors() -> Iterator[None]:
    """Report failures the caller can act on as tool errors.

    A malformed query, a missing API key and a rate limit all carry a message
    the model can react to; anything else stays a crash with a traceback.
    """
    try:
        yield
    except (SciMeshError, httpx.HTTPError, ValueError) as e:
        raise ToolError(str(e)) from e


def _target(paper_id: str | None, title: str | None, year: int | None) -> str | Paper:
    """What to fetch: a paper when it can be found by title, else its id."""
    if title and year:
        return Paper(title=title, authors=(), year=year, source="mcp", doi=paper_id)
    if paper_id:
        return paper_id
    raise ToolError("Give paper_id, or title and year.")


def _no_pdf(target: str | Paper) -> ToolError:
    message = f"No PDF found for: {target if isinstance(target, str) else target.title}"
    # The downloader's own warning goes to stderr, which the model never sees.
    if not os.environ.get("UNPAYWALL_EMAIL"):
        message += (
            ". Open Access downloads are off: set UNPAYWALL_EMAIL in the server's environment"
        )
    return ToolError(message)


def _info(paper: Paper, abstract: bool) -> PaperInfo:
    info: PaperInfo = {
        "title": paper.title,
        "authors": [author.name for author in paper.authors],
        "year": paper.year,
        "source": paper.source,
        "open_access": paper.open_access,
    }

    # arXiv papers without a publisher DOI are reported by their arXiv DOI, so
    # every paper that can be fetched carries the id the other tools take.
    key = paper_key(paper)
    doi = key_to_doi(key) if key else None
    if doi:
        info["doi"] = doi
    if paper.url:
        info["url"] = paper.url
    if paper.journal:
        info["journal"] = paper.journal
    if paper.citations_count is not None:
        info["citations_count"] = paper.citations_count
    if abstract and paper.abstract:
        info["abstract"] = paper.abstract

    return info


__all__ = ["create_server"]
