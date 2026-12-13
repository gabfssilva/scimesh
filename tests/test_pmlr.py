"""Tests for PMLR keys, the AISTATS title index and the PMLR downloader."""

import asyncio

import httpx
import pytest

from scimesh.download.pmlr import PmlrDownloader
from scimesh.pmlr import AistatsIndex, key_from_url, parse_key

HOME = """
<ul>
<li><a href="v238"><b>Volume 238</b></a> Proceedings of AISTATS 2024</li>
<li><a href="v235"><b>Volume 235</b></a> Proceedings of ICML 2024</li>
<li><a href="v9"><b>Volume 9</b></a> AISTATS 2010 Proceedings</li>
<li><a href="r5"><b>Volume R5</b></a> Proceedings of AISTATS 2005</li>
</ul>
"""

V9_BIB = """
@Proceedings{AISTATS2010,
  title =     {Proceedings of the Thirteenth International Conference on AI and Statistics},
  volume =    9
}

@InProceedings{pmlr-v9-glorot10a,
  title = 	 {Understanding the difficulty of training deep feedforward neural networks},
  year = 	 {2010},
  pdf = 	 {http://proceedings.mlr.press/v9/glorot10a/glorot10a.pdf},
  url = 	 {https://proceedings.mlr.press/v9/glorot10a.html},
}

@InProceedings{pmlr-v9-lacoste_julien10a,
  title = 	 {{PAC}-Bayesian bounds for {G}aussian processes with Sch{\\"o}lkopf kernels},
  year = 	 {2010},
  url = 	 {https://proceedings.mlr.press/v9/lacoste_julien10a.html},
}
"""

V238_BIB = """
@InProceedings{pmlr-v238-preface24a,
  title = 	 {Preface},
  url = 	 {https://proceedings.mlr.press/v238/preface24a.html},
}
"""

R5_BIB = """
@InProceedings{pmlr-vR5-preface05a,
  title = 	 {Preface},
  url = 	 {https://proceedings.mlr.press/r5/preface05a.html},
}
"""

ICML_BIB = """
@InProceedings{pmlr-v235-other24a,
  title = 	 {An ICML Paper},
  url = 	 {https://proceedings.mlr.press/v235/other24a.html},
}
"""


class TestKeys:
    @pytest.mark.parametrize(
        "url",
        [
            "https://proceedings.mlr.press/v9/glorot10a.html",
            "http://proceedings.mlr.press/v9/glorot10a/glorot10a.pdf",
            "https://PROCEEDINGS.MLR.PRESS/v9/glorot10a.html",
        ],
    )
    def test_page_and_pdf_urls_collapse(self, url):
        assert key_from_url(url) == "pmlr:v9/glorot10a"

    def test_reissued_volume_and_underscore_slug(self):
        url = "https://proceedings.mlr.press/r5/lacoste_julien05a.html"

        assert key_from_url(url) == "pmlr:r5/lacoste_julien05a"

    @pytest.mark.parametrize(
        "url",
        [
            "https://raw.githubusercontent.com/mlresearch/v300/main/assets/x26a/x26a.pdf",
            "https://proceedings.mlr.press/v9/",
            "https://arxiv.org/abs/1706.03762",
        ],
    )
    def test_other_urls_have_no_key(self, url):
        assert key_from_url(url) is None

    def test_parse_key(self):
        assert parse_key("pmlr:v9/glorot10a") == ("v9", "glorot10a")
        assert parse_key("10.1234/a") is None


class Server:
    """Serves fixed bodies by path and counts requests."""

    def __init__(self, routes: dict[str, tuple[int, str | bytes]]):
        self.routes = routes
        self.requests: list[str] = []

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(str(request.url))
        await asyncio.sleep(0)
        status, body = self.routes.get(request.url.path, (404, "not found"))
        return httpx.Response(status, content=body.encode() if isinstance(body, str) else body)


@pytest.fixture
def server():
    return Server(
        {
            "/": (200, HOME),
            "/v9/assets/bib/bibliography.bib": (200, V9_BIB),
            "/v238/assets/bib/bibliography.bib": (200, V238_BIB),
            "/r5/assets/bib/bibliography.bib": (200, R5_BIB),
            "/v235/assets/bib/bibliography.bib": (200, ICML_BIB),
        }
    )


@pytest.fixture
async def index(server):
    async with httpx.AsyncClient(transport=httpx.MockTransport(server)) as client:
        yield AistatsIndex(client)


class TestAistatsIndex:
    async def test_finds_paper_by_title_and_year(self, index):
        title = "Understanding the difficulty of training deep feedforward neural networks"

        assert await index.find(title, 2010) == "pmlr:v9/glorot10a"

    async def test_ignores_case_latex_and_accents(self, index):
        title = "PAC-Bayesian Bounds for Gaussian Processes with Schölkopf Kernels"

        assert await index.find(title, 2010) == "pmlr:v9/lacoste_julien10a"

    async def test_finds_paper_dated_years_off(self, index):
        title = "Understanding the difficulty of training deep feedforward neural networks"

        assert await index.find(title, 2009) == "pmlr:v9/glorot10a"
        assert await index.find(title, 2014) == "pmlr:v9/glorot10a"

    async def test_prefers_the_volume_nearest_the_year(self, index):
        assert await index.find("Preface", 2023) == "pmlr:v238/preface24a"
        assert await index.find("Preface", 2006) == "pmlr:r5/preface05a"

    async def test_none_for_unknown_title(self, index):
        assert await index.find("Attention Is All You Need", 2010) is None

    async def test_only_reads_aistats_volumes(self, index, server):
        assert await index.find("An ICML Paper", 2024) is None
        assert not any("v235" in url for url in server.requests)

    async def test_fetches_each_listing_once(self, index, server):
        await index.find("A", 2010)
        await index.find("B", 2010)

        assert len(server.requests) == 4

    async def test_concurrent_lookups_fetch_each_listing_once(self, index, server):
        await asyncio.gather(*(index.find(title, 2010) for title in "ABCDE"))

        assert len(server.requests) == 4

    async def test_raises_when_pmlr_fails(self, server, index):
        server.routes["/"] = (503, "unavailable")

        with pytest.raises(httpx.HTTPStatusError):
            await index.find("A", 2010)


PDF = b"%PDF-1.4 fake"

PAGE = """
<a href="https://raw.githubusercontent.com/mlresearch/v300/main/assets/x26a/x26a-supp.pdf">Supp</a>
<a href="https://raw.githubusercontent.com/mlresearch/v300/main/assets/x26a/x26a.pdf">PDF</a>
"""


async def pmlr_download(key: str, server: Server) -> bytes | None:
    downloader = PmlrDownloader()
    async with httpx.AsyncClient(transport=httpx.MockTransport(server)) as client:
        downloader._client = client
        return await downloader.download(key)


class TestPmlrDownloader:
    async def test_follows_the_pdf_link_on_the_page(self):
        server = Server(
            {
                "/v300/x26a.html": (200, PAGE),
                "/mlresearch/v300/main/assets/x26a/x26a.pdf": (200, PDF),
                "/mlresearch/v300/main/assets/x26a/x26a-supp.pdf": (200, b"supplement"),
            }
        )

        assert await pmlr_download("pmlr:v300/x26a", server) == PDF

    async def test_ignores_keys_that_are_not_pmlr(self):
        server = Server({})

        assert await pmlr_download("10.1234/a", server) is None
        assert server.requests == []

    async def test_none_when_the_page_is_missing(self):
        assert await pmlr_download("pmlr:v9/absent10a", Server({})) is None

    async def test_none_when_the_page_has_no_pdf_link(self):
        server = Server({"/v9/glorot10a.html": (200, "<html>no link</html>")})

        assert await pmlr_download("pmlr:v9/glorot10a", server) is None

    async def test_none_when_the_pdf_link_answers_with_a_page(self):
        server = Server(
            {
                "/v300/x26a.html": (200, PAGE),
                "/mlresearch/v300/main/assets/x26a/x26a.pdf": (200, "<html>rate limited</html>"),
            }
        )

        assert await pmlr_download("pmlr:v300/x26a", server) is None
