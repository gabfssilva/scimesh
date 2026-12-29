"""Tests for the CORE provider: query translation, parsing, paging and lookups.

Works are trimmed from real responses of api.core.ac.uk/v3.
"""

import asyncio
from datetime import date

import httpx
import pytest

from scimesh.models import Paper
from scimesh.providers.core import Core
from scimesh.query.combinators import Field, Query, citations, title
from scimesh.query.parser import parse

VASWANI = {
    "id": 391275825,
    "title": "Attention Is All You Need",
    "authors": [
        {"name": "Uszkoreit, Jakob"},
        {"name": "Parmar, Niki"},
        {"name": "Vaswani, Ashish"},
    ],
    "abstract": (
        "The dominant sequence transduction models are based on complex recurrent or\n"
        "convolutional neural networks in an encoder-decoder configuration."
    ),
    "arxivId": None,
    "citationCount": 0,
    "dataProviders": [{"id": 144, "name": "arXiv.org e-Print Archive"}],
    "doi": None,
    "downloadUrl": "https://core.ac.uk/download/83868954.pdf",
    "identifiers": [
        {"identifier": "83868954", "type": "core_id"},
        {"identifier": "oai:arxiv.org:1706.03762", "type": "oai_id"},
        {"identifier": "1706.03762", "type": "arxiv_id"},
    ],
    "journals": [],
    "publishedDate": "2023-08-01T01:00:00+01:00",
    "yearPublished": 2023,
}

BAHDANAU = {
    "id": 17221819,
    "title": "Neural Machine Translation by Jointly Learning to Align and Translate",
    "authors": [{"name": "Bahdanau, Dzmitry"}, {"name": "Cho, Kyunghyun"}],
    "abstract": (
        "Neural machine translation is a recently proposed approach to machine translation. "
        "Unlike the traditional statistical machine translation, the neural machine translation "
        "aims at building a single neural network that can be jointly tuned"
    ),
    "doi": None,
    "downloadUrl": "https://core.ac.uk/download/25054981.pdf",
    "identifiers": [{"identifier": "1409.0473", "type": "arxiv_id"}],
    "publishedDate": "2016-05-19T01:00:00+01:00",
    "yearPublished": 2016,
}

KRONKE = {
    "id": 144975462,
    "title": "Attention Is All You Need",
    "authors": [{"name": "Krönke, Christoph"}],
    "abstract": "",
    "arxivId": None,
    "citationCount": 0,
    "dataProviders": [{"id": 726, "name": "<intR>²Dok"}],
    "doi": "10.17176/20230414-190229-0",
    "downloadUrl": "",
    "identifiers": [{"identifier": "668372750", "type": "core_id"}],
    "journals": [],
    "publishedDate": "2023-04-14T01:00:00+01:00",
    "yearPublished": 2023,
}

LEE = {
    "id": 371244374,
    "title": "Window Axial Vision Transformer for Image Classification",
    "authors": [{"name": "Lee, Jisoo"}],
    "abstract": (
        "Currently, a popular approach to image classification uses the deep Transformer "
        "architecture."
    ),
    "doi": None,
    "downloadUrl": "https://core.ac.uk/download/593692551.pdf",
    "journals": [],
    "publishedDate": "",
    "yearPublished": None,
}

TRAINABLE = {
    "id": 157635118,
    "title": "Trainable Transformer in Transformer",
    "authors": [{"name": "Malladi, Sadhika"}, {"name": "Arora, Sanjeev"}],
    "citationCount": 0,
    "doi": None,
    "downloadUrl": "https://core.ac.uk/download/571297108.pdf",
    "publishedDate": "2024-02-08T00:00:00+00:00",
    "yearPublished": 2024,
}

WOLK = {
    "id": 24731721,
    "title": (
        "Neural-based machine translation for medical text domain. "
        "Based on European Medicines Agency leaflet texts"
    ),
    "authors": [{"name": "Wołk, Krzysztof"}, {"name": "Marasek, Krzysztof"}],
    "abstract": (
        "The quality of machine translation is rapidly evolving. Today one can find several "
        "machine translation systems on the web that provide reasonable translations"
    ),
    "doi": "10.1016/j.procs.2015.08.456",
    "publishedDate": "2015-09-29T01:00:00+01:00",
    "yearPublished": 2015,
}

# CORE's answer to doi:"10.1038/nature14539": two theses carry the DOI by mistake.
NATURE_DOI = [
    {
        "id": 298867710,
        "title": (
            "Uso de la inteligencia artificial en la implementación de la campaña Missing Stock, "
            "durante el año 2022"
        ),
        "authors": [{"name": "García Tovar, Natalia"}],
        "dataProviders": [{"id": 2077, "name": "Repositorio Universidad Autónoma de Occidente"}],
        "doi": "10.1038/nature14539",
        "yearPublished": 2024,
    },
    {
        "id": 89192877,
        "title": "Deep learning",
        "authors": [{"name": "Yoshua Bengio"}, {"name": "Yann LeCun"}, {"name": "Geoffrey Hinton"}],
        "dataProviders": [
            {"id": 4786, "name": "Crossref"},
            {"id": 2038, "name": "Repositorio Documental UMNG"},
        ],
        "doi": "10.1038/nature14539",
        "yearPublished": 2015,
    },
    {
        "id": 317883039,
        "title": (
            "Optimización del proceso de especificación de funcionalidades en la plataforma "
            "LOW-CODE PEN® mediante la integración de inteligencia artificial"
        ),
        "authors": [{"name": "Garay-Morales, Javier Edilson"}],
        "dataProviders": [
            {"id": 2071, "name": "Repositorio Institucional Universidad Católica de Colombia"}
        ],
        "doi": "10.1038/nature14539",
        "yearPublished": 2024,
    },
]

NOT_FOUND = {"message": "Work with identifier 999999999999 not found."}


class Api:
    """Answers requests with canned responses, in order, and records them."""

    def __init__(self, *responses: httpx.Response) -> None:
        self.responses = list(responses)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.responses.pop(0)


def page(*works: dict, total: int | None = None) -> httpx.Response:
    hits = len(works) if total is None else total
    return httpx.Response(200, json={"totalHits": hits, "offset": 0, "results": list(works)})


def core(api: Api, api_key: str | None = None) -> Core:
    provider = Core(api_key)
    provider.RATE_LIMIT_DELAY = 0
    provider.transport_factory = lambda: httpx.MockTransport(api)
    return provider


async def search(provider: Core, query: Query | str) -> list[Paper]:
    ast = parse(query) if isinstance(query, str) else query
    async with provider:
        return [paper async for paper in provider.search(ast)]


async def parsed(work: dict) -> Paper:
    provider = core(Api(httpx.Response(200, json=work)))
    async with provider:
        paper = await provider.get(f"core:{work['id']}")
    assert paper is not None
    return paper


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    monkeypatch.delenv("CORE_API_KEY", raising=False)


class TestTranslation:
    @pytest.mark.parametrize(
        ("query", "expected"),
        [
            ("TITLE(graph neural)", 'title:("graph" AND "neural")'),
            ('TITLE("graph neural")', 'title:("graph" AND "neural")'),
            ("ABS(attention)", 'abstract:("attention")'),
            ("AUTH(Bahdanau)", 'authors:("Bahdanau")'),
            ("DOI(10.1038/nature14539)", 'doi:"10.1038/nature14539"'),
            ("KEY(transformer)", '("transformer")'),
            ("ALL(soft search)", '("soft" AND "search")'),
            ("TITLE(a) OR TITLE(b)", '(title:("a") OR title:("b"))'),
            (
                "(TITLE(a) AND AUTH(b)) OR TITLE(c)",
                '((title:("a") AND authors:("b")) OR title:("c"))',
            ),
            ("TITLE(a) AND PUBYEAR > 2020", 'title:("a") AND yearPublished>=2021'),
            ("TITLE(a) AND PUBYEAR < 2020", 'title:("a") AND yearPublished<=2019'),
            (
                "TITLE(a) AND PUBYEAR = 2020",
                'title:("a") AND yearPublished>=2020 AND yearPublished<=2020',
            ),
            ("TITLE(a) AND NOT TITLE(b)", 'title:("a")'),
        ],
    )
    def test_sends_what_core_honours(self, query, expected):
        assert Core()._translate_query(parse(query)) == expected

    def test_keeps_years_out_of_queries_with_an_or_group(self):
        query = parse("TITLE-ABS-KEY(rag) AND PUBYEAR > 2020")

        assert Core()._translate_query(query) == (
            '((title:("rag") OR abstract:("rag")) OR ("rag"))'
        )

    @pytest.mark.parametrize(
        "query",
        [~title("a"), citations(10), title("a") | ~title("b"), parse("PUBYEAR > 2020")],
    )
    def test_nothing_to_send(self, query):
        assert Core()._translate_query(query) is None

    def test_drops_characters_that_would_end_a_quoted_term(self):
        assert Core()._translate_query(Field("title", 'say "hi\\')) == 'title:("say" AND "hi")'


class TestParsing:
    async def test_full_work(self):
        paper = await parsed(VASWANI)

        assert paper.title == "Attention Is All You Need"
        assert [a.name for a in paper.authors] == [
            "Uszkoreit, Jakob",
            "Parmar, Niki",
            "Vaswani, Ashish",
        ]
        assert paper.year == 2023
        assert paper.source == "core"
        assert paper.abstract == (
            "The dominant sequence transduction models are based on complex recurrent or "
            "convolutional neural networks in an encoder-decoder configuration."
        )
        assert paper.doi is None
        assert paper.url == "https://core.ac.uk/works/391275825"
        assert paper.pdf_url == "https://core.ac.uk/download/83868954.pdf"
        assert paper.open_access
        assert paper.publication_date == date(2023, 8, 1)
        assert paper.extras == {"core_id": "391275825", "arxiv_id": "1706.03762"}

    async def test_zero_citations_mean_unknown(self):
        paper = await parsed(VASWANI)

        assert paper.citations_count is None

    async def test_empty_strings_are_missing_values(self):
        paper = await parsed(KRONKE)

        assert paper.doi == "10.17176/20230414-190229-0"
        assert paper.abstract is None
        assert paper.pdf_url is None
        assert not paper.open_access
        assert paper.journal is None
        assert paper.extras == {"core_id": "144975462"}

    async def test_missing_year_and_date(self):
        paper = await parsed(LEE)

        assert paper.year == 0
        assert paper.publication_date is None


class TestSearch:
    async def test_pages_until_a_short_page(self):
        api = Api(page(BAHDANAU, KRONKE, total=3), page(LEE, total=3))
        provider = core(api)
        provider.PAGE_SIZE = 2

        papers = await search(provider, "TITLE(attention)")

        assert [p.extras["core_id"] for p in papers] == ["17221819", "144975462", "371244374"]
        assert [r.url.params["offset"] for r in api.requests] == ["0", "2"]
        assert [r.url.params["limit"] for r in api.requests] == ["2", "2"]

    async def test_stops_at_the_total(self):
        api = Api(page(BAHDANAU, KRONKE))
        provider = core(api)
        provider.PAGE_SIZE = 2

        assert len(await search(provider, "TITLE(attention)")) == 2
        assert len(api.requests) == 1

    async def test_stops_at_max_results(self):
        api = Api(page(BAHDANAU, KRONKE, total=100), page(LEE, total=100))
        provider = core(api)
        provider.PAGE_SIZE = 2
        provider.MAX_RESULTS = 3

        assert len(await search(provider, "TITLE(attention)")) == 3
        assert [r.url.params["limit"] for r in api.requests] == ["2", "1"]

    async def test_sends_the_translated_query(self):
        api = Api(page())

        await search(core(api), "TITLE(graph neural) AND PUBYEAR > 2020")

        request = api.requests[0]
        assert request.url.path == "/v3/search/works/"
        assert request.url.params["q"] == 'title:("graph" AND "neural") AND yearPublished>=2021'

    async def test_no_request_when_nothing_can_be_sent(self):
        api = Api()

        assert await search(core(api), ~title("vision")) == []
        assert api.requests == []

    async def test_filters_out_negated_terms(self):
        api = Api(page(TRAINABLE, LEE))

        papers = await search(core(api), "TITLE(transformer) AND NOT TITLE(vision)")

        assert [p.title for p in papers] == ["Trainable Transformer in Transformer"]

    async def test_filters_out_abstracts_without_the_phrase(self):
        api = Api(page(WOLK, BAHDANAU))

        papers = await search(
            core(api), 'ABS("neural machine translation is a recently proposed approach")'
        )

        assert [p.extras["core_id"] for p in papers] == ["17221819"]

    async def test_filters_years_beside_an_or_group(self):
        api = Api(page(TRAINABLE, LEE, WOLK))

        papers = await search(core(api), "TITLE-ABS-KEY(transformer) AND PUBYEAR > 2023")

        assert [p.extras["core_id"] for p in papers] == ["157635118", "371244374"]

    async def test_citation_ranges_drop_works_without_a_count(self):
        api = Api(page(TRAINABLE))

        assert await search(core(api), title("transformer") & citations(1)) == []


class TestGet:
    async def test_by_core_id(self):
        api = Api(httpx.Response(200, json=BAHDANAU))
        provider = core(api)

        async with provider:
            paper = await provider.get("core:17221819")

        assert paper is not None
        assert paper.title.startswith("Neural Machine Translation")
        assert api.requests[0].url.path == "/v3/works/17221819"

    async def test_unknown_core_id(self):
        provider = core(Api(httpx.Response(404, json=NOT_FOUND)))

        async with provider:
            assert await provider.get("core:999999999999") is None

    async def test_by_doi_prefers_the_work_crossref_feeds(self):
        api = Api(page(*NATURE_DOI))
        provider = core(api)

        async with provider:
            paper = await provider.get("https://doi.org/10.1038/NATURE14539")

        assert paper is not None
        assert paper.title == "Deep learning"
        assert api.requests[0].url.params["q"] == 'doi:"10.1038/nature14539"'

    async def test_by_doi_without_crossref_takes_the_first_match(self):
        provider = core(Api(page(KRONKE)))

        async with provider:
            paper = await provider.get("10.17176/20230414-190229-0")

        assert paper is not None
        assert paper.extras["core_id"] == "144975462"

    async def test_unknown_doi(self):
        provider = core(Api(page()))

        async with provider:
            assert await provider.get("10.1234/absent") is None

    @pytest.mark.parametrize("paper_id", ["W2741809807", "17221819", "pmlr:v9/glorot10a"])
    async def test_other_ids_are_not_looked_up(self, paper_id):
        api = Api()
        provider = core(api)

        async with provider:
            assert await provider.get(paper_id) is None
        assert api.requests == []


class TestRequests:
    async def test_sends_the_key_as_a_bearer_token(self):
        api = Api(page())

        await search(core(api, api_key="secret"), "TITLE(a)")

        assert api.requests[0].headers["Authorization"] == "Bearer secret"

    async def test_reads_the_key_from_the_environment(self, monkeypatch):
        monkeypatch.setenv("CORE_API_KEY", "from-env")
        api = Api(page())

        await search(core(api), "TITLE(a)")

        assert api.requests[0].headers["Authorization"] == "Bearer from-env"

    async def test_keyless_requests_carry_no_authorization(self):
        api = Api(page())

        await search(core(api), "TITLE(a)")

        assert "Authorization" not in api.requests[0].headers

    async def test_spaces_requests_by_the_delay(self, monkeypatch):
        waits: list[float] = []

        async def sleep(seconds: float) -> None:
            waits.append(seconds)

        monkeypatch.setattr(asyncio, "sleep", sleep)
        provider = core(Api(page(), page()))
        provider.RATE_LIMIT_DELAY = 6.0

        await search(provider, "TITLE(a)")
        await search(provider, "TITLE(b)")

        assert len(waits) == 1
        assert 5.0 < waits[0] <= 6.0
