import  base64
from agent.cdp.cdp_client import CDP
from agent.types import ElementRef, Observation

INTERACTIVE_ROLES: set[str]


def take_screenshot(cdp: CDP, session_id: str) -> bytes:
    """Page.captureScreenshot (format='png'). The reply's 'data' is base64: return real bytes."""
    screenshot = cdp.call('Page.captureScreenshot', session_id, format = 'png') 
    return base64.b64decode(screenshot['data'])

def get_page_info(cdp: CDP, session_id: str) -> dict:
    """Return {'url', 'title', 'loader_id'}.
    url and loaderId: Page.getFrameTree, under reply['frameTree']['frame'].
    title: your own evaluate() with document.title."""

def get_ax_snapshot(cdp: CDP, session_id: str) -> tuple[str, dict[int, ElementRef]]:
    """Accessibility.getFullAXTree, reply['nodes'].
    Skip ignored nodes, non-interactive roles, and nodes with no backendDOMNodeId.
    Return (text, elements). One text line per element: [7] button "Pay now"
    elements maps backend_node_id -> ElementRef."""

def observe(cdp: CDP, session_id: str, step: int) -> Observation:
    """Call the three above and build one Observation. taken_at = time.monotonic()."""