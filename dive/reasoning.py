"""Authenticated access to the existing Strata model through Localdive."""

import json
import os
import subprocess
import threading
import time
from pathlib import Path

import httpx
from localdive.providers import OpenAICompatBrain
from dive.local_http import run_cancellable

BASE_URL = "http://127.0.0.1:18281/v1"
MODEL = "qwen4-35b-a3b"


def ensure_strata(cancelled=None):
    cancelled = cancelled or threading.Event()
    active = subprocess.run(
        ["systemctl", "--user", "is-active", "--quiet", "strata-qwen4.service"],
        check=False,
    )
    if active.returncode == 0:
        return
    if cancelled.is_set():
        raise RuntimeError("Cancelled")
    # Start only the existing production service using its own lifecycle safeguards.
    process = subprocess.Popen(
        ["strata", "start"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    deadline = time.monotonic() + 600
    while process.poll() is None:
        if cancelled.wait(0.2) or time.monotonic() >= deadline:
            # Let the shared Strata startup finish under its own lifecycle manager.
            threading.Thread(target=process.wait,daemon=True).start()
            raise RuntimeError("Stopped waiting for Strata startup")
    if process.returncode:
        raise RuntimeError("Strata startup failed; run strata status")


def credential():
    if key := os.environ.get("OMARCHY_DIVE_API_KEY"):
        return key
    config = Path.home() / ".pi/agent/models.json"
    provider = json.loads(config.read_text())["providers"]["strata"]
    if provider["baseUrl"].rstrip("/") != BASE_URL:
        raise ValueError(
            "Existing Pi Strata endpoint does not match the local endpoint"
        )
    key = provider["apiKey"]
    if isinstance(key, str) and key.startswith("!"):
        # Pi uses a shell command reference; read only the known credential file.
        state = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state"))
        key = (state / "strata-qwen4/api-key").read_text().strip()
    if not isinstance(key, str) or not key:
        raise ValueError("Strata credential is missing")
    return key


class StrataBrain(OpenAICompatBrain):
    def __init__(self):
        self._close_lock = threading.Lock()
        self._closed = False
        super().__init__(
            BASE_URL,
            MODEL,
            api_key=credential(),
            context=24576,
            timeout=120,
            transport=httpx.HTTPTransport(),
        )

    def load(self):
        # Strata manages its own model lifecycle. Avoid extra generation per turn.
        return 0.0

    def _payload(self, messages, max_tokens):
        payload = super()._payload(messages, min(max_tokens or 1024, 4096))
        # Strata's verified API accepts none and low. Avoid contradictory
        # upstream compatibility flags that disable reasoning in other servers.
        payload.pop("chat_template_kwargs", None)
        payload.pop("enable_thinking", None)
        payload["reasoning_effort"] = getattr(self, "effort", "none")
        return payload

    def close(self):
        # Cancellation and the request worker may both close the same client.
        with self._close_lock:
            if not self._closed:
                self._closed = True
                self._client.close()

    def stream_plan(self, messages, tools, cancelled, on_text, selected=None):
        """Stream answer text and collect native function-call deltas."""
        from localdive.interfaces import BrainReply

        started = time.monotonic()
        payload = self._payload(messages, getattr(self, "turn_tokens", 1024))
        choice = (
            {"type": "function", "function": {"name": selected}} if selected else "auto"
        )
        payload.update(stream=True, tools=tools, tool_choice=choice, stream_options={"include_usage": True})
        self.last_usage = 0
        self.metrics = {"schemas": len(tools), "images": sum(isinstance(m.get("content"), list) for m in messages),
                        "payload_build_seconds": round(time.monotonic() - started, 3)}
        self.finish_reason = None
        calls = {}
        text = []
        generated_chars = 0
        remaining = max(1, getattr(self, "deadline", time.monotonic() + self.timeout) - time.monotonic())
        async def receive():
            nonlocal generated_chars
            async with httpx.AsyncClient(headers=self._client.headers, trust_env=False,
                                         timeout=min(self.timeout, remaining)) as client:
                async with client.stream(
                    "POST", f"{BASE_URL}/chat/completions", json=payload
                ) as response:
                    response.raise_for_status()
                    content_length = response.request.headers.get("content-length")
                    if content_length and content_length.isdecimal():
                        self.metrics["payload_bytes"] = int(content_length)
                    async for line in response.aiter_lines():
                        if cancelled.is_set():
                            break
                        if time.monotonic() >= getattr(self, "deadline", float("inf")):
                            self.finish_reason = "length"
                            break
                        if not line.startswith("data:"):
                            continue
                        raw = line[5:].strip()
                        if raw == "[DONE]":
                            break
                        data = json.loads(raw)
                        usage = data.get("usage") or {}
                        self.last_usage = usage.get("completion_tokens", self.last_usage)
                        for key in ("prompt_tokens", "completion_tokens"):
                            if type(usage.get(key)) is int:
                                self.metrics[key] = usage[key]
                        cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens")
                        if type(cached) is int:
                            self.metrics["cached_tokens"] = cached
                        choices = data.get("choices", [])
                        if not choices:
                            continue
                        if self.finish_reason or len(choices) != 1:
                            raise ValueError("Unexpected stream choice")
                        self.finish_reason = choices[0].get("finish_reason")
                        delta = choices[0].get("delta", {})
                        if any(delta.get(k) for k in ("content", "reasoning_content", "reasoning", "tool_calls")):
                            self.metrics.setdefault("first_delta_seconds", round(time.monotonic() - started, 3))
                        generated_chars += len(delta.get("reasoning_content") or delta.get("reasoning") or "")
                        if content := delta.get("content"):
                            text.append(content)
                            generated_chars += len(content)
                            on_text(content)
                        for part in delta.get("tool_calls") or []:
                            index = part.get("index", 0)
                            if type(index) is not int or index < 0:
                                raise ValueError("Invalid call index")
                            entry = calls.setdefault(
                                index,
                                {
                                    "id": "",
                                    "type": "function",
                                    "function": {"name": "", "arguments": ""},
                                },
                            )
                            fragment = part.get("id") or ""
                            # Some compatible servers repeat the full identifier on
                            # subsequent deltas. Preserve it; concatenate true fragments.
                            if fragment and fragment != entry["id"]:
                                entry["id"] += fragment
                            fn = part.get("function") or {}
                            for key in ("name", "arguments"):
                                value = fn.get(key) or ""
                                entry["function"][key] += value
                                generated_chars += len(value)

        try:
            run_cancellable(receive, cancelled, min(self.timeout, remaining))
            if self.finish_reason == "tool_calls":
                # Validate the entire batch before any consumer can run its first call.
                if not calls or sorted(calls) != list(range(len(calls))):
                    raise ValueError("Missing call")
                for entry in calls.values():
                    function = entry["function"]
                    if not entry["id"].strip() or not function["name"].strip():
                        raise ValueError("Incomplete call")
                    if not isinstance(json.loads(function["arguments"]), dict):
                        raise ValueError("Invalid arguments")
            elif not self.finish_reason and not calls and not cancelled.is_set():
                raise ValueError("Missing completion")
        except (ValueError, TypeError, AttributeError, KeyError, RecursionError) as exc:
            raise ValueError("Malformed reasoning stream; request stopped") from exc
        self.metrics["duration"] = round(time.monotonic() - started, 3)
        if not self.last_usage:
            self.last_usage = max(1, generated_chars // 3)
        # A truncated, cancelled or unterminated stream must never dispatch a
        # partially assembled call, even if its JSON happens to parse.
        complete = self.finish_reason == "tool_calls" and not cancelled.is_set()
        assembled = [calls[index] for index in sorted(calls)] if complete else []
        if calls and not complete and not cancelled.is_set():
            self.finish_reason = "length"
        return BrainReply(content="".join(text), tool_calls=assembled)
