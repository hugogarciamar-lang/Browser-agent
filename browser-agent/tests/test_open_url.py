"""Extra actions, 4 of 6: open_url. The last test needs REAL_CHROME=1."""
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
from agent.plan import parse_action
from agent.types import Action, Observation

PAGE = Observation(step=0, url="https://shop.test", title="Shop", loader_id="L", ax_text="",
                   elements={}, screenshot_png=b"", taken_at=0.0)
OPEN = Action("open_url", text="https://www.wikipedia.org", reason="start there")


def fake_chrome(answer):
    sent = []

    def call(method, session_id=None, **params):
        assert session_id == "TAB", f"{method} was sent without the tab's session_id"
        sent.append((method, params))
        return answer

    def wait_for_event(*args, **kwargs):
        raise TimeoutError("this page never finishes loading")

    return SimpleNamespace(call=call, wait_for_event=wait_for_event, events=[], sent=sent)


@pytest.mark.parametrize("url", ["https://www.wikipedia.org", "http://shop.test/cart"])
def test_act_opens_the_page(url):
    cdp = fake_chrome({"frameId": "F", "loaderId": "L"})
    act.open_url(cdp, "TAB", url)  # a page that never finishes loading must not crash the agent
    assert cdp.sent == [("Page.navigate", {"url": url})]


@pytest.mark.parametrize("url", [
    "wikipedia.org", "file:///etc/passwd", "chrome://settings", "javascript:alert(1)", "",
])
def test_act_refuses_anything_that_is_not_a_web_address(url):
    cdp = fake_chrome({})
    with pytest.raises(RuntimeError):
        act.open_url(cdp, "TAB", url)
    assert cdp.sent == []


def test_act_reports_a_page_that_does_not_open():
    cdp = fake_chrome({"frameId": "F", "errorText": "net::ERR_NAME_NOT_RESOLVED"})
    with pytest.raises(RuntimeError, match="ERR_NAME_NOT_RESOLVED"):
        act.open_url(cdp, "TAB", "https://no-such-site.test")


def test_plan_understands_open_url():
    message = Message.model_validate({
        "id": "m", "type": "message", "role": "assistant", "model": "fake",
        "stop_reason": "tool_use", "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
        "content": [{"type": "tool_use", "id": "t", "name": "open_url",
                     "input": {"url": "https://www.wikipedia.org", "reason": "start there"}}],
    })
    assert parse_action(message, PAGE) == OPEN


def test_execute_needs_no_element(monkeypatch):
    log = []
    monkeypatch.setattr(loop, "open_url", lambda cdp, tab, url: log.append(url))
    loop.execute("CDP", "TAB", OPEN, PAGE)
    assert log == ["https://www.wikipedia.org"]


@pytest.mark.skipif("REAL_CHROME" not in os.environ, reason="set REAL_CHROME=1 to run")
def test_open_url_real_chrome():
    inside = "http://127.0.0.1:9222/json/version"  # Chrome's own page, so no internet is needed
    with connect(wait_ready_sync("http://127.0.0.1:9223"), max_size=50 * 1024 * 1024) as ws:
        cdp = CDP(ws)
        tab = new_tab(cdp)
        try:
            act.open_url(cdp, tab, inside)
            time.sleep(1)
            assert evaluate(cdp, tab, "location.href") == inside
            with pytest.raises(RuntimeError):
                act.open_url(cdp, tab, "http://127.0.0.1:5999")  # nobody answers there
        finally:
            cdp.call("Page.close", tab)
