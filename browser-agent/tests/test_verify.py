"""A7 stage 1: did the page change? Only the last test needs Chrome."""
import os
from dataclasses import replace

import pytest
from websockets.sync.client import connect

from agent.act import type_text
from agent.cdp.cdp_client import CDP, evaluate, new_tab
from agent.env.container import wait_ready_sync
from agent.observe import observe
from agent.verify import PageProbe, probe, what_changed

BEFORE = PageProbe(url="https://shop.test", loader_id="L1", text="Shop", fields="", scroll_y=0)


def test_identical_probes_mean_no_change():
    assert what_changed(BEFORE, replace(BEFORE)) == "no change"


@pytest.mark.parametrize("difference", [
    {"text": "Shop. Added to cart"}, {"fields": "Oslo"}, {"scroll_y": 500},
])
def test_same_page_but_something_moved(difference):
    assert what_changed(BEFORE, replace(BEFORE, **difference)) == "page changed"


@pytest.mark.parametrize("difference", [
    {"url": "https://shop.test/cart"},  # some sites swap the url without loading a new page
    {"loader_id": "L2"},                # a reload: same url, new page
    {"url": "https://shop.test/cart", "loader_id": "L2", "text": "Cart"},
])
def test_new_page_wins_over_page_changed(difference):
    assert what_changed(BEFORE, replace(BEFORE, **difference)) == "new page"


@pytest.mark.skipif("REAL_CHROME" not in os.environ, reason="set REAL_CHROME=1 to run")
def test_probe_sees_what_observe_misses_real_chrome():
    with connect(wait_ready_sync("http://127.0.0.1:9223"), max_size=50 * 1024 * 1024) as ws:
        cdp = CDP(ws)
        tab = new_tab(cdp)
        try:
            evaluate(cdp, tab, """document.body.innerHTML =
                '<input aria-label=Search><div style="height:5000px">long page</div>'""")
            box = next(iter(observe(cdp, tab, step=0).elements.values()))
            start = probe(cdp, tab)
            assert what_changed(start, probe(cdp, tab)) == "no change"

            type_text(cdp, tab, box, "Oslo")
            typed = probe(cdp, tab)
            assert typed.fields == "Oslo"
            assert what_changed(start, typed) == "page changed"

            evaluate(cdp, tab, "window.scrollTo(0, 500)")
            scrolled = probe(cdp, tab)
            assert scrolled.scroll_y == 500
            assert what_changed(typed, scrolled) == "page changed"
        finally:
            cdp.call("Page.close", tab)
