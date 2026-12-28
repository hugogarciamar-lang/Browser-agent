from agent.cdp.cdp_client import CDP
from agent.types import ElementRef


class StaleElement(Exception):
   pass

class TargetCovered(Exception):
    pass

IS_ON_TOP = "function(x, y) { return this.contains(document.elementFromPoint(x, y)); }"

def resolve_point(cdp: CDP, session_id: str, el: ElementRef) -> tuple[float, float]:
    try:
        cdp.call('DOM.scrollIntoViewIfNeeded', session_id, backendNodeId = el.backend_node_id)
        reply = cdp.call('DOM.getBoxModel', session_id, backendNodeId = el.backend_node_id)
        corners = reply['model']['border']
        x = sum(corners[0::2]) / 4
        y = sum(corners[1::2]) / 4
    except RuntimeError as error:
        raise StaleElement(str(error)) from error
    return x, y

def check_not_covered(cdp: CDP, session_id: str, el: ElementRef, x: float, y: float) -> None:
    reply = cdp.call('DOM.resolveNode', session_id, backendNodeId = el.backend_node_id)
    object_id = reply['object']['objectId']
    answer = cdp.call('Runtime.callFunctionOn', session_id,
                  objectId = object_id,
                  functionDeclaration = IS_ON_TOP,
                  arguments = [{'value': x}, {'value': y}],
                  returnByValue = True)
    if not answer['result']['value']:
        raise TargetCovered(f'{el.role} "{el.name}" is covered at ({x}, {y})')
