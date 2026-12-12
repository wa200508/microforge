"""A single inference interface shared by local servers and replay."""
import ipaddress
import json
import math
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Reply:
    text: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    processed_input_tokens: int | None = None
    prompt_seconds: float | None = None


class Backend(Protocol):
    def complete(self, messages: list[dict], limit: int, timeout: float, seed: int) -> Reply:
        ...


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class LocalBackend:
    def __init__(self, endpoint: str, model: str, api: str, temperature: float = 0.2):
        url = urlsplit(endpoint)
        try:
            loopback = ipaddress.ip_address(url.hostname or "").is_loopback
        except ValueError:
            loopback = False
        if url.scheme != "http" or not loopback or url.username or url.query or url.fragment:
            raise ValueError("Use an HTTP loopback endpoint such as http://127.0.0.1:11434")
        if not math.isfinite(temperature) or temperature < 0:
            raise ValueError("Temperature must be finite and nonnegative")
        self.temperature = temperature
        self.endpoint = endpoint.rstrip("/")
        self.model = model
        self.api = api
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def complete(self, messages, limit, timeout, seed):
        body = {"model": self.model, "messages": messages, "stream": False}
        if self.api == "ollama":
            path = "/api/chat"
            body["options"] = {"num_predict": limit, "seed": seed, "temperature": self.temperature}
        else:
            path = "/chat/completions"
            body.update(max_tokens=limit, seed=seed, temperature=self.temperature)
        request = urllib.request.Request(
            self.endpoint + path, json.dumps(body).encode(),
            {"Content-Type": "application/json"},
        )
        with self.opener.open(request, timeout=timeout) as response:
            raw = response.read(4_000_001)
        if len(raw) > 4_000_000:
            raise ValueError("Backend response exceeds size limit")
        data = json.loads(raw)
        if self.api == "ollama":
            duration = data.get("prompt_eval_duration")
            return Reply(data["message"]["content"], data.get("prompt_eval_count"),
                         data.get("eval_count"),
                         prompt_seconds=duration / 1e9 if duration is not None else None)
        usage = data.get("usage") or {}
        timings = data.get("timings") or {}
        duration = timings.get("prompt_ms")
        return Reply(data["choices"][0]["message"]["content"],
                     usage.get("prompt_tokens"), usage.get("completion_tokens"),
                     timings.get("prompt_n"), duration / 1000 if duration is not None else None)


class Replay:
    def __init__(self, replies):
        self.replies = iter(replies)

    @classmethod
    def load(cls, path: Path):
        return cls(json.loads(path.read_text(encoding="utf-8")))

    def complete(self, messages, limit, timeout, seed):
        try:
            return Reply(**next(self.replies))
        except StopIteration as exc:
            raise ValueError("Replay exhausted") from exc
