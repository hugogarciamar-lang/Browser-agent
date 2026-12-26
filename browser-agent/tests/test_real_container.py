"""Needs the real container: docker compose up -d"""
import os

import pytest
from websockets.sync.client import connect

from agent.cdp.cdp_client import CDP
from agent.env.container import wait_ready_sync


@pytest.mark.skipif("REAL_CHROME" not in os.environ, reason="set REAL_CHROME=1 to run")
def test_real_chrome_answers_cdp():
    ws_url = wait_ready_sync("http://127.0.0.1:9223", timeout=30)
    with connect(ws_url, max_size = 50 * 1024 *1024) as ws:
        assert "Chrome/" in CDP(ws).call("Browser.getVersion")["product"]
