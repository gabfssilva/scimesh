"""Tests for the Crossref provider."""

import asyncio
import time
from collections.abc import Iterable, Mapping
from dataclasses import asdict
from datetime import date
from itertools import pairwise
from typing import Literal, Self

import httpx
import pytest

import scimesh.providers.crossref as crossref_module
from scimesh.models import Author, Paper
from scimesh.providers.crossref import Crossref, _params, _satisfies
from scimesh.query.combinators import title
from scimesh.query.parser import parse

# Trimmed copies of api.crossref.org responses captured on 2026-12-19: the
# "message" of /works/{doi} lookups and of /works list requests.

NATURE = {
    "DOI": "10.1038/nature14539",
    "URL": "https://doi.org/10.1038/nature14539",
    "title": ["Deep learning"],
    "subtitle": [],
    "author": [
        {"given": "Yann", "family": "LeCun", "sequence": "first", "affiliation": []},
        {"given": "Yoshua", "family": "Bengio", "sequence": "additional", "affiliation": []},
        {"given": "Geoffrey", "family": "Hinton", "sequence": "additional", "affiliation": []},
    ],
    "published": {"date-parts": [[2015, 5, 27]]},
    "issued": {"date-parts": [[2015, 5, 27]]},
    "container-title": ["Nature"],
    "link": [
        {
            "URL": "http://www.nature.com/articles/nature14539.pdf",
            "content-type": "application/pdf",
            "content-version": "vor",
            "intended-application": "text-mining",
        },
    ],
    "license": [
        {
            "start": {"date-parts": [[2015, 5, 27]]},
            "content-version": "tdm",
            "delay-in-days": 0,
            "URL": "https://www.springer.com/tdm",
        },
        {
            "start": {"date-parts": [[2015, 5, 27]]},
            "content-version": "vor",
            "delay-in-days": 0,
            "URL": "https://www.springer.com/tdm",
        },
    ],
    "is-referenced-by-count": 80624,
    "references-count": 103,
    "type": "journal-article",
    "subject": [],
}

QGNN = {
    "DOI": "10.1088/2632-2153/adffe2",
    "URL": "https://doi.org/10.1088/2632-2153/adffe2",
    "title": ["Guided graph compression for quantum graph neural networks"],
    "subtitle": [],
    "author": [
        {
            "ORCID": "https://orcid.org/0009-0008-7480-1958",
            "given": "Mikel",
            "family": "Casals",
            "sequence": "first",
            "affiliation": [],
        },
        {
            "ORCID": "https://orcid.org/0000-0001-7663-7153",
            "given": "Eduard",
            "family": "Alarcón",
            "sequence": "additional",
            "affiliation": [],
        },
    ],
    "abstract": (
        "<jats:title>Abstract</jats:title>\n                  <jats:p>Graph neural networks "
        "(GNNs) are effective for processing graph-structured data but face challenges with "
        "large graphs due to high memory requirements and inefficient sparse matrix operations "
        "on GPUs. Quantum computing offers a promising avenue to address these issues and "
        "inspires new algorithmic approaches.</jats:p>"
    ),
    "published": {"date-parts": [[2025, 9, 12]]},
    "issued": {"date-parts": [[2025, 9, 12]]},
    "container-title": ["Machine Learning: Science and Technology"],
    "link": [
        {
            "URL": "https://iopscience.iop.org/article/10.1088/2632-2153/adffe2",
            "content-type": "text/html",
            "content-version": "am",
            "intended-application": "text-mining",
        },
        {
            "URL": "https://iopscience.iop.org/article/10.1088/2632-2153/adffe2/pdf",
            "content-type": "application/pdf",
            "content-version": "am",
            "intended-application": "text-mining",
        },
        {
            "URL": "https://iopscience.iop.org/article/10.1088/2632-2153/adffe2",
            "content-type": "text/html",
            "content-version": "vor",
            "intended-application": "text-mining",
        },
        {
            "URL": "https://iopscience.iop.org/article/10.1088/2632-2153/adffe2/pdf",
            "content-type": "application/pdf",
            "content-version": "vor",
            "intended-application": "text-mining",
        },
    ],
    "license": [
        {
            "start": {"date-parts": [[2025, 9, 12]]},
            "content-version": "vor",
            "delay-in-days": 0,
            "URL": "https://creativecommons.org/licenses/by/4.0/",
        },
        {
            "start": {"date-parts": [[2025, 9, 12]]},
            "content-version": "tdm",
            "delay-in-days": 0,
            "URL": "https://iopscience.iop.org/info/page/text-and-data-mining",
        },
    ],
    "is-referenced-by-count": 4,
    "references-count": 48,
    "type": "journal-article",
    "subject": [],
    "reference": [
        {
            "key": "mlstadffe2bib1",
            "article-title": "Graph neural networks for social recommendation",
            "author": "Fan",
            "year": "2019",
        },
        {
            "key": "mlstadffe2bib2",
            "DOI": "10.1093/bioinformatics/btad774",
            "article-title": (
                "Gennius: an ultrafast drug-target interaction inference method based on graph "
                "neural networks"
            ),
            "author": "Veleiro",
            "year": "2023",
        },
        {
            "key": "mlstadffe2bib8",
            "DOI": "10.1137/S0097539795293172",
            "article-title": (
                "Polynomial-time algorithms for prime factorization and discrete logarithms on "
                "a quantum computer"
            ),
            "author": "Shor",
            "year": "1997",
        },
        {"key": "mlstadffe2bib11", "author": "Schuld", "year": "2021"},
        {
            "key": "mlstadffe2bib45",
            "DOI": "10.5281/zenodo.3164691)",
            "article-title": "Pythia8 quark and gluon jets for energy flow",
            "author": "Komiske",
            "year": "2019",
        },
        {
            "key": "mlstadffe2bib5",
            "DOI": "10.1145/3477141",
            "article-title": (
                "Computing graph neural networks: a survey from algorithms to accelerators"
            ),
            "author": "Abadal",
            "year": "2021",
        },
    ],
}

REFERENCES = {
    "items": [
        {
            "DOI": "10.1137/s0097539795293172",
            "URL": "https://doi.org/10.1137/s0097539795293172",
            "title": [
                (
                    "Polynomial-Time Algorithms for Prime Factorization and Discrete Logarithms "
                    "on a Quantum Computer"
                ),
            ],
            "author": [{"given": "Peter W.", "family": "Shor", "sequence": "first"}],
            "published": {"date-parts": [[1997, 10]]},
            "issued": {"date-parts": [[1997, 10]]},
            "container-title": ["SIAM Journal on Computing"],
            "is-referenced-by-count": 6194,
            "references-count": 79,
            "type": "journal-article",
        },
        {
            "DOI": "10.1093/bioinformatics/btad774",
            "URL": "https://doi.org/10.1093/bioinformatics/btad774",
            "title": [
                (
                    "<scp>Ge</scp>\n                    N\n                    <scp>Nius</scp>\n"
                    "                    : an ultrafast drug–target interaction inference "
                    "method based on graph neural networks"
                ),
            ],
            "author": [
                {
                    "ORCID": "https://orcid.org/0000-0003-0655-7259",
                    "given": "Uxía",
                    "family": "Veleiro",
                    "sequence": "first",
                },
            ],
            "published": {"date-parts": [[2023, 12, 22]]},
            "issued": {"date-parts": [[2023, 12, 22]]},
            "container-title": ["Bioinformatics"],
            "is-referenced-by-count": 22,
            "references-count": 42,
            "type": "journal-article",
        },
        {
            "DOI": "10.1145/3477141",
            "URL": "https://doi.org/10.1145/3477141",
            "title": ["Computing Graph Neural Networks: A Survey from Algorithms to Accelerators"],
            "author": [{"given": "Sergi", "family": "Abadal", "sequence": "first"}],
            "published": {"date-parts": [[2021, 10, 8]]},
            "issued": {"date-parts": [[2021, 10, 8]]},
            "container-title": ["ACM Computing Surveys"],
            "is-referenced-by-count": 256,
            "references-count": 188,
            "type": "journal-article",
        },
    ],
}

PCOS = {
    "DOI": "10.1111/cen.14931",
    "URL": "https://doi.org/10.1111/cen.14931",
    "title": [
        (
            "A randomized controlled trial comparing myoinositol with metformin versus "
            "metformin monotherapy in polycystic ovary syndrome"
        ),
    ],
    "author": [
        {
            "given": "Roshan",
            "family": "Nazirudeen",
            "sequence": "first",
            "affiliation": [
                {
                    "name": (
                        "Department of Endocrinology Madurai Medical College &amp; Government "
                        "Rajaji Hospital  Madurai Tamil Nadu India"
                    ),
                },
            ],
        },
        {
            "ORCID": "https://orcid.org/0000-0001-5451-0848",
            "given": "Subbiah",
            "family": "Sridhar",
            "sequence": "additional",
            "affiliation": [
                {
                    "name": (
                        "Department of Endocrinology Madurai Medical College &amp; Government "
                        "Rajaji Hospital  Madurai Tamil Nadu India"
                    ),
                },
            ],
        },
    ],
    "abstract": (
        "<jats:title>Abstract</jats:title><jats:sec><jats:title>Objective</jats:title><jats:p>"
        "Insulin resistance and hyperinsulinemia plays an important role in pathogenesis of "
        "polycystic ovary syndrome (PCOS). Metformin, Myoinositol and <jats:sc>d</jats:sc>"
        "‐chiro‐inositol acts as insulin sensitizers and exerts a beneficial effects in "
        "PCOS.</jats:p></jats:sec><jats:sec><jats:title>Results</jats:title><jats:p>Menstrual "
        "cycle regularity improved in both groups with significantly greater improvement in the "
        "group receiving myoinositol‐based therapy (<jats:italic>p</jats:italic> &lt; "
        ".001).</jats:p></jats:sec>"
    ),
    "published": {"date-parts": [[2023, 6, 2]]},
    "issued": {"date-parts": [[2023, 6, 2]]},
    "container-title": ["Clinical Endocrinology"],
    "link": [
        {
            "URL": "https://onlinelibrary.wiley.com/doi/pdf/10.1111/cen.14931",
            "content-type": "unspecified",
            "content-version": "vor",
            "intended-application": "similarity-checking",
        },
    ],
    "license": [
        {
            "start": {"date-parts": [[2023, 6, 2]]},
            "content-version": "vor",
            "delay-in-days": 0,
            "URL": "http://onlinelibrary.wiley.com/termsAndConditions#vor",
        },
    ],
    "is-referenced-by-count": 20,
    "references-count": 26,
    "type": "journal-article",
}

PREPRINT = {
    "DOI": "10.1101/2023.06.06.23290989",
    "URL": "https://doi.org/10.1101/2023.06.06.23290989",
    "title": [
        "Metformin reduces SARS-CoV-2 in a Phase 3 Randomized Placebo Controlled Clinical Trial",
    ],
    "author": [
        {
            "ORCID": "https://orcid.org/0000-0001-5858-2080",
            "given": "Carolyn T",
            "family": "Bramante",
            "sequence": "first",
            "affiliation": [],
        },
        {"name": "the COVID-OUT study team", "sequence": "additional", "affiliation": []},
    ],
    "published": {"date-parts": [[2023, 6, 7]]},
    "issued": {"date-parts": [[2023, 6, 7]]},
    "link": [
        {
            "URL": "https://syndication.highwire.org/content/doi/10.1101/2023.06.06.23290989",
            "content-type": "unspecified",
            "content-version": "vor",
            "intended-application": "similarity-checking",
        },
    ],
    "is-referenced-by-count": 14,
    "references-count": 44,
    "type": "posted-content",
}

FEBS = {
    "DOI": "10.1016/0014-5793(93)80820-k",
    "URL": "https://doi.org/10.1016/0014-5793(93)80820-k",
    "title": [
        (
            "Demonstration of (Ca<sup>2+</sup>‐Mg<sup>2+</sup>‐ATPase activity of the neural "
            "cell adhesion molecule"
        ),
    ],
    "author": [
        {"given": "Karine", "family": "Dzhandzhugazyan", "sequence": "first", "affiliation": []},
        {"given": "Elisabeth", "family": "Bock", "sequence": "additional", "affiliation": []},
    ],
    "published": {"date-parts": [[1993, 12, 27]]},
    "issued": {"date-parts": [[1993, 12, 27]]},
    "container-title": ["FEBS Letters"],
    "is-referenced-by-count": 57,
    "references-count": 23,
    "type": "journal-article",
}

EMBARGOED = {
    "DOI": "10.17077/2154-4751.31116",
    "URL": "https://doi.org/10.17077/2154-4751.31116",
    "title": ["Title Pending 31116"],
    "subtitle": [],
    "published": {"date-parts": [[2033, 1, 11]]},
    "issued": {"date-parts": [[2033, 1, 11]]},
    "container-title": ["Proceedings in Obstetrics and Gynecology"],
    "license": [
        {
            "start": {"date-parts": [[2033, 1, 11]]},
            "content-version": "unspecified",
            "delay-in-days": 0,
            "URL": "http://creativecommons.org/licenses/by/4.0/",
        },
    ],
    "is-referenced-by-count": 0,
    "references-count": 0,
    "type": "journal-article",
    "subject": [],
}

# As deposited for the authors of 10.1364/oe.534316.
ROR_ONLY = {
    "id": [
        {"id": "https://ror.org/044ysd349", "id-type": "ROR", "asserted-by": "publisher"},
    ],
}

UNTITLED = {
    "DOI": "10.1136/rapm-2022-104110.supp2",
    "type": "component",
    "issued": {"date-parts": [[None]]},
    "URL": "https://doi.org/10.1136/rapm-2022-104110.supp2",
}

SEARCH_PAGE = {
    "total-results": 592923,
    "items": [
        {
            "DOI": "10.1016/b978-0-32-396126-4.00014-x",
            "URL": "https://doi.org/10.1016/b978-0-32-396126-4.00014-x",
            "title": ["Graph neural networks"],
            "author": [
                {"given": "Yinhai", "family": "Wang", "sequence": "first", "affiliation": []},
                {"given": "Zhiyong", "family": "Cui", "sequence": "additional", "affiliation": []},
            ],
            "published": {"date-parts": [[2023]]},
            "issued": {"date-parts": [[2023]]},
            "container-title": ["Machine Learning for Transportation Research and Applications"],
            "is-referenced-by-count": 3,
            "references-count": 22,
            "type": "book-chapter",
        },
        {
            "DOI": "10.1007/978-3-032-10738-1_17",
            "URL": "https://doi.org/10.1007/978-3-032-10738-1_17",
            "title": ["Graph Neural Networks"],
            "author": [
                {"given": "Benyamin", "family": "Ghojogh", "sequence": "first", "affiliation": []},
                {"given": "Ali", "family": "Ghodsi", "sequence": "additional", "affiliation": []},
            ],
            "published": {"date-parts": [[2026]]},
            "issued": {"date-parts": [[2026]]},
            "container-title": ["Elements of Deep Learning"],
            "is-referenced-by-count": 0,
            "references-count": 35,
            "type": "book-chapter",
        },
        {
            "DOI": "10.1017/9781108891530.010",
            "URL": "https://doi.org/10.1017/9781108891530.010",
            "title": ["Graph Neural Networks"],
            "published": {"date-parts": [[2022, 8, 18]]},
            "issued": {"date-parts": [[2022, 8, 18]]},
            "container-title": ["The Science of Deep Learning"],
            "is-referenced-by-count": 4,
            "references-count": 0,
            "type": "book-chapter",
        },
        {
            "DOI": "10.1145/3566097.3568345",
            "URL": "https://doi.org/10.1145/3566097.3568345",
            "title": ["Graph Neural Networks"],
            "subtitle": [
                (
                    "A Powerful and Versatile Tool for Advancing Design, Reliability, and "
                    "Security of ICs"
                ),
            ],
            "author": [
                {
                    "given": "Lilas",
                    "family": "Alrahis",
                    "sequence": "first",
                    "affiliation": [
                        {
                            "name": (
                                "New York University Abu Dhabi, Abu Dhabi, United Arab Emirates "
                                "(UAE)"
                            ),
                        },
                    ],
                },
                {
                    "given": "Johann",
                    "family": "Knechtel",
                    "sequence": "additional",
                    "affiliation": [
                        {
                            "name": (
                                "New York University Abu Dhabi, Abu Dhabi, United Arab Emirates "
                                "(UAE)"
                            ),
                        },
                    ],
                },
            ],
            "published": {"date-parts": [[2023, 1, 16]]},
            "issued": {"date-parts": [[2023, 1, 16]]},
            "container-title": [
                "Proceedings of the 28th Asia and South Pacific Design Automation Conference",
            ],
            "is-referenced-by-count": 26,
            "references-count": 98,
            "type": "proceedings-article",
        },
    ],
    "next-cursor": "MjUuMDI4MTUyLDE2NzUxOTA0NDkwMDAsMTAuMTE0NSUyRjM1NjYwOTcuMzU2ODM0NQ==",
}

DOI_PAGE_1 = {
    "total-results": 3,
    "items": [
        {
            "DOI": "10.1038/nature14539",
            "URL": "https://doi.org/10.1038/nature14539",
            "title": ["Deep learning"],
            "published": {"date-parts": [[2015, 5, 27]]},
            "issued": {"date-parts": [[2015, 5, 27]]},
            "type": "journal-article",
        },
        {
            "DOI": "10.1007/s10618-022-00890-9",
            "URL": "https://doi.org/10.1007/s10618-022-00890-9",
            "title": ["Hierarchical message-passing graph neural networks"],
            "published": {"date-parts": [[2022, 11, 17]]},
            "issued": {"date-parts": [[2022, 11, 17]]},
            "type": "journal-article",
        },
    ],
    "next-cursor": "MC4wLDE2Njg2OTc1MDMwMDAsMTAuMTAwNyUyRnMxMDYxOC0wMjItMDA4OTAtOQ==",
}

DOI_PAGE_2 = {
    "total-results": 3,
    "items": [
        {
            "DOI": "10.1088/2632-2153/adffe2",
            "URL": "https://doi.org/10.1088/2632-2153/adffe2",
            "title": ["Guided graph compression for quantum graph neural networks"],
            "published": {"date-parts": [[2025, 9, 12]]},
            "issued": {"date-parts": [[2025, 9, 12]]},
            "type": "journal-article",
        },
    ],
    "next-cursor": "MC4wLDE3NTYzMzUzNzMwMDAsMTAuMTA4OCUyRjI2MzItMjE1MyUyRmFkZmZlMg==",
}

PEER_REVIEW_PAGE = {
    "total-results": 33893,
    "items": [
        {
            "DOI": "10.1002/eng2.12854/v1/review2",
            "type": "peer-review",
            "is-referenced-by-count": 0,
            "title": [
                (
                    'Review for "Preserving node similarity adversarial learning graph '
                    'representation with graph neural network"'
                ),
            ],
            "issued": {"date-parts": [[2023, 11, 7]]},
            "references-count": 0,
            "URL": "https://doi.org/10.1002/eng2.12854/v1/review2",
            "published": {"date-parts": [[2023, 11, 7]]},
        },
    ],
}


class Server:
    """Answers like api.crossref.org, from the captured responses."""

    def __init__(
        self,
        works: Iterable[Mapping[str, object]] = (),
        pages: Mapping[str, Mapping[str, object]] | None = None,
        references: Mapping[str, object] | None = None,
    ) -> None:
        self.works = {str(work["DOI"]): work for work in works}
        self.pages = pages or {}
        self.references = references or {"items": []}
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        doi = request.url.path.removeprefix("/works").removeprefix("/")
        if doi:
            work = self.works.get(doi)
            if work is None:
                return httpx.Response(404, text="Resource not found.")
            return httpx.Response(200, json={"status": "ok", "message": work})

        cursor = request.url.params.get("cursor")
        message = self.references if cursor is None else self.pages[cursor]
        return httpx.Response(200, json={"status": "ok", "message": message})

    @property
    def lists(self) -> list[httpx.QueryParams]:
        """Query parameters of the list requests, in order."""
        return [request.url.params for request in self.requests if request.url.path == "/works"]


def crossref(server: Server, mailto: str | None = None) -> Crossref:
    provider = Crossref(mailto)
    provider.RATE_LIMIT_DELAY = 0
    provider.transport_factory = lambda: httpx.MockTransport(server)
    return provider


async def get(work: Mapping[str, object]) -> Paper:
    async with crossref(Server([work])) as provider:
        paper = await provider.get(str(work["DOI"]))
    assert paper is not None
    return paper


async def search(
    server: Server,
    query: str,
    page_size: int = Crossref.PAGE_SIZE,
    max_results: int = Crossref.MAX_RESULTS,
) -> list[Paper]:
    provider = crossref(server)
    provider.PAGE_SIZE = page_size
    provider.MAX_RESULTS = max_results
    async with provider:
        return [paper async for paper in provider.search(parse(query))]


@pytest.fixture(autouse=True)
def no_mailto(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CROSSREF_MAILTO", raising=False)


class TestTranslation:
    @pytest.mark.parametrize(
        ("query", "params"),
        [
            ("TITLE(graph neural networks)", {"query.title": "graph neural networks"}),
            ('TITLE("graph neural networks")', {"query.title": "graph neural networks"}),
            ("AUTHOR(LeCun)", {"query.author": "LeCun"}),
            ("ABS(dropout)", {"query": "dropout"}),
            ("TITLE-ABS-KEY(transformer)", {"query": "transformer"}),
            ("TITLE(graph) AND TITLE(molecular)", {"query.title": "graph molecular"}),
            (
                "TITLE(transformer) AND AUTHOR(Vaswani)",
                {"query.title": "transformer", "query.author": "Vaswani"},
            ),
            ("TITLE(attention) OR AUTHOR(Bahdanau)", {"query": "attention Bahdanau"}),
            ("TITLE(graph) AND NOT TITLE(survey)", {"query.title": "graph"}),
            (
                "TITLE(graph) AND PUBYEAR > 2021",
                {"query.title": "graph", "filter": "from-pub-date:2022"},
            ),
            (
                "TITLE(graph) AND PUBYEAR > 2019 AND PUBYEAR < 2023",
                {"query.title": "graph", "filter": "from-pub-date:2020,until-pub-date:2022"},
            ),
            (
                "DOI(10.1038/nature14539) OR DOI(10.1145/3065386)",
                {"filter": "doi:10.1038/nature14539,doi:10.1145/3065386"},
            ),
            (
                "DOI(10.1038/NATURE14539) AND PUBYEAR = 2015",
                {"filter": "from-pub-date:2015,until-pub-date:2015,doi:10.1038/nature14539"},
            ),
        ],
    )
    def test_maps_groups_to_field_queries_and_filters(self, query: str, params: dict[str, str]):
        assert _params(parse(query)) == params

    @pytest.mark.parametrize(
        "query", ["PUBYEAR > 2020", "CITEDBY > 100", "PUBYEAR = 2020 AND CITEDBY > 10"]
    )
    def test_ranges_alone_are_not_searchable(self, query: str):
        assert _params(parse(query)) == {}

    def test_negation_alone_is_not_searchable(self):
        assert _params(~title("survey")) == {}


class TestMatching:
    @pytest.mark.parametrize(
        ("query", "expected"),
        [
            ("TITLE(metformin ovary)", True),
            ("TITLE(metformin insulin)", False),
            ("TITLE-ABS(metformin insulin)", True),
            ('TITLE("polycystic ovary syndrome")', True),
            ('TITLE("ovary polycystic")', False),
            ("TITLE(polycyst)", True),
            ("TITLE(cystic)", False),
            ("AUTHOR(sridhar)", True),
            ('AUTHOR("Subbiah Sridhar")', True),
            ("AUTHOR(Roshan Sridhar)", False),
            ("KEY(myoinositol)", True),
            ("ALL(hyperinsulinemia)", True),
            ("DOI(10.1111/CEN.14931)", True),
            ("TITLE(metformin) AND NOT TITLE(monotherapy)", False),
            ("TITLE(metformin) AND PUBYEAR = 2022", False),
            ("TITLE(metformin) AND CITEDBY > 10", True),
            ("TITLE(metformin) AND CITEDBY > 100", False),
        ],
    )
    async def test_checks_the_whole_query(self, query: str, expected: bool):
        assert _satisfies(await get(PCOS), parse(query)) is expected

    async def test_ignores_accents(self):
        assert _satisfies(await get(QGNN), parse("AUTHOR(alarcon)"))

    async def test_abstract_terms_need_a_deposited_abstract(self):
        assert not _satisfies(await get(PREPRINT), parse("ABS(metformin)"))


class TestParse:
    async def test_reads_the_work_metadata(self):
        paper = await get(NATURE)

        assert asdict(paper) == {
            "title": "Deep learning",
            "authors": (
                {"name": "Yann LeCun", "affiliation": None, "orcid": None},
                {"name": "Yoshua Bengio", "affiliation": None, "orcid": None},
                {"name": "Geoffrey Hinton", "affiliation": None, "orcid": None},
            ),
            "year": 2015,
            "source": "crossref",
            "abstract": None,
            "doi": "10.1038/nature14539",
            "url": "https://doi.org/10.1038/nature14539",
            "topics": (),
            "citations_count": 80624,
            "publication_date": date(2015, 5, 27),
            "journal": "Nature",
            "pdf_url": None,
            "open_access": False,
            "references_count": 103,
            "extras": {},
        }

    async def test_open_licence_exposes_the_pdf(self):
        paper = await get(QGNN)

        assert paper.open_access
        assert paper.pdf_url == "https://iopscience.iop.org/article/10.1088/2632-2153/adffe2/pdf"

    @pytest.mark.parametrize(
        ("on", "open_access"), [(date(2026, 12, 19), False), (date(2033, 1, 11), True)]
    )
    async def test_cc_licence_counts_once_it_starts(
        self, monkeypatch: pytest.MonkeyPatch, on: date, open_access: bool
    ):
        class Today(date):
            @classmethod
            def today(cls) -> Self:
                return cls(on.year, on.month, on.day)

        monkeypatch.setattr(crossref_module, "date", Today)

        assert (await get(EMBARGOED)).open_access is open_access

    async def test_jats_abstracts_become_plain_text(self):
        assert (await get(QGNN)).abstract == (
            "Graph neural networks (GNNs) are effective for processing graph-structured data "
            "but face challenges with large graphs due to high memory requirements and "
            "inefficient sparse matrix operations on GPUs. Quantum computing offers a promising "
            "avenue to address these issues and inspires new algorithmic approaches."
        )
        assert (await get(PCOS)).abstract == (
            "Objective\n"
            "Insulin resistance and hyperinsulinemia plays an important role in pathogenesis "
            "of polycystic ovary syndrome (PCOS). Metformin, Myoinositol and "
            "d\u2010chiro\u2010inositol acts as insulin sensitizers and exerts a beneficial "
            "effects in PCOS.\n"
            "Results\n"
            "Menstrual cycle regularity improved in both groups with significantly greater "
            "improvement in the group receiving myoinositol\u2010based therapy (p < .001)."
        )

    async def test_authors_keep_orcid_and_affiliation(self):
        assert (await get(QGNN)).authors == (
            Author("Mikel Casals", orcid="0009-0008-7480-1958"),
            Author("Eduard Alarcón", orcid="0000-0001-7663-7153"),
        )
        assert (await get(PCOS)).authors[0].affiliation == (
            "Department of Endocrinology Madurai Medical College & Government Rajaji Hospital "
            "Madurai Tamil Nadu India"
        )

    @pytest.mark.parametrize(
        ("affiliations", "expected"),
        [
            pytest.param([ROR_ONLY], None, id="only a ROR id"),
            pytest.param([ROR_ONLY, {"name": "Wuhan University"}], "Wuhan University", id="mixed"),
        ],
    )
    async def test_skips_affiliations_without_a_name(
        self, affiliations: list[dict[str, object]], expected: str | None
    ):
        author = {"given": "Jiaxin", "family": "Long", "affiliation": affiliations}

        paper = await get({**NATURE, "author": [author]})

        assert paper.authors == (Author(name="Jiaxin Long", affiliation=expected),)

    async def test_missing_fields_stay_empty(self):
        paper = await get(PREPRINT)

        assert [author.name for author in paper.authors] == [
            "Carolyn T Bramante",
            "the COVID-OUT study team",
        ]
        assert paper.abstract is None
        assert paper.journal is None
        assert not paper.open_access
        assert paper.pdf_url is None

    async def test_strips_markup_from_titles(self):
        assert (await get(FEBS)).title == (
            "Demonstration of (Ca2+\u2010Mg2+\u2010ATPase activity of the neural cell adhesion "
            "molecule"
        )

    async def test_work_without_title_is_not_a_paper(self):
        async with crossref(Server([UNTITLED])) as provider:
            assert await provider.get("10.1136/rapm-2022-104110.supp2") is None


THREE_DOIS = (
    "DOI(10.1038/nature14539) OR DOI(10.1007/s10618-022-00890-9) OR DOI(10.1088/2632-2153/adffe2)"
)
NEXT_CURSOR = "MC4wLDE2Njg2OTc1MDMwMDAsMTAuMTAwNyUyRnMxMDYxOC0wMjItMDA4OTAtOQ=="


class TestSearch:
    async def test_sends_field_queries_filters_and_cursor(self):
        server = Server(pages={"*": SEARCH_PAGE})

        await search(server, 'TITLE("graph neural networks") AND PUBYEAR > 2021')

        (params,) = server.lists
        assert params["query.title"] == "graph neural networks"
        assert params["filter"] == "from-pub-date:2022"
        assert params["sort"] == "relevance"
        assert params["cursor"] == "*"
        assert params["rows"] == str(Crossref.PAGE_SIZE)
        assert "abstract" in params["select"].split(",")

    async def test_reads_titles_and_partial_dates(self):
        papers = await search(Server(pages={"*": SEARCH_PAGE}), 'TITLE("graph neural networks")')

        assert [(paper.title, paper.year, paper.publication_date) for paper in papers] == [
            ("Graph neural networks", 2023, None),
            ("Graph Neural Networks", 2026, None),
            ("Graph Neural Networks", 2022, date(2022, 8, 18)),
            (
                "Graph Neural Networks: A Powerful and Versatile Tool for Advancing Design, "
                "Reliability, and Security of ICs",
                2023,
                date(2023, 1, 16),
            ),
        ]

    async def test_yields_only_works_matching_the_whole_query(self):
        server = Server(pages={"*": SEARCH_PAGE})

        papers = await search(server, 'TITLE("graph neural networks") AND TITLE(security)')

        assert [paper.doi for paper in papers] == ["10.1145/3566097.3568345"]

    async def test_leaves_out_peer_reviews(self):
        server = Server(pages={"*": PEER_REVIEW_PAGE})

        assert await search(server, "TITLE(graph neural network)") == []

    async def test_follows_the_cursor_until_a_short_page(self):
        server = Server(pages={"*": DOI_PAGE_1, NEXT_CURSOR: DOI_PAGE_2})

        papers = await search(server, THREE_DOIS, page_size=2)

        assert [paper.doi for paper in papers] == [
            "10.1038/nature14539",
            "10.1007/s10618-022-00890-9",
            "10.1088/2632-2153/adffe2",
        ]
        assert [params["cursor"] for params in server.lists] == ["*", NEXT_CURSOR]

    async def test_stops_at_max_results(self):
        server = Server(pages={"*": DOI_PAGE_1, NEXT_CURSOR: DOI_PAGE_2})

        papers = await search(server, THREE_DOIS, page_size=2, max_results=2)

        assert len(papers) == 2
        assert len(server.lists) == 1

    async def test_stops_when_crossref_returns_no_cursor(self):
        last = {key: value for key, value in DOI_PAGE_1.items() if key != "next-cursor"}
        server = Server(pages={"*": last})

        papers = await search(server, THREE_DOIS, page_size=2)

        assert len(papers) == 2
        assert len(server.lists) == 1

    async def test_nothing_searchable_sends_no_request(self):
        server = Server()

        assert await search(server, "PUBYEAR > 2020") == []
        assert server.requests == []

    async def test_spaces_list_requests_and_sends_one_at_a_time(self):
        server = Server(pages={"*": SEARCH_PAGE})
        starts: list[float] = []
        in_flight = peak = 0

        async def slow(request: httpx.Request) -> httpx.Response:
            nonlocal in_flight, peak
            starts.append(time.monotonic())
            in_flight += 1
            peak = max(peak, in_flight)
            await asyncio.sleep(0.01)
            in_flight -= 1
            return server(request)

        provider = crossref(server)
        provider.RATE_LIMIT_DELAY = 0.05
        provider.transport_factory = lambda: httpx.MockTransport(slow)
        query = parse("TITLE(graph neural networks)")

        async def run() -> list[Paper]:
            return [paper async for paper in provider.search(query)]

        async with provider:
            await asyncio.gather(run(), run(), run())

        assert peak == 1
        assert all(later - earlier >= 0.05 for earlier, later in pairwise(starts))


async def first_request(mailto: str | None = None) -> httpx.Request:
    server = Server([NATURE])
    async with crossref(server, mailto) as provider:
        await provider.get("10.1038/nature14539")
    return server.requests[0]


class TestPolitePool:
    async def test_sends_the_contact_in_the_user_agent(self):
        request = await first_request("me@example.org")

        assert request.headers["user-agent"].endswith(" (mailto:me@example.org)")
        assert "mailto" not in str(request.url)

    async def test_reads_the_contact_from_the_environment(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("CROSSREF_MAILTO", "env@example.org")

        request = await first_request()

        assert request.headers["user-agent"].endswith(" (mailto:env@example.org)")

    async def test_public_pool_without_a_contact(self):
        request = await first_request()

        assert "mailto" not in request.headers["user-agent"]


class TestGet:
    async def test_normalizes_the_doi(self):
        server = Server([NATURE])

        async with crossref(server) as provider:
            paper = await provider.get("https://doi.org/10.1038/NATURE14539")

        assert paper is not None
        assert paper.title == "Deep learning"
        assert server.requests[0].url.path == "/works/10.1038/nature14539"

    async def test_none_when_crossref_does_not_know_the_doi(self):
        async with crossref(Server()) as provider:
            assert await provider.get("10.48550/arxiv.1706.03762") is None

    async def test_none_without_a_request_for_ids_that_are_not_dois(self):
        server = Server()

        async with crossref(server) as provider:
            assert await provider.get("W2741809807") is None

        assert server.requests == []


QGNN_DOI = "10.1088/2632-2153/adffe2"
RESOLVED = ["10.1093/bioinformatics/btad774", "10.1137/s0097539795293172", "10.1145/3477141"]


def citing() -> Server:
    return Server([QGNN], references=REFERENCES)


async def cited_dois(
    server: Server,
    direction: Literal["in", "out", "both"],
    max_results: int = 100,
    batch_size: int = Crossref.DOI_BATCH_SIZE,
) -> list[str | None]:
    provider = crossref(server)
    provider.DOI_BATCH_SIZE = batch_size
    async with provider:
        return [paper.doi async for paper in provider.citations(QGNN_DOI, direction, max_results)]


class TestCitations:
    async def test_resolves_referenced_dois_in_reference_order(self):
        server = citing()

        assert await cited_dois(server, "out") == RESOLVED
        (params,) = server.lists
        assert params["filter"] == (
            "doi:10.1093/bioinformatics/btad774,doi:10.1137/s0097539795293172,"
            "doi:10.5281/zenodo.3164691),doi:10.1145/3477141"
        )
        assert params["rows"] == "4"

    async def test_both_directions_yield_the_references(self):
        assert await cited_dois(citing(), "both") == RESOLVED

    async def test_cited_by_is_not_available(self):
        server = citing()

        assert await cited_dois(server, "in") == []
        assert server.requests == []

    async def test_stops_at_max_results(self):
        server = citing()

        assert await cited_dois(server, "out", max_results=2, batch_size=2) == RESOLVED[:2]
        assert len(server.lists) == 1

    async def test_unknown_work_has_no_references(self):
        server = Server()

        assert await cited_dois(server, "out") == []
        assert len(server.requests) == 1
