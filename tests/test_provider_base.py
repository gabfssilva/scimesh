# tests/test_provider_base.py
import asyncio
from collections.abc import AsyncIterator

import httpx
import pytest

from scimesh.models import Paper
from scimesh.providers.base import Provider
from scimesh.query.combinators import Query


def test_provider_is_abstract():
    with pytest.raises(TypeError):
        Provider()  # type: ignore[abstract]


class EchoProvider(Provider):
    """Answers every lookup with the id it was asked for, after yielding to the loop."""

    name = "echo"
    supports_get = True

    def __init__(self) -> None:
        super().__init__()
        self.opened = 0
        self.transport_factory = self._transport

    def _transport(self) -> httpx.MockTransport:
        self.opened += 1

        async def handler(request: httpx.Request) -> httpx.Response:
            await asyncio.sleep(0)
            return httpx.Response(200, text=request.url.path.lstrip("/"))

        return httpx.MockTransport(handler)

    def _load_from_env(self) -> str | None:
        return None

    async def search(self, query: Query) -> AsyncIterator[Paper]:
        return
        yield

    async def fetch(self, paper_id: str, requests: int = 1) -> str:
        text = ""
        for _ in range(requests):
            assert self._client is not None
            text = (await self._client.get(f"https://example.org/{paper_id}")).text
        return text


class TestConcurrentUse:
    async def test_overlapping_opens_share_one_client(self):
        provider = EchoProvider()

        async def lookup(number: int) -> str:
            async with provider:
                return await provider.fetch(f"p{number}", requests=number + 1)

        results = await asyncio.gather(*(lookup(number) for number in range(5)))

        assert results == [f"p{number}" for number in range(5)]
        assert provider.opened == 1
        assert provider._client is None

    async def test_reopens_after_the_last_close(self):
        provider = EchoProvider()

        async with provider:
            await provider.fetch("a")
        async with provider:
            assert await provider.fetch("b") == "b"

        assert provider.opened == 2
