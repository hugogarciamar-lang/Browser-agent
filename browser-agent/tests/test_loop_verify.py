"""A7 stage 2b: the history tells the AI what the action really did."""
import os
import time

import pytest
from websockets.sync.client import connect

import agent.loop as loop
import agent.verify as verify
from agent.cdp.cdp_client import CDP, evaluate, new_tab
from agent.env.container import wait_ready_sync
from agent.types import Action, ElementRef, Observation

BUY = ElementRef(9, "button", "Buy")
PAGE = Observation(step=0, url="https://shop.test", title="Shop", loader_id="L", ax_text="",
                   elements={9: BUY}, screenshot_png=b"", taken_at=0.0)


def run_one_click(monkeypatch, execute, result="no change"):
    """One click, then done. Returns the order of events and what the AI was told."""
    log, told = [], []

    def fake_decide(client, task, obs, history):
        told.append(list(history))
        return Action("click", target=9, reason="buy it") if len(told) == 1 else Action("done", text="ok")

    def fake_execute(*args):
        log.append("execute")
        execute()

    def fake_wait_for_change(cdp, tab, before):
        assert before == "THE PROBE FROM BEFORE"
        log.append("wait_for_change")
        return result

    monkeypatch.setattr("time.sleep", lambda seconds: None)
    monkeypatch.setattr(loop, "observe", lambda cdp, tab, step: PAGE)
    monkeypatch.setattr(loop, "decide", fake_decide)
    monkeypatch.setattr(loop, "execute", fake_execute)
    monkeypatch.setattr(loop, "probe", lambda cdp, tab: log.append("probe") or "THE PROBE FROM BEFORE")
    monkeypatch.setattr(loop, "wait_for_change", fake_wait_for_change)
    assert loop.run("CLIENT", "CDP", "TAB", "task") == "ok"
    [line] = told[1]
    return log, line


def test_probe_then_act_then_look_again(monkeypatch):
    log, _ = run_one_click(monkeypatch, lambda: None)
    assert log == ["probe", "execute", "wait_for_change"]


@pytest.mark.parametrize("result", ["no change", "page changed", "new page", "could not check"])
def test_history_says_what_happened(monkeypatch, result):
    _, line = run_one_click(monkeypatch, lambda: None, result)
    for needed in ("click", "Buy", result, "buy it"):
        assert needed in line
    assert "worked" not in line


def test_failed_action_is_still_a_failure(monkeypatch):
    def broken():
        raise RuntimeError("Chrome said no")

    log, line = run_one_click(monkeypatch, broken)
    assert log == ["probe", "execute"]  # it never happened, so there is nothing to wait for
    assert "failed" in line and "Chrome said no" in line


@pytest.mark.skipif("REAL_CHROME" not in os.environ, reason="set REAL_CHROME=1 to run")
def test_dead_button_and_working_button_real_chrome(monkeypatch):
    told = []

    def fake_decide(client, task, obs, history):
        told.append(list(history))
        if len(told) == 3:
            return Action("done", text="ok")
        wanted = ["Dead", "Buy"][len(told) - 1]
        [target] = [i for i, el in obs.elements.items() if el.name == wanted]
        return Action("click", target=target, reason="try it")

    real_sleep = time.sleep
    monkeypatch.setattr("time.sleep", lambda seconds: real_sleep(min(seconds, 0.2)))
    monkeypatch.setattr(loop, "decide", fake_decide)
    monkeypatch.setattr(loop, "probe", verify.probe)
    monkeypatch.setattr(loop, "wait_for_change", verify.wait_for_change)
    with connect(wait_ready_sync("http://127.0.0.1:9223"), max_size=50 * 1024 * 1024) as ws:
        cdp = CDP(ws)
        tab = new_tab(cdp)
        try:
            evaluate(cdp, tab, """document.body.innerHTML =
                '<button>Dead</button><button id=b>Buy</button><p id=p>Cart: 0</p>';
                b.onclick = () => setTimeout(() => { p.textContent = 'Cart: 1' }, 600); 0""")
            assert loop.run("CLIENT", cdp, tab, "task") == "ok"
        finally:
            cdp.call("Page.close", tab)
    dead, buy = told[2]
    assert "Dead" in dead and "no change" in dead
    assert "Buy" in buy and "page changed" in buy
