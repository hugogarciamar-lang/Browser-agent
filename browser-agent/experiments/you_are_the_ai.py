"""You play the AI: read the elements, choose an action, your agent code does it."""
import sys
import time

from websockets.sync.client import connect

from agent.act import click, type_text
from agent.cdp.cdp_client import CDP, navigate, new_tab
from agent.env.container import wait_ready_sync
from agent.ground import StaleElement, TargetCovered, check_not_covered, resolve_point
from agent.observe import observe

url = sys.argv[1] if len(sys.argv) > 1 else "https://www.amazon.es"

with connect(wait_ready_sync("http://127.0.0.1:9223"), max_size=50 * 1024 * 1024) as ws:
    cdp = CDP(ws)
    tab = new_tab(cdp)
    navigate(cdp, tab, url)
    step = 0
    while True:
        time.sleep(3)  # crude: let the page settle
        obs = observe(cdp, tab, step)
        print(f"\nstep {step}: {obs.title[:70]} ({len(obs.elements)} elements)")
        command = input("find WORD | click ID | type ID TEXT | quit > ").split(maxsplit=2)
        try:
            match command:
                case ["quit"]:
                    break
                case ["find", *words]:
                    word = " ".join(words).lower()
                    print("\n".join(l[:110] for l in obs.ax_text.splitlines() if word in l.lower()))
                case ["click", number]:
                    el = obs.elements[int(number)]
                    x, y = resolve_point(cdp, tab, el)
                    check_not_covered(cdp, tab, el, x, y)
                    click(cdp, tab, x, y)
                    step += 1
                case ["type", number, text]:
                    type_text(cdp, tab, obs.elements[int(number)], text)
                    step += 1
                case _:
                    print("I don't know that action")
        except (KeyError, ValueError):
            print("that ID isn't in this observation")
        except (StaleElement, TargetCovered) as error:
            print(type(error).__name__, error)
    cdp.call("Page.close", tab)
