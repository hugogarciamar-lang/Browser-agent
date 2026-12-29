from agent.cdp.cdp_client import CDP
from agent.types import ElementRef

KEYS = {'Enter': (13, '\r'), 'Tab': (9, '\t'), 'Escape': (27, ''), 'Backspace': (8, '')}


def click(cdp: CDP, session_id: str, x: float, y: float) -> None:
    cdp.call('Input.dispatchMouseEvent', session_id, type = 'mousePressed', x = x, y = y, button = 'left', clickCount = 1)
    cdp.call('Input.dispatchMouseEvent', session_id, type = 'mouseReleased', x = x, y = y, button = 'left', clickCount = 1)

def type_text(cdp: CDP, session_id: str, el: ElementRef, text: str) -> None:
    cdp.call('DOM.focus', session_id, backendNodeId = el.backend_node_id)
    cdp.call('Input.insertText', session_id, text = text)

def press_key(cdp: CDP, session_id: str, key: str) -> None:
    number, text = KEYS[key]
    cdp.call('Input.dispatchKeyEvent', session_id, type = 'keyDown', key = key, code = key, windowsVirtualKeyCode = number, text = text)
    cdp.call('Input.dispatchKeyEvent', session_id, type = 'keyUp', key = key, code = key, windowsVirtualKeyCode = number)

def scroll(cdp: CDP, session_id: str, direction: str) -> None:
    if direction == 'down':
        amount = 500
    else:
        amount = -500
    cdp.call('Input.dispatchMouseEvent', session_id, type = 'mouseWheel', x = 400, y = 300, deltaX = 0, deltaY = amount)

def go_back(cdp: CDP, session_id: str) -> None:
    history = cdp.call('Page.getNavigationHistory', session_id)
    current = history['currentIndex']
    if current == 0:
        raise RuntimeError("Previous page doesn't exist")
    previous = history['entries'][current - 1]
    if previous['url'] == 'about:blank':
        raise RuntimeError("Previous page doesn't exist")
    cdp.call('Page.navigateToHistoryEntry', session_id, entryId = previous['id'])

def open_url(cdp: CDP, session_id: str, url: str) -> None:
    if not(url.startswith('https://') or url.startswith('http://')):
        raise RuntimeError(f'{url} is not valid, it must start with https://')
    answer = cdp.call('Page.navigate', session_id, url = url)
    if 'errorText' in answer:
        raise RuntimeError(answer['errorText'])