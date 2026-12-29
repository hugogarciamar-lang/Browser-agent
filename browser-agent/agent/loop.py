import time
from agent.cdp.cdp_client import CDP
from agent.types import Action, Observation
from anthropic import Anthropic
from agent.ground import resolve_point, check_not_covered
from agent.act import click, type_text

def execute(cdp: CDP, session_id: str, action: Action, obs: Observation) -> None:
    """Do one click or type_text. Never called with done.
    Click: find the point, check it isn't covered, then click.
    Let errors go up: run() handles them."""

    el = obs.elements[action.target]
    if action.kind == 'click':
        x, y = resolve_point(cdp, session_id, el)
        check_not_covered(cdp, session_id, el, x, y)
        click(cdp, session_id, x, y)
    elif action.kind == 'type_text':
        type_text(cdp, session_id, el, action.text)




def run(client: Anthropic, cdp: CDP, session_id: str, task: str, max_steps: int = 15) -> str | None:
    """Each step: wait, observe, decide, execute, add one line to the history.
    Return the text of done, or None when the steps run out.
    BadDecision, StaleElement, TargetCovered, RuntimeError: record and continue.
    Any other error: let it crash."""