"""Ollama client for the Stage 2 harness (SPEC sections 5 and 9).

Stdlib-only HTTP client for the two endpoints the harness uses:
``/api/tags`` (model name -> served digest; a name is never trusted
to denote the same weights twice, the Project 10 lesson) and
``/api/generate`` (temperature 0, optional JSON format). The transport
is an injectable callable so tests and the oracle proof run host-free
against scripted replies.
"""

from __future__ import annotations

import json
import time
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, cast

# (url, body-or-None, timeout seconds) -> response body. None = GET.
Transport = Callable[[str, bytes | None, float], bytes]


def urllib_transport(url: str, body: bytes | None, timeout: float) -> bytes:
    """POST `body` to `url` (or GET when `body` is None) via urllib."""
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST" if body is not None else "GET",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data: bytes = response.read()
        return data


@dataclass(frozen=True)
class ModelRef:
    """A model name plus the digest of the weights actually served."""

    name: str
    digest: str


@dataclass(frozen=True)
class Generation:
    """One generation call: text, token counts, and wall latency."""

    text: str
    prompt_tokens: int
    completion_tokens: int
    latency_s: float


class OllamaClient:
    """Minimal client for one Ollama host."""

    def __init__(
        self,
        base_url: str,
        transport: Transport = urllib_transport,
        timeout: float = 600.0,
    ) -> None:
        """Create a client for `base_url` (e.g. ``http://host:11434``)."""
        self._base = base_url.rstrip("/")
        self._transport = transport
        self._timeout = timeout

    def _call(self, path: str, payload: dict[str, Any] | None) -> dict[str, Any]:
        body = None if payload is None else json.dumps(payload).encode()
        raw = self._transport(f"{self._base}{path}", body, self._timeout)
        parsed: Any = json.loads(raw)
        if not isinstance(parsed, dict):
            raise ValueError(f"unexpected response from {path}: not an object")
        return cast("dict[str, Any]", parsed)

    def tags(self) -> list[dict[str, Any]]:
        """Return the host's raw ``/api/tags`` model list (evidence)."""
        data = self._call("/api/tags", None)
        return cast("list[dict[str, Any]]", data.get("models", []))

    def model_ref(self, name: str) -> ModelRef:
        """Resolve `name` to its served digest via ``/api/tags``.

        Raises:
            LookupError: If the host does not serve the model.
        """
        for model in self.tags():
            served = str(model.get("name", ""))
            if served == name or served == f"{name}:latest":
                return ModelRef(name=served, digest=str(model["digest"]))
        raise LookupError(f"model {name!r} not served at {self._base}")

    def generate(self, model: str, prompt: str, *, json_format: bool = False) -> Generation:
        """Generate at temperature 0 and return text plus accounting."""
        payload: dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0},
        }
        if json_format:
            payload["format"] = "json"
        started = time.monotonic()
        data = self._call("/api/generate", payload)
        latency = time.monotonic() - started
        return Generation(
            text=str(data.get("response", "")),
            prompt_tokens=int(data.get("prompt_eval_count", 0)),
            completion_tokens=int(data.get("eval_count", 0)),
            latency_s=latency,
        )
