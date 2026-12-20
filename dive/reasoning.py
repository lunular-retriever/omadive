"""Authenticated access to the existing Strata model through Localdive."""
import json
import os
from pathlib import Path

import httpx
from localdive.providers import OpenAICompatBrain

BASE_URL = 'http://127.0.0.1:18281/v1'
MODEL = 'qwen4-35b-a3b'


def credential():
    if key := os.environ.get('OMARCHY_DIVE_API_KEY'):
        return key
    config = Path.home() / '.pi/agent/models.json'
    provider = json.loads(config.read_text())['providers']['strata']
    if provider['baseUrl'].rstrip('/') != BASE_URL:
        raise ValueError('Existing Pi Strata endpoint does not match the local endpoint')
    key = provider['apiKey']
    if isinstance(key, str) and key.startswith('!'):
        # Pi uses a shell command reference; read only the known credential file.
        state = Path(os.environ.get('XDG_STATE_HOME', Path.home() / '.local/state'))
        key = (state / 'strata-qwen4/api-key').read_text().strip()
    if not isinstance(key, str) or not key:
        raise ValueError('Strata credential is missing')
    return key


class StrataBrain(OpenAICompatBrain):
    def __init__(self):
        super().__init__(BASE_URL, MODEL, api_key=credential(), context=8192,
                         timeout=120, transport=httpx.HTTPTransport())

    def load(self):
        # Strata manages its own model lifecycle. Avoid extra generation per turn.
        return 0.0

    def _payload(self, messages, max_tokens):
        payload = super()._payload(messages, min(max_tokens or 512, 1024))
        return payload

    def close(self):
        self._client.close()
