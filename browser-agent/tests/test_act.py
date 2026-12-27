"""A4: act. The fake test needs no Docker; the last one needs REAL_CHROME=1."""
import os

import pytest
from websockets.sync.client import connect

from agent.act import click
from agent.cdp.cdp_client import CDP, evaluate, new_tab
from agent.env.container import wait_ready_sync
from agent.ground import resolve_point
from agent.observe import observe


class FakeCDP:
    def __init__(self):
        self.sent = []

    def call(self, method, session_id=None, **params):
        assert session_id == "TAB", f"{method} was sent without the tab's session_id"
        assert method == "Input.dispatchMouseEvent"
        self.sent.append(params)
        return {}


def test_click_is_press_then_release_at_the_same_point():
    cdp = FakeCDP()
    click(cdp, "TAB", 108, 638)
    sent = [p for p in cdp.sent if p["type"] != "mouseMoved"]  # moving first is allowed
    assert [p["type"] for p in sent] == ["mousePressed", "mouseReleased"]
    for p in sent:
        assert (p["x"], p["y"], p["button"], p["clickCount"]) == (108, 638, "left", 1)


@pytest.mark.skipif("REAL_CHROME" not in os.environ, reason="set REAL_CHROME=1 to run")
def test_observe_ground_click_real_chrome():
    with connect(wait_ready_sync("http://127.0.0.1:9223"), max_size=50 * 1024 * 1024) as ws:
        cdp = CDP(ws)
        tab = new_tab(cdp)
        evaluate(cdp, tab, "document.body.innerHTML = '<div style=\"height:3000px\"></div>"
                 "<button onclick=\"document.title=`Paid`\">Pay now</button>'")
        el = next(iter(observe(cdp, tab, step=0).elements.values()))
        x, y = resolve_point(cdp, tab, el)
        click(cdp, tab, x, y)
        title = evaluate(cdp, tab, "document.title")
        cdp.call("Page.close", tab)
    assert title == "Paid"
