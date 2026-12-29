"""Extra actions, 5 of 6: select_option. The last test needs REAL_CHROME=1."""
import os
from types import SimpleNamespace

import pytest
from anthropic.types import Message
from websockets.sync.client import connect

import agent.act as act
import agent.loop as loop
from agent.cdp.cdp_client import CDP, evaluate, new_tab
from agent.env.container import wait_ready_sync
from agent.observe import observe
from agent.plan import BadDecision, parse_action
from agent.types import Action, ElementRef, Observation

SIZE = ElementRef(6, "combobox", "Size")
PAGE = Observation(step=0, url="https://shop.test", title="Shop", loader_id="L",
                   ax_text='[6] combobox "Size"', elements={6: SIZE}, screenshot_png=b"", taken_at=0.0)
CHOOSE = Action("select_option", target=6, text="Large", reason="my size")


def fake_chrome(problem):
    sent = []

    def call(method, session_id=None, **params):
        assert session_id == "TAB", f"{method} was sent without the tab's session_id"
        sent.append((method, params))
        if method == "DOM.resolveNode":
            return {"object": {"objectId": "OBJ"}}
        return {"result": {"type": "string", "value": problem}}

    return SimpleNamespace(call=call, sent=sent)


def test_act_runs_the_javascript_on_the_dropdown():
    cdp = fake_chrome("")
    act.select_option(cdp, "TAB", SIZE, "Large")
    [(first, node), (second, run)] = cdp.sent
    assert (first, node) == ("DOM.resolveNode", {"backendNodeId": 6})
    assert second == "Runtime.callFunctionOn"
    assert run["objectId"] == "OBJ"
    assert run["functionDeclaration"] == act.SELECT_OPTION
    assert run["arguments"] == [{"value": "Large"}]
    assert run["returnByValue"] is True


def test_act_reports_the_problem():
    with pytest.raises(RuntimeError, match="choose one of: Small, Medium"):
        act.select_option(fake_chrome("no such option, choose one of: Small, Medium"), "TAB", SIZE, "Huge")


def reply(**fields):
    return Message.model_validate({
        "id": "m", "type": "message", "role": "assistant", "model": "fake",
        "stop_reason": "tool_use", "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
        "content": [{"type": "tool_use", "id": "t", "name": "select_option", "input": fields}],
    })


def test_plan_understands_select_option():
    assert parse_action(reply(element_id=6, option="Large", reason="my size"), PAGE) == CHOOSE


def test_plan_refuses_an_invented_id():
    with pytest.raises(BadDecision, match="999"):
        parse_action(reply(element_id=999, option="Large", reason="my size"), PAGE)


def test_execute_passes_the_element_and_the_option(monkeypatch):
    log = []
    monkeypatch.setattr(loop, "select_option", lambda cdp, tab, el, option: log.append((el, option)))
    loop.execute("CDP", "TAB", CHOOSE, PAGE)
    assert log == [(SIZE, "Large")]


@pytest.mark.skipif("REAL_CHROME" not in os.environ, reason="set REAL_CHROME=1 to run")
def test_select_option_real_chrome():
    with connect(wait_ready_sync("http://127.0.0.1:9223"), max_size=50 * 1024 * 1024) as ws:
        cdp = CDP(ws)
        tab = new_tab(cdp)
        try:
            evaluate(cdp, tab, "document.body.innerHTML = '<select aria-label=Size><option>Small</option>"
                     "<option value=L>Large</option></select><button>Buy</button>';"
                     "document.querySelector('select').onchange = e => { document.title = e.target.value }")
            elements = {el.name: el for el in observe(cdp, tab, step=0).elements.values()}
            act.select_option(cdp, tab, elements["Size"], "Large")
            assert evaluate(cdp, tab, "document.title") == "L"  # the page noticed the change
            with pytest.raises(RuntimeError, match="Small, Large"):
                act.select_option(cdp, tab, elements["Size"], "Huge")
            with pytest.raises(RuntimeError):
                act.select_option(cdp, tab, elements["Buy"], "Large")
        finally:
            cdp.call("Page.close", tab)
