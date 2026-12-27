"""All settings in one place. Every value can be overridden by an environment variable or .env."""

from __future__ import annotations

import os
from dataclasses import dataclass, field, fields
from pathlib import Path
from urllib.parse import urlparse

from .errors import ModelNotAllowed

ROOT = Path(__file__).resolve().parent.parent
MAX_PARAMETERS = 4_000_000_000
LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def _load_dotenv(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip("\"'")
    return values


@dataclass(frozen=True)
class Settings:
    # Where the local model server listens. Only this computer is accepted.
    ollama_url: str = "http://127.0.0.1:11434"
    llm_model: str = "qwen3.5:2b-q4_K_M"
    embed_model: str = "embeddinggemma:300m-qat-q8_0"

    document: str = "data/documents/AICTE_BTech_CSE_AI_DS_Model_Curriculum_2021.pdf"
    index_dir: str = "data/index"

    chunk_size: int = 900          # characters
    chunk_overlap: int = 150       # characters
    retrieval: str = "dense"       # dense | hybrid
    top_k: int = 5
    min_similarity: float = 0.30   # below this the model is not even asked

    prompt: str = "v1"             # v1 | v2, see app/generation/prompt.py
    num_ctx: int = 4096
    think: str = "off"             # off | on: let the model reason before it answers. Slower, never shown
    max_answer_tokens: int = 2400  # thoughts included
    temperature: float = 0.0
    seed: int = 7
    keep_alive: str = "15m"
    # Ollama's server keeps every finished prompt in memory, by default up to 8 GB. Above this limit the
    # model is loaded afresh right after an answer, while the user is reading.
    model_memory_limit_mb: int = 3000
    request_timeout_s: float = 120.0

    host: str = "127.0.0.1"
    port: int = 8000

    root: Path = field(default=ROOT, compare=False)

    def __post_init__(self) -> None:
        host = urlparse(self.ollama_url).hostname
        if host not in LOOPBACK:
            raise ModelNotAllowed(
                f"The model server address {self.ollama_url} is not on this computer. "
                "This assistant only talks to a local Ollama (127.0.0.1)."
            )
        if self.host not in LOOPBACK:
            raise ModelNotAllowed("The web interface may only listen on this computer (127.0.0.1).")
        if self.retrieval not in {"dense", "hybrid"}:
            raise ValueError("RETRIEVAL must be 'dense' or 'hybrid'.")
        if self.think not in {"off", "on"}:
            raise ValueError("THINK must be 'off' or 'on'.")
        if self.prompt not in {"v1", "v2", "v3", "v4", "v5"}:
            raise ValueError("PROMPT must be one of v1 to v5.")
        if not 0 <= self.chunk_overlap < self.chunk_size:
            raise ValueError("CHUNK_OVERLAP must be smaller than CHUNK_SIZE.")

    @property
    def document_path(self) -> Path:
        path = Path(self.document)
        return path if path.is_absolute() else self.root / path

    @property
    def index_path(self) -> Path:
        path = Path(self.index_dir)
        return path if path.is_absolute() else self.root / path


def load_settings(**overrides) -> Settings:
    env = {**_load_dotenv(ROOT / ".env"), **os.environ}
    values = {}
    for item in fields(Settings):
        if item.name == "root":
            continue
        raw = env.get("PRAMAAN_" + item.name.upper())
        if raw is not None and raw != "":
            kind = type(item.default)
            values[item.name] = kind(raw)
    values.update(overrides)
    return Settings(**values)
