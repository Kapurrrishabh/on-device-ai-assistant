import hashlib
import json
import re
import sys
from pathlib import Path

import httpx
import numpy as np
import pymupdf
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import Settings
from app.ollama import Ollama


class FakeOllama:
    """Stands in for the model server. Embeds by hashing words, so similar texts get similar vectors."""

    def __init__(self):
        self.reply = "NOT_FOUND"
        self.parameters = 3_000_000_000
        self.missing: set[str] = set()
        self.fail_embedding = False
        self.error: Exception | None = None
        self.chats: list[dict] = []
        self.show: dict = {}
        self.reloads: list = []

    def vector(self, text: str) -> list[float]:
        v = np.zeros(256)
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            v[int(hashlib.md5(word.encode()).hexdigest(), 16) % 256] += 1
        return (v / (np.linalg.norm(v) or 1)).tolist()

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.error:
            raise self.error
        path = request.url.path
        body = json.loads(request.content) if request.content else {}
        if path == "/api/version":
            return httpx.Response(200, json={"version": "0.0-test"})
        if path == "/api/ps":
            return httpx.Response(200, json={"models": []})
        if body.get("model") in self.missing:
            return httpx.Response(404, json={"error": "not found"})
        if path == "/api/show":
            return httpx.Response(200, json={"model_info": {"general.parameter_count": self.parameters, "x.context_length": 8192},
                                             "details": {"quantization_level": "Q4", "family": "test"},
                                             "license": "Apache License\nVersion 2.0", **self.show})
        if path == "/api/embed":
            return httpx.Response(200, json={"embeddings": [] if self.fail_embedding else [self.vector(t) for t in body["input"]]})
        if path == "/api/generate":
            self.reloads.append(body.get("keep_alive"))
            return httpx.Response(200, json={"done": True})
        if path == "/api/chat":
            self.chats.append(body)
            lines = [{"message": {"content": p}} for p in re.findall(r"\S+\s*", self.reply)]
            lines.append({"done": True, "done_reason": "stop", "prompt_eval_count": 10, "eval_count": 5})
            return httpx.Response(200, text="\n".join(json.dumps(x) for x in lines))
        return httpx.Response(404)


@pytest.fixture
def fake():
    return FakeOllama()


def make_pdf(path: Path, pages: list[list[str]], header: str = "A Small Handbook") -> Path:
    document = pymupdf.open()
    for number, lines in enumerate(pages, 1):
        page = document.new_page()
        page.insert_text((60, 30), header, fontsize=9)
        page.insert_text((290, 820), str(number + 10), fontsize=9)
        y = 90
        for line in lines:
            bold = line.isupper()
            page.insert_text((60, y), line, fontsize=11, fontname="hebo" if bold else "helv")
            y += 18
    document.save(path)
    return path


PAGES = [
    ["LIBRARY RULES", "The library is open from 9 am to 8 pm on working days.",
     "A student may borrow four books for fourteen days.", "The fine for a late book is 2 rupees per day."],
    ["HOSTEL RULES", "The hostel gate closes at 10 pm every night.",
     "Guests may stay for at most two nights with written permission."],
    [],
    ["EXAMINATION RULES", "A student needs 40 percent marks to pass a theory paper.",
     "The library is open from 9 am to 8 pm on working days."],
]


@pytest.fixture
def setup(tmp_path, fake):
    make_pdf(tmp_path / "handbook.pdf", PAGES)
    settings = Settings(document=str(tmp_path / "handbook.pdf"), index_dir=str(tmp_path / "index"),
                        embed_model="test-embed", llm_model="test-llm", min_similarity=0.12)
    return settings, Ollama(settings, httpx.MockTransport(fake)), fake
