"""A3: observe. The fake tests need no Docker; the last one needs REAL_CHROME=1."""
import base64
import dataclasses
import json
import os

import pytest
from websockets.sync.client import connect

from agent.cdp.cdp_client import CDP, evaluate, new_tab
from agent.env.container import wait_ready_sync
from agent.observe import get_ax_snapshot, get_page_info, observe, take_screenshot
from agent.types import ElementRef

PNG = b"\x89PNG\r\n\x1a\n" + b"fake pixels"


def node(backend_id, role, name):
    return {
        "nodeId": str(backend_id),
        "ignored": False,
        "role": {"type": "role", "value": role},
        "name": {"type": "computedString", "value": name},
        "backendDOMNodeId": backend_id,
    }


NODES = [
    node(1, "RootWebArea", "Shop"),
    {"nodeId": "2", "ignored": True, "backendDOMNodeId": 2},  # no role, no name
    node(6, "heading", "Cart"),
    node(7, "button", "Pay now"),
    node(17, "StaticText", "Pay now"),
    {"nodeId": "-1", "ignored": False, "role": {"value": "InlineTextBox"}},  # no DOM id
    node(9, "button", ""),  # icon button: no name, still clickable
    node(10, "textbox", "Email"),
    node(12, "link", "Help"),
]


class FakeCDP:
    """Answers like Chrome, but only for the tab called 'TAB'."""

    replies = {
        "Accessibility.getFullAXTree": {"nodes": NODES},
        "Page.captureScreenshot": {"data": base64.b64encode(PNG).decode()},
        "Page.getFrameTree": {
            "frameTree": {"frame": {"id": "F", "loaderId": "L1", "url": "https://shop.test/"}}
        },
        "Runtime.evaluate": {"result": {"type": "string", "value": "Shop"}},
    }

    def call(self, method, session_id=None, **params):
        assert session_id == "TAB", f"{method} was sent without the tab's session_id"
        return self.replies[method]


def test_screenshot_is_decoded_png_bytes():
    assert take_screenshot(FakeCDP(), "TAB") == PNG


def test_page_info():
    assert get_page_info(FakeCDP(), "TAB") == {
        "url": "https://shop.test/", "title": "Shop", "loader_id": "L1",
    }


def test_ax_snapshot_keeps_only_interactive_nodes():
    _, elements = get_ax_snapshot(FakeCDP(), "TAB")
    assert elements == {
        7: ElementRef(7, "button", "Pay now"),
        9: ElementRef(9, "button", ""),
        10: ElementRef(10, "textbox", "Email"),
        12: ElementRef(12, "link", "Help"),
    }


def test_ax_text_is_one_line_per_element():
    text, _ = get_ax_snapshot(FakeCDP(), "TAB")
    assert text.splitlines() == [
        '[7] button "Pay now"', '[9] button ""', '[10] textbox "Email"', '[12] link "Help"',
    ]


def test_observe_puts_it_together_and_is_frozen():
    obs = observe(FakeCDP(), "TAB", step=3)
    assert (obs.step, obs.url, obs.title, obs.loader_id) == (3, "https://shop.test/", "Shop", "L1")
    assert obs.screenshot_png == PNG
    assert '[7] button "Pay now"' in obs.ax_text
    assert obs.elements[7].name == "Pay now"
    assert obs.taken_at > 0
    with pytest.raises(dataclasses.FrozenInstanceError):
        obs.step = 4


@pytest.mark.skipif("REAL_CHROME" not in os.environ, reason="set REAL_CHROME=1 to run")
def test_observe_real_chrome():
    ws_url = wait_ready_sync("http://127.0.0.1:9223", timeout=30)
    with connect(ws_url, max_size=50 * 1024 * 1024) as ws:
        cdp = CDP(ws)
        tab = new_tab(cdp)
        html = "<title>Shop</title><h1>Cart</h1><button>Pay now</button><a href=/x>Help</a>"
        evaluate(cdp, tab, f"document.documentElement.innerHTML = {json.dumps(html)}")
        obs = observe(cdp, tab, step=0)
        cdp.call("Page.close", tab)
    assert obs.title == "Shop"
    assert obs.screenshot_png.startswith(b"\x89PNG")
    assert [(e.role, e.name) for e in obs.elements.values()] == [("button", "Pay now"), ("link", "Help")]
