"""Extra actions, 2 of 6: scroll. The last test needs REAL_CHROME=1."""
import os
import time
from types import SimpleNamespace

import pytest
from anthropic.types import Message
from websockets.sync.client import connect

import agent.act as act
import agent.loop as loop
from agent.cdp.cdp_client import CDP, evaluate, new_tab
from agent.env.container import wait_ready_sync
from agent.plan import TOOLS, parse_action
from agent.types import Action, Observation

PAGE = Observation(step=0, url="https://shop.test", title="Shop", loader_id="L", ax_text="",
                   elements={}, screenshot_png=b"", taken_at=0.0)
DOWN = Action("scroll", text="down", reason="see more")


@pytest.mark.parametrize("direction, sign", [("down", 1), ("up", -1)])
def test_act_turns_the_wheel(direction, sign):
    sent = []

    def call(method, session_id=None, **params):
        assert (method, session_id) == ("Input.dispatchMouseEvent", "TAB")
        sent.append(params)
        return {}

    act.scroll(SimpleNamespace(call=call), "TAB", direction)
    [wheel] = sent
    assert wheel["type"] == "mouseWheel"
    assert wheel["x"] > 0 and wheel["y"] > 0
    assert wheel["deltaX"] == 0
    assert wheel["deltaY"] * sign >= 100  # down is positive, up is negative


def test_plan_offers_scroll():
    [tool] = [t for t in TOOLS if t["name"] == "scroll"]
    fields = tool["input_schema"]["properties"]
    assert set(fields) == {"direction", "reason"}
    assert set(fields["direction"]["enum"]) == {"up", "down"}


def test_plan_understands_scroll():
    message = Message.model_validate({
        "id": "m", "type": "message", "role": "assistant", "model": "fake",
        "stop_reason": "tool_use", "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
        "content": [{"type": "tool_use", "id": "t", "name": "scroll",
                     "input": {"direction": "down", "reason": "see more"}}],
    })
    assert parse_action(message, PAGE) == DOWN


def test_execute_needs_no_element(monkeypatch):
    log = []
    monkeypatch.setattr(loop, "scroll", lambda cdp, tab, direction: log.append(direction))
    loop.execute("CDP", "TAB", DOWN, PAGE)
    assert log == ["down"]


@pytest.mark.skipif("REAL_CHROME" not in os.environ, reason="set REAL_CHROME=1 to run")
def test_scroll_real_chrome():
    with connect(wait_ready_sync("http://127.0.0.1:9223"), max_size=50 * 1024 * 1024) as ws:
        cdp = CDP(ws)
        tab = new_tab(cdp)
        evaluate(cdp, tab, "document.body.innerHTML = '<div style=\"height:5000px\"></div>'")
        places = [evaluate(cdp, tab, "window.scrollY")]
        for direction in ("down", "up"):
            act.scroll(cdp, tab, direction)
            time.sleep(1)  # the page glides, it does not jump
            places.append(evaluate(cdp, tab, "window.scrollY"))
        cdp.call("Page.close", tab)
    start, after_down, after_up = places
    assert start == 0 and after_down > 0 and after_up == 0
