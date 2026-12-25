"""wait_ready_sync against a small fake server, so no Docker is needed."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from agent.env.container import wait_ready_sync

WS_URL = "ws://127.0.0.1:9223/devtools/browser/fake"


@pytest.fixture
def fake_chrome():
    """Start a server that plays a list of behaviours, one per request.

    The last behaviour repeats forever. Yields a start(behaviours) function
    that returns (base_url, hits); hits grows by one per request.
    """
    servers = []

    def start(behaviours):
        hits = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                hits.append(self.path)
                what = behaviours[min(len(hits), len(behaviours)) - 1]
                if what == "drop":  # socat is up, Chrome is not: closes with no reply
                    return
                if what == "hang":  # accepts the connection, never answers
                    time.sleep(3)
                    return
                status, body = what
                self.send_response(status)
                self.end_headers()
                self.wfile.write(body.encode())

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        servers.append(server)
        return f"http://127.0.0.1:{server.server_port}", hits

    yield start
    for server in servers:
        server.shutdown()


READY = (200, json.dumps({"webSocketDebuggerUrl": WS_URL}))


def test_returns_ws_url_when_ready(fake_chrome):
    base_url, hits = fake_chrome([READY])
    assert wait_ready_sync(base_url, timeout=5) == WS_URL
    assert hits == ["/json/version"]


@pytest.mark.parametrize(
    "not_ready",
    ["drop", (500, "oops"), (200, "not json"), (200, "{}")],
    ids=["dropped", "http-500", "not-json", "no-ws-url"],
)
def test_keeps_trying_until_ready(fake_chrome, not_ready):
    base_url, hits = fake_chrome([not_ready, not_ready, READY])
    assert wait_ready_sync(base_url, timeout=10) == WS_URL
    assert len(hits) == 3


def test_gives_up_at_the_deadline(fake_chrome):
    base_url, _ = fake_chrome(["drop"])
    start = time.monotonic()
    with pytest.raises(TimeoutError):
        wait_ready_sync(base_url, timeout=1)
    assert time.monotonic() - start < 2


def test_one_hanging_request_cannot_break_the_deadline(fake_chrome):
    base_url, _ = fake_chrome(["hang"])
    start = time.monotonic()
    with pytest.raises(TimeoutError):
        wait_ready_sync(base_url, timeout=1)
    assert time.monotonic() - start < 2
