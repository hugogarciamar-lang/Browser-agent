from agent.cdp.cdp_client import CDP
from agent.types import ElementRef


class StaleElement(Exception):
   pass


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
