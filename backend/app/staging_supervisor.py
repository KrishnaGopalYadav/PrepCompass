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
from pathlib import Path
from typing import Callable
from urllib.request import urlopen


def ensure_data_directories() -> None:
    """Create writable staging paths after Railway mounts the persistent volume."""
    data_root = Path(os.getenv("PREPCOMPASS_DATA_ROOT", "/app/data")).expanduser()
    documents = Path(
        os.getenv("PREPCOMPASS_DOCUMENTS_PATH", str(data_root / "documents"))
    ).expanduser()
    for directory in (data_root, documents, data_root / "backups", data_root / "reports"):
        directory.mkdir(parents=True, exist_ok=True)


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


def wait_for_api_ready(
    process: subprocess.Popen,
    port: str,
    *,
    timeout_seconds: int = 120,
    opener: Callable = urlopen,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """Do not start schema-mutating workers until API schema initialization is ready."""
    deadline = time.monotonic() + timeout_seconds
    health_url = "http://127.0.0.1:" + port + "/api/health"
    while time.monotonic() < deadline:
        code = process.poll()
        if code is not None:
            raise RuntimeError(f"API process exited before readiness ({code})")
        try:
            with opener(health_url, timeout=2):
                return
        except Exception:
            sleep(1)
    raise TimeoutError(f"PrepCompass API did not become healthy within {timeout_seconds} seconds")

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
        ensure_data_directories()
        specs = build_process_specs()
        name, command, overrides = specs[0]
        environment = os.environ.copy()
        environment.update(overrides)
        print(f"Starting staging process: {name}", flush=True)
        api_process = popen(command, env=environment)
        children.append((name, api_process))
        api_port = command[command.index("--port") + 1]
        wait_for_api_ready(api_process, api_port)

        for name, command, overrides in specs[1:]:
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
