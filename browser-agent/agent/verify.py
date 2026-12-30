from dataclasses import dataclass
from agent.cdp.cdp_client import CDP, evaluate
from agent.observe import get_page_info
import time

FIELDS = """[...document.querySelectorAll('input, textarea, select')]
    .map(e => ['checkbox', 'radio'].includes(e.type) ? e.checked : e.value).join('|')"""

@dataclass(frozen = True)
class PageProbe:
    url: str
    loader_id: str   # Chrome gives a new one for each page load
    text: str        # document.body.innerText
    fields: str      # what is typed or ticked (use FIELDS)
    scroll_y: float  # window.scrollY

def probe(cdp: CDP, session_id: str) -> PageProbe:
    info = get_page_info(cdp, session_id)
    text = evaluate(cdp, session_id, 'document.body.innerText')
    fields = evaluate(cdp, session_id, FIELDS)
    scroll_y = evaluate(cdp, session_id, 'window.scrollY')
    return PageProbe (
        url = info['url'],
        loader_id = info['loader_id'],
        text = text,
        fields = fields,
        scroll_y = scroll_y,
    )

def what_changed(before: PageProbe, after: PageProbe) -> str:
    if before.url != after.url or before.loader_id != after.loader_id:
        return 'new page'
    if before != after:
        return 'page changed'
    return 'no change'


def wait_for_change(cdp: CDP, session_id: str, before: PageProbe, timeout: float = 3.0) -> str:
    result = 'could not check'
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            after = probe(cdp, session_id)
            result = what_changed(before, after)
        except RuntimeError:
            pass
        if result == 'new page' or result == 'page changed':
            return result
        time.sleep(0.2)
    return result