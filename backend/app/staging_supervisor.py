"""Small fail-fast supervisor for the single-volume staging deployment.

Production should split API and worker pools after shared object storage is available.
This staging-only process group keeps API, scheduler and one worker on the same
persistent filesystem so document paths remain visible to every process.
"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from typing import Callable


def build_process_specs() -> list[tuple[str, list[str], dict[str, str]]]:
    """Return the API, durable scheduler and one durable worker process contract."""
    python = sys.executable
    port = str(max(1, min(65535, int(os.getenv("PORT", "8000")))))
    return [
        (
            "api",
            [python, "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", port],
            {},
        ),
        (
            "agent-scheduler",
            [python, "-m", "app.current_affairs_worker"],
            {"AGENT_WORKER_MODE": "scheduler"},
        ),
        (
            "agent-worker",
            [python, "-m", "app.current_affairs_worker"],
            {"AGENT_WORKER_MODE": "worker"},
        ),
    ]


def _stop_children(children: list[tuple[str, subprocess.Popen]]) -> None:
    for _, process in children:
        if process.poll() is None:
            try:
                process.terminate()
            except ProcessLookupError:
                pass
    for _, process in children:
        if process.poll() is None:
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


def supervise(
    *,
    popen: Callable = subprocess.Popen,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Run all staging processes; any unexpected exit restarts the whole container."""
    children: list[tuple[str, subprocess.Popen]] = []
    stopping = False
    exit_code = 0

    def request_stop(signum, frame):
        nonlocal stopping
        stopping = True

    previous_handlers = {}
    for signum in (signal.SIGTERM, signal.SIGINT):
        previous_handlers[signum] = signal.getsignal(signum)
        signal.signal(signum, request_stop)

    try:
        for name, command, overrides in build_process_specs():
            environment = os.environ.copy()
            environment.update(overrides)
            print(f"Starting staging process: {name}", flush=True)
            children.append((name, popen(command, env=environment)))
        while not stopping:
            for name, process in children:
                code = process.poll()
                if code is not None:
                    print(f"Staging process exited unexpectedly: {name} ({code})", flush=True)
                    exit_code = 1
                    stopping = True
                    break
            if not stopping:
                sleep(1)
    finally:
        _stop_children(children)
        for signum, handler in previous_handlers.items():
            signal.signal(signum, handler)
    return exit_code


def main() -> int:
    return supervise()


if __name__ == "__main__":
    raise SystemExit(main())
