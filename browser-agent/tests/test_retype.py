"""Found by a real run: Oslo + Bergen became OsloBergen, and the AI forgot what it had typed."""
import os
from types import SimpleNamespace

import pytest
from websockets.sync.client import connect

import agent.act as act
import agent.loop as loop
from agent.cdp.cdp_client import CDP, evaluate, new_tab
from agent.env.container import wait_ready_sync
from agent.observe import observe
from agent.types import Action, ElementRef, Observation

SEARCH = ElementRef(9, "textbox", "Search")
PAGE = Observation(step=0, url="https://shop.test", title="Shop", loader_id="L", ax_text="",
                   elements={9: SEARCH}, screenshot_png=b"", taken_at=0.0)


def test_act_selects_the_old_text_before_typing():
    sent = []
    cdp = SimpleNamespace(call=lambda method, tab, **params: sent.append((method, params)) or {})
    act.type_text(cdp, "TAB", SEARCH, "Bergen")
    assert sent[0] == ("DOM.focus", {"backendNodeId": 9})
    assert sent[-1] == ("Input.insertText", {"text": "Bergen"})
    keys = [p for method, p in sent[1:-1] if method == "Input.dispatchKeyEvent"]
    assert [p["type"] for p in keys] == ["keyDown", "keyUp"]
    assert keys[0]["commands"] == ["selectAll"]
    assert all((p["key"], p["code"], p["modifiers"]) == ("a", "KeyA", 2) for p in keys)


@pytest.mark.parametrize("problem", [None, RuntimeError("Chrome said no")])
def test_history_says_what_was_typed_and_why(monkeypatch, problem):
    seen = []

    def fake_decide(client, task, obs, history):
        seen.append(list(history))
        if len(seen) == 1:
            return Action("type_text", target=9, text="Bergen", reason="Oslo has 700000 people")
        return Action("done", text="ok")

    def fake_execute(*args):
        if problem:
            raise problem

    monkeypatch.setattr("time.sleep", lambda seconds: None)
    monkeypatch.setattr(loop, "observe", lambda cdp, tab, step: PAGE)
    monkeypatch.setattr(loop, "decide", fake_decide)
    monkeypatch.setattr(loop, "execute", fake_execute)
    loop.run("CLIENT", "CDP", "TAB", "task")
    [line] = seen[1]
    for needed in ("type_text", "Search", "Bergen", "Oslo has 700000 people"):
        assert needed in line


@pytest.mark.skipif("REAL_CHROME" not in os.environ, reason="set REAL_CHROME=1 to run")
def test_typing_twice_keeps_only_the_last_real_chrome():
    with connect(wait_ready_sync("http://127.0.0.1:9223"), max_size=50 * 1024 * 1024) as ws:
        cdp = CDP(ws)
        tab = new_tab(cdp)
        try:
            evaluate(cdp, tab, "document.body.innerHTML = '<input aria-label=Search>'")
            box = next(iter(observe(cdp, tab, step=0).elements.values()))
            for text in ("Oslo", "Bergen"):
                act.type_text(cdp, tab, box, text)
            assert evaluate(cdp, tab, "document.querySelector('input').value") == "Bergen"
        finally:
            cdp.call("Page.close", tab)
