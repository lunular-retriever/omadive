"""A blocked inference transport must release the request worker on cancellation."""

import asyncio
import threading
import time
import unittest
from unittest.mock import patch

import httpx
from dive.reasoning import StrataBrain
from dive.local_http import run_cancellable


class CancellationTests(unittest.TestCase):
    def test_waiting_for_headers_and_tokens(self):
        for stage in ('headers', 'tokens'):
            with self.subTest(stage=stage):
                entered = threading.Event()
                cleaned = threading.Event()
                cancelled = threading.Event()
                errors = []

                class Stream(httpx.AsyncByteStream):
                    async def __aiter__(self):
                        yield b'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"partial","function":{"name":"workspace","arguments":"{}"}}]}}]}\n\n'
                        entered.set()
                        await asyncio.sleep(60)

                    async def aclose(self):
                        cleaned.set()

                async def handler(_):
                    if stage == 'headers':
                        entered.set()
                        try:
                            await asyncio.sleep(60)
                        finally:
                            cleaned.set()
                    return httpx.Response(200, stream=Stream())

                brain = object.__new__(StrataBrain)
                brain.timeout = 120
                brain._close_lock = threading.Lock()
                brain._closed = False
                brain._client = httpx.Client()
                client = httpx.AsyncClient(transport=httpx.MockTransport(handler))

                def work():
                    try:
                        brain.stream_plan([], [], cancelled, lambda _: None)
                    except Exception as exc:
                        errors.append(exc)

                with patch.object(StrataBrain, '_payload', return_value={}), patch('dive.reasoning.httpx.AsyncClient', return_value=client):
                    worker = threading.Thread(target=work, daemon=True)
                    worker.start()
                    self.assertTrue(entered.wait(2))
                    started = time.monotonic()
                    cancelled.set()
                    worker.join(1)
                    self.assertFalse(worker.is_alive())
                    self.assertLess(time.monotonic() - started, 1)
                brain.close()
                self.assertTrue(cleaned.is_set())
                self.assertEqual(len(errors), 1)
                self.assertEqual(str(errors[0]), 'Cancelled')

    def test_already_cancelled_never_opens_connection(self):
        cancelled = threading.Event()
        cancelled.set()
        async def operation():
            self.fail('Unexpected local HTTP request')
        with self.assertRaisesRegex(RuntimeError, 'Cancelled'):
            run_cancellable(operation, cancelled, 10)


if __name__ == '__main__':
    unittest.main()
