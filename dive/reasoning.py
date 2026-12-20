"""Authenticated access to the existing Strata model through Localdive."""

import json
import os
import subprocess
import threading
import time
from pathlib import Path

import httpx
from localdive.providers import OpenAICompatBrain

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
        super().__init__(
            BASE_URL,
            MODEL,
            api_key=credential(),
            context=8192,
            timeout=120,
            transport=httpx.HTTPTransport(),
        )

    def load(self):
        # Strata manages its own model lifecycle. Avoid extra generation per turn.
        return 0.0

    def _payload(self, messages, max_tokens):
        payload = super()._payload(messages, min(max_tokens or 512, 1024))
        return payload

    def close(self):
        self._client.close()

    def stream_plan(self, messages, tools, cancelled, on_text, selected=None):
        """Stream answer text and collect native function-call deltas."""
        from localdive.interfaces import BrainReply

        payload = self._payload(messages, 512)
        choice = (
            {"type": "function", "function": {"name": selected}} if selected else "auto"
        )
        payload.update(stream=True, tools=tools, tool_choice=choice)
        calls = {}
        text = []
        with self._client.stream(
            "POST", f"{BASE_URL}/chat/completions", json=payload
        ) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if cancelled.is_set():
                    break
                if not line.startswith("data:"):
                    continue
                raw = line[5:].strip()
                if raw == "[DONE]":
                    break
                choices = json.loads(raw).get("choices", [])
                if not choices:
                    continue
                delta = choices[0].get("delta", {})
                if content := delta.get("content"):
                    text.append(content)
                    on_text(content)
                for part in delta.get("tool_calls") or []:
                    entry = calls.setdefault(
                        part.get("index", 0),
                        {
                            "id": "",
                            "type": "function",
                            "function": {"name": "", "arguments": ""},
                        },
                    )
                    entry["id"] += part.get("id") or ""
                    fn = part.get("function") or {}
                    for key in ("name", "arguments"):
                        entry["function"][key] += fn.get(key) or ""
        return BrainReply(content="".join(text), tool_calls=list(calls.values()))
