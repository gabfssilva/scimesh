"""Base class for paper downloaders."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from collections.abc import Iterable
from contextlib import AsyncExitStack
from typing import TYPE_CHECKING, Self

import httpx

from scimesh.cache import is_pdf

if TYPE_CHECKING:
    from scimesh.download.host_concurrency import HostSemaphores

logger = logging.getLogger(__name__)


def pdf_body(response: httpx.Response) -> bytes | None:
    """The body of a response when it is a PDF, else None.

    Hosts answer 200 with an HTML page for download interstitials, logins,
    captchas and rate limits; saving one would cache it as the paper.
    """
    if response.status_code == 200 and is_pdf(response.content):
        return response.content
    return None


class Downloader(ABC):
    """Base class for paper downloaders.

    Downloaders can use HostSemaphores for per-host concurrency control,
    allowing fine-grained limits on concurrent requests to each service.

    Example:
        >>> semaphores = HostSemaphores({
        ...     "arxiv.org": 2,
        ...     "api.unpaywall.org": 3,
        ... })
        >>> open_access = OpenAccessDownloader(host_semaphores=semaphores)
        >>> scihub = SciHubDownloader(host_semaphores=semaphores)
        >>>
    """

    name: str

    def __init__(self, host_semaphores: HostSemaphores | None = None) -> None:
        """Initialize the downloader.

        Args:
            host_semaphores: Shared per-host semaphores for concurrency control.
                If None, no concurrency limits are applied. Default: None.
        """
        self._client: httpx.AsyncClient | None = None
        self._host_semaphores = host_semaphores

    @abstractmethod
    async def download(self, key: str) -> bytes | None:
        """Download the PDF of the paper with this cache key.

        Args:
            key: Normalized cache key, a DOI or a key like ``pmlr:v9/glorot10a``.

        Returns:
            PDF bytes if found, None otherwise, including for keys this
            downloader cannot fetch.
        """
        ...

    async def _get(self, url: str, follow_redirects: bool = False) -> httpx.Response:
        """GET a URL, holding the host's semaphore when limits are configured."""
        if self._client is None:
            raise RuntimeError("Downloader must be used as async context manager")

        if self._host_semaphores:
            async with self._host_semaphores.acquire(url):
                return await self._client.get(url, follow_redirects=follow_redirects)
        return await self._client.get(url, follow_redirects=follow_redirects)

    async def __aenter__(self) -> Self:
        self._client = httpx.AsyncClient(
            timeout=30.0,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
            },
        )
        return self

    async def __aexit__(self, *_: object) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None


async def start_downloaders(
    stack: AsyncExitStack, downloaders: Iterable[Downloader]
) -> list[Downloader]:
    """Open downloaders on the stack, skipping those that fail to start.

    Args:
        stack: Exit stack that owns the opened downloaders.
        downloaders: Downloaders to open, in order.

    Returns:
        The downloaders that started, in the original order.
    """
    started: list[Downloader] = []
    for downloader in downloaders:
        try:
            started.append(await stack.enter_async_context(downloader))
        except Exception as e:
            logger.warning("Skipping downloader %s: failed to start: %s", downloader.name, e)
    return started
