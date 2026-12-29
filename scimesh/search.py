import logging
from collections.abc import AsyncIterator
from typing import Literal

import streamish as st

from scimesh.models import Paper, SearchResult
from scimesh.providers.base import Provider
from scimesh.query.combinators import Query
from scimesh.query.parser import parse

logger = logging.getLogger(__name__)

OnError = Literal["fail", "ignore", "warn"]

DEFAULT_DEDUPE_WINDOW = 10_000


def dedupe_key(paper: Paper) -> str:
    """Identity of a paper across providers: its DOI, case-insensitive, else title and year."""
    if paper.doi:
        return paper.doi.lower()
    return f"{paper.title.lower()}:{paper.year}"


async def _search_stream(
    query: Query,
    providers: list[Provider],
    on_error: OnError,
    dedupe: bool = True,
    dedupe_window: int = DEFAULT_DEDUPE_WINDOW,
) -> AsyncIterator[Paper]:
    """Stream papers from multiple providers with optional windowed deduplication."""
    logger.info("Starting search with %s providers", len(providers))

    async def safe_search(provider: Provider) -> AsyncIterator[Paper]:
        """Wrap provider search with error handling."""
        try:
            async with provider:
                async for paper in provider.search(query):
                    yield paper
        except Exception as e:
            if on_error == "fail":
                raise
            elif on_error == "warn":
                logger.warning("Provider %s failed: %s", provider.name, e)

    searchable = [p for p in providers if p.supports_search]
    if not searchable:
        names = ", ".join(p.name for p in providers)
        raise ValueError(f"None of these providers can search: {names}")

    streams = [safe_search(p) for p in searchable]
    merged = st.merge(*streams)

    if dedupe:
        merged = st.distinct_by(dedupe_key, merged, window=dedupe_window)

    async for paper in merged:
        yield paper


async def collect_search(stream: AsyncIterator[Paper]) -> SearchResult:
    """Collect streamed papers into a SearchResult."""
    papers: list[Paper] = []
    totals: dict[str, int] = {}

    async for paper in stream:
        papers.append(paper)
        totals[paper.source] = totals.get(paper.source, 0) + 1

    return SearchResult(papers=papers, total_by_provider=totals)


def search(
    query: Query | str,
    providers: list[Provider],
    take: int = -1,
    on_error: OnError = "warn",
    dedupe: bool = True,
) -> AsyncIterator[Paper]:
    """
    Search for papers across multiple providers.

    Args:
        query: Query AST or Scopus-style query string
        providers: List of providers to search
        on_error: Error handling mode - "fail", "ignore", or "warn"
        dedupe: Whether to deduplicate results (uses sliding window of 10k)

    Returns:
        AsyncIterator yielding Paper objects as they arrive.

    Examples:

        async for paper in search(query, providers):
            print(paper.title)

        result = await collect_search(search(query, providers))
    """
    match query:
        case str():
            logger.debug("Parsing query string: %s", query)
            query = parse(query)

    if take < 0:
        return _search_stream(query, providers, on_error, dedupe)

    return st.take(take, _search_stream(query, providers, on_error, dedupe))
