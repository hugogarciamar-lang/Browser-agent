"""A4: ground. The fake tests need no Docker; the last one needs REAL_CHROME=1."""
import os

import pytest
from websockets.sync.client import connect

from agent.cdp.cdp_client import CDP, evaluate, new_tab
from agent.env.container import wait_ready_sync
from agent.ground import StaleElement, resolve_point
from agent.observe import observe
from agent.types import ElementRef

PAY = ElementRef(7, "button", "Pay now")
QUAD = [8, 613, 208, 613, 208, 663, 8, 663]  # 4 corners: x, y, x, y, ...


class FakeCDP:
    """Like Chrome: the box is only on screen after scrolling to it."""

    def __init__(self, broken=None):
        self.broken = broken
        self.scrolled = False

    def call(self, method, session_id=None, **params):
        assert session_id == "TAB", f"{method} was sent without the tab's session_id"
        assert params == {"backendNodeId": 7}
        if method == self.broken:
            raise RuntimeError("Node is detached from document")
        if method == "DOM.scrollIntoViewIfNeeded":
            self.scrolled = True
            return {}
        assert method == "DOM.getBoxModel", f"unexpected call {method}"
        shift = 0 if self.scrolled else 2395
        quad = [n + shift if i % 2 else n for i, n in enumerate(QUAD)]
        return {"model": {"content": quad, "border": quad, "width": 200, "height": 50}}


def test_point_is_the_centre_after_scrolling():
    assert resolve_point(FakeCDP(), "TAB", PAY) == (108, 638)


@pytest.mark.parametrize("method", ["DOM.scrollIntoViewIfNeeded", "DOM.getBoxModel"])
def test_missing_element_is_stale(method):
    with pytest.raises(StaleElement):
        resolve_point(FakeCDP(broken=method), "TAB", PAY)


@pytest.mark.skipif("REAL_CHROME" not in os.environ, reason="set REAL_CHROME=1 to run")
def test_point_real_chrome():
    with connect(wait_ready_sync("http://127.0.0.1:9223"), max_size=50 * 1024 * 1024) as ws:
        cdp = CDP(ws)
        tab = new_tab(cdp)
        evaluate(cdp, tab, "document.body.innerHTML = "
                 "'<div style=\"height:3000px\"></div><button>Pay now</button>'")
        el = next(iter(observe(cdp, tab, step=0).elements.values()))
        x, y = resolve_point(cdp, tab, el)
        hit = evaluate(cdp, tab, f"document.elementFromPoint({x}, {y})?.textContent")
        evaluate(cdp, tab, "document.body.innerHTML = '<button>Pay now</button>'")
        with pytest.raises(StaleElement):  # same look, different element
            resolve_point(cdp, tab, el)
        cdp.call("Page.close", tab)
    assert hit == "Pay now"
