"""Tests for the dblp provider.

Fixtures are trimmed copies of responses from https://api.dblp.org/v1.
"""

import asyncio
import time
from collections.abc import Callable, Mapping
from datetime import date

import httpx
import pytest

from scimesh.models import Author, Paper
from scimesh.providers.dblp import Dblp, _Info, _parse_hit
from scimesh.query.combinators import (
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

ATTENTION_PAGE = {
    "result": {
        "hits": {
            "@total": "121",
            "@sent": "3",
            "@first": "0",
            "hit": [
                {
                    "info": {
                        "key": "conf/dac/ZhangYY21",
                        "title": "Attentional Transfer is All You Need: Technology-aware Layout "
                        "Pattern Generation.",
                        "authors": {
                            "author": [
                                {"text": "Xiaopeng Zhang 0009"},
                                {"text": "Haoyu Yang"},
                                {"text": "Evangeline F. Y. Young"},
                            ]
                        },
                        "venue": "DAC",
                        "year": "2021",
                        "type": "Conference and Workshop Papers",
                        "access": "closed",
                        "doi": "10.1109/DAC18074.2021.9586227",
                        "ee": "https://doi.org/10.1109/DAC18074.2021.9586227",
                    }
                },
                {
                    "info": {
                        "key": "journals/corr/abs-2407-15516",
                        "title": "Attention Is All You Need But You Don&apos;t Need All Of It For "
                        "Inference of Large Language Models.",
                        "authors": {
                            "author": [
                                {"text": "Georgy Tyukin"},
                                {"text": "Gbètondji J.-S. Dovonon"},
                                {"text": "Jean Kaddour"},
                                {"text": "Pasquale Minervini"},
                            ]
                        },
                        "venue": "CoRR",
                        "year": "2024",
                        "type": "Informal and Other Publications",
                        "access": "open",
                        "doi": "10.48550/ARXIV.2407.15516",
                        "ee": "https://doi.org/10.48550/arXiv.2407.15516",
                    }
                },
                {
                    "info": {
                        "key": "journals/access/HouichimeA25",
                        "title": "Context Is All You Need: A Hybrid Attention-Based Method for "
                        "Detecting Code Design Patterns.",
                        "authors": {
                            "author": [{"text": "Tarik Houichime"}, {"text": "Younès El Amrani"}]
                        },
                        "venue": "IEEE Access",
                        "year": "2025",
                        "type": "Journal Articles",
                        "access": "open",
                        "doi": "10.1109/ACCESS.2025.3525849",
                        "ee": "https://doi.org/10.1109/ACCESS.2025.3525849",
                    }
                },
            ],
        }
    }
}

VASWANI_AUTHORS = {
    "author": [
        {"text": "Ashish Vaswani"},
        {"text": "Noam Shazeer"},
        {"text": "Niki Parmar"},
        {"text": "Jakob Uszkoreit"},
        {"text": "Llion Jones"},
        {"text": "Aidan N. Gomez"},
        {"text": "Lukasz Kaiser"},
        {"text": "Illia Polosukhin"},
    ]
}

VASWANI_PAGE = {
    "result": {
        "hits": {
            "@total": "2",
            "@sent": "2",
            "@first": "0",
            "hit": [
                {
                    "info": {
                        "key": "conf/nips/VaswaniSPUJGKP17",
                        "title": "Attention is All you Need.",
                        "authors": VASWANI_AUTHORS,
                        "venue": "NIPS",
                        "year": "2017",
                        "type": "Conference and Workshop Papers",
                        "access": "open",
                        "ee": "https://proceedings.neurips.cc/paper/2017/hash/3f5ee243547dee91fbd053c1c4a845aa-Abstract.html",
                    }
                },
                {
                    "info": {
                        "key": "journals/corr/VaswaniSPUJGKP17",
                        "title": "Attention Is All You Need.",
                        "authors": VASWANI_AUTHORS,
                        "venue": "CoRR",
                        "year": "2017",
                        "type": "Informal and Other Publications",
                        "access": "open",
                        "doi": "10.48550/ARXIV.1706.03762",
                        "ee": "https://doi.org/10.48550/arXiv.1706.03762",
                    }
                },
            ],
        }
    }
}

CODD_PAGE = {
    "result": {
        "hits": {
            "@total": "3",
            "@sent": "3",
            "@first": "0",
            "hit": [
                {
                    "info": {
                        "key": "books/sp/02/Codd02",
                        "title": "A Relational Model of Data for Large Shared Data Banks "
                        "(Reprint).",
                        "authors": {"author": {"text": "E. F. Codd"}},
                        "venue": "Software Pioneers",
                        "year": "2002",
                        "type": "Parts in Books or Collections",
                        "access": "closed",
                        "doi": "10.1007/978-3-642-59412-0_16",
                        "ee": "https://doi.org/10.1007/978-3-642-59412-0_16",
                    }
                },
                {
                    "info": {
                        "key": "journals/cacm/Codd83",
                        "title": "A Relational Model of Data for Large Shared Data Banks "
                        "(Reprint).",
                        "authors": {"author": {"text": "E. F. Codd"}},
                        "venue": "Commun. ACM",
                        "year": "1983",
                        "type": "Journal Articles",
                        "access": "closed",
                        "doi": "10.1145/357980.358007",
                        "ee": "https://doi.org/10.1145/357980.358007",
                    }
                },
                {
                    "info": {
                        "key": "journals/cacm/Codd70",
                        "title": "A Relational Model of Data for Large Shared Data Banks.",
                        "authors": {"author": {"text": "E. F. Codd"}},
                        "venue": "Commun. ACM",
                        "year": "1970",
                        "type": "Journal Articles",
                        "access": "closed",
                        "doi": "10.1145/362384.362685",
                        "ee": "https://doi.org/10.1145/362384.362685",
                    }
                },
            ],
        }
    }
}

ACSW_INFO: _Info = {
    "key": "conf/acsw/2005",
    "title": "ACSW Frontiers 2005, 2005 ACSW Workshops - the Australasian Workshop on Grid "
    "Computing and e-Research (AusGrid 2005) and the Third Australasian Information Security "
    "Workshop (AISW 2005), Newcastle, NSW, Australia, January/February 2005",
    "authors": {"author": [{"text": "Rajkumar Buyya"}, {"text": "Paul D. Coddington"}]},
    "venue": ["ACSW", "CRPIT"],
    "year": "2005",
    "type": "Editorship",
    "access": "unavailable",
}

SINGLE_HIT_PAGE = {
    "result": {
        "hits": {
            "@total": "1",
            "@sent": "1",
            "@first": "0",
            "hit": [
                {
                    "info": {
                        "key": "conf/nips/VaswaniSPUJGKP17",
                        "title": "Attention is All you Need.",
                        "year": "2017",
                    }
                }
            ],
        }
    }
}

NO_HITS_PAGE = {"result": {"hits": {"@total": "0", "@sent": "0", "@first": "0"}}}


def hits(*records: tuple[str, str]) -> list[dict[str, dict[str, str]]]:
    return [{"info": {"key": key, "title": title}} for key, title in records]


VASWANI_ATTENTION_PAGES = {
    0: {
        "result": {
            "hits": {
                "@total": "13",
                "@sent": "5",
                "@first": "0",
                "hit": hits(
                    (
                        "journals/tacl/RoySVG21",
                        "Efficient Content-Based Sparse Attention with Routing Transformers.",
                    ),
                    (
                        "conf/cvpr/VaswaniRSPHS21",
                        "Scaling Local Self-Attention for Parameter Efficient Visual Backbones.",
                    ),
                    (
                        "journals/corr/abs-2103-12731",
                        "Scaling Local Self-Attention for Parameter Efficient Visual Backbones.",
                    ),
                    (
                        "journals/corr/abs-2003-05997",
                        "Efficient Content-Based Sparse Attention with Routing Transformers.",
                    ),
                    ("conf/iccv/BelloZLVS19", "Attention Augmented Convolutional Networks."),
                ),
            }
        }
    },
    5: {
        "result": {
            "hits": {
                "@total": "13",
                "@sent": "5",
                "@first": "5",
                "hit": hits(
                    ("conf/nips/ParmarRVBLS19", "Stand-Alone Self-Attention in Vision Models."),
                    ("journals/corr/abs-1904-09925", "Attention Augmented Convolutional Networks."),
                    (
                        "journals/corr/abs-1906-05909",
                        "Stand-Alone Self-Attention in Vision Models.",
                    ),
                    (
                        "conf/naacl/ShawUV18",
                        "Self-Attention with Relative Position Representations.",
                    ),
                    (
                        "journals/corr/abs-1803-02155",
                        "Self-Attention with Relative Position Representations.",
                    ),
                ),
            }
        }
    },
    10: {
        "result": {
            "hits": {
                "@total": "13",
                "@sent": "3",
                "@first": "10",
                "hit": hits(
                    (
                        "journals/corr/abs-1809-04281",
                        "An Improved Relative Self-Attention Mechanism for Transformer with "
                        "Application to Music Generation.",
                    ),
                    ("conf/nips/VaswaniSPUJGKP17", "Attention is All you Need."),
                    ("journals/corr/VaswaniSPUJGKP17", "Attention Is All You Need."),
                ),
            }
        }
    },
}

CODD02_XML = """<?xml version="1.0" encoding="US-ASCII"?>
<dblp>
<incollection key="books/sp/02/Codd02" mdate="2017-07-17">
<author>E. F. Codd</author>
<title>A Relational Model of Data for Large Shared Data Banks (Reprint).</title>
<pages>263-294</pages>
<year>2002</year>
<booktitle>Software Pioneers</booktitle>
<ee>https://doi.org/10.1007/978-3-642-59412-0_16</ee>
<crossref>books/sp/BD2002</crossref>
<url>db/books/collections/BD2002.html#Codd02</url>
</incollection>
</dblp>
"""

NIPS_XML = """<?xml version="1.0" encoding="US-ASCII"?>
<dblp>
<inproceedings key="conf/nips/VaswaniSPUJGKP17" mdate="2021-01-21">
<author>Ashish Vaswani</author>
<author>Noam Shazeer</author>
<title>Attention is All you Need.</title>
<pages>5998-6008</pages>
<year>2017</year>
<booktitle>NIPS</booktitle>
<ee type="oa">https://proceedings.neurips.cc/paper/2017/hash/3f5ee243547dee91fbd053c1c4a845aa-Abstract.html</ee>
<ee type="oa">http://papers.nips.cc/paper/7181-attention-is-all-you-need</ee>
<crossref>conf/nips/2017</crossref>
<url>db/conf/nips/nips2017.html#VaswaniSPUJGKP17</url>
</inproceedings></dblp>
"""

CORR_XML = """<?xml version="1.0" encoding="US-ASCII"?>
<dblp>
<article key="journals/corr/abs-1809-04281" publtype="informal" mdate="2026-10-01">
<author>Cheng-Zhi Anna Huang</author>
<author>Ashish Vaswani</author>
<title>An Improved Relative Self-Attention Mechanism for Transformer with Application to Music Generation.</title>
<year>2018</year>
<volume>abs/1809.04281</volume>
<journal>CoRR</journal>
<ee type="oa">https://doi.org/10.48550/arXiv.1809.04281</ee>
<url>db/journals/corr/corr1809.html#abs-1809-04281</url>
</article></dblp>
"""  # noqa: E501

NEURAL_NETWORKS_XML = """<?xml version="1.0" encoding="US-ASCII"?>
<dblp>
<article key="journals/nn/OladyshkinPKMNO23" mdate="2023-09-30">
<author orcid="0000-0003-4676-5685">Sergey Oladyshkin</author>
<author>Timothy Praditia</author>
<author orcid="0000-0003-0360-5307">Ilja Kr&#246;ker</author>
<title>The deep arbitrary polynomial chaos neural network or how Deep Artificial Neural Networks could benefit from data-driven homogeneous chaos theory.</title>
<pages>85-104</pages>
<year>2023</year>
<month>September</month>
<volume>166</volume>
<journal>Neural Networks</journal>
<ee>https://doi.org/10.1016/j.neunet.2023.06.036</ee>
<url>db/journals/nn/nn166.html#OladyshkinPKMNO23</url>
</article></dblp>
"""  # noqa: E501

NOT_FOUND_XML = """<?xml version="1.0" encoding="US-ASCII"?>
<dblp>
<!-- DOI 10.9999/does-not-exist not found in dblp -->
</dblp>
"""

type Respond = Callable[[httpx.Request], httpx.Response]


def not_found(request: httpx.Request) -> httpx.Response:
    return httpx.Response(404, text=NOT_FOUND_XML)


def serving(respond: Respond) -> tuple[Dblp, list[httpx.Request]]:
    """A provider answered by ``respond``, unpaced, with the requests it sent."""
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return respond(request)

    provider = Dblp()
    provider.RATE_LIMIT_DELAY = 0
    provider.transport_factory = lambda: httpx.MockTransport(handler)
    return provider, requests


def pages(by_offset: Mapping[int, object]) -> Respond:
    return lambda request: httpx.Response(200, json=by_offset[int(request.url.params["f"])])


def record_at(path: str, xml: str) -> Respond:
    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=xml) if request.url.path == path else not_found(request)

    return respond


async def search(provider: Dblp, query: Query | str) -> list[Paper]:
    q = parse(query) if isinstance(query, str) else query
    async with provider:
        return [paper async for paper in provider.search(q)]


async def get(provider: Dblp, paper_id: str) -> Paper | None:
    async with provider:
        return await provider.get(paper_id)


def keys(papers: list[Paper]) -> list[str]:
    return [paper.extras["dblp_key"] for paper in papers]


class TestTranslation:
    def translate(self, query: Query | str) -> str | None:
        return Dblp()._translate_query(parse(query) if isinstance(query, str) else query)

    def test_title_words(self):
        assert self.translate(title("Transformer")) == "transformer"

    def test_phrase_is_sent_as_its_words(self):
        assert self.translate('TITLE("attention is all you need")') == "attention is all you need"

    def test_fields_are_all_required(self):
        assert self.translate(title("deep learning") & author("LeCun")) == "deep learning lecun"

    def test_or_of_words(self):
        assert self.translate("TITLE(graph OR network)") == "graph|network"

    def test_or_distributes_over_the_words_of_each_side(self):
        translated = self.translate('TITLE("deep learning" OR "neural network")')

        assert translated == "deep|neural deep|network learning|neural learning|network"

    def test_same_words_in_several_fields_are_searched_once(self):
        assert self.translate("TITLE-ABS-KEY(federated learning)") == "federated learning"

    def test_implied_clauses_are_dropped(self):
        translated = self.translate('TITLE("language model" OR "large language model")')

        assert translated == "language model"

    def test_large_or_falls_back_to_one_clause_of_every_word(self):
        translated = self.translate('TITLE("a b" OR "c d" OR "e f" OR "g h" OR "i j")')

        assert translated is not None
        assert " " not in translated
        assert set(translated.split("|")) == set("abcdefghij")

    def test_dblp_operators_in_values_are_plain_words(self):
        assert self.translate(title("graph|net$ -survey")) == "graph net survey"

    def test_negation_is_not_sent(self):
        assert self.translate(title("transformer") & ~title("survey")) == "transformer"

    def test_year_range_becomes_year_facets(self):
        translated = self.translate(title("transformer") & year(2020, 2022))

        assert translated == "transformer year:2020:|year:2021:|year:2022:"

    def test_open_year_range_runs_to_next_year(self):
        next_year = date.today().year + 1
        facets = "|".join(f"year:{y}:" for y in range(2024, next_year + 1))

        assert self.translate(title("transformer") & year(start=2024)) == f"transformer {facets}"

    def test_year_range_without_start_is_only_filtered(self):
        assert self.translate(title("transformer") & year(end=2010)) == "transformer"

    def test_unsearchable_parts_are_dropped(self):
        query = title("transformer") & abstract("vision") & fulltext("x") & citations(10)

        assert self.translate(query) == "transformer"

    def test_plain_text_searches_the_title(self):
        assert self.translate("transformer") == "transformer"

    @pytest.mark.parametrize(
        "query",
        [
            abstract("attention"),
            fulltext("attention"),
            doi("10.1145/362384.362685"),
            citations(100),
            year(2020, 2021),
            ~title("survey"),
            abstract("attention") & year(2020, 2021),
        ],
    )
    def test_nothing_to_search(self, query: Query):
        assert self.translate(query) is None


class TestSearch:
    async def test_sends_the_query_with_paging_and_app(self):
        provider, requests = serving(pages({0: NO_HITS_PAGE}))

        await search(provider, 'TITLE("attention is all you need") AND PUBYEAR = 2017')

        [request] = requests
        assert request.url.path == "/v1/search/publ/api"
        assert dict(request.url.params) == {
            "q": "attention is all you need year:2017:",
            "format": "json",
            "h": "100",
            "f": "0",
            "c": "0",
            "app": Dblp.APP,
        }

    async def test_parses_hits(self):
        provider, _ = serving(pages({0: VASWANI_PAGE}))

        nips, corr = await search(provider, keyword("attention"))

        assert corr.title == "Attention Is All You Need"
        assert corr.year == 2017
        assert corr.source == "dblp"
        assert corr.journal == "CoRR"
        assert corr.doi == "10.48550/arXiv.1706.03762"
        assert corr.url == "https://doi.org/10.48550/arXiv.1706.03762"
        assert corr.open_access is True
        assert corr.abstract is None
        assert corr.citations_count is None
        assert [a.name for a in corr.authors][:2] == ["Ashish Vaswani", "Noam Shazeer"]
        assert corr.extras == {
            "dblp_key": "journals/corr/VaswaniSPUJGKP17",
            "dblp_type": "Informal and Other Publications",
        }
        assert nips.doi is None
        assert nips.url is not None
        assert nips.url.startswith("https://proceedings.neurips.cc/paper/2017/hash/")

    async def test_single_author_given_as_object(self):
        provider, _ = serving(pages({0: CODD_PAGE}))

        papers = await search(provider, keyword("relational"))

        assert [p.authors for p in papers] == [(Author("E. F. Codd"),)] * 3
        assert papers[2].doi == "10.1145/362384.362685"
        assert papers[2].open_access is False

    async def test_strips_homonym_numbers_entities_and_the_closing_period(self):
        provider, _ = serving(pages({0: ATTENTION_PAGE}))

        dac, corr, _ = await search(provider, keyword("attention"))

        assert dac.authors[0].name == "Xiaopeng Zhang"
        assert corr.title == (
            "Attention Is All You Need But You Don't Need All Of It For Inference of Large "
            "Language Models"
        )

    def test_first_venue_of_a_list(self):
        paper = _parse_hit(ACSW_INFO)

        assert paper is not None
        assert paper.journal == "ACSW"
        assert paper.url == "https://dblp.org/rec/conf/acsw/2005"


class TestClientSideFilters:
    async def found(self, query: Query | str) -> list[str]:
        provider, _ = serving(pages({0: ATTENTION_PAGE}))
        return keys(await search(provider, query))

    async def test_title_phrase(self):
        assert await self.found('TITLE("attention is all you need")') == [
            "journals/corr/abs-2407-15516"
        ]

    async def test_title_words_match_as_prefixes(self):
        assert len(await self.found("TITLE(attention need)")) == 3

    async def test_author(self):
        assert await self.found("TITLE(need) AND AUTHOR(Minervini)") == [
            "journals/corr/abs-2407-15516"
        ]

    async def test_author_ignores_diacritics(self):
        assert await self.found("AUTHOR(Gbetondji Dovonon) OR AUTHOR(Younes)") == [
            "journals/corr/abs-2407-15516",
            "journals/access/HouichimeA25",
        ]

    async def test_negation(self):
        assert await self.found("TITLE(need) AND NOT TITLE(context)") == [
            "conf/dac/ZhangYY21",
            "journals/corr/abs-2407-15516",
        ]

    async def test_year_range(self):
        assert await self.found("TITLE(need) AND PUBYEAR > 2023") == [
            "journals/corr/abs-2407-15516",
            "journals/access/HouichimeA25",
        ]

    async def test_negated_keyword_cannot_be_checked(self):
        assert len(await self.found("KEY(need) AND NOT KEY(context)")) == 3


class TestPaging:
    async def test_pages_until_a_short_page(self):
        provider, requests = serving(pages(VASWANI_ATTENTION_PAGES))
        provider.PAGE_SIZE = 5

        papers = await search(provider, keyword("attention"))

        assert len(papers) == 13
        assert [r.url.params["f"] for r in requests] == ["0", "5", "10"]

    async def test_stops_at_max_results(self):
        provider, requests = serving(pages(VASWANI_ATTENTION_PAGES))
        provider.PAGE_SIZE = 5
        provider.MAX_RESULTS = 10

        papers = await search(provider, keyword("attention"))

        assert len(papers) == 10
        assert len(requests) == 2

    async def test_stops_when_the_total_is_reached(self):
        provider, requests = serving(pages({0: SINGLE_HIT_PAGE}))
        provider.PAGE_SIZE = 1

        assert keys(await search(provider, keyword("attention"))) == ["conf/nips/VaswaniSPUJGKP17"]
        assert len(requests) == 1

    async def test_no_hits(self):
        provider, requests = serving(pages({0: NO_HITS_PAGE}))

        assert await search(provider, keyword("qqxzzyqv")) == []
        assert len(requests) == 1

    async def test_nothing_to_search_sends_nothing(self):
        provider, requests = serving(pages({}))

        assert await search(provider, abstract("attention")) == []
        assert requests == []


class TestGet:
    async def test_by_doi_follows_dblp_to_the_record(self):
        def respond(request: httpx.Request) -> httpx.Response:
            match request.url.path:
                case "/v1/doi/10.1007/978-3-642-59412-0_16":
                    location = f"{Dblp.BASE_URL}/rec/books/sp/02/Codd02.xml?app={Dblp.APP}"
                    return httpx.Response(302, headers={"location": location})
                case "/v1/rec/books/sp/02/Codd02.xml":
                    return httpx.Response(200, text=CODD02_XML)
                case _:
                    return not_found(request)

        provider, requests = serving(respond)

        paper = await get(provider, "https://doi.org/10.1007/978-3-642-59412-0_16")

        assert paper is not None
        assert paper.title == "A Relational Model of Data for Large Shared Data Banks (Reprint)"
        assert paper.authors == (Author("E. F. Codd"),)
        assert paper.year == 2002
        assert paper.source == "dblp"
        assert paper.doi == "10.1007/978-3-642-59412-0_16"
        assert paper.url == "https://doi.org/10.1007/978-3-642-59412-0_16"
        assert paper.journal == "Software Pioneers"
        assert paper.open_access is False
        assert paper.extras == {
            "dblp_key": "books/sp/02/Codd02",
            "dblp_type": "Parts in Books or Collections",
        }
        assert requests[0].url.params["app"] == Dblp.APP

    async def test_unknown_doi(self):
        provider, _ = serving(not_found)

        assert await get(provider, "10.9999/does-not-exist") is None

    async def test_by_dblp_key(self):
        provider, _ = serving(record_at("/v1/rec/conf/nips/VaswaniSPUJGKP17.xml", NIPS_XML))

        paper = await get(provider, "conf/nips/VaswaniSPUJGKP17")

        assert paper is not None
        assert paper.title == "Attention is All you Need"
        assert paper.journal == "NIPS"
        assert paper.doi is None
        assert paper.url is not None
        assert paper.url.startswith("https://proceedings.neurips.cc/paper/2017/hash/")
        assert paper.open_access is True
        assert paper.extras["dblp_type"] == "Conference and Workshop Papers"

    async def test_by_prefixed_dblp_key(self):
        path = "/v1/rec/journals/corr/abs-1809-04281.xml"
        provider, _ = serving(record_at(path, CORR_XML))

        paper = await get(provider, "dblp:journals/corr/abs-1809-04281")

        assert paper is not None
        assert paper.doi == "10.48550/arXiv.1809.04281"
        assert paper.extras["dblp_type"] == "Informal and Other Publications"

    async def test_decodes_entities_and_keeps_orcids(self):
        path = "/v1/rec/journals/nn/OladyshkinPKMNO23.xml"
        provider, _ = serving(record_at(path, NEURAL_NETWORKS_XML))

        paper = await get(provider, "journals/nn/OladyshkinPKMNO23")

        assert paper is not None
        assert paper.authors[2] == Author("Ilja Kröker", orcid="0000-0003-0360-5307")
        assert paper.doi == "10.1016/j.neunet.2023.06.036"
        assert paper.open_access is False

    @pytest.mark.parametrize(
        "paper_id", ["openalex:W2741809807", "1706.03762", "https://arxiv.org/abs/1706.03762"]
    )
    async def test_other_ids_send_nothing(self, paper_id: str):
        provider, requests = serving(not_found)

        assert await get(provider, paper_id) is None
        assert requests == []


async def test_requests_are_paced_across_concurrent_calls():
    provider, requests = serving(not_found)
    provider.RATE_LIMIT_DELAY = 0.05

    start = time.monotonic()
    async with provider:
        await asyncio.gather(*(provider.get(f"10.9999/{n}") for n in range(3)))

    assert len(requests) == 3
    assert time.monotonic() - start >= 0.09
