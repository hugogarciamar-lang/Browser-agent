from agent.cdp.cdp_client import CDP
from agent.types import ElementRef


def click(cdp: CDP, session_id: str, x: float, y: float) -> None:
    cdp.call('Input.dispatchMouseEvent', session_id, type = 'mousePressed', x = x, y = y, button = 'left', clickCount = 1)
    cdp.call('Input.dispatchMouseEvent', session_id, type = 'mouseReleased', x = x, y = y, button = 'left', clickCount = 1)

def type_text(cdp: CDP, session_id: str, el: ElementRef, text: str) -> None:
    cdp.call('DOM.focus', session_id, backendNodeId = el.backend_node_id)
    cdp.call('Input.insertText', session_id, text = text)
