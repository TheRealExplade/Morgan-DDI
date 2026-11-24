"""Browser acceptance for the optional Mechanism Exploration control, over CDP.

Drives the real UI: analyses atorvastatin + montelukast, presses "Explore possible mechanisms",
and checks that the retrieved record is shown unchanged beside the research output, that the
abstention is explained, and that nothing on the page claims the mechanism was established.

Start the server first, then from the worktree root:

    python -P scripts/browser_exploration.py [port]
"""
import base64
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen

import websocket

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 5066
URL = f"http://127.0.0.1:{PORT}/"
profile = Path(f".cache/browser-explore-{os.getpid()}").resolve()
screens = Path(".cache/screenshots")
screens.mkdir(parents=True, exist_ok=True)
chrome = Path(os.environ.get("DDI_CHROME") or (
    Path.home() / "AppData/Local/ms-playwright/chromium_headless_shell-1228"
                  "/chrome-headless-shell-win64/chrome-headless-shell.exe"))
if not chrome.is_file():
    raise SystemExit(f"Chromium not found at {chrome}. Set DDI_CHROME.")

proc = subprocess.Popen(
    [str(chrome), f"--user-data-dir={profile}", "--remote-debugging-port=0",
     "--remote-allow-origins=http://127.0.0.1", "--window-size=1440,1100",
     "--disable-gpu", "--no-proxy-server", URL],
    creationflags=subprocess.CREATE_NO_WINDOW,
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
ws = None
seq = 0
checks = []


def wait(pred, message, timeout=200):
    limit = time.monotonic() + timeout
    while time.monotonic() < limit:
        value = pred()
        if value:
            return value
        time.sleep(0.15)
    raise AssertionError(message)


def rpc(method, params=None):
    global seq
    seq += 1
    ws.send(json.dumps({"id": seq, "method": method, "params": params or {}}))
    while True:
        value = json.loads(ws.recv())
        if value.get("id") == seq:
            assert "error" not in value, value
            return value["result"]


def js(expr):
    rv = rpc("Runtime.evaluate", {"expression": expr, "returnByValue": True,
                                  "awaitPromise": True})
    if "exceptionDetails" in rv:
        raise AssertionError(rv["exceptionDetails"])
    return rv["result"].get("value")


def check(label, condition):
    checks.append(bool(condition))
    print(f"  [{'PASS' if condition else 'FAIL'}] {label}")
    assert condition, label


def screenshot(name):
    png = rpc("Page.captureScreenshot", {"format": "png"})["data"]
    (screens / name).write_bytes(base64.b64decode(png))
    print("  screenshot", name)


try:
    meta = profile / "DevToolsActivePort"
    port = wait(lambda: meta.read_text().splitlines()[0] if meta.exists() else None, "debug port")
    with urlopen(f"http://127.0.0.1:{port}/json/list", timeout=7) as resp:
        pages = json.load(resp)
    ws = websocket.create_connection(
        next(p for p in pages if p["type"] == "page")["webSocketDebuggerUrl"],
        origin="http://127.0.0.1", timeout=60)
    rpc("Page.navigate", {"url": URL})
    wait(lambda: js("document.querySelector('#workspace-health')"
                    "?.textContent.includes('ready')"), "health", timeout=60)

    print("\nAnalyse the documented pair whose mechanism is unknown")
    js("""for (const n of ['atorvastatin','montelukast']) {
        document.querySelector('#drug-input').value = n;
        document.querySelector('#add-btn').click();
    }""")
    js("document.querySelector('#analyse-btn').click()")
    wait(lambda: js("document.querySelector('nav [data-tab=pairs]')"
                    ".getAttribute('aria-selected')==='true'"), "pair view", timeout=240)
    check("documented record shown", js(
        "document.querySelector('#selected-pair').textContent.includes('DDInter')"))
    check("exploration control present",
          js("!!document.querySelector('[data-explore]')"))
    check("unknown-mechanism prompt shown", js(
        "document.querySelector('.exploration-stage').textContent"
        ".includes('states no mechanism')"))
    check("control is labelled research-only", js(
        "document.querySelector('.exploration-stage').textContent.includes('research only')"))
    js("document.querySelector('.exploration-stage').scrollIntoView({block:'center'})")
    screenshot("explore-01-invite.png")

    print("\nRun the exploration")
    js("document.querySelector('[data-explore]').click()")
    wait(lambda: js("!!document.querySelector('.exploration-result')"),
         "exploration result", timeout=240)
    text = js("document.querySelector('.exploration-result').innerText")

    check("verdict is an abstention for this pair", "no mechanism" in text.lower())
    check("retrieved severity reproduced unchanged", "Unknown" in text)
    check("source mechanism text reproduced", "DDInter actions: unknown" in text)
    check("source evidence and research output side by side",
          js("document.querySelectorAll('.explore-split .explore-panel').length") == 2)
    check("P1 abstention explained by applicability domain",
          "applicability domain" in text)
    check("the 0.2571 nearest-training value is shown", "0.2571" in text)
    check("near-miss premise named (cyp_inhibitor)", "cyp_inhibitor" in text)
    check("premise actually present is named (cyp_substrate)", "cyp_substrate" in text)
    check("deterministic trace rendered",
          js("!!document.querySelector('.exploration-result .reasoning-flow')"
             " || document.querySelector('.exploration-result').innerHTML"
             ".includes('execution trace')"))
    check("limitations disclosed", "not evidence" in text.lower())

    # The scientific guard: nothing here may claim the mechanism was established, and the
    # project's forbidden negative phrasings must not appear.
    lowered = text.lower()
    for forbidden in ("no interaction expected", "safe to combine", "mechanism confirmed",
                      "mechanism established", "no interaction."):
        check(f"does not claim {forbidden!r}", forbidden not in lowered)
    check("baseline tier preserved on the record", "tier 1" in lowered)

    js("document.querySelector('.exploration-result').scrollIntoView({block:'start'})")
    screenshot("explore-02-result.png")
    js("window.scrollBy(0, 620)")
    screenshot("explore-03-gaps.png")

    print("\nA documented pair that already states a mechanism")
    js("document.querySelector('nav [data-tab=overview]').click();"
       "document.querySelector('#clear-btn').click();"
       "for (const n of ['itraconazole','midazolam']) {"
       "  document.querySelector('#drug-input').value = n;"
       "  document.querySelector('#add-btn').click(); }"
       "document.querySelector('#analyse-btn').click()")
    wait(lambda: js("document.querySelector('nav [data-tab=pairs]')"
                    ".getAttribute('aria-selected')==='true'"), "second pair", timeout=240)
    check("no unknown-mechanism prompt for a stated mechanism", not js(
        "document.querySelector('.exploration-stage').textContent"
        ".includes('states no mechanism')"))
    js("document.querySelector('[data-explore]').click()")
    wait(lambda: js("!!document.querySelector('.exploration-result')"), "second result",
         timeout=240)
    second = js("document.querySelector('.exploration-result').innerText")
    check("exploration agrees with the baseline here",
          "agrees with baseline" in second.lower() or "reproduced the baseline" in second.lower())
    check("recorded mechanism reproduced", "metabolism" in second.lower())
    screenshot("explore-04-known-mechanism.png")

    print("\nA documented pair where exploration produces a candidate")
    js("document.querySelector('nav [data-tab=overview]').click();"
       "document.querySelector('#clear-btn').click();"
       "for (const n of ['bortezomib','alprazolam']) {"
       "  document.querySelector('#drug-input').value = n;"
       "  document.querySelector('#add-btn').click(); }"
       "document.querySelector('#analyse-btn').click()")
    wait(lambda: js("document.querySelector('nav [data-tab=pairs]')"
                    ".getAttribute('aria-selected')==='true'"), "third pair", timeout=240)
    check("unknown-mechanism prompt shown again", js(
        "document.querySelector('.exploration-stage').textContent"
        ".includes('states no mechanism')"))
    js("document.querySelector('[data-explore]').click()")
    wait(lambda: js("!!document.querySelector('.exploration-result')"), "third result",
         timeout=240)
    third = js("document.querySelector('.exploration-result').innerText")
    check("a candidate mechanism is offered", "candidate" in third.lower())
    check("the candidate is marked new under exploration",
          "new under exploration" in third.lower())
    check("the candidate is tiered 3, not 2", "tier 3" in third.lower())
    check("P1 score and domain shown for bortezomib", "0.7799" in third or "0.78" in third)
    check("still says it is not evidence", "not evidence" in third.lower())
    check("does not say the mechanism is explained",
          "mechanism established" not in third.lower()
          and "confirms the record" not in third.lower())
    js("document.querySelector('.exploration-result').scrollIntoView({block:'start'})")
    screenshot("explore-07-candidate.png")

    print("\nResponsive")
    rpc("Emulation.setDeviceMetricsOverride",
        {"width": 412, "height": 892, "deviceScaleFactor": 1, "mobile": True})
    check("no horizontal overflow at 412px", js("document.documentElement.scrollWidth") <= 413)

    print(f"\nExploration browser acceptance: {sum(checks)}/{len(checks)} checks passed.")
finally:
    if ws:
        ws.close()
    proc.terminate()
    proc.wait(timeout=12)
