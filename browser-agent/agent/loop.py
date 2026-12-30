from agent.cdp.cdp_client import CDP
from agent.types import Action, Observation
from anthropic import Anthropic
from agent.ground import resolve_point, check_not_covered
from agent.act import click, type_text, press_key, scroll, go_back, open_url, select_option, wait

from agent.observe import observe
from agent.plan import decide, BadDecision
from agent.ground import StaleElement, TargetCovered

from agent.verify import probe, wait_for_change

import time

def execute(cdp: CDP, session_id: str, action: Action, obs: Observation) -> None:
    if action.kind == 'press_key':
        press_key(cdp, session_id, action.text)
        return
    
    if action.kind == 'scroll':
        scroll(cdp, session_id, action.text)
        return

    if action.kind == 'go_back':
        go_back(cdp, session_id)
        return
    
    if action.kind == 'open_url':
        open_url(cdp, session_id, action.text)
        return
    
    if action.kind == 'wait':
        wait()
        return
    
    el = obs.elements[action.target]
    if action.kind == 'click':
        x, y = resolve_point(cdp, session_id, el)
        check_not_covered(cdp, session_id, el, x, y)
        click(cdp, session_id, x, y)
    elif action.kind == 'type_text':
        type_text(cdp, session_id, el, action.text)

    elif action.kind == 'select_option':
        select_option(cdp, session_id, el, action.text)



def run(client: Anthropic, cdp: CDP, session_id: str, task: str, max_steps: int = 15) -> str | None:
    history = []
    for step in range(max_steps):
        time.sleep(3)
        obs = observe(cdp, session_id, step)
        try:
            action = decide(client, task, obs, history)
        except BadDecision as error:
            history.append(f'bad decision: {error}')
            print(f'step {step}: {history[-1]}')
            continue

        if action.kind == 'done':
            return action.text

        if action.target is None:
            name = action.text or ''
        else:
            name = obs.elements[action.target].name
            if action.text:
                name = f'{name}: {action.text}'
        try:
            before = probe(cdp, session_id)
            execute(cdp, session_id, action, obs)
            result = wait_for_change(cdp, session_id, before)
            history.append(f'{action.kind} "{name}": {result}. Reason: {action.reason}')
        except (StaleElement, TargetCovered, RuntimeError) as error:
            history.append(f'{action.kind} "{name}": failed: {error}. Reason: {action.reason}')
        print(f'step {step}: {history[-1]}')

    return None
