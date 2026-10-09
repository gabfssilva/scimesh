"""Downloader for papers published on PMLR."""

from __future__ import annotations

import re

import httpx

from scimesh.download.base import Downloader
from scimesh.pmlr import BASE_URL, parse_key


class PmlrDownloader(Downloader):
    """Downloads PMLR papers by following the PDF link on the paper's page.

    The PDF URL cannot be derived from the key: older volumes serve PDFs from
    proceedings.mlr.press, newer ones from raw.githubusercontent.com.

    Hosts accessed:
        - proceedings.mlr.press (paper page, older PDFs)
        - raw.githubusercontent.com (newer PDFs)
    """

    name = "pmlr"

    async def download(self, key: str) -> bytes | None:
        """Download the PDF of a paper keyed ``pmlr:<volume>/<slug>``.

        Args:
            key: Cache key of the paper; only PMLR keys are fetched.

        Returns:
            PDF bytes if found, None otherwise.
        """
        if self._client is None:
            raise RuntimeError("Downloader must be used as async context manager")

        parsed = parse_key(key)
        if parsed is None:
            return None
        volume, slug = parsed

        try:
            page = await self._get(f"{BASE_URL}/{volume}/{slug}.html")
            if page.status_code != 200:
                return None

            # Matching the slug skips the supplementary PDFs some pages also link.
            link = re.search(rf'href="([^"]+/{re.escape(slug)}\.pdf)"', page.text)
            if link is None:
                return None

            pdf = await self._get(link.group(1), follow_redirects=True)
            if pdf.status_code == 200:
                return pdf.content
        except httpx.RequestError:
            return None

        return None
