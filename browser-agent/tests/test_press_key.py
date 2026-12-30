"""Extra actions, 1 of 6: press_key. The last test needs REAL_CHROME=1."""
import os
from types import SimpleNamespace

import pytest
from anthropic.types import Message
from websockets.sync.client import connect

import agent.act as act
import agent.loop as loop
from agent.cdp.cdp_client import CDP, evaluate, new_tab
from agent.env.container import wait_ready_sync
from agent.plan import parse_action
from agent.types import Action, Observation

PAGE = Observation(step=0, url="https://shop.test", title="Shop", loader_id="L", ax_text="",
                   elements={}, screenshot_png=b"", taken_at=0.0)
ENTER = Action("press_key", text="Enter", reason="search")


@pytest.mark.parametrize("key, number, text", [
    ("Enter", 13, "\r"), ("Tab", 9, "\t"), ("Escape", 27, ""), ("Backspace", 8, ""),
])
def test_act_presses_then_releases(key, number, text):
    sent = []

    def call(method, session_id=None, **params):
        assert (method, session_id) == ("Input.dispatchKeyEvent", "TAB")
        sent.append(params)
        return {}

    act.press_key(SimpleNamespace(call=call), "TAB", key)
    assert [p["type"] for p in sent] == ["keyDown", "keyUp"]
    for p in sent:
        assert (p["key"], p["code"], p["windowsVirtualKeyCode"]) == (key, key, number)
    assert sent[0].get("text", "") == text


def test_plan_understands_press_key():
    message = Message.model_validate({
        "id": "m", "type": "message", "role": "assistant", "model": "fake",
        "stop_reason": "tool_use", "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
        "content": [{"type": "tool_use", "id": "t", "name": "press_key",
                     "input": {"key": "Enter", "reason": "search"}}],
    })
    assert parse_action(message, PAGE) == ENTER


def test_execute_needs_no_element(monkeypatch):
    log = []
    monkeypatch.setattr(loop, "press_key", lambda cdp, tab, key: log.append(key))
    loop.execute("CDP", "TAB", ENTER, PAGE)
    assert log == ["Enter"]


def test_run_writes_the_key_in_the_history(monkeypatch):
    seen = []

    def fake_decide(client, task, obs, history):
        seen.append(list(history))
        return ENTER if len(seen) == 1 else Action("done", text="ok")

    monkeypatch.setattr("time.sleep", lambda seconds: None)
    monkeypatch.setattr(loop, "observe", lambda cdp, tab, step: PAGE)
    monkeypatch.setattr(loop, "decide", fake_decide)
    monkeypatch.setattr(loop, "execute", lambda *args: None)
    assert loop.run("CLIENT", "CDP", "TAB", "task") == "ok"
    [line] = seen[1]
    for needed in ("press_key", "Enter", "page changed"):
        assert needed in line


@pytest.mark.skipif("REAL_CHROME" not in os.environ, reason="set REAL_CHROME=1 to run")
def test_enter_submits_a_form_real_chrome():
    with connect(wait_ready_sync("http://127.0.0.1:9223"), max_size=50 * 1024 * 1024) as ws:
        cdp = CDP(ws)
        tab = new_tab(cdp)
        evaluate(cdp, tab, "document.body.innerHTML = '<form><input></form>';"
                 "document.querySelector('form').onsubmit = () => { document.title = 'Sent'; return false };"
                 "document.querySelector('input').focus()")
        act.press_key(cdp, tab, "Enter")
        title = evaluate(cdp, tab, "document.title")
        cdp.call("Page.close", tab)
    assert title == "Sent"
