"""Tests for the MCP server, driven through an MCP client."""

import asyncio
import sys

import pytest
from mcp import Client, StdioServerParameters
from mcp.types import CallToolResult, TextContent

from scimesh.cache import Cache
from scimesh.cli import app
from scimesh.exceptions import ProviderError
from scimesh.mcp import create_server
from scimesh.providers import REGISTRY
from tests.test_api import FakeAistats, FakeDownloader, FakeProvider, paper, with_downloaders

TEXT = "# Title\n\n" + "word " * 40

# Written by hand so the test process never imports PyMuPDF, whose SWIG
# bindings emit deprecation warnings on import. MuPDF rebuilds the missing xref.
PDF_WITH_TEXT = b"""%PDF-1.4
1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj
2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj
3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R
/Resources<</Font<</F1 5 0 R>>>>>>endobj
4 0 obj<</Length 56>>stream
BT /F1 12 Tf 72 720 Td (Attention is all you need) Tj ET
endstream endobj
5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj
trailer<</Root 1 0 R>>
%%EOF
"""


def text_of(result: CallToolResult) -> str:
    block = result.content[0]
    assert isinstance(block, TextContent)
    return block.text


@pytest.fixture
def cache(tmp_path):
    with Cache(tmp_path / "scimesh") as cache:
        yield cache


@pytest.fixture
def server(cache):
    return create_server(cache=cache)


@pytest.fixture
def call(server):
    """Call a tool over a fresh client connection."""

    async def call(name: str, **arguments: object) -> CallToolResult:
        async with Client(server) as client:
            return await client.call_tool(name, arguments)

    return call


@pytest.fixture
def provide(monkeypatch):
    """Replace a provider in the registry with a fake."""

    def provide(name: str, *papers, error=None):
        monkeypatch.setitem(
            REGISTRY, name, lambda: FakeProvider(name=name, papers=papers, error=error)
        )

    return provide


@pytest.fixture
def extracted(monkeypatch):
    monkeypatch.setattr("scimesh.api.extract_markdown", lambda path: TEXT)
    monkeypatch.setattr("scimesh.api.extractor_version", lambda: "test/1")


class TestSearchPapers:
    async def test_returns_papers(self, call, provide):
        provide("openalex", paper(title="Deep Learning", doi="10.1038/Nature14539", abstract="An"))

        result = await call("search_papers", query="TITLE(deep learning)")

        assert result.structured_content == {
            "papers": [
                {
                    "title": "Deep Learning",
                    "authors": ["Ada"],
                    "year": 2020,
                    "source": "fake",
                    "open_access": False,
                    "doi": "10.1038/nature14539",
                    "abstract": "An",
                }
            ]
        }

    async def test_arxiv_paper_is_reported_by_its_arxiv_doi(self, call, provide):
        provide("arxiv", paper(extras={"arxiv_id": "1706.03762"}))

        result = await call("search_papers", query="x", providers=["arxiv"])

        assert result.structured_content["papers"][0]["doi"] == "10.48550/arxiv.1706.03762"

    async def test_abstracts_can_be_left_out(self, call, provide):
        provide("openalex", paper(doi="10.1234/a", abstract="Long"))

        result = await call("search_papers", query="x", abstracts=False)

        assert "abstract" not in result.structured_content["papers"][0]

    async def test_respects_max_results(self, call, provide):
        provide("openalex", *(paper(title=f"P{i}", doi=f"10.1234/{i}") for i in range(5)))

        result = await call("search_papers", query="x", max_results=2)

        assert len(result.structured_content["papers"]) == 2

    async def test_searches_the_requested_providers(self, call, provide):
        provide("arxiv", paper(title="From arXiv", doi="10.1234/a"))
        provide("openalex", paper(title="From OpenAlex", doi="10.1234/b"))

        result = await call("search_papers", query="x", providers=["arxiv", "openalex"])

        titles = {p["title"] for p in result.structured_content["papers"]}
        assert titles == {"From arXiv", "From OpenAlex"}

    async def test_malformed_query_is_reported(self, call, provide):
        provide("openalex")

        result = await call("search_papers", query="TITLE(unclosed")

        assert result.is_error
        assert "Unexpected end of query" in text_of(result)

    async def test_error_points_at_the_offending_token(self, call, provide):
        provide("openalex")

        result = await call("search_papers", query="TITLE(a) TITLE(b)")

        assert result.is_error
        assert "got 'TITLE' at position 9" in text_of(result)

    async def test_provider_failure_is_reported(self, call, provide):
        provide("openalex", error=ProviderError("openalex", "rate limited, quota returns in 5min"))

        result = await call("search_papers", query="x")

        assert result.is_error
        assert "openalex: rate limited, quota returns in 5min" in text_of(result)

    async def test_unknown_provider_is_rejected(self, call):
        result = await call("search_papers", query="x", providers=["pubmed"])

        assert result.is_error

    async def test_concurrent_searches_do_not_share_providers(self, server, provide):
        provide("openalex", paper(doi="10.1234/a"))

        async with Client(server) as client:
            results = await asyncio.gather(
                *(client.call_tool("search_papers", {"query": "x"}) for _ in range(5))
            )

        assert all(len(r.structured_content["papers"]) == 1 for r in results)


class TestGetPaper:
    async def test_returns_the_paper(self, call, provide):
        provide("openalex", paper(title="Deep Learning", doi="10.1038/nature14539", abstract="An"))

        result = await call("get_paper", paper_id="10.1038/nature14539")

        assert result.structured_content["title"] == "Deep Learning"
        assert result.structured_content["abstract"] == "An"

    async def test_missing_paper_is_reported(self, call, provide):
        provide("openalex")

        result = await call("get_paper", paper_id="10.1234/missing")

        assert result.is_error
        assert "10.1234/missing" in text_of(result)


class TestGetCitations:
    async def test_returns_papers(self, call, provide):
        provide("openalex", paper(title="Citing", doi="10.1234/a"))

        result = await call("get_citations", paper_id="10.1038/nature14539", direction="in")

        assert [p["title"] for p in result.structured_content["papers"]] == ["Citing"]


class TestReadPaper:
    async def test_short_paper_is_returned_whole(self, call, monkeypatch, extracted):
        with_downloaders(monkeypatch, FakeDownloader())

        result = await call("read_paper", paper_id="10.1234/a")

        assert text_of(result) == TEXT
        assert result.structured_content is None

    async def test_pages_cover_the_paper(self, call, monkeypatch, extracted):
        with_downloaders(monkeypatch, FakeDownloader())

        first = text_of(await call("read_paper", paper_id="10.1234/a", max_chars=100))
        body, note = first.rsplit("\n\n", 1)
        rest = text_of(await call("read_paper", paper_id="10.1234/a", offset=100))

        assert note == (
            f"[Characters 0-100 of {len(TEXT)}. Call read_paper again with offset=100 to continue.]"
        )
        assert body + rest == TEXT

    async def test_second_read_does_not_download_again(self, call, monkeypatch, extracted):
        downloader = FakeDownloader()
        with_downloaders(monkeypatch, downloader)

        await call("read_paper", paper_id="10.1234/a")
        await call("read_paper", paper_id="10.1234/a")

        assert downloader.calls == ["10.1234/a"]

    async def test_finds_paper_by_title_on_pmlr(self, call, monkeypatch, extracted, cache):
        index = FakeAistats({"Glorot": "pmlr:v9/glorot10a"})
        monkeypatch.setattr("scimesh.api.AistatsIndex", lambda client: index)
        with_downloaders(monkeypatch, FakeDownloader())

        result = await call("read_paper", title="Glorot", year=2010)

        assert text_of(result) == TEXT
        assert cache.text("pmlr:v9/glorot10a") == TEXT

    async def test_paper_without_pdf_is_reported(self, call, monkeypatch):
        with_downloaders(monkeypatch, FakeDownloader(content=None))

        result = await call("read_paper", paper_id="10.1234/paywalled")

        assert result.is_error
        assert "10.1234/paywalled" in text_of(result)

    async def test_missing_unpaywall_email_is_named_as_the_cause(self, call, monkeypatch):
        with_downloaders(monkeypatch, FakeDownloader(content=None))
        monkeypatch.delenv("UNPAYWALL_EMAIL", raising=False)

        without = text_of(await call("read_paper", paper_id="10.1234/a"))
        monkeypatch.setenv("UNPAYWALL_EMAIL", "someone@example.org")
        configured = text_of(await call("read_paper", paper_id="10.1234/b"))

        assert "set UNPAYWALL_EMAIL" in without
        assert "UNPAYWALL_EMAIL" not in configured

    @pytest.mark.parametrize("arguments", [{"max_chars": 0}, {"offset": -1}])
    async def test_rejects_pages_that_cannot_advance(self, call, arguments):
        result = await call("read_paper", paper_id="10.1234/a", **arguments)

        assert result.is_error

    async def test_needs_an_id_or_a_title(self, call):
        result = await call("read_paper")

        assert result.is_error
        assert "paper_id" in text_of(result)


class TestDownloadPaper:
    async def test_returns_the_cached_path(self, call, monkeypatch, cache):
        with_downloaders(monkeypatch, FakeDownloader())

        result = await call("download_paper", paper_id="10.1234/a")

        assert text_of(result) == str(cache.pdf("10.1234/a"))


class TestSearchCachedText:
    async def test_returns_matching_keys(self, call, cache):
        cache.save_text("10.1234/a", "attention is all you need", "test/1")
        cache.save_text("10.1234/b", "convolutional networks", "test/1")

        result = await call("search_cached_text", term="attention")

        assert result.structured_content == {
            "matches": [{"key": "10.1234/a", "snippet": "attention is all you need"}]
        }

    async def test_invalid_query_is_reported(self, call):
        result = await call("search_cached_text", term='"unbalanced')

        assert result.is_error
        assert "FTS5" in text_of(result)


class TestStdio:
    """The server as clients launch it: a subprocess speaking MCP on stdout."""

    @pytest.fixture
    def home(self, tmp_path):
        return tmp_path / "scimesh"

    @pytest.fixture
    def params(self, home):
        return StdioServerParameters(
            command=sys.executable,
            args=["-m", "scimesh.cli", "mcp"],
            env={"SCIMESH_HOME": str(home)},
        )

    async def test_lists_the_tools(self, params):
        async with Client(params) as client:
            tools = await client.list_tools()

        assert {tool.name for tool in tools.tools} == {
            "search_papers",
            "get_paper",
            "get_citations",
            "read_paper",
            "download_paper",
            "search_cached_text",
        }

    async def test_extraction_keeps_stdout_clean(self, home, params):
        with Cache(home) as cache:
            cache.save_pdf("10.1234/a", PDF_WITH_TEXT, source="test")

        async with Client(params) as client:
            result = await client.call_tool("read_paper", {"paper_id": "10.1234/a"})

        assert "Attention is all you need" in text_of(result)


def test_cli_documents_the_command():
    with pytest.raises(SystemExit) as exit_info:
        app(["mcp", "--help"])
    assert exit_info.value.code == 0
