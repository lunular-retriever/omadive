"""Interrupt local HTTP operations even while waiting for headers or tokens."""

import asyncio
import time

import httpx


def run_cancellable(operation, cancelled, timeout):
    """Run one async HTTP operation in the existing synchronous request worker."""
    async def run():
        if cancelled is not None and cancelled.is_set():
            raise RuntimeError("Cancelled")
        task = asyncio.create_task(operation())
        deadline = time.monotonic() + timeout
        try:
            while not task.done():
                if cancelled is not None and cancelled.is_set():
                    raise RuntimeError("Cancelled")
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise httpx.TimeoutException("Local inference request timed out")
                await asyncio.wait({task}, timeout=min(0.05, remaining))
            if cancelled is not None and cancelled.is_set():
                raise RuntimeError("Cancelled")
            return task.result()
        finally:
            # Cancel the actual transport operation and await cleanup before
            # allowing the planner or a replacement request to proceed.
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    return asyncio.run(run())
