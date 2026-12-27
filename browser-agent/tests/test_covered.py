"""A4: never click something that covers the target. Needs REAL_CHROME=1."""
import os

import pytest
from websockets.sync.client import connect

from agent.cdp.cdp_client import CDP, evaluate, new_tab
from agent.env.container import wait_ready_sync
from agent.ground import TargetCovered, check_not_covered, resolve_point
from agent.observe import observe

pytestmark = pytest.mark.skipif("REAL_CHROME" not in os.environ, reason="set REAL_CHROME=1 to run")

BANNER = '<div style="position:fixed;inset:0;background:red">cookies</div>'


@pytest.fixture
def page():
    with connect(wait_ready_sync("http://127.0.0.1:9223"), max_size=50 * 1024 * 1024) as ws:
        cdp = CDP(ws)
        tab = new_tab(cdp)
        yield cdp, tab
        cdp.call("Page.close", tab)


def ground(page, html):
    cdp, tab = page
    evaluate(cdp, tab, f"document.body.innerHTML = `{html}`")
    el = next(iter(observe(cdp, tab, step=0).elements.values()))
    x, y = resolve_point(cdp, tab, el)
    check_not_covered(cdp, tab, el, x, y)


def test_plain_button_is_fine(page):
    ground(page, "<button>Pay now</button>")


def test_span_inside_the_button_is_fine(page):
    ground(page, "<button><span>Pay now</span></button>")


def test_banner_on_top_raises(page):
    with pytest.raises(TargetCovered):
        ground(page, "<button><span>Pay now</span></button>" + BANNER)
