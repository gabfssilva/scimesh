"""Open Access downloader using Unpaywall API."""

from __future__ import annotations

import json
import os
from typing import TYPE_CHECKING, Self

import httpx

from scimesh.cache import key_to_doi
from scimesh.download.base import Downloader

if TYPE_CHECKING:
    from scimesh.download.host_concurrency import HostSemaphores


class OpenAccessDownloader(Downloader):
    """Downloader that uses Unpaywall API to find open access PDFs.

    Hosts accessed:
        - api.unpaywall.org (metadata lookup)
        - arxiv.org (PDF download for arXiv DOIs)
        - Various OA repository hosts (PDF downloads)
    """

    name = "open_access"

    def __init__(self, host_semaphores: HostSemaphores | None = None):
        """Initialize the Open Access downloader.

        Args:
            host_semaphores: Shared per-host semaphores for concurrency control.
        """
        super().__init__(host_semaphores=host_semaphores)
        self.email = os.environ.get("UNPAYWALL_EMAIL")

    async def __aenter__(self) -> Self:
        # Raised on start rather than construction, so the other downloaders
        # still run when Unpaywall is not configured.
        if not self.email:
            raise ValueError(
                "UNPAYWALL_EMAIL environment variable is required for OpenAccessDownloader"
            )
        return await super().__aenter__()

    def _unpaywall_url(self, doi: str) -> str:
        """Construct Unpaywall API URL for a given DOI."""
        return f"https://api.unpaywall.org/v2/{doi}?email={self.email}"

    def _extract_arxiv_id(self, doi: str) -> str | None:
        """Extract arXiv ID from an arXiv DOI.

        Args:
            doi: The DOI to extract arXiv ID from.

        Returns:
            arXiv ID if the DOI is an arXiv DOI, None otherwise.
        """
        arxiv_prefix = "10.48550/arxiv."
        if doi.lower().startswith(arxiv_prefix):
            return doi[len(arxiv_prefix) :]
        return None

    def _arxiv_pdf_url(self, arxiv_id: str) -> str:
        """Construct arXiv PDF URL for a given arXiv ID."""
        return f"https://arxiv.org/pdf/{arxiv_id}.pdf"

    async def download(self, key: str) -> bytes | None:
        """Download PDF for the given DOI.

        Uses Unpaywall API to find open access PDF locations.
        Falls back to direct arXiv URL for arXiv DOIs.

        Args:
            key: Cache key of the paper; only DOIs are fetched.

        Returns:
            PDF bytes if found, None otherwise.
        """
        if self._client is None:
            raise RuntimeError("Downloader must be used as async context manager")

        doi = key_to_doi(key)
        if doi is None:
            return None

        try:
            unpaywall_url = self._unpaywall_url(doi)
            response = await self._get(unpaywall_url)

            if response.status_code == 200:
                try:
                    data = response.json()
                except json.JSONDecodeError:
                    return None

                oa_locations = data.get("oa_locations", [])

                for location in oa_locations:
                    pdf_url = location.get("url_for_pdf")
                    if pdf_url:
                        pdf_response = await self._get(pdf_url, follow_redirects=True)
                        if pdf_response.status_code == 200:
                            return pdf_response.content

            arxiv_id = self._extract_arxiv_id(doi)
            if arxiv_id:
                arxiv_url = self._arxiv_pdf_url(arxiv_id)
                pdf_response = await self._get(arxiv_url, follow_redirects=True)
                if pdf_response.status_code == 200:
                    return pdf_response.content

        except httpx.RequestError:
            return None

        return None
