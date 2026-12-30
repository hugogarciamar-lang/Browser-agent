"""A7 stage 2a: give the page time to react. Only the last test needs Chrome."""
import os
import time
from dataclasses import replace

import pytest
from websockets.sync.client import connect

import agent.verify as verify
from agent.cdp.cdp_client import CDP, evaluate, new_tab
from agent.env.container import wait_ready_sync
from agent.verify import PageProbe, wait_for_change

BEFORE = PageProbe(url="https://shop.test", loader_id="L1", text="Shop", fields="", scroll_y=0)
CART = replace(BEFORE, text="Added to cart")
NEW_PAGE = replace(BEFORE, loader_id="L2")
LOADING = RuntimeError("the old page is gone, the new one is not ready")


@pytest.fixture
def pages(monkeypatch):
    """What each probe finds, in order. The last one repeats forever."""
    queue = []

    def fake_probe(cdp, tab):
        found = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(found, Exception):
            raise found
        return found

    monkeypatch.setattr(verify, "probe", fake_probe)
    return queue


@pytest.mark.parametrize("found, answer", [
    ([CART], "page changed"),
    ([BEFORE, BEFORE, CART], "page changed"),  # a slow page: the first look is too early
    ([LOADING, NEW_PAGE], "new page"),         # probing in the middle of a page load
    ([BEFORE], "no change"),
    ([LOADING], "could not check"),            # never managed to look: do not claim "no change"
])
def test_answer(pages, found, answer):
    pages.extend(found)
    assert wait_for_change("CDP", "TAB", BEFORE, timeout=1.0) == answer


def test_does_not_wait_when_the_page_already_changed(pages):
    pages.append(CART)
    start = time.monotonic()
    wait_for_change("CDP", "TAB", BEFORE, timeout=5.0)
    assert time.monotonic() - start < 1


def test_gives_up_after_the_timeout(pages):
    pages.append(BEFORE)
    start = time.monotonic()
    wait_for_change("CDP", "TAB", BEFORE, timeout=1.0)
    assert 0.7 < time.monotonic() - start < 2


@pytest.mark.skipif("REAL_CHROME" not in os.environ, reason="set REAL_CHROME=1 to run")
def test_slow_button_real_chrome():
    with connect(wait_ready_sync("http://127.0.0.1:9223"), max_size=50 * 1024 * 1024) as ws:
        cdp = CDP(ws)
        tab = new_tab(cdp)
        try:
            evaluate(cdp, tab, "document.body.innerHTML = '<p>Shop</p>'")
            before = verify.probe(cdp, tab)
            evaluate(cdp, tab, "setTimeout(() => { document.body.innerHTML = '<p>Added</p>' }, 600); 0")
            assert verify.what_changed(before, verify.probe(cdp, tab)) == "no change"  # too early!
            assert wait_for_change(cdp, tab, before) == "page changed"
        finally:
            cdp.call("Page.close", tab)
