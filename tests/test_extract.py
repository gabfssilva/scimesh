"""Tests for PDF text extraction."""

import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

from scimesh.extract import extract_markdown


def test_extractions_never_overlap(monkeypatch):
    active = 0
    overlapped = False
    guard = threading.Lock()

    def to_markdown(path: Path) -> str:
        nonlocal active, overlapped
        with guard:
            active += 1
            overlapped |= active > 1
        time.sleep(0.01)
        with guard:
            active -= 1
        return "text"

    monkeypatch.setitem(sys.modules, "pymupdf4llm", SimpleNamespace(to_markdown=to_markdown))

    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(extract_markdown, [Path("paper.pdf")] * 4))

    assert results == ["text"] * 4
    assert not overlapped
