import json
from websockets.sync.client import connect

class CDP:
    def __init__(self, ws):
        self.ws = ws
        self.next_id = 0
        self.events: list[dict] = []

    def call(self, method: str, session_id: str | None  = None, **params) -> dict:
        self.next_id += 1
        message = {'method':method, 'id':self.next_id, 'params': params}
        if session_id:
            message['session_id'] = session_id
        self.ws.send(json.dumps(message))
        while True:
            reply = json.loads(self.ws.recv(timeout = 20))
            if reply.get('id') == message['id']:
                if 'error' in reply:
                    raise RuntimeError(reply['error']['message'])
                return reply['result']
            if 'method' in reply:
                self.events.append(reply)

def title_after_load(cdp:CDP, url:str) -> str:
    answer = cdp.call('Target.createTarget', url = 'about:blank')
    target_id = answer['targetId']
    attach = cdp.call('Target.attachToTarget', targetId = target_id, flatten = True)
    session_id = attach['sessionId']

    enable = cdp.call('Page.enable', session_id)
    navigate = cdp.call('Page.navigate', session_id, url = url)

    loaded = False 
    while not loaded:
        for event in cdp.events:
            if event['method'] == 'Page.loadEventFired':
                loaded = True
        if not loaded:
            reply = json.loads(cdp.ws.recv(timeout = 20))
            cdp.events.append(reply)
    title = cdp.call('Runtime.evaluate', session_id, expression = 'document.title')
    return title['result']['value']