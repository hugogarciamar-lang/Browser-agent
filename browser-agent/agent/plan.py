from anthropic.types import Message
from agent.types import Observation, Action


class BadDecision(Exception):
    pass

def parse_action(message: Message, obs: Observation) -> Action:
    if message.stop_reason != 'tool_use':
        raise BadDecision(f'the reply stopped because of {message.stop_reason}, not tool_use')

    valid = []
    for cont in message.content:
        if cont.type == 'tool_use':
            valid.append(cont)

    if len(valid) != 1:
        raise BadDecision(f'expected exactly 1 tool call, got {len(valid)}')

    name = valid[0].name
    fields = valid[0].input

    
    try:
        if name == 'done':
            return Action(kind = name, text = fields['text'], reason = fields['reason'])

        if name not in ('click', 'type_text'):
            raise BadDecision(f'unknown tool: {name}')

        target = fields['element_id']
        if target not in obs.elements:
            raise BadDecision(f'element {target} is not on this page')

        if name == 'click':
            return Action(kind = name, target = target, reason = fields['reason'])
        return Action(kind = name, target = target, text = fields['text'], reason = fields['reason'])
    except KeyError as error:
        raise BadDecision(f'{name} is missing the field {error}') from error
