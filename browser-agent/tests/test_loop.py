"""A6: the loop. Everything around it is faked: no Docker, no API key, no cost."""
from types import SimpleNamespace

import pytest

import agent.loop as loop
from agent.ground import StaleElement, TargetCovered
from agent.plan import BadDecision, decide
from agent.types import Action, ElementRef, Observation

EMAIL = ElementRef(9, "textbox", "Email")
CLICK = Action("click", target=9, reason="open it")
DONE = Action("done", text="5 euros", reason="found it")


def page(step):
    return Observation(step=step, url="https://shop.test", title="Shop", loader_id="L",
                       ax_text='[9] textbox "Email"', elements={9: EMAIL},
                       screenshot_png=b"x", taken_at=0.0)


@pytest.fixture
def world(monkeypatch):
    """choices: what the AI answers each step. problems: what execute raises each step."""
    w = SimpleNamespace(choices=[], problems=[], seen=[], histories=[], executed=[])

    def fake_decide(client, task, obs, history):
        assert task == "find the price"
        w.seen.append(obs.step)
        w.histories.append(list(history))
        choice = w.choices[len(w.seen) - 1]
        if isinstance(choice, Exception):
            raise choice
        return choice

    def fake_execute(cdp, tab, action, obs):
        assert action.kind != "done", "done must not be executed"
        w.executed.append(action)
        problem = w.problems[len(w.executed) - 1] if w.problems else None
        if problem:
            raise problem

    monkeypatch.setattr("time.sleep", lambda seconds: None)
    monkeypatch.setattr(loop, "observe", lambda cdp, tab, step: page(step))
    monkeypatch.setattr(loop, "decide", fake_decide)
    monkeypatch.setattr(loop, "execute", fake_execute)
    w.run = lambda max_steps=5: loop.run("CLIENT", "CDP", "TAB", "find the price", max_steps)
    return w


def test_acts_until_done_and_returns_the_answer(world):
    world.choices = [CLICK, CLICK, DONE]
    assert world.run() == "5 euros"
    assert world.executed == [CLICK, CLICK]


def test_looks_again_before_every_decision(world):
    world.choices = [CLICK, CLICK, DONE]
    world.run()
    assert world.seen == [0, 1, 2]


def test_stops_at_max_steps(world):
    world.choices = [CLICK] * 10
    assert world.run(max_steps=3) is None
    assert len(world.executed) == 3


def test_remembers_what_it_did(world):
    world.choices = [CLICK, DONE]
    world.run()
    assert world.histories[0] == []
    [line] = world.histories[1]
    for needed in ("click", "Email", "page changed"):  # the name: IDs mean nothing on a new page
        assert needed in line


@pytest.mark.parametrize("problem", [
    StaleElement("node is gone"), TargetCovered("a banner covers it"), RuntimeError("Chrome said no"),
])
def test_failed_action_is_told_to_the_ai(world, problem):
    world.choices, world.problems = [CLICK, DONE], [problem]
    assert world.run() == "5 euros"
    [line] = world.histories[1]
    assert "failed" in line and str(problem) in line and "worked" not in line


def test_bad_decision_is_told_to_the_ai(world):
    world.choices = [BadDecision("element 999 is not on this page"), DONE]
    assert world.run() == "5 euros"
    [line] = world.histories[1]
    assert "element 999 is not on this page" in line
    assert world.executed == []


def test_execute_click_grounds_first(monkeypatch):
    log = []
    monkeypatch.setattr(loop, "resolve_point", lambda c, t, el: log.append(("point", el)) or (10, 20))
    monkeypatch.setattr(loop, "check_not_covered", lambda c, t, el, x, y: log.append(("covered?", x, y)))
    monkeypatch.setattr(loop, "click", lambda c, t, x, y: log.append(("click", x, y)))
    loop.execute("CDP", "TAB", CLICK, page(0))
    assert log == [("point", EMAIL), ("covered?", 10, 20), ("click", 10, 20)]


def test_execute_type_text(monkeypatch):
    log = []
    monkeypatch.setattr(loop, "type_text", lambda c, t, el, text: log.append((el, text)))
    loop.execute("CDP", "TAB", Action("type_text", target=9, text="hi"), page(0))
    assert log == [(EMAIL, "hi")]


def test_decide_sends_the_history():
    sent = []

    def create(**request):
        sent.append(request)
        return SimpleNamespace(stop_reason="end_turn", content=[])

    client = SimpleNamespace(messages=SimpleNamespace(create=create))
    with pytest.raises(BadDecision):
        decide(client, "find the price", page(1), ["1. click Email: failed"])
    text = "".join(b.get("text", "") for b in sent[0]["messages"][0]["content"])
    assert "1. click Email: failed" in text
