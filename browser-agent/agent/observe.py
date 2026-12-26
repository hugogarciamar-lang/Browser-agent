import base64, time
from agent.cdp.cdp_client import CDP, evaluate
from agent.types import ElementRef, Observation

INTERACTIVE_ROLES: set[str] = {
    'button', 'link', 'textbox', 'searchbox', 'combobox',
        'checkbox',
    'radio', 'switch', 'slider', 'spinbutton', 'tab',
        'option',
    'listbox', 'menuitem', 'menuitemcheckbox',
        'menuitemradio',
}

def take_screenshot(cdp: CDP, session_id: str) -> bytes:
    screenshot = cdp.call('Page.captureScreenshot', session_id, format = 'png') 
    return base64.b64decode(screenshot['data'])

def get_page_info(cdp: CDP, session_id: str) -> dict:
    reply = cdp.call('Page.getFrameTree', session_id = session_id)
    frame = reply['frameTree']['frame']
    return {
        'url': frame['url'],
        'title': evaluate(cdp, session_id, 'document.title'),
        'loader_id': frame['loaderId'],
    }
def get_ax_snapshot(cdp: CDP, session_id: str) -> tuple[str, dict[int, ElementRef]]:
    reply = cdp.call('Accessibility.getFullAXTree', session_id)
    lines = []
    elements = {}
    for node in reply['nodes']:
        if node['ignored']:
            continue
        role = node['role']['value']
        if role not in INTERACTIVE_ROLES:
            continue
        if 'backendDOMNodeId' not in node:
            continue
        # only useful nodes get this far
        backend_id = node['backendDOMNodeId']
        name = node.get('name', {}).get('value', '')

        elements[backend_id] = ElementRef(backend_id, role, name)
        lines.append(f'[{backend_id}] {role} "{name}"')
    return '\n' .join(lines), elements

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
