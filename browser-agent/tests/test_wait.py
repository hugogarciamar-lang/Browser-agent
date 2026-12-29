"""Extra actions, 6 of 6: wait. No Chrome needed: it sends nothing."""
import pytest
from anthropic.types import Message

import agent.act as act
import agent.loop as loop
from agent.plan import parse_action
from agent.types import Action, Observation

PAGE = Observation(step=0, url="https://shop.test", title="Shop", loader_id="L", ax_text="",
                   elements={}, screenshot_png=b"", taken_at=0.0)
WAIT = Action("wait", reason="still loading")


def test_act_sleeps_once_for_a_few_seconds(monkeypatch):
    slept = []
    monkeypatch.setattr("time.sleep", slept.append)
    act.wait()
    [seconds] = slept
    assert 1 <= seconds <= 10


def test_plan_understands_wait():
    message = Message.model_validate({
        "id": "m", "type": "message", "role": "assistant", "model": "fake",
        "stop_reason": "tool_use", "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
        "content": [{"type": "tool_use", "id": "t", "name": "wait",
                     "input": {"reason": "still loading"}}],
    })
    assert parse_action(message, PAGE) == WAIT


def test_execute_waits(monkeypatch):
    log = []
    monkeypatch.setattr(loop, "wait", lambda: log.append("waited"))
    loop.execute("CDP", "TAB", WAIT, PAGE)
    assert log == ["waited"]


def test_an_agent_that_only_waits_still_stops(monkeypatch):
    waits = []
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    monkeypatch.setattr(loop, "observe", lambda cdp, tab, step: PAGE)
    monkeypatch.setattr(loop, "decide", lambda client, task, obs, history: WAIT)
    monkeypatch.setattr(loop, "wait", lambda: waits.append(1))
    assert loop.run("CLIENT", "CDP", "TAB", "task", max_steps=4) is None
    assert len(waits) == 4
