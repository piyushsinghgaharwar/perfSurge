from __future__ import annotations

import socket
import threading
import time
from collections.abc import Iterator

import pytest
import uvicorn

from examples.demo_target.app import CHAOS, app


@pytest.fixture(scope="session")
def demo_target_url() -> Iterator[str]:
    """The real demo target, served by uvicorn on a free local port for the whole session."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning", lifespan="off"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        if time.monotonic() > deadline:
            raise RuntimeError("demo target did not start")
        time.sleep(0.01)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=10)


@pytest.fixture
def demo(demo_target_url: str) -> Iterator[str]:
    """Demo target with chaos switched off before and after the test."""
    CHAOS.latency_ms, CHAOS.error_rate = 0, 0.0
    yield demo_target_url
    CHAOS.latency_ms, CHAOS.error_rate = 0, 0.0
