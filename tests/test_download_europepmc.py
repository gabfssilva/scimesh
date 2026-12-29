"""Tests for the Europe PMC downloader.

Bodies are trimmed copies of responses from the Europe PMC search API and the
PMC article datasets bucket (pmc-oa-opendata.s3.amazonaws.com).
"""

import json
from collections.abc import Mapping

import httpx
import pytest

from scimesh.download.europepmc import EuropePMCDownloader

SEARCH = "www.ebi.ac.uk/europepmc/webservices/rest/search"
BUCKET = "pmc-oa-opendata.s3.amazonaws.com"

PDF = b"%PDF-1.5\n"

OPEN_ACCESS_HIT = {
    "version": "6.9",
    "hitCount": 1,
    "resultList": {
        "result": [{"id": "22253597", "source": "MED", "pmid": "22253597", "pmcid": "PMC3257301"}]
    },
}
OPEN_ACCESS_MISS = {"version": "6.9", "hitCount": 0, "resultList": {"result": []}}
UNAVAILABLE = {
    "errCode": 503,
    "errMsg": "Search service is temporarily unavailable. Please retry later.",
}

VERSIONS = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
    "<Name>pmc-oa-opendata</Name><Prefix>PMC3257301.</Prefix><KeyCount>1</KeyCount>"
    "<MaxKeys>1000</MaxKeys><Delimiter>/</Delimiter><IsTruncated>false</IsTruncated>"
    "<CommonPrefixes><Prefix>PMC3257301.1/</Prefix></CommonPrefixes></ListBucketResult>"
)
METADATA = {
    "pmcid": "PMC3257301",
    "version": 1,
    "doi": "10.1371/journal.ppat.1002485",
    "is_pmc_openaccess": True,
    "is_manuscript": False,
    "license_code": "CC BY",
    "pdf_url": "s3://pmc-oa-opendata/PMC3257301.1/PMC3257301.1.pdf"
    "?md5=a4601076705a2494de8b6bbfd9a1660e",
}

TWO_VERSIONS_HIT = {
    "version": "6.9",
    "hitCount": 1,
    "resultList": {
        "result": [{"id": "39726173", "source": "MED", "pmid": "39726173", "pmcid": "PMC11769897"}]
    },
}
TWO_VERSIONS = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
    "<Name>pmc-oa-opendata</Name><Prefix>PMC11769897.</Prefix><KeyCount>2</KeyCount>"
    "<MaxKeys>1000</MaxKeys><Delimiter>/</Delimiter><IsTruncated>false</IsTruncated>"
    "<CommonPrefixes><Prefix>PMC11769897.1/</Prefix></CommonPrefixes>"
    "<CommonPrefixes><Prefix>PMC11769897.2/</Prefix></CommonPrefixes></ListBucketResult>"
)
PUBLISHED_METADATA = {
    "pmcid": "PMC11769897",
    "version": 1,
    "doi": "10.1017/S0033291724002022",
    "is_pmc_openaccess": True,
    "is_manuscript": False,
    "license_code": "CC BY",
    "pdf_url": "s3://pmc-oa-opendata/PMC11769897.1/PMC11769897.1.pdf"
    "?md5=00e92c4ee6e854e7e46f3c1ac9d14355",
}
MANUSCRIPT_METADATA = {
    "pmcid": "PMC11769897",
    "version": 2,
    "doi": "10.1017/S0033291724002022",
    "is_pmc_openaccess": True,
    "is_manuscript": True,
    "license_code": "CC BY",
    "pdf_url": "s3://pmc-oa-opendata/PMC11769897.2/PMC11769897.2.pdf"
    "?md5=ae117818f900f97c033278d895775352",
}


def body(value: Mapping[str, object] | str | bytes) -> bytes:
    match value:
        case bytes():
            return value
        case str():
            return value.encode()
        case _:
            return json.dumps(value).encode()


class Hosts:
    """Serves fixed bodies by host and path, and logs the URLs requested."""

    def __init__(self, routes: Mapping[str, tuple[int, Mapping[str, object] | str | bytes]]):
        self.routes = routes
        self.requests: list[httpx.URL] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request.url)
        status, content = self.routes.get(f"{request.url.host}{request.url.path}", (404, b""))
        return httpx.Response(status, content=body(content))


async def download(key: str, hosts: Hosts) -> bytes | None:
    downloader = EuropePMCDownloader()
    async with httpx.AsyncClient(transport=httpx.MockTransport(hosts)) as client:
        downloader._client = client
        return await downloader.download(key)


class TestEuropePMCDownloader:
    async def test_downloads_the_open_access_pdf(self):
        hosts = Hosts(
            {
                SEARCH: (200, OPEN_ACCESS_HIT),
                f"{BUCKET}/": (200, VERSIONS),
                f"{BUCKET}/PMC3257301.1/PMC3257301.1.json": (200, METADATA),
                f"{BUCKET}/PMC3257301.1/PMC3257301.1.pdf": (200, PDF),
            }
        )

        assert await download("10.1371/journal.ppat.1002485", hosts) == PDF
        lookup, listing = hosts.requests[0], hosts.requests[1]
        assert lookup.params["query"] == 'DOI:"10.1371/journal.ppat.1002485" AND OPEN_ACCESS:y'
        assert listing.params["prefix"] == "PMC3257301."

    async def test_prefers_the_published_version_over_the_manuscript(self):
        hosts = Hosts(
            {
                SEARCH: (200, TWO_VERSIONS_HIT),
                f"{BUCKET}/": (200, TWO_VERSIONS),
                f"{BUCKET}/PMC11769897.1/PMC11769897.1.json": (200, PUBLISHED_METADATA),
                f"{BUCKET}/PMC11769897.2/PMC11769897.2.json": (200, MANUSCRIPT_METADATA),
                f"{BUCKET}/PMC11769897.1/PMC11769897.1.pdf": (200, PDF),
                f"{BUCKET}/PMC11769897.2/PMC11769897.2.pdf": (200, PDF),
            }
        )

        assert await download("10.1017/s0033291724002022", hosts) == PDF
        assert hosts.requests[-1].path == "/PMC11769897.1/PMC11769897.1.pdf"

    async def test_none_when_the_article_is_not_in_the_open_access_subset(self):
        hosts = Hosts({SEARCH: (200, OPEN_ACCESS_MISS)})

        assert await download("10.1038/nature14539", hosts) is None
        assert [url.host for url in hosts.requests] == ["www.ebi.ac.uk"]

    async def test_ignores_keys_that_are_not_dois(self):
        hosts = Hosts({})

        assert await download("pmlr:v9/glorot10a", hosts) is None
        assert hosts.requests == []

    async def test_raises_when_the_lookup_is_unavailable(self):
        # A miss is cached for days; an outage must not be recorded as one.
        hosts = Hosts({SEARCH: (503, UNAVAILABLE)})

        with pytest.raises(httpx.HTTPStatusError):
            await download("10.1371/journal.ppat.1002485", hosts)
