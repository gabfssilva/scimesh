"""Tests for the Europe PMC provider.

Records are trimmed copies of responses from
https://www.ebi.ac.uk/europepmc/webservices/rest/search with ``resultType=core``.
"""

from collections.abc import Mapping
from datetime import date

import httpx
import pytest

from scimesh.models import Author, Paper
from scimesh.providers.europepmc import EuropePMC, translate
from scimesh.query.combinators import (
    Field,
    Query,
    abstract,
    author,
    citations,
    doi,
    fulltext,
    keyword,
    title,
    year,
)
from scimesh.query.parser import parse

JOURNAL_ARTICLE = {
    "id": "41827013",
    "source": "MED",
    "pmid": "41827013",
    "pmcid": "PMC13097953",
    "doi": "10.1186/s12936-026-05848-6",
    "title": "Timing of the fourth dose of RTS,S/AS01 malaria vaccine in perennial settings: "
    "a modelling study.",
    "authorList": {
        "author": [
            {
                "fullName": "Figueroa-Downing D",
                "lastName": "Figueroa-Downing",
                "firstName": "Daniella",
                "initials": "D",
                "authorAffiliationDetailsList": {
                    "authorAffiliation": [
                        {
                            "affiliation": "Swiss Tropical and Public Health Institute, "
                            "Allschwil, Switzerland."
                        },
                        {"affiliation": "University of Basel, Basel, Switzerland."},
                    ]
                },
            },
            {
                "fullName": "Kelly SL",
                "lastName": "Kelly",
                "firstName": "Sherrie L",
                "initials": "SL",
                "authorAffiliationDetailsList": {
                    "authorAffiliation": [
                        {
                            "affiliation": "Swiss Tropical and Public Health Institute, "
                            "Allschwil, Switzerland."
                        }
                    ]
                },
            },
        ]
    },
    "pubYear": "2026",
    "abstractText": "<h4>Background</h4>The recommendation of the RTS,S/AS01 malaria vaccine "
    "for use in children in moderate to high transmission areas by the WHO in 2021 provided "
    "another crucial tool in reducing malaria morbidity and mortality. As countries introduce "
    "the RTS,S/AS01 vaccine, there is an interest in exploring vaccination schedules that align "
    "with existing routine health touchpoints and to optimize vaccine coverage.<h4>Results</h4>"
    "For example, at a baseline Plasmodium falciparum prevalence in 2-10\xa0year olds "
    "(PfPR<sub>2-10</sub>) of 20%,",
    "journalInfo": {"journal": {"medlineAbbreviation": "Malar J", "title": "Malaria journal"}},
    "firstPublicationDate": "2026-03-13",
    "citedByCount": 0,
    "isOpenAccess": "Y",
    "fullTextUrlList": {
        "fullTextUrl": [
            {
                "availability": "Subscription required",
                "availabilityCode": "S",
                "documentStyle": "doi",
                "site": "DOI",
                "url": "https://doi.org/10.1186/s12936-026-05848-6",
            },
            {
                "availability": "Open access",
                "availabilityCode": "OA",
                "documentStyle": "html",
                "site": "Europe_PMC",
                "url": "https://europepmc.org/articles/PMC13097953",
            },
            {
                "availability": "Open access",
                "availabilityCode": "OA",
                "documentStyle": "pdf",
                "site": "Europe_PMC",
                "url": "https://europepmc.org/articles/PMC13097953?pdf=render",
            },
        ]
    },
    "keywordList": {
        "keyword": [
            "Malaria",
            "Malaria vaccine",
            "Mathematical Modelling",
            "Vaccine Impact",
            "Rts,s/as01",
        ]
    },
    "meshHeadingList": {
        "meshHeading": [
            {"descriptorName": "Humans"},
            {"descriptorName": "Malaria, Falciparum"},
            {"descriptorName": "Vaccines, Synthetic"},
        ]
    },
}

PREPRINT = {
    "id": "PPR1344237",
    "source": "PPR",
    "doi": "10.64898/2026.10.15.759406",
    "title": "Evolutionarily Conserved  <i>Plasmodium falciparum</i>  HSP70-3 Enhances the "
    "Immunogenicity of the Established Malaria Vaccine Antigen Circumsporozoite Protein through "
    "Cross-Presentation",
    "authorList": {
        "author": [
            {"fullName": "Garg P", "lastName": "Garg", "firstName": "Prachi", "initials": "P"},
            {
                "fullName": "Verma CK",
                "lastName": "Verma",
                "firstName": "Chandan Kumar",
                "initials": "CK",
            },
        ]
    },
    "pubYear": "2026",
    "abstractText": "<h4>SUMMARY</h4>  <h4>Background</h4>  Clinically approved  P. falciparum "
    "circumsporozoite protein (  Pf CSP)-based pre-erythrocytic stage malaria vaccines suffer "
    "from sub-optimal ",
    "pubTypeList": {"pubType": ["Preprint"]},
    "bookOrReportDetails": {"publisher": "bioRxiv", "yearOfPublication": 2026},
    "fullTextUrlList": {
        "fullTextUrl": [
            {
                "availability": "Free",
                "availabilityCode": "F",
                "documentStyle": "doi",
                "site": "DOI",
                "url": "https://doi.org/10.64898/2026.10.15.759406",
            }
        ]
    },
    "isOpenAccess": "N",
    "citedByCount": 0,
    "firstPublicationDate": "2026-10-16",
}

SPARSE_RECORD = {
    "id": "C7533",
    "source": "CTX",
    "title": "Prediction of Metabolic Pathways Involvement in Prokaryotic UniProtKB Data by "
    "Association Rule Mining",
    "authorList": {
        "author": [
            {"fullName": "Boudellioua I", "lastName": "Boudellioua", "initials": "I"},
            {"fullName": "Saidi R", "lastName": "Saidi", "initials": "R"},
            {
                "fullName": "Martin M",
                "lastName": "Martin",
                "initials": "M",
                "authorId": {"type": "ORCID", "value": "0000-0001-5454-2815"},
            },
        ]
    },
    "pubYear": "2015",
    "bookOrReportDetails": {"publisher": "arXiv", "yearOfPublication": 2015},
    "isOpenAccess": "N",
    "citedByCount": 0,
    "firstPublicationDate": "2015-09-01",
}

LOOKUP_RECORD = {
    "id": "22253597",
    "source": "MED",
    "pmid": "22253597",
    "pmcid": "PMC3257301",
    "doi": "10.1371/journal.ppat.1002485",
    "title": "The bZIP transcription factor Rca1p is a central regulator of a novel CO₂ "
    "sensing pathway in yeast.",
    "authorList": {
        "author": [
            {
                "fullName": "Kurzai O",
                "lastName": "Kurzai",
                "firstName": "Oliver",
                "initials": "O",
                "authorId": {"type": "ORCID", "value": "0000-0002-7277-2646"},
            }
        ]
    },
    "pubYear": "2012",
    "firstPublicationDate": "2012-01-12",
    "citedByCount": 47,
    "isOpenAccess": "Y",
}

ICECAP = {
    "id": "PPR1396041",
    "source": "PPR",
    "doi": "10.64898/2026.12.14.773928",
    "title": "ICECAP: A capture–based CRISPR diagnostic platform that decouples target "
    "recognition from nuclease activity",
    "pubYear": "2026",
}
CONVEXML = {
    "id": "40795361",
    "source": "MED",
    "doi": "10.1093/sysbio/syaf054",
    "title": "ConvexML: Fast and Accurate Branch Length Estimation under Irreversible Mutation "
    "Models, Illustrated through Applications to CRISPR/Cas9-Based Lineage Tracing.",
    "pubYear": "2026",
}
RCA1P = {
    "id": "22253597",
    "source": "MED",
    "doi": "10.1371/journal.ppat.1002485",
    "title": "The bZIP transcription factor Rca1p is a central regulator of a novel CO₂ sensing "
    "pathway in yeast.",
    "pubYear": "2012",
}

# Three hits at pageSize=2: the second page is partial and still carries a cursor.
PAGE_ONE = {
    "version": "6.9",
    "hitCount": 3,
    "nextCursorMark": "AoIIQFyrLSg1MzYwMjg0MQ==",
    "resultList": {"result": [ICECAP, CONVEXML]},
}
PAGE_TWO = {
    "version": "6.9",
    "hitCount": 3,
    "nextCursorMark": "AoIIPxqPZCgyOTQ5NzA3MQ==",
    "resultList": {"result": [RCA1P]},
}
# The same three hits at pageSize=3: a page holding every hit carries no cursor.
WHOLE_PAGE = {"version": "6.9", "hitCount": 3, "resultList": {"result": [ICECAP, CONVEXML, RCA1P]}}

CITING_PAGE = {
    "version": "6.9",
    "hitCount": 47,
    "nextCursorMark": "AoIIQIPGMig1NTU5NDY0NA==",
    "resultList": {
        "result": [
            {
                "id": "42646082",
                "source": "MED",
                "doi": "10.3390/jof12080555",
                "title": "Fungal Carbonic Anhydrases: A Systematic Review from Molecular "
                "Profiling to Pathogenic Regulation in &lt;i&gt;Magnaporthe oryzae&lt;/i&gt;.",
                "pubYear": "2026",
            },
            {
                "id": "42157423",
                "source": "MED",
                "doi": "10.4103/mgr.medgasres-d-26-00038",
                "title": "Sensing the host atmosphere: carbon dioxide regulates virulence and "
                "drug response in medically relevant fungi.",
                "pubYear": "2026",
            },
        ]
    },
}
CITED_PAGE = {
    "version": "6.9",
    "hitCount": 43,
    "nextCursorMark": "AoIIPw8kNygyODk3OTY1NQ==",
    "resultList": {
        "result": [
            {
                "id": "20857482",
                "source": "MED",
                "doi": "10.1002/jcp.22400",
                "title": "pH control mechanisms of tumor survival and growth.",
                "pubYear": "2011",
            },
            {
                "id": "21921921",
                "source": "MED",
                "doi": "10.1038/nrd3554",
                "title": "Interfering with pH regulation in tumours as a therapeutic strategy.",
                "pubYear": "2011",
            },
        ]
    },
}

NOT_FOUND = {"version": "6.9", "hitCount": 0, "resultList": {"result": []}}


def page(*records: Mapping[str, object]) -> dict[str, object]:
    """A search response holding these records and no cursor."""
    return {"version": "6.9", "hitCount": len(records), "resultList": {"result": list(records)}}


class Api:
    """Answers successive requests with fixed bodies and logs their query parameters."""

    def __init__(self, *responses: Mapping[str, object]) -> None:
        self.responses = responses
        self.requests: list[httpx.QueryParams] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request.url.params)
        return httpx.Response(200, json=self.responses[len(self.requests) - 1])


def europepmc(api: Api) -> EuropePMC:
    provider = EuropePMC()
    provider.transport_factory = lambda: httpx.MockTransport(api)
    return provider


CRISPR = title("crispr")


async def search(provider: EuropePMC, query: Query = CRISPR) -> list[Paper]:
    async with provider:
        return [paper async for paper in provider.search(query)]


async def parsed(record: Mapping[str, object]) -> Paper:
    [paper] = await search(europepmc(Api(page(record))))
    return paper


class TestTranslate:
    @pytest.mark.parametrize(
        ("query", "expected"),
        [
            (title("crispr"), "TITLE:(crispr)"),
            (abstract("gene drive"), "ABSTRACT:(gene drive)"),
            (author("Doudna"), "AUTH:(Doudna)"),
            (keyword("malaria"), "KW:(malaria)"),
            (doi("10.1371/journal.ppat.1002485"), 'DOI:"10.1371/journal.ppat.1002485"'),
            (fulltext("base editing"), "(base editing)"),
            (year(2020, 2024), "PUB_YEAR:[2020 TO 2024]"),
            (year(start=2020), "PUB_YEAR:[2020 TO *]"),
            (year(end=1950), "PUB_YEAR:[* TO 1950]"),
            (citations(100), "CITED:[100 TO *]"),
            (citations(0, 10), "CITED:[0 TO 10]"),
            (citations(max=5), "CITED:[* TO 5]"),
            (~title("survey"), "NOT TITLE:(survey)"),
            (title("a") | abstract("b"), "TITLE:(a) OR ABSTRACT:(b)"),
        ],
    )
    def test_translates_every_node_natively(self, query, expected):
        assert translate(query) == expected

    @pytest.mark.parametrize(
        ("query", "expected"),
        [
            ('TITLE("acute pancreatitis")', 'TITLE:"acute pancreatitis"'),
            ('AUTHOR("Vaswani A")', 'AUTH:"Vaswani A"'),
            ('ALL("single-cell RNA-seq")', '"single-cell RNA-seq"'),
            ("crispr cas9", "TITLE_ABS:(crispr cas9)"),
            ('TITLE-ABS("base editing")', 'TITLE_ABS:"base editing"'),
            ("TITLE-ABS-KEY(malaria)", "(TITLE_ABS:(malaria)) OR KW:(malaria)"),
            ("TITLE(cancer) AND NOT TITLE(breast)", "TITLE:(cancer) AND (NOT TITLE:(breast))"),
            (
                "(TITLE(fish) OR TITLE(bird)) AND PUBYEAR > 2020",
                "(TITLE:(fish) OR TITLE:(bird)) AND PUB_YEAR:[2021 TO *]",
            ),
            ("TITLE(malaria) AND CITEDBY >= 50", "TITLE:(malaria) AND CITED:[50 TO *]"),
        ],
    )
    def test_translates_parsed_queries(self, query, expected):
        assert translate(parse(query)) == expected

    def test_parenthesizes_a_negation_under_or(self):
        # Unparenthesized, Europe PMC reads "a OR NOT b" as "a AND NOT b".
        assert translate(title("a") | ~title("b")) == "TITLE:(a) OR (NOT TITLE:(b))"

    def test_rejects_unknown_fields(self):
        with pytest.raises(ValueError):
            translate(Field("venue", "Nature"))


class TestParse:
    async def test_journal_article(self):
        paper = await parsed(JOURNAL_ARTICLE)

        assert paper.title == (
            "Timing of the fourth dose of RTS,S/AS01 malaria vaccine in perennial settings: "
            "a modelling study"
        )
        assert paper.authors == (
            Author(
                "Daniella Figueroa-Downing",
                affiliation="Swiss Tropical and Public Health Institute, Allschwil, Switzerland.",
            ),
            Author(
                "Sherrie L Kelly",
                affiliation="Swiss Tropical and Public Health Institute, Allschwil, Switzerland.",
            ),
        )
        assert paper.abstract == (
            "Background The recommendation of the RTS,S/AS01 malaria vaccine for use in children "
            "in moderate to high transmission areas by the WHO in 2021 provided another crucial "
            "tool in reducing malaria morbidity and mortality. As countries introduce the "
            "RTS,S/AS01 vaccine, there is an interest in exploring vaccination schedules that "
            "align with existing routine health touchpoints and to optimize vaccine coverage. "
            "Results For example, at a baseline Plasmodium falciparum prevalence in 2-10 year "
            "olds (PfPR2-10) of 20%,"
        )
        assert paper.doi == "10.1186/s12936-026-05848-6"
        assert paper.year == 2026
        assert paper.publication_date == date(2026, 3, 13)
        assert paper.journal == "Malaria journal"
        assert paper.citations_count == 0
        assert paper.url == "https://europepmc.org/article/MED/41827013"
        assert paper.open_access is True
        assert paper.pdf_url == "https://europepmc.org/articles/PMC13097953?pdf=render"
        assert paper.topics == (
            "Malaria",
            "Malaria vaccine",
            "Mathematical Modelling",
            "Vaccine Impact",
            "Rts,s/as01",
            "Humans",
            "Malaria, Falciparum",
            "Vaccines, Synthetic",
        )
        assert paper.source == "europepmc"
        assert paper.extras == {"europepmc_id": "MED/41827013"}

    async def test_preprint_carries_its_server_and_doi(self):
        paper = await parsed(PREPRINT)

        assert paper.title == (
            "Evolutionarily Conserved Plasmodium falciparum HSP70-3 Enhances the Immunogenicity "
            "of the Established Malaria Vaccine Antigen Circumsporozoite Protein through "
            "Cross-Presentation"
        )
        assert paper.journal == "bioRxiv"
        assert paper.doi == "10.64898/2026.10.15.759406"
        assert paper.abstract == (
            "SUMMARY Background Clinically approved P. falciparum circumsporozoite protein "
            "( Pf CSP)-based pre-erythrocytic stage malaria vaccines suffer from sub-optimal"
        )
        assert paper.open_access is False
        assert paper.pdf_url is None
        assert paper.url == "https://europepmc.org/article/PPR/PPR1344237"
        assert paper.extras == {"europepmc_id": "PPR/PPR1344237"}

    async def test_sparse_record(self):
        paper = await parsed(SPARSE_RECORD)

        assert paper.authors == (
            Author("Boudellioua I"),
            Author("Saidi R"),
            Author("Martin M", orcid="0000-0001-5454-2815"),
        )
        assert paper.abstract is None
        assert paper.doi is None
        assert paper.journal == "arXiv"
        assert paper.topics == ()
        assert paper.pdf_url is None
        assert paper.year == 2015
        assert paper.publication_date == date(2015, 9, 1)


class TestSearch:
    async def test_sends_the_translated_query_for_full_records(self):
        api = Api(NOT_FOUND)

        await search(europepmc(api), title("crispr") & year(2020, 2024))

        assert api.requests[0]["query"] == "TITLE:(crispr) AND PUB_YEAR:[2020 TO 2024]"
        assert api.requests[0]["resultType"] == "core"
        assert api.requests[0]["cursorMark"] == "*"

    async def test_follows_the_cursor_until_a_partial_page(self):
        api = Api(PAGE_ONE, PAGE_TWO)
        provider = europepmc(api)
        provider.PAGE_SIZE = 2

        papers = await search(provider)

        assert [p.doi for p in papers] == [
            "10.64898/2026.12.14.773928",
            "10.1093/sysbio/syaf054",
            "10.1371/journal.ppat.1002485",
        ]
        assert [r["cursorMark"] for r in api.requests] == ["*", "AoIIQFyrLSg1MzYwMjg0MQ=="]
        assert api.requests[0]["pageSize"] == "2"

    async def test_stops_when_a_full_page_has_no_cursor(self):
        api = Api(WHOLE_PAGE)
        provider = europepmc(api)
        provider.PAGE_SIZE = 3

        papers = await search(provider)

        assert len(papers) == 3
        assert len(api.requests) == 1

    async def test_stops_at_max_results(self):
        api = Api(PAGE_ONE)
        provider = europepmc(api)
        provider.PAGE_SIZE = 2
        provider.MAX_RESULTS = 2

        papers = await search(provider)

        assert len(papers) == 2
        assert len(api.requests) == 1


class TestGet:
    @pytest.mark.parametrize(
        ("paper_id", "query"),
        [
            ("10.1371/journal.ppat.1002485", 'DOI:"10.1371/journal.ppat.1002485"'),
            ("https://doi.org/10.1371/journal.ppat.1002485", 'DOI:"10.1371/journal.ppat.1002485"'),
            ("PMC3257301", "PMCID:PMC3257301"),
            ("pmc3257301", "PMCID:PMC3257301"),
            ("22253597", "EXT_ID:22253597 AND SRC:MED"),
            ("MED/22253597", "EXT_ID:22253597 AND SRC:MED"),
        ],
    )
    async def test_finds_a_paper_by_each_kind_of_id(self, paper_id, query):
        api = Api(page(LOOKUP_RECORD))
        provider = europepmc(api)

        async with provider:
            paper = await provider.get(paper_id)

        assert paper is not None
        assert paper.authors == (Author("Oliver Kurzai", orcid="0000-0002-7277-2646"),)
        assert paper.extras == {"europepmc_id": "MED/22253597"}
        assert api.requests[0]["query"] == query
        assert api.requests[0]["pageSize"] == "1"

    async def test_none_when_not_found(self):
        provider = europepmc(Api(NOT_FOUND))

        async with provider:
            assert await provider.get("10.9999/does-not-exist") is None

    async def test_none_without_a_request_for_other_ids(self):
        api = Api()
        provider = europepmc(api)

        async with provider:
            assert await provider.get("1706.03762") is None
        assert api.requests == []


class TestCitations:
    async def collect(self, api: Api, direction, max_results: int) -> list[Paper]:
        provider = europepmc(api)
        async with provider:
            return [
                paper
                async for paper in provider.citations(
                    "10.1371/journal.ppat.1002485", direction=direction, max_results=max_results
                )
            ]

    async def test_in_yields_citing_papers(self):
        api = Api(page(LOOKUP_RECORD), CITING_PAGE)

        papers = await self.collect(api, "in", max_results=2)

        assert [p.doi for p in papers] == [
            "10.3390/jof12080555",
            "10.4103/mgr.medgasres-d-26-00038",
        ]
        assert papers[0].title == (
            "Fungal Carbonic Anhydrases: A Systematic Review from Molecular Profiling to "
            "Pathogenic Regulation in Magnaporthe oryzae"
        )
        assert api.requests[1]["query"] == "CITES:22253597_MED"

    async def test_out_yields_referenced_papers(self):
        api = Api(page(LOOKUP_RECORD), CITED_PAGE)

        papers = await self.collect(api, "out", max_results=2)

        assert [p.doi for p in papers] == ["10.1002/jcp.22400", "10.1038/nrd3554"]
        assert api.requests[1]["query"] == "REFFED_BY:22253597_MED"

    async def test_both_share_max_results(self):
        api = Api(page(LOOKUP_RECORD), CITING_PAGE, CITED_PAGE)

        papers = await self.collect(api, "both", max_results=3)

        assert [p.doi for p in papers] == [
            "10.3390/jof12080555",
            "10.4103/mgr.medgasres-d-26-00038",
            "10.1002/jcp.22400",
        ]
        assert [r["query"] for r in api.requests[1:]] == [
            "CITES:22253597_MED",
            "REFFED_BY:22253597_MED",
        ]
        assert [r["pageSize"] for r in api.requests[1:]] == ["3", "1"]

    async def test_nothing_for_an_unknown_paper(self):
        api = Api(NOT_FOUND)

        assert await self.collect(api, "both", max_results=10) == []
        assert len(api.requests) == 1
