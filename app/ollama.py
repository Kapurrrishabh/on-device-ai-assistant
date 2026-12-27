"""The only network client in this project. It talks to Ollama on this computer and nowhere else."""

from __future__ import annotations

import json
import re
import time
from typing import Iterator

import httpx

from .config import MAX_PARAMETERS, Settings
from .errors import EmbeddingError, ModelNotAllowed, ModelTimeout, ModelUnavailable

START_HINT = "Start it by opening the Ollama app, or run: ollama serve"


class Ollama:
    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None):
        self.settings = settings
        # trust_env=False: ignore proxy variables, so a request can never leave through a proxy.
        self.http = httpx.Client(base_url=settings.ollama_url, trust_env=False, transport=transport,
                                 timeout=httpx.Timeout(settings.request_timeout_s, connect=3.0))

    def _post(self, path: str, body: dict) -> dict:
        try:
            response = self.http.post(path, json=body)
        except httpx.TimeoutException as error:
            raise ModelTimeout("The local model took too long to answer. Try again, or ask a shorter question.") from error
        except httpx.HTTPError as error:
            raise ModelUnavailable(f"Ollama is not running on this computer. {START_HINT}") from error
        if response.status_code == 404:
            raise ModelUnavailable(f"The model {body.get('model')} is not installed. Run: ollama pull {body.get('model')}")
        if response.is_error:
            raise ModelUnavailable(f"Ollama reported an error: {response.text[:200]}")
        return response.json()

    def version(self) -> str:
        try:
            return self.http.get("/api/version", timeout=3.0).json()["version"]
        except (httpx.HTTPError, KeyError, ValueError) as error:
            raise ModelUnavailable(f"Ollama is not running on this computer. {START_HINT}") from error

    def loaded(self) -> list[dict]:
        try:
            return self.http.get("/api/ps", timeout=3.0).json().get("models", [])
        except (httpx.HTTPError, ValueError):
            return []

    def reload(self, model: str) -> None:
        """Give back the memory that the model server has collected, then load the model again."""
        self._post("/api/generate", {"model": model, "keep_alive": 0})
        for _ in range(50):
            if all(m.get("name") != model for m in self.loaded()):
                break
            time.sleep(0.1)
        self._post("/api/generate", {"model": model, "keep_alive": self.settings.keep_alive,
                                     "options": {"num_ctx": self.settings.num_ctx}})

    def describe(self, model: str) -> dict:
        """Facts about an installed model, read from the model file itself."""
        data = self._post("/api/show", {"model": model})
        info, details = data.get("model_info", {}), data.get("details", {})
        licence = (data.get("license") or "").strip()
        name = next((n for n in ("Apache License", "MIT License", "LLAMA 3.2 COMMUNITY LICENSE", "Gemma Terms of Use")
                     if n.lower() in licence.lower()), licence.splitlines()[0].strip() if licence else "not stated")
        return {
            "model": model,
            "parameters": info.get("general.parameter_count"),
            "quantization": details.get("quantization_level"),
            "family": details.get("family"),
            "context_length": next((v for k, v in info.items() if k.endswith(".context_length")), None),
            "licence": name,
            "remote": bool(data.get("remote_model") or data.get("remote_host")),
            "capabilities": data.get("capabilities", []),
        }

    def check_language_model(self, model: str) -> dict:
        """Enforce the assignment's rules in code: local, open weights, strictly under 4 billion parameters."""
        if re.search(r"(^|[:-])cloud$", model):
            raise ModelNotAllowed(f"{model} runs in the cloud. Only models that run on this computer are allowed.")
        facts = self.describe(model)
        if facts["remote"]:
            raise ModelNotAllowed(f"{model} is a remote model. Only models that run on this computer are allowed.")
        if not facts["parameters"]:
            raise ModelNotAllowed(f"The parameter count of {model} could not be read, so it cannot be verified.")
        if facts["parameters"] >= MAX_PARAMETERS:
            raise ModelNotAllowed(f"{model} has {facts['parameters'] / 1e9:.2f} billion parameters. The limit is below 4 billion.")
        return facts

    def embed(self, texts: list[str], purpose: str, titles: list[str] | None = None) -> list[list[float]]:
        model = self.settings.embed_model
        data = self._post("/api/embed", {
            "model": model, "keep_alive": self.settings.keep_alive, "truncate": True,
            "input": [_prepare(model, t, purpose, titles[i] if titles else "") for i, t in enumerate(texts)]})
        vectors = data.get("embeddings") or []
        if len(vectors) != len(texts) or not all(vectors):
            raise EmbeddingError("The embedding model returned no usable result. Try again, or reinstall it with ollama pull.")
        return vectors

    def chat(self, system: str, user: str) -> Iterator[dict]:
        """Stream one answer. Yields {"thinking": True} and {"text": ...} pieces and ends with {"stats": ...}."""
        s = self.settings
        body = {"model": s.llm_model, "stream": True, "think": s.think == "on", "keep_alive": s.keep_alive,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "options": {"temperature": s.temperature, "seed": s.seed, "num_ctx": s.num_ctx,
                            "num_predict": s.max_answer_tokens}}
        try:
            with self.http.stream("POST", "/api/chat", json=body) as response:
                if response.is_error:
                    detail = response.read().decode(errors="ignore")
                    if response.status_code == 404:
                        raise ModelUnavailable(f"The model {s.llm_model} is not installed. Run: ollama pull {s.llm_model}")
                    raise ModelUnavailable(f"Ollama reported an error: {detail[:200]}")
                for line in response.iter_lines():
                    if not line:
                        continue
                    part = json.loads(line)
                    if part.get("error"):
                        raise ModelUnavailable(f"Ollama reported an error: {part['error'][:200]}")
                    message = part.get("message", {})
                    if message.get("thinking"):
                        yield {"thinking": True}            # a sign of life. The thoughts themselves are not kept
                    if text := message.get("content"):
                        yield {"text": text}
                    if part.get("done"):
                        ns = 1e9
                        yield {"stats": {
                            "prompt_tokens": part.get("prompt_eval_count"), "answer_tokens": part.get("eval_count"),
                            "load_s": round(part.get("load_duration", 0) / ns, 3),
                            "prompt_s": round(part.get("prompt_eval_duration", 0) / ns, 3),
                            "answer_s": round(part.get("eval_duration", 0) / ns, 3),
                            "stopped_by": part.get("done_reason")}}
        except httpx.TimeoutException as error:
            raise ModelTimeout("The local model took too long to answer. Try again, or ask a shorter question.") from error
        except httpx.HTTPError as error:
            raise ModelUnavailable(f"The connection to Ollama was lost. {START_HINT}") from error


def _prepare(model: str, text: str, purpose: str, title: str) -> str:
    """Each embedding model expects its own documented prefix."""
    name = model.lower()
    if "embeddinggemma" in name:
        return f"task: search result | query: {text}" if purpose == "query" else f"title: {title or 'none'} | text: {text}"
    if "nomic" in name:
        return f"search_query: {text}" if purpose == "query" else f"search_document: {title}\n{text}".replace(": \n", ": ")
    return text if purpose == "query" or not title else f"{title}\n{text}"
