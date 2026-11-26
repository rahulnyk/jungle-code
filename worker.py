"""Temporal mode: build() runs as a durable workflow and each step runs as an activity.

    temporal server start-dev --db-filename ~/.temporal/dev.db   # UI at http://localhost:8233
    uv run --env-file .env python worker.py                       # leave running
    uv run python pipeline.py <repo> "<task>" --temporal          # submit and wait
"""
import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from temporalio import workflow
from temporalio.client import Client
from temporalio.common import RetryPolicy
from temporalio.worker import Worker

with workflow.unsafe.imports_passed_through():
    import pipeline

ADDRESS = "localhost:7233"
QUEUE = "jungle-code"
RETRY = RetryPolicy(maximum_attempts=2, non_retryable_error_types=["GateError"])


async def activity_step(fn, *args):
    return await workflow.execute_activity(
        fn, args=list(args), retry_policy=RETRY,
        # ponytail: no heartbeats, so a worker that dies mid-agent is noticed only at this timeout
        start_to_close_timeout=timedelta(hours=1) if fn is pipeline.agent else timedelta(minutes=10))


@workflow.defn(failure_exception_types=[pipeline.GateError])
class Build:
    @workflow.run
    async def run(self, args: dict) -> dict:
        return await pipeline.build(**args, step=activity_step)


def make_worker(client: Client) -> Worker:
    return Worker(client, task_queue=QUEUE, workflows=[Build], activities=pipeline.STEPS,
                  activity_executor=ThreadPoolExecutor(8))


async def submit(args: dict, client: Client | None = None) -> dict:
    client = client or await Client.connect(ADDRESS)
    return await client.execute_workflow(Build.run, args, id=f"build-{time.strftime('%Y%m%d-%H%M%S')}",
                                         task_queue=QUEUE)


async def main():
    client = await Client.connect(ADDRESS)
    print(f"worker polling '{QUEUE}' on {ADDRESS}; UI at http://localhost:8233", flush=True)
    await make_worker(client).run()


if __name__ == "__main__":
    asyncio.run(main())
