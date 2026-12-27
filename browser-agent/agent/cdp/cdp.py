import json, time
from websockets.sync.client import connect

class CDP:
    def __init__(self, ws):
        self.ws = ws
        self.next_id = 0
        self.events: list[dict] = []

    def call(self, method: str, session_id: str | None = None, **params) -> dict:
        self.next_id += 1
        message = {'method': method, 'id': self.next_id, 'params': params}
        if session_id:
            message['sessionId'] = session_id
        self.ws.send(json.dumps(message))
        deadline = time.monotonic() + 20
        while time.monotonic < deadline:
            reply = json.loads(self.ws.recv(timeout = deadline - time.monotonic()))
            if reply.get('id') == message['id']:
                if 'error' in reply:
                    raise RuntimeError(reply['error']['message'])
                return reply['result']
            if 'method' in reply:
                self.events.append(reply)
        raise TimeoutError(f"{method} got no reply within 20s")

    def wait_for_event(self, method: str, session_id: str, timeout: float = 20.0) -> dict:
        deadline = time.monotonic() + timeout
        for event in self.events:
            if event.get('method') == method and event.get('sessionId') == session_id:
                self.events.remove(event)
                return event
        while time.monotonic() < deadline:
            mes = json.loads(self.ws.recv(timeout = deadline - time.monotonic()))
            if mes.get('method') == method and mes.get('sessionId') == session_id:
                return mes
            self.events.append(mes)
        raise TimeoutError(f"{method} never arrived within {timeout}s")

def new_tab(cdp: CDP) -> str:
    answer = cdp.call('Target.createTarget', url = 'about:blank')
    target_id = answer['targetId']
    attach = cdp.call('Target.attachToTarget', targetId = target_id, flatten = True)
    session_id = attach['sessionId']
    cdp.call('Page.enable', session_id)
    return session_id

def navigate(cdp: CDP, session_id: str, url: str) -> None:
    kept = []
    for event in cdp. events:
        if not (event.get('method') == 'Page.loadEventFired' and event.get('sessionId') == session_id):
            kept.append(event)
    cdp.events = kept
    navigate = cdp.call('Page.navigate', session_id, url = url)
    if 'errorText' in navigate:
        raise RuntimeError(f"could not open {url}: {navigate['errorText']}")
    cdp.wait_for_event('Page.loadEventFired', session_id)

def evaluate(cdp: CDP, session_id: str, expression: str):
    element = cdp.call('Runtime.evaluate', session_id = session_id, expression = expression, returnByValue = True)
    if 'exceptionDetails' in element:
        raise RuntimeError(f"JavaScript failed {expression}: {element['exceptionDetails']}")
    return element['result'].get('value')