"""Tests for the OpenCitations provider, against trimmed copies of real Index and Meta responses."""

from datetime import date
from typing import Literal

import httpx
import pytest

from scimesh.models import Author, Paper
from scimesh.providers.opencitations import OpenCitations

JD = "10.1108/jd-12-2013-0166"
JD_IDS = "omid:br/06180334099 doi:10.1108/jd-12-2013-0166 openalex:W1977728350"

INDEX = {
    f"/index/v2/citations/doi:{JD}": [
        {
            "oci": "06012708740-06180334099",
            "citing": "omid:br/06012708740 doi:10.53730/ijhs.v9n2.15534 openalex:W4411604700",
            "cited": JD_IDS,
        },
        {
            "oci": "06013267230-06180334099",
            "citing": "omid:br/06013267230 doi:10.59350/hmtf1-95k19",
            "cited": JD_IDS,
        },
        {
            "oci": "06022292033-06180334099",
            "citing": "omid:br/06022292033 arxiv:1610.06766",
            "cited": JD_IDS,
        },
        {
            "oci": "0610442128-06180334099",
            "citing": "omid:br/0610442128 doi:10.1057/s41275-017-0070-x openalex:W2738594812",
            "cited": JD_IDS,
        },
        {
            "oci": "061804381075-06180334099",
            "citing": ("omid:br/061804381075 doi:10.1007/978-3-031-47243-5_6 openalex:W4388144113"),
            "cited": JD_IDS,
        },
        {
            "oci": "061901511243-06180334099",
            "citing": ("omid:br/061901511243 openalex:W3125576532 doi:10.1109/mcse.2019.2952840"),
            "cited": JD_IDS,
        },
    ],
    f"/index/v2/references/doi:{JD}": [
        {
            "oci": "06180334099-0610269965",
            "citing": JD_IDS,
            "cited": (
                "omid:br/0610269965 doi:10.1001/jama.295.1.90 openalex:W2132631086 pmid:16391221"
            ),
        },
        {
            "oci": "06180334099-061703067488",
            "citing": JD_IDS,
            "cited": (
                "omid:br/061703067488 doi:10.1073/pnas.0407743101 pmid:15601767 "
                "openalex:W2101514744"
            ),
        },
        {
            "oci": "06180334099-061902130984",
            "citing": JD_IDS,
            "cited": "omid:br/061902130984 openalex:W2131409840 doi:10.1023/a:1021919228368",
        },
        {
            "oci": "06180334099-062203087140",
            "citing": JD_IDS,
            "cited": ("omid:br/062203087140 openalex:W1538798473 doi:10.1007/978-3-540-89704-0_17"),
        },
    ],
}

PNAS = {
    "id": ("doi:10.1073/pnas.0407743101 openalex:W2101514744 pmid:15601767 omid:br/061703067488"),
    "title": (
        "Who Gets Acknowledged: Measuring Scientific Contributions Through Automatic "
        "Acknowledgment Indexing"
    ),
    "author": (
        "Giles, C. Lee [orcid:0000-0002-1931-585X omid:ra/061702666]; "
        "Councill, Isaac G. [omid:ra/061708447978]"
    ),
    "pub_date": "2004-12-15",
}

RECORDS = [
    {
        "id": "doi:10.1108/jd-12-2013-0166 openalex:W1977728350 omid:br/06180334099",
        "title": "Setting Our Bibliographic References Free: Towards Open Citation Data",
        "author": (
            "Peroni, Silvio [orcid:0000-0003-0530-4305 omid:ra/0614010840729]; "
            "Dutton, Alexander [orcid:0000-0003-1448-3114 omid:ra/06180954031]; "
            "Gray, Tanya [omid:ra/06180954032]; Shotton, David [omid:ra/06180954033]"
        ),
        "pub_date": "2015-03-09",
        "venue": (
            "Journal Of Documentation [issn:0022-0418 issn:1758-7379 openalex:S10082577 "
            "omid:br/061907124]"
        ),
    },
    {
        "id": "doi:10.1109/tasl.2011.2134090 openalex:W2147768505 omid:br/06301414134",
        "title": (
            "Context-Dependent Pre-Trained Deep Neural Networks For Large-Vocabulary "
            "Speech Recognition"
        ),
        "author": (
            "Dahl, G. E. [omid:ra/06304198118]; Dong Yu, [omid:ra/06304198119]; "
            "Li Deng, [omid:ra/06304198120]; Acero, A. [omid:ra/06304198121]"
        ),
        "pub_date": "2012-01",
        "venue": (
            "IEEE Transactions On Audio, Speech, And Language Processing [issn:1558-7916 "
            "issn:1558-7924 openalex:S199497470 omid:br/062030850]"
        ),
    },
    {
        "id": "doi:10.53730/ijhs.v9n2.15534 openalex:W4411604700 omid:br/06012708740",
        "title": "Comprehensive Review Of Advancements In Alzheimer's Diagnosis And Care",
        "author": (
            "Eswani, Mohamed S A [omid:ra/06032835535]; Elbahri, Ellafi. A. [omid:ra/06032835536]"
        ),
        "pub_date": "2025-06-24",
        "venue": (
            "International Journal Of Health Sciences [issn:2550-696X issn:2550-6978 "
            "openalex:S4210179027 omid:br/06201846255]"
        ),
    },
    {
        "id": "doi:10.59350/hmtf1-95k19 omid:br/06013267230",
        "title": "Three Publications Describing The Open Citations Corpus",
        "author": "Shotton, David [orcid:0000-0001-5506-523X omid:ra/0621012370565]",
        "pub_date": "2014-01-24",
        "venue": "",
    },
    {
        "id": "arxiv:1610.06766 omid:br/06022292033",
        "title": "The Societal Impact Of Big Data: A Research Roadmap For Europe",
        "author": "Cuquet, Martí [omid:ra/06052621177]; Fensel, Anna [omid:ra/06052621178]",
        "pub_date": "2018",
        "venue": "",
    },
    {
        "id": "doi:10.1057/s41275-017-0070-x openalex:W2738594812 omid:br/0610442128",
        "title": "Disseminating Scientific Research: A Double-Edged Sword?",
        "author": (
            "Ribeiro-Soriano, Domingo [orcid:0000-0003-3222-9101 omid:ra/0622011195824]; "
            "Berbegal-Mirabent, Jasmina [omid:ra/06101226018]"
        ),
        "pub_date": "2017-08",
        "venue": (
            "Knowledge Management Research & Practice [issn:1477-8238 issn:1477-8246 "
            "openalex:S192723185 omid:br/0610442927]"
        ),
    },
    {
        "id": "doi:10.1007/978-3-031-47243-5_6 openalex:W4388144113 omid:br/061804381075",
        "title": "",
        "author": "",
        "pub_date": "",
        "venue": "",
    },
    {
        "id": "doi:10.1109/mcse.2019.2952840 openalex:W3125576532 omid:br/061901511243",
        "title": "Software And Dependencies In Research Citation Graphs",
        "author": "Druskat, Stephan [orcid:0000-0003-4925-7248 omid:ra/0624011076140]",
        "pub_date": "2020-03",
        "venue": (
            "Computing In Science & Engineering [issn:1521-9615 issn:1558-366X "
            "openalex:S107923245 omid:br/065032121]"
        ),
    },
    {
        "id": "doi:10.1001/jama.295.1.90 openalex:W2132631086 pmid:16391221 omid:br/0610269965",
        "title": "The History And Meaning Of The Journal Impact Factor",
        "author": "Garfield, Eugene [omid:ra/0610738701]",
        "pub_date": "2006-01-04",
        "venue": "Jama [issn:0098-7484 issn:1538-3598 openalex:S172573765 omid:br/062607399]",
    },
    # Meta repeats a work once per venue linked to it.
    {**PNAS, "venue": "Proceedings Of The National Academy Of Sciences [omid:br/06021702067]"},
    {
        **PNAS,
        "venue": (
            "Proceedings Of The National Academy Of Sciences [doi:10.1073/pnas "
            "issn:0027-8424 issn:1091-6490 openalex:S125754415 omid:br/0621062545]"
        ),
    },
    {
        "id": "doi:10.1023/a:1021919228368 openalex:W2131409840 omid:br/061902130984",
        "title": "",
        "author": "Aksnes, Dag W [orcid:0000-0002-1519-195X omid:ra/065010943397]",
        "pub_date": "2003",
        "venue": (
            "Scientometrics [issn:0138-9130 issn:1588-2861 openalex:S148561398 omid:br/0626055628]"
        ),
    },
    {
        "id": "doi:10.1007/978-3-540-89704-0_17 openalex:W1538798473 omid:br/062203087140",
        "title": (
            "Identifying Key Concepts In An Ontology, Through The Integration Of Cognitive "
            "Principles With Statistical And Topological Measures"
        ),
        "author": (
            "Peroni, Silvio [orcid:0000-0003-0530-4305 omid:ra/0614010840729]; "
            "Motta, Enrico [orcid:0000-0003-0015-1952 omid:ra/061010578563]; "
            "d’Aquin, Mathieu [omid:ra/062208578838]"
        ),
        "pub_date": "",
        "venue": (
            "The Semantic Web [doi:10.1007/978-3-540-89704-0 isbn:9783540897033 "
            "isbn:9783540897040 openalex:W4250292873 omid:br/0613059359]"
        ),
    },
]

CITING = ["br/06012708740", "br/06013267230", "br/06022292033", "br/0610442128", "br/061901511243"]
CITED = ["br/0610269965", "br/061703067488", "br/062203087140"]

META = "/meta/v1/metadata/"


class Server:
    """Answers Index lookups from fixed rows, and Meta lookups with the records of the ids
    asked for, leaving out ids it has no record of, as Meta does."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if path.startswith(META):
            ids = path.removeprefix(META).split("__")
            return httpx.Response(
                200, json=[r for i in ids for r in RECORDS if i.lower() in r["id"].split()]
            )
        return httpx.Response(200, json=INDEX.get(path, []))

    @property
    def paths(self) -> list[str]:
        return [request.url.path for request in self.requests]

    @property
    def meta_batches(self) -> list[list[str]]:
        return [p.removeprefix(META).split("__") for p in self.paths if p.startswith(META)]


def make_provider(server: Server) -> OpenCitations:
    provider = OpenCitations()
    provider.RATE_LIMIT_DELAY = 0
    provider.transport_factory = lambda: httpx.MockTransport(server)
    return provider


@pytest.fixture
def server() -> Server:
    return Server()


@pytest.fixture
def provider(server: Server, monkeypatch: pytest.MonkeyPatch) -> OpenCitations:
    monkeypatch.delenv("OPENCITATIONS_ACCESS_TOKEN", raising=False)
    return make_provider(server)


async def get(provider: OpenCitations, paper_id: str) -> Paper | None:
    async with provider:
        return await provider.get(paper_id)


async def citations(
    provider: OpenCitations, direction: Literal["in", "out", "both"], max_results: int = 100
) -> list[Paper]:
    async with provider:
        return [p async for p in provider.citations(JD, direction, max_results)]


def omids(papers: list[Paper]) -> list[str]:
    return [paper.extras["omid"] for paper in papers]


class TestGet:
    async def test_parses_a_work_found_by_doi(self, provider, server):
        paper = await get(provider, "https://doi.org/10.1108/JD-12-2013-0166")

        assert server.paths == [f"{META}doi:10.1108/JD-12-2013-0166"]
        assert paper is not None
        assert paper.title == (
            "Setting Our Bibliographic References Free: Towards Open Citation Data"
        )
        assert paper.authors == (
            Author("Silvio Peroni", orcid="0000-0003-0530-4305"),
            Author("Alexander Dutton", orcid="0000-0003-1448-3114"),
            Author("Tanya Gray"),
            Author("David Shotton"),
        )
        assert paper.doi == JD
        assert paper.year == 2015
        assert paper.publication_date == date(2015, 3, 9)
        assert paper.journal == "Journal Of Documentation"
        assert paper.url == f"https://doi.org/{JD}"
        assert paper.citations_count is None
        assert paper.source == "opencitations"
        assert paper.extras == {"omid": "br/06180334099"}

    async def test_reads_names_without_a_given_part_and_month_precision_dates(self, provider):
        paper = await get(provider, "doi:10.1109/tasl.2011.2134090")

        assert paper is not None
        assert [a.name for a in paper.authors] == ["G. E. Dahl", "Dong Yu", "Li Deng", "A. Acero"]
        assert paper.journal == "IEEE Transactions On Audio, Speech, And Language Processing"
        assert paper.year == 2012
        assert paper.publication_date is None

    async def test_unknown_doi_is_none(self, provider):
        assert await get(provider, "10.9999/does-not-exist") is None

    async def test_ids_other_than_doi_or_omid_are_not_looked_up(self, provider, server):
        assert await get(provider, "1706.03762") is None
        assert server.requests == []


class TestCitations:
    async def test_in_yields_citing_works_in_index_order(self, provider, server):
        papers = await citations(provider, "in")

        assert server.paths[0] == f"/index/v2/citations/doi:{JD}"
        assert omids(papers) == CITING

    async def test_works_meta_has_no_title_for_are_dropped(self, provider):
        papers = await citations(provider, "both")

        assert "br/061804381075" not in omids(papers)
        assert "br/061902130984" not in omids(papers)

    async def test_work_without_doi_links_to_its_omid(self, provider):
        papers = await citations(provider, "in")

        arxiv = next(p for p in papers if p.extras["omid"] == "br/06022292033")
        assert arxiv.doi is None
        assert arxiv.url == "https://w3id.org/oc/meta/br/06022292033"
        assert arxiv.year == 2018
        assert arxiv.publication_date is None

    async def test_out_yields_cited_works_once_each(self, provider, server):
        papers = await citations(provider, "out")

        assert server.paths[0] == f"/index/v2/references/doi:{JD}"
        assert omids(papers) == CITED

    async def test_work_without_date_has_year_zero(self, provider):
        papers = await citations(provider, "out")

        assert papers[-1].title.startswith("Identifying Key Concepts In An Ontology")
        assert papers[-1].year == 0

    async def test_both_yields_citing_then_cited(self, provider):
        assert omids(await citations(provider, "both")) == CITING + CITED

    async def test_both_shares_max_results_across_directions(self, provider):
        assert omids(await citations(provider, "both", len(CITING) + 1)) == CITING + CITED[:1]

    async def test_both_skips_references_once_citations_fill_max_results(self, provider, server):
        assert omids(await citations(provider, "both", len(CITING))) == CITING
        assert not any("/references/" in path for path in server.paths)

    async def test_meta_is_asked_in_batches_for_only_the_works_still_missing(
        self, provider, server
    ):
        provider.BATCH_SIZE = 2

        papers = await citations(provider, "in", max_results=5)

        assert omids(papers) == CITING
        assert server.meta_batches == [
            ["omid:br/06012708740", "omid:br/06013267230"],
            ["omid:br/06022292033", "omid:br/0610442128"],
            ["omid:br/061804381075"],
            ["omid:br/061901511243"],
        ]

    async def test_resolves_no_more_works_than_max_results(self, provider, server):
        papers = await citations(provider, "in", max_results=1)

        assert omids(papers) == CITING[:1]
        assert server.meta_batches == [["omid:br/06012708740"]]


class TestAccessToken:
    async def test_token_from_env_is_sent_as_authorization_header(self, server, monkeypatch):
        monkeypatch.setenv("OPENCITATIONS_ACCESS_TOKEN", "token-123")

        await get(make_provider(server), JD)

        assert server.requests[0].headers["authorization"] == "token-123"

    async def test_no_token_sends_no_authorization_header(self, provider, server):
        await get(provider, JD)

        assert "authorization" not in server.requests[0].headers
