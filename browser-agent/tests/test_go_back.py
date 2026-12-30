"""Extra actions, 3 of 6: go_back. The last test needs REAL_CHROME=1."""
import os
import time
from types import SimpleNamespace

import pytest
from anthropic.types import Message
from websockets.sync.client import connect

import agent.act as act
import agent.loop as loop
from agent.cdp.cdp_client import CDP, evaluate, navigate, new_tab
from agent.env.container import wait_ready_sync
from agent.plan import parse_action
from agent.types import Action, Observation

PAGE = Observation(step=0, url="https://shop.test", title="Shop", loader_id="L", ax_text="",
                   elements={}, screenshot_png=b"", taken_at=0.0)
BACK = Action("go_back", reason="wrong page")
BLANK, SHOP, CART, PAY = [
    {"id": 32, "url": "about:blank"}, {"id": 34, "url": "https://shop.test"},
    {"id": 36, "url": "https://shop.test/cart"}, {"id": 38, "url": "https://shop.test/pay"},
]


def fake_chrome(entries, current):
    sent = []

    def call(method, session_id=None, **params):
        assert session_id == "TAB", f"{method} was sent without the tab's session_id"
        if method == "Page.getNavigationHistory":
            return {"currentIndex": current, "entries": entries}
        sent.append((method, params))
        return {}

    return SimpleNamespace(call=call, sent=sent)


@pytest.mark.parametrize("current, expected_id", [(2, 34), (3, 36)])
def test_act_opens_the_page_before_the_current_one(current, expected_id):
    cdp = fake_chrome([BLANK, SHOP, CART, PAY], current)
    act.go_back(cdp, "TAB")
    assert cdp.sent == [("Page.navigateToHistoryEntry", {"entryId": expected_id})]


@pytest.mark.parametrize("entries, current", [
    pytest.param([SHOP, CART], 0, id="nothing before"),
    pytest.param([BLANK, SHOP], 1, id="only the empty start page before"),
])
def test_act_refuses_when_there_is_no_previous_page(entries, current):
    cdp = fake_chrome(entries, current)
    with pytest.raises(RuntimeError):
        act.go_back(cdp, "TAB")
    assert cdp.sent == []


def test_plan_understands_go_back():
    message = Message.model_validate({
        "id": "m", "type": "message", "role": "assistant", "model": "fake",
        "stop_reason": "tool_use", "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
        "content": [{"type": "tool_use", "id": "t", "name": "go_back",
                     "input": {"reason": "wrong page"}}],
    })
    assert parse_action(message, PAGE) == BACK


def test_execute_needs_no_element(monkeypatch):
    log = []
    monkeypatch.setattr(loop, "go_back", lambda cdp, tab: log.append(tab))
    loop.execute("CDP", "TAB", BACK, PAGE)
    assert log == ["TAB"]


def test_run_does_not_write_none_in_the_history(monkeypatch):
    seen = []

    def fake_decide(client, task, obs, history):
        seen.append(list(history))
        return BACK if len(seen) == 1 else Action("done", text="ok")

    monkeypatch.setattr("time.sleep", lambda seconds: None)
    monkeypatch.setattr(loop, "observe", lambda cdp, tab, step: PAGE)
    monkeypatch.setattr(loop, "decide", fake_decide)
    monkeypatch.setattr(loop, "execute", lambda *args: None)
    loop.run("CLIENT", "CDP", "TAB", "task")
    [line] = seen[1]
    assert "go_back" in line and "page changed" in line and "None" not in line


@pytest.mark.skipif("REAL_CHROME" not in os.environ, reason="set REAL_CHROME=1 to run")
def test_go_back_real_chrome():
    with connect(wait_ready_sync("http://127.0.0.1:9223"), max_size=50 * 1024 * 1024) as ws:
        cdp = CDP(ws)
        tab = new_tab(cdp)
        try:
            for name in ("one", "two"):
                navigate(cdp, tab, f"data:text/html,<title>{name}</title>")
            act.go_back(cdp, tab)
            time.sleep(1)
            assert evaluate(cdp, tab, "document.title") == "one"
            with pytest.raises(RuntimeError):
                act.go_back(cdp, tab)
        finally:
            cdp.call("Page.close", tab)
