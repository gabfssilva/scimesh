# tests/test_search.py
from dataclasses import replace
from unittest.mock import AsyncMock, MagicMock

import pytest
import streamish as st

from scimesh.models import Author, Paper
from scimesh.providers import OpenCitations
from scimesh.query.combinators import title
from scimesh.search import collect_search, search


@pytest.fixture
def mock_paper():
    return Paper(
        title="Test Paper",
        authors=(Author(name="Test Author"),),
        year=2020,
        source="mock",
        doi="10.1234/test",
    )


@pytest.fixture
def mock_provider(mock_paper):
    provider = MagicMock()
    provider.name = "mock"

    async def mock_search(query, max_results=100):
        yield mock_paper

    provider.search = mock_search
    provider.__aenter__ = AsyncMock(return_value=provider)
    provider.__aexit__ = AsyncMock(return_value=None)
    return provider


@pytest.mark.asyncio
async def test_search_single_provider(mock_provider, mock_paper):
    result = await collect_search(search(title("test"), providers=[mock_provider]))
    assert len(result.papers) == 1
    assert result.papers[0] == mock_paper


@pytest.mark.asyncio
async def test_search_with_string_query(mock_provider):
    result = await collect_search(search("TITLE(test)", providers=[mock_provider]))
    assert len(result.papers) == 1


@pytest.mark.asyncio
async def test_search_deduplicates_by_default(mock_paper):
    provider1 = MagicMock()
    provider1.name = "p1"
    provider2 = MagicMock()
    provider2.name = "p2"

    async def search1(q, max_results=100):
        yield mock_paper

    async def search2(q, max_results=100):
        # Same DOI, different source
        yield Paper(
            title="Test Paper Copy",
            authors=(),
            year=2020,
            source="p2",
            doi="10.1234/test",
        )

    provider1.search = search1
    provider2.search = search2
    provider1.__aenter__ = AsyncMock(return_value=provider1)
    provider1.__aexit__ = AsyncMock()
    provider2.__aenter__ = AsyncMock(return_value=provider2)
    provider2.__aexit__ = AsyncMock()

    result = await collect_search(search(title("test"), providers=[provider1, provider2]))
    assert len(result.papers) == 1


@pytest.mark.asyncio
async def test_search_no_dedupe():
    provider1 = MagicMock()
    provider1.name = "p1"
    provider2 = MagicMock()
    provider2.name = "p2"

    paper = Paper(title="Test", authors=(), year=2020, source="p1", doi="10.1/a")

    async def search1(q, max_results=100):
        yield paper

    async def search2(q, max_results=100):
        yield Paper(title="Test Copy", authors=(), year=2020, source="p2", doi="10.1/a")

    provider1.search = search1
    provider2.search = search2
    provider1.__aenter__ = AsyncMock(return_value=provider1)
    provider1.__aexit__ = AsyncMock()
    provider2.__aenter__ = AsyncMock(return_value=provider2)
    provider2.__aexit__ = AsyncMock()

    stream = search(title("test"), providers=[provider1, provider2], dedupe=False)
    result = await collect_search(stream)
    assert len(result.papers) == 2


@pytest.mark.asyncio
async def test_search_on_error_fail():
    provider = MagicMock()
    provider.name = "failing"

    async def failing_search(q, max_results=100):
        raise ValueError("API Error")
        yield  # type: ignore

    provider.search = failing_search
    provider.__aenter__ = AsyncMock(return_value=provider)
    provider.__aexit__ = AsyncMock(return_value=False)

    with pytest.raises(ValueError, match="API Error"):
        await collect_search(search(title("test"), providers=[provider], on_error="fail"))


@pytest.mark.asyncio
async def test_search_on_error_ignore():
    provider = MagicMock()
    provider.name = "failing"

    async def failing_search(q):
        raise ValueError("API Error")
        yield  # type: ignore

    provider.search = failing_search
    provider.__aenter__ = AsyncMock(return_value=provider)
    provider.__aexit__ = AsyncMock(return_value=False)

    # on_error="ignore" should complete without raising, returning empty results
    result = await collect_search(search(title("test"), providers=[provider], on_error="ignore"))
    assert len(result.papers) == 0


@pytest.mark.asyncio
async def test_search_tracks_totals(mock_provider, mock_paper):
    result = await collect_search(search(title("test"), providers=[mock_provider]))
    assert result.total_by_provider["mock"] == 1


@pytest.mark.asyncio
async def test_take_limits_items():
    """Test that take limits the number of items yielded."""

    async def infinite():
        i = 0
        while True:
            yield i
            i += 1

    items = [x async for x in st.take(5, infinite())]
    assert items == [0, 1, 2, 3, 4]


@pytest.mark.asyncio
async def test_take_with_fewer_items():
    """Test take when iterator has fewer items than n."""

    async def finite():
        for i in range(3):
            yield i

    items = [x async for x in st.take(10, finite())]
    assert items == [0, 1, 2]


@pytest.mark.asyncio
async def test_take_zero():
    """Test take with n=0 yields nothing."""

    async def some_items():
        yield 1
        yield 2

    items = [x async for x in st.take(0, some_items())]
    assert items == []


@pytest.mark.asyncio
async def test_collect_search_returns_search_result(mock_provider, mock_paper):
    """Test that collect_search consumes stream and returns SearchResult."""
    stream = search(title("test"), providers=[mock_provider])
    result = await collect_search(stream)
    assert len(result.papers) == 1
    assert result.papers[0] == mock_paper
    assert result.total_by_provider["mock"] == 1


def _provider(name: str, *papers: Paper) -> MagicMock:
    provider = MagicMock()
    provider.name = name

    async def found(query):
        for paper in papers:
            yield paper

    provider.search = found
    provider.__aenter__ = AsyncMock(return_value=provider)
    provider.__aexit__ = AsyncMock(return_value=None)
    return provider


async def test_search_skips_providers_that_cannot_search(mock_provider, mock_paper):
    providers = [OpenCitations(), mock_provider]

    result = await collect_search(search(title("test"), providers=providers, on_error="fail"))

    assert result.papers == [mock_paper]


async def test_search_refuses_when_no_provider_can_search():
    with pytest.raises(ValueError, match="opencitations"):
        await collect_search(search(title("test"), providers=[OpenCitations()]))


async def test_search_deduplicates_dois_regardless_of_case():
    resnet = Paper(
        title="Deep Residual Learning for Image Recognition",
        authors=(),
        year=2016,
        source="semantic_scholar",
        doi="10.1109/CVPR.2016.90",
    )
    providers = [
        _provider("semantic_scholar", resnet),
        _provider("openalex", replace(resnet, source="openalex", doi="10.1109/cvpr.2016.90")),
    ]

    result = await collect_search(search(title("residual"), providers=providers))

    assert len(result.papers) == 1
