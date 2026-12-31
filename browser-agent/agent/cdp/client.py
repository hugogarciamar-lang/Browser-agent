import asyncio, json


class AsyncCDP:
    def __init__(self, ws):
        self.ws = ws
        self.next_id = 0
        self.events: list[dict] = []
        self.pending = {}
        self.reader_task = None

    def start(self) -> None:
        self.reader_task = asyncio.create_task(self._reader())

    async def call(self, method: str, session_id: str | None = None, **params) -> dict:
        self.next_id += 1
        message = {'method': method, 'id': self.next_id, 'params': params}
        if session_id:
            message['sessionId'] = session_id
        future = asyncio.get_running_loop().create_future()
        self.pending[message['id']] = future
        await self.ws.send(json.dumps(message))
        return await future
  
    async def _reader(self) -> None:
        while True:
            reply = json.loads(await self.ws.recv())
            if reply.get('id') in self.pending:
                future = self.pending.pop(reply['id'])
                if 'error' in reply:
                    future.set_exception(RuntimeError(reply['error']['message']))
                else:
                    future.set_result(reply['result'])
            elif 'method' in reply:
                self.events.append(reply)

    async def close(self) -> None:
        self.reader_task.cancel()        
        try:
            await self.reader_task       
        except asyncio.CancelledError:   
            pass