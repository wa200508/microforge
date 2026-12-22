"""A single inference interface shared by local servers and replay."""
import hashlib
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
    finish_reason: str | None = None


def request_digest(messages, schema=None):
    """Identify the input independently of the requested completion limit."""
    packet = json.dumps({"messages": messages, "schema": schema}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(packet.encode()).hexdigest()


def completion_boundary(reason, tokens, limit):
    if reason == "length":
        return "reported_length"
    if reason == "stop":
        return "reported_stop"
    if reason is not None:
        return "other_reported"
    return "possible_limit" if type(limit) is int and limit > 0 and tokens == limit else "unknown"


def reply_measurements(reply, limit):
    reason = getattr(reply, "finish_reason", None)
    text = getattr(reply, "text", None)
    return {"completion_boundary": completion_boundary(reason, getattr(reply, "output_tokens", None), limit),
            "final_reply_chars": len(text) if isinstance(text, str) else None,
            "empty_final_reply": not text.strip() if isinstance(text, str) else None}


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
        return self._complete(messages, limit, timeout, seed, None)

    def complete_structured(self, messages, limit, timeout, seed, schema):
        return self._complete(messages, limit, timeout, seed, schema)

    def _complete(self, messages, limit, timeout, seed, schema):
        body = {"model": self.model, "messages": messages, "stream": False}
        if self.api == "ollama":
            path = "/api/chat"
            body["options"] = {"num_predict": limit, "seed": seed, "temperature": self.temperature}
            if schema is not None:
                body["format"] = schema
        else:
            path = "/chat/completions"
            body.update(max_tokens=limit, seed=seed, temperature=self.temperature)
            if schema is not None:
                body["response_format"] = {"type": "json_schema", "json_schema": {
                    "name": "microforge_edit", "strict": True, "schema": schema,
                }}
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
                         prompt_seconds=duration / 1e9 if duration is not None else None,
                         finish_reason=data.get("done_reason"))
        usage = data.get("usage") or {}
        timings = data.get("timings") or {}
        duration = timings.get("prompt_ms")
        choice = data["choices"][0]
        return Reply(choice["message"]["content"],
                     usage.get("prompt_tokens"), usage.get("completion_tokens"),
                     timings.get("prompt_n"), duration / 1000 if duration is not None else None,
                     choice.get("finish_reason"))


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

    def complete_structured(self, messages, limit, timeout, seed, schema):
        return self.complete(messages, limit, timeout, seed)
