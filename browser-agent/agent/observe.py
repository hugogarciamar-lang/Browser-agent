import base64, time
from agent.cdp.cdp_client import CDP, evaluate
from agent.types import ElementRef, Observation

INTERACTIVE_ROLES: set[str] = {
    'button', 'link',
    'textbox', 'searchbox', 'spinbutton', 'slider',
    'checkbox', 'radio', 'switch',
    'combobox', 'listbox', 'option',
    'menuitem', 'menuitemcheckbox', 'menuitemradio',
    'tab', 'treeitem',
}

def take_screenshot(cdp: CDP, session_id: str) -> bytes:
    screenshot = cdp.call('Page.captureScreenshot', session_id, format = 'png') 
    return base64.b64decode(screenshot['data'])

def get_page_info(cdp: CDP, session_id: str) -> dict:
    reply = cdp.call('Page.getFrameTree', session_id)
    frame = reply['frameTree']['frame']
    return {
        'url': frame['url'],
        'title': evaluate(cdp, session_id, "document.title"),
        'loader_id': frame['loaderId'],
    }

def get_ax_snapshot(cdp: CDP, session_id: str) -> tuple[str, dict[int, ElementRef]]:
    elements = {}
    lines = []
    tree = cdp.call('Accessibility.getFullAXTree', session_id)
    nodes = tree['nodes']
    for node in nodes:
        if node['ignored']:
            continue
        role = node.get('role', {}).get('value')
        if role not in INTERACTIVE_ROLES:
            continue
        if 'backendDOMNodeId' not in node:
            continue
        backend_id = node['backendDOMNodeId']
        name = node.get('name', {}).get('value', '')
        lines.append(f'[{backend_id}] {role} "{name}"')
        elements[backend_id] = ElementRef(backend_id, role, name)
    return '\n'.join(lines), elements

def observe(cdp: CDP, session_id: str, step: int) -> Observation:
    """Call the three above and build one Observation. taken_at = time.monotonic()."""
    info = get_page_info(cdp, session_id)
    ax_text, elements = get_ax_snapshot(cdp, session_id)
    screenshot = take_screenshot(cdp, session_id)
    return Observation (
        step = step,
        url = info['url'],
        title = info['title'],
        loader_id = info['loader_id'],
        ax_text = ax_text,
        elements = elements,
        screenshot_png = screenshot,
        taken_at = time.monotonic()
    )
