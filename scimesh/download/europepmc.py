"""Downloader for PDFs of articles in the PMC open-access subset."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import TypedDict
from urllib.parse import urlencode, urlsplit

from scimesh.cache import key_to_doi
from scimesh.download.base import Downloader, pdf_body


class EuropePMCDownloader(Downloader):
    """Finds an article's PMCID on Europe PMC and downloads its open-access PDF.

    The PDF comes from PMC's article datasets on AWS: europepmc.org's PDF links
    sit behind a browser check, and NCBI retired its OA web service. Lookup and
    bucket errors are raised, so a transient failure is not cached as a miss.

    Hosts accessed:
        - www.ebi.ac.uk (DOI to PMCID lookup)
        - pmc-oa-opendata.s3.amazonaws.com (article versions, metadata and PDFs)
    """

    name = "europepmc"
    SEARCH_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
    BUCKET_URL = "https://pmc-oa-opendata.s3.amazonaws.com"

    async def download(self, key: str) -> bytes | None:
        """Download the open-access PDF of the paper with this DOI key.

        Args:
            key: Cache key of the paper; only DOIs are fetched.

        Returns:
            PDF bytes if the article is in the open-access subset with a PDF,
            None otherwise.
        """

        async def open_access_pmcid(doi: str) -> str | None:
            query = {
                "query": f'DOI:"{doi}" AND OPEN_ACCESS:y',
                "resultType": "idlist",
                "format": "json",
            }
            response = await self._get(f"{self.SEARCH_URL}?{urlencode(query)}")
            response.raise_for_status()
            data: _SearchResponse = response.json()
            records = data.get("resultList", {}).get("result", [])
            return next(filter(None, (record.get("pmcid") for record in records)), None)

        async def versions(pmcid: str) -> list[str]:
            # Prefixes are named PMCID.version; the trailing dot keeps PMC1 from listing PMC10.
            query = {"list-type": 2, "prefix": f"{pmcid}.", "delimiter": "/"}
            response = await self._get(f"{self.BUCKET_URL}/?{urlencode(query)}")
            response.raise_for_status()
            prefixes = ET.fromstring(response.text).iterfind(f"{_S3}CommonPrefixes/{_S3}Prefix")
            names = (prefix.text for prefix in prefixes)
            return [name.rstrip("/") for name in names if name]

        async def metadata(version: str) -> _Metadata:
            response = await self._get(f"{self.BUCKET_URL}/{version}/{version}.json")
            response.raise_for_status()
            return response.json()

        def published_first(meta: _Metadata) -> tuple[bool, int]:
            # Version numbers follow processing order, and the author manuscript is
            # often the highest, so the published article is preferred over it.
            return not meta.get("is_manuscript", False), meta.get("version", 0)

        doi = key_to_doi(key)
        if doi is None:
            return None

        pmcid = await open_access_pmcid(doi)
        if pmcid is None:
            return None

        candidates = [await metadata(version) for version in await versions(pmcid)]
        for meta in sorted(candidates, key=published_first, reverse=True):
            pdf = meta.get("pdf_url")
            # NLM's terms allow redistributing only licensed versions; a manuscript
            # outside the open-access subset is licensed for text mining only.
            if meta.get("is_pmc_openaccess") and pdf:
                return pdf_body(await self._get(f"{self.BUCKET_URL}{urlsplit(pdf).path}"))
        return None


_S3 = "{http://s3.amazonaws.com/doc/2006-03-01/}"


class _Record(TypedDict, total=False):
    pmcid: str


class _ResultList(TypedDict, total=False):
    result: list[_Record]


class _SearchResponse(TypedDict, total=False):
    resultList: _ResultList


class _Metadata(TypedDict, total=False):
    version: int
    is_pmc_openaccess: bool
    is_manuscript: bool
    pdf_url: str
