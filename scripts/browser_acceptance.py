"""Browser acceptance for the local workbench, driven over CDP against a real Chromium.

Checks all eight views on a live four-drug analysis, and asserts that the figures rendered in
Architecture & subsystems equal the values `/api/subsystems` reports, so the page cannot drift
away from the frozen artifacts. Also greps the rendered page for forbidden negative phrasing.

Start the server first, then from the worktree root:

    python -P scripts/browser_acceptance.py [port]

Needs the `websocket-client` package and a Chromium binary. The binary defaults to the Playwright
headless shell already present on the development laptop; set DDI_CHROME to use another one.
Screenshots are written to .cache/screenshots/.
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

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 5062
URL = f"http://127.0.0.1:{PORT}/"
profile = Path(f".cache/browser-final-{os.getpid()}").resolve()
screens = Path(".cache/screenshots")
screens.mkdir(parents=True, exist_ok=True)
chrome = Path(os.environ.get("DDI_CHROME") or (
    Path.home() / "AppData/Local/ms-playwright/chromium_headless_shell-1228"
                  "/chrome-headless-shell-win64/chrome-headless-shell.exe"))
if not chrome.is_file():
    raise SystemExit(f"Chromium not found at {chrome}. Set DDI_CHROME to a Chromium binary.")

proc = subprocess.Popen(
    [str(chrome), f"--user-data-dir={profile}", "--remote-debugging-port=0",
     "--remote-allow-origins=http://127.0.0.1", "--window-size=1440,1050",
     "--disable-gpu", "--no-proxy-server", URL],
    creationflags=subprocess.CREATE_NO_WINDOW,
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
ws = None
sequence = 0
checks = []


def wait(pred, message, timeout=120):
    limit = time.monotonic() + timeout
    while time.monotonic() < limit:
        result = pred()
        if result:
            return result
        time.sleep(0.13)
    raise AssertionError(message)


def rpc(method, params=None):
    global sequence
    sequence += 1
    ws.send(json.dumps({"id": sequence, "method": method, "params": params or {}}))
    while True:
        value = json.loads(ws.recv())
        if value.get("id") == sequence:
            assert "error" not in value, value
            return value["result"]


def js(expression):
    rv = rpc("Runtime.evaluate", {"expression": expression, "returnByValue": True})
    if "exceptionDetails" in rv:
        raise AssertionError(rv["exceptionDetails"])
    return rv["result"].get("value")


def has(selector, text):
    return js(f"document.querySelector({json.dumps(selector)})"
              f"?.textContent.includes({json.dumps(text)})")


def click(selector):
    js(f"document.querySelector({json.dumps(selector)})"
       f".dispatchEvent(new MouseEvent('click', {{bubbles:true}}))")


def screenshot(name):
    png = rpc("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False})["data"]
    (screens / name).write_bytes(base64.b64decode(png))
    print("  screenshot", name)


def check(label, condition):
    checks.append((label, bool(condition)))
    print(f"  [{'PASS' if condition else 'FAIL'}] {label}")
    assert condition, label


try:
    meta = profile / "DevToolsActivePort"
    port = wait(lambda: meta.read_text().splitlines()[0] if meta.exists() else None, "debug port")
    with urlopen(f"http://127.0.0.1:{port}/json/list", timeout=7) as resp:
        pages = json.load(resp)
    ws = websocket.create_connection(
        next(p for p in pages if p["type"] == "page")["webSocketDebuggerUrl"],
        origin="http://127.0.0.1", timeout=40)
    rpc("Page.navigate", {"url": URL})
    wait(lambda: has("#workspace-health", "Local data ready"), "health startup", timeout=40)
    print("\nInput and overview")
    check("page title", js("document.title") == "DDI Research Workbench")
    check("eight navigation tabs", js("document.querySelectorAll('nav [role=tab]').length") == 8)
    check("architecture tab present",
          js("!!document.querySelector('nav [data-tab=architecture]')"))
    screenshot("final-01-input.png")

    # A real four-drug run.
    js("""for (const name of ['econazole','triazolam','ondansetron','meclizine']) {
        document.querySelector('#drug-input').value = name;
        document.querySelector('#add-btn').click();
    }""")
    check("four chips", js("document.querySelectorAll('#chips .chip').length") == 4)
    click("#analyse-btn")
    wait(lambda: js("document.querySelector('nav [data-tab=pairs]')"
                    ".getAttribute('aria-selected')==='true'"), "live pair screen", timeout=200)

    print("\nPairwise findings and network")
    check("four network nodes", js("document.querySelectorAll('.net-node').length") == 4)
    check("six network edges", js("document.querySelectorAll('.net-edge').length") == 6)
    js("window.scrollTo({top:0,behavior:'instant'})")
    screenshot("final-02-network.png")
    index = js("""Array.from(document.querySelectorAll('.pair-link')).find(b =>
        b.textContent.includes('econazole') && b.textContent.includes('triazolam')).dataset.pair""")
    click(f'.net-edge[data-pair="{index}"]')
    check("R-007 mechanism on the selected pair", has("#selected-pair", "R-007"))
    check("verbatim negative phrasing, never 'no interaction'",
          not js("document.body.innerText.toLowerCase().includes('no interaction expected')"))

    print("\nMolecular explorer")
    click(".net-node")
    check("molecules tab opened",
          js("document.querySelector('nav [data-tab=molecules]').getAttribute('aria-selected')==='true'"))
    wait(lambda: js("Array.from(document.querySelectorAll('.molecule-drawing'))"
                    ".every(im => im.complete && im.naturalWidth === 440)"), "RDKit images")
    check("four real RDKit depictions", js("document.querySelectorAll('.molecule-drawing').length") == 4)
    check("Tanimoto heatmap cells", js("document.querySelectorAll('[data-heat-pair]').length") == 12)
    js("window.scrollTo({top:0,behavior:'instant'})")
    screenshot("final-03-molecules.png")

    print("\nModel inference")
    click("nav [data-tab=models]")
    check("P1 econazole score rendered", has("#models-out", "0.96087"))
    check("diagnostic P1 distinguished", has("#models-out", "molecular diagnostic"))
    check("threshold markers drawn", js("document.querySelectorAll('.score-threshold').length") > 0)

    print("\nPipeline trace")
    click("nav [data-tab=trace]")
    check("measured execution time", has("#trace-out", "Measured execution time"))
    check("seven timed stages", js("document.querySelectorAll('.timing-row').length") == 7)

    print("\nEvidence and conflicts")
    click("nav [data-tab=sources]")
    check("FDA source listed", has("#sources-out", "FDA:examples"))
    check("DDInter source listed", has("#sources-out", "DDInter2"))

    print("\nResearch evaluation")
    click("nav [data-tab=evaluation]")
    wait(lambda: has("#evaluation-out", "Frozen drug-group candidate triage"), "frozen evaluation")
    check("triage 281 withheld", has("#evaluation-out", "281"))
    check("independent P2 near chance 0.494", has("#evaluation-out", "0.494"))
    check("P1 AUROC 0.845", has("#evaluation-out", "0.845"))
    js("window.scrollTo({top:0,behavior:'instant'})")
    screenshot("final-04-evaluation.png")

    print("\nArchitecture and subsystems")
    click("nav [data-tab=architecture]")
    wait(lambda: has("#architecture-out", "How a request flows"), "architecture view", timeout=60)
    # Compare what the page renders against the API, so the page cannot drift from the artifacts.
    with urlopen(f"http://127.0.0.1:{PORT}/api/subsystems", timeout=60) as resp:
        api = json.load(resp)
    check(f"all {len(api['subsystems'])} subsystems rendered",
          js("document.querySelectorAll('.arch-card').length") == len(api["subsystems"]))
    check("pipeline diagram drawn", js("document.querySelectorAll('.arch-diagram .arch-node').length") == 13)
    check("status legend complete",
          js("document.querySelectorAll('.arch-legend > div').length") == len(api["status_meaning"]))
    check("findings, limitations and recommendations listed",
          js("document.querySelectorAll('.arch-list li').length")
          == len(api["findings"]) + len(api["limitations"]) + len(api["recommendations"]))
    check("SERT shown as withheld, not deleted", has("#architecture-out", "SERT"))
    check("evaluation-only routes disclosed", has("#architecture-out", "evaluation only"))
    js("window.scrollTo({top:0,behavior:'instant'})")
    screenshot("final-05-architecture.png")

    # Every frozen metric from the API must appear verbatim in the rendered page. The cards are
    # collapsed <details>, whose hidden text innerText omits, so expand them before reading.
    js("document.querySelectorAll('.arch-card').forEach(d => { d.open = true; })")
    expected = []
    for entry in api["subsystems"]:
        for metric in entry["metrics"]:
            value = metric["value"]
            if isinstance(value, float) and 0 <= value <= 1:
                expected.append(f"{value:.3f}")
    rendered = js("document.querySelector('#architecture-out').innerText")
    missing = [v for v in expected if v not in rendered]
    check(f"all {len(expected)} frozen metric values rendered (missing {missing})", not missing)
    screenshot("final-06-architecture-expanded.png")

    print("\nResponsive layout")
    rpc("Emulation.setDeviceMetricsOverride",
        {"width": 412, "height": 892, "deviceScaleFactor": 1, "mobile": True})
    click("nav [data-tab=architecture]")
    check("no horizontal overflow at 412px", js("document.documentElement.scrollWidth") <= 413)
    click("nav [data-tab=pairs]")
    check("pairs view fits 412px", js("document.documentElement.scrollWidth") <= 413)
    screenshot("final-07-mobile.png")

    passed = sum(1 for _, ok in checks if ok)
    print(f"\nBrowser acceptance: {passed}/{len(checks)} checks passed on Chromium.")
finally:
    if ws:
        ws.close()
    proc.terminate()
    proc.wait(timeout=12)
