# tests/test_openalex.py
from unittest.mock import MagicMock

import pytest

from scimesh.providers.openalex import OpenAlex
from scimesh.query.combinators import abstract, author, citations, fulltext, keyword, title, year


def test_translate_title():
    provider = OpenAlex()
    q = title("transformer")
    search, filters = provider._build_params(q)
    # Title searches now use title.search filter for field-specific matching
    assert "title.search:transformer" in filters


def test_translate_author():
    provider = OpenAlex()
    q = author("Vaswani")
    search, filters = provider._build_params(q)
    assert "raw_author_name.search:Vaswani" in filters


def test_translate_abstract():
    provider = OpenAlex()
    q = abstract("attention mechanism")
    search, filters = provider._build_params(q)
    # Abstract searches now use abstract.search filter for field-specific matching
    assert "abstract.search:attention mechanism" in filters


def test_translate_keyword():
    provider = OpenAlex()
    q = keyword("machine learning")
    search, filters = provider._build_params(q)
    assert "machine learning" in search


def test_translate_fulltext():
    provider = OpenAlex()
    q = fulltext("neural network")
    search, filters = provider._build_params(q)
    # OpenAlex has native fulltext search via fulltext.search filter
    assert "fulltext.search:neural network" in filters


def test_translate_and():
    provider = OpenAlex()
    q = title("BERT") & author("Google")
    search, filters = provider._build_params(q)
    # Both title and author use filters
    assert "title.search:BERT" in filters
    assert "raw_author_name.search:Google" in filters


def test_translate_or():
    provider = OpenAlex()
    q = title("BERT") | title("GPT")
    search, filters = provider._build_params(q)
    # OR of same field type uses pipe syntax: filter_name:value1|value2
    assert "title.search:BERT|GPT" in filters


def test_translate_year_range():
    provider = OpenAlex()
    q = year(2020, 2024)
    search, filters = provider._build_params(q)
    assert "publication_year:2020-2024" in filters


def test_translate_year_single():
    provider = OpenAlex()
    q = year(2023, 2023)
    search, filters = provider._build_params(q)
    assert "publication_year:2023" in filters


def test_translate_year_start_only():
    provider = OpenAlex()
    q = year(start=2020)
    search, filters = provider._build_params(q)
    assert "publication_year:>2019" in filters


def test_translate_year_end_only():
    provider = OpenAlex()
    q = year(end=2024)
    search, filters = provider._build_params(q)
    assert "publication_year:<2025" in filters


def test_works_without_an_api_key(monkeypatch):
    monkeypatch.delenv("OPENALEX_API_KEY", raising=False)
    provider = OpenAlex()

    assert provider._api_key is None
    assert provider._auth_headers() == {}


def test_api_key_from_env_is_sent_as_a_bearer_token(monkeypatch):
    monkeypatch.setenv("OPENALEX_API_KEY", "secret")

    assert OpenAlex()._auth_headers() == {"Authorization": "Bearer secret"}


def test_reconstruct_abstract():
    provider = OpenAlex()
    inverted_index = {
        "The": [0],
        "quick": [1],
        "brown": [2],
        "fox": [3],
        "jumps": [4],
    }
    result = provider._reconstruct_abstract(inverted_index)
    assert result == "The quick brown fox jumps"


def test_reconstruct_abstract_multiple_occurrences():
    provider = OpenAlex()
    inverted_index = {
        "the": [0, 5],
        "cat": [1],
        "sat": [2],
        "on": [3],
        "mat": [4, 6],
    }
    result = provider._reconstruct_abstract(inverted_index)
    assert result == "the cat sat on mat the mat"


def test_translate_title_abs_no_duplicate_terms():
    """TITLE-ABS should use title_and_abstract.search filter.

    When TITLE-ABS(x) expands to Or(Field(title, x), Field(abstract, x)),
    it should be recognized as the TITLE-ABS pattern and use the dedicated filter.
    """
    from scimesh.query.parser import parse

    provider = OpenAlex()
    q = parse('TITLE-ABS("deep learning") AND TITLE-ABS(imputation)')
    search, filters = provider._build_params(q)

    # Each term should use title_and_abstract.search filter, ANDed via comma
    assert 'title_and_abstract.search:"deep learning"' in filters
    assert "title_and_abstract.search:imputation" in filters


def test_translate_or_inside_title_abs():
    """OR inside TITLE-ABS should use pipe syntax in filters."""
    from scimesh.query.parser import parse

    provider = OpenAlex()
    q = parse('TITLE-ABS("deep learning" OR "neural network")')
    search, filters = provider._build_params(q)

    # OpenAlex OR syntax: filter_name:value1|value2
    assert 'title_and_abstract.search:"deep learning"|"neural network"' in filters


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ('TITLE("data distribution")', 'title.search:"data distribution"'),
        ('ABS("data distribution")', 'abstract.search:"data distribution"'),
        ('ALL("data distribution")', 'fulltext.search:"data distribution"'),
        ('AUTHOR("Yoshua Bengio")', 'raw_author_name.search:"Yoshua Bengio"'),
        ('TITLE("missing data" OR imputation)', 'title.search:"missing data"|imputation'),
        ("TITLE(data distribution)", "title.search:data distribution"),
        ('DOI("10.3389/fdata.2021.693674")', "doi:10.3389/fdata.2021.693674"),
    ],
)
def test_phrases_stay_quoted_in_filters(query, expected):
    from scimesh.query.parser import parse

    _, filters = OpenAlex()._build_params(parse(query))

    assert filters == expected


def test_a_keyword_phrase_stays_quoted_in_the_search():
    from scimesh.query.parser import parse

    search, _ = OpenAlex()._build_params(parse('KEY("energy distance" OR imputation)'))

    assert search == '("energy distance" OR imputation)'


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("TITLE-ABS-KEY(imputation)", "title_and_abstract.search:imputation"),
        (
            'TITLE-ABS-KEY("missing data" OR "missing values" OR imputation)',
            'title_and_abstract.search:"missing data"|"missing values"|imputation',
        ),
        (
            'TITLE-ABS-KEY(imputation) AND TITLE-ABS-KEY(benchmark OR "energy distance")',
            "title_and_abstract.search:imputation,"
            'title_and_abstract.search:benchmark|"energy distance"',
        ),
    ],
)
def test_title_abs_key_searches_title_and_abstract(query, expected):
    from scimesh.query.parser import parse

    search, filters = OpenAlex()._build_params(parse(query))

    assert (search, filters) == ("", expected)


def test_translate_complex_or_and_structure():
    """Complex query with multiple OR groups connected by AND."""
    from scimesh.query.parser import parse

    provider = OpenAlex()
    q = parse("TITLE-ABS(a OR b) AND TITLE-ABS(c OR d)")
    search, filters = provider._build_params(q)

    # OpenAlex OR syntax: filter_name:value1|value2, ANDed via comma
    assert "title_and_abstract.search:a|b" in filters
    assert "title_and_abstract.search:c|d" in filters


def _make_openalex_response(results: list[dict], total: int, next_cursor: str | None) -> dict:
    """Create a mock OpenAlex API response."""
    return {
        "meta": {
            "count": total,
            "db_response_time_ms": 10,
            "page": None,
            "per_page": 200,
            "next_cursor": next_cursor,
        },
        "results": results,
    }


def _make_work(work_id: str, title: str, year: int) -> dict:
    """Create a minimal OpenAlex work object."""
    return {
        "id": f"https://openalex.org/{work_id}",
        "title": title,
        "publication_year": year,
        "authorships": [],
        "concepts": [],
        "open_access": {"is_oa": False},
    }


@pytest.mark.asyncio
async def test_search_paginates_when_more_results_available():
    """OpenAlex search should paginate when total results exceed per_page limit."""
    provider = OpenAlex()

    # Create 3 pages of results (200 + 200 + 50 = 450 total)
    page1_works = [_make_work(f"W{i}", f"Paper {i}", 2023) for i in range(200)]
    page2_works = [_make_work(f"W{i}", f"Paper {i}", 2023) for i in range(200, 400)]
    page3_works = [_make_work(f"W{i}", f"Paper {i}", 2023) for i in range(400, 450)]

    page1_response = _make_openalex_response(page1_works, 450, "cursor_page2")
    page2_response = _make_openalex_response(page2_works, 450, "cursor_page3")
    page3_response = _make_openalex_response(page3_works, 450, None)

    call_count = 0

    async def mock_get(url: str):
        nonlocal call_count
        call_count += 1
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.raise_for_status = MagicMock()

        if call_count == 1:
            mock_response.json = MagicMock(return_value=page1_response)
        elif call_count == 2:
            mock_response.json = MagicMock(return_value=page2_response)
        else:
            mock_response.json = MagicMock(return_value=page3_response)

        return mock_response

    mock_client = MagicMock()
    mock_client.get = mock_get

    provider._client = mock_client

    from scimesh.query.combinators import title

    papers = []
    async for paper in provider.search(title("test")):
        papers.append(paper)

    # Should have fetched all 450 papers across 3 pages
    assert len(papers) == 450
    assert call_count == 3


@pytest.mark.asyncio
async def test_search_single_page_when_results_fit():
    """OpenAlex search should not paginate when results fit in single page."""
    provider = OpenAlex()

    works = [_make_work(f"W{i}", f"Paper {i}", 2023) for i in range(50)]
    response = _make_openalex_response(works, 50, None)

    call_count = 0

    async def mock_get(url: str):
        nonlocal call_count
        call_count += 1
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.raise_for_status = MagicMock()
        mock_response.json = MagicMock(return_value=response)
        return mock_response

    mock_client = MagicMock()
    mock_client.get = mock_get

    provider._client = mock_client

    from scimesh.query.combinators import title

    papers = []
    async for paper in provider.search(title("test")):
        papers.append(paper)

    assert len(papers) == 50
    assert call_count == 1


def _mock_citations_client(pages: list[dict]) -> tuple[MagicMock, list[str]]:
    """Client whose first GET resolves the seed work and later GETs return pages."""
    seed = _make_work("W1", "Seed", 2020)
    responses = [seed, *pages]
    urls: list[str] = []

    async def mock_get(url: str):
        urls.append(url)
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.raise_for_status = MagicMock()
        mock_response.json = MagicMock(return_value=responses[len(urls) - 1])
        return mock_response

    client = MagicMock()
    client.get = mock_get
    return client, urls


@pytest.mark.asyncio
async def test_citations_paginates_with_cursor():
    pages = [
        _make_openalex_response(
            [_make_work(f"W{i}", f"Citing {i}", 2023) for i in range(200)], 232, "cursor_2"
        ),
        _make_openalex_response(
            [_make_work(f"W{i}", f"Citing {i}", 2023) for i in range(200, 232)], 232, None
        ),
    ]
    provider = OpenAlex()
    provider._client, urls = _mock_citations_client(pages)

    papers = [p async for p in provider.citations("10.1/seed", direction="in", max_results=1000)]

    assert len(papers) == 232
    assert "cursor=cursor_2" in urls[2]


@pytest.mark.asyncio
async def test_citations_stops_at_max_results_without_extra_pages():
    pages = [
        _make_openalex_response(
            [_make_work(f"W{i}", f"Citing {i}", 2023) for i in range(200)], 476, "cursor_2"
        ),
    ]
    provider = OpenAlex()
    provider._client, urls = _mock_citations_client(pages)

    papers = [p async for p in provider.citations("10.1/seed", direction="in", max_results=150)]

    assert len(papers) == 150
    assert len(urls) == 2


# Tests for CitationRange filter


def test_openalex_citation_filter_min():
    """Test that CitationRange with min translates to filter.

    OpenAlex uses > and < only (not >= or <=), so min=100 becomes >99.
    """
    provider = OpenAlex()
    query = title("transformer") & citations(100)
    search_str, filter_str = provider._build_params(query)
    assert "cited_by_count:>99" in filter_str


def test_openalex_citation_filter_max():
    """Test that CitationRange with max translates to filter.

    OpenAlex uses > and < only (not >= or <=), so max=500 becomes <501.
    """
    provider = OpenAlex()
    query = title("transformer") & citations(max=500)
    search_str, filter_str = provider._build_params(query)
    assert "cited_by_count:<501" in filter_str


def test_openalex_citation_filter_range():
    """Test that CitationRange with min and max translates to filters.

    OpenAlex uses > and < only, so 100-500 becomes >99 and <501.
    """
    provider = OpenAlex()
    query = title("transformer") & citations(100, 500)
    search_str, filter_str = provider._build_params(query)
    assert "cited_by_count:>99" in filter_str
    assert "cited_by_count:<501" in filter_str


def test_pdf_url_is_the_pdf_of_the_best_open_access_location():
    work = _make_work("W1", "A Paper", 2020)
    work["open_access"] = {"is_oa": True, "oa_url": "https://example.com/paper.pdf"}
    work["best_oa_location"] = {"pdf_url": "https://example.com/paper.pdf"}

    paper = OpenAlex()._parse_work(work)

    assert paper is not None
    assert paper.pdf_url == "https://example.com/paper.pdf"


def test_no_pdf_url_when_open_access_is_only_a_landing_page():
    work = _make_work("W1", "A Paper", 2020)
    work["open_access"] = {"is_oa": True, "oa_url": "https://hdl.handle.net/2434/594064"}
    work["best_oa_location"] = {"pdf_url": None}

    paper = OpenAlex()._parse_work(work)

    assert paper is not None
    assert paper.open_access
    assert paper.pdf_url is None
