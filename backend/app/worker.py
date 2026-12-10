"""
Simple in-process async job queue. Good enough for a single-machine app;
swappable for Celery/RQ + Redis later without changing the API surface --
routers only ever call `enqueue()`.
"""

from __future__ import annotations

import asyncio
import logging

from .config import Settings, get_settings
from .services.pipeline import run_job

logger = logging.getLogger("app.worker")

_queue: asyncio.Queue[str] = asyncio.Queue()
_workers: list[asyncio.Task] = []


async def _worker_loop(worker_name: str, settings: Settings) -> None:
    while True:
        job_id = await _queue.get()
        try:
            logger.info("[%s] starting job %s", worker_name, job_id)
            await run_job(job_id, settings)
        except Exception:
            logger.exception("[%s] unhandled error running job %s", worker_name, job_id)
        finally:
            _queue.task_done()


def start_workers() -> None:
    settings = get_settings()
    if _workers:
        return
    for i in range(settings.MAX_CONCURRENT_JOBS):
        task = asyncio.create_task(_worker_loop(f"worker-{i}", settings))
        _workers.append(task)
    logger.info("Started %d render worker(s)", len(_workers))


def stop_workers() -> None:
    for task in _workers:
        task.cancel()
    _workers.clear()


async def enqueue(job_id: str) -> None:
    await _queue.put(job_id)
