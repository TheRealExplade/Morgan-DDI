"""Local web app.   python -m ddiplus   →   http://127.0.0.1:8100

Read-only: the store, the literature index and the DrugBank supplement are opened read-only; nothing is written.
"""
from __future__ import annotations

import os
import threading

from flask import Flask, Response, jsonify, render_template, request

from . import analyse as A
from .render import body_html, standalone_html, summary_html
from .summarise import summarise_cached
from . import explain as EX

app = Flask(__name__, static_folder="static", template_folder="templates")
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024
app.config["TEMPLATES_AUTO_RELOAD"] = True      # a template edit is picked up without restarting the server
_NARR_LOCK = threading.Lock()
# Licence switch. Default "1" shows Stockley's and DrugBank quotations on screen for the person running the app (as before). Start the app with
# DDIPLUS_ONSCREEN_LICENSED_TEXT=0 and those quotations are withheld on screen too, in the same way exports already withhold them; only grades,
# headlines and citations remain. Exports are withheld either way.
ONSCREEN_LICENSED_TEXT = os.environ.get("DDIPLUS_ONSCREEN_LICENSED_TEXT", "1") != "0"


@app.get("/")
def index():
    return render_template("app.html")


@app.get("/api/suggest")
def suggest():
    q = request.args.get("q", "")[:60]
    return jsonify(suggestions=A.get_index().suggest(q, 8) if hasattr(A, "get_index") else [])


@app.post("/api/report")
def report():
    body = request.get_json(silent=True) or {}
    names = [str(n)[:80] for n in (body.get("names") or [])][:8]
    if len(names) < 2:
        return jsonify(error="Enter at least two drug names."), 400
    data = A.analyse(names)
    data["ui"] = 2                                           # yes/no line and reaction-outcome row are always shown
    if not ONSCREEN_LICENSED_TEXT:
        from .redact import HIDDEN_ON_SCREEN, export_safe
        data = export_safe(data, HIDDEN_ON_SCREEN, "Quoted text from Stockley's and DrugBank is not shown, for licence reasons. Grades, headlines and citations are kept.")
    return jsonify(data=data, html=body_html(data))


@app.post("/api/narrate")
def narrate():
    body = request.get_json(silent=True) or {}
    a, b = str(body.get("a", ""))[:80], str(body.get("b", ""))[:80]
    if not a or not b:
        return jsonify(error="two names required"), 400
    with _NARR_LOCK:
        return jsonify(narrations=A.narrate_pair(a, b))


@app.get("/api/models")
def models():
    return jsonify(models=[dict(key=k, tag=v) for k, v in EX.MODELS.items()], default=EX.DEFAULT_MODEL)


@app.post("/api/warm")
def warm_model():
    """Load the chosen model into memory while the user is still choosing drugs, so the first paragraph is not slowed by the load."""
    body = request.get_json(silent=True) or {}
    key = str(body.get("model") or EX.DEFAULT_MODEL)
    if key not in EX.MODELS: key = EX.DEFAULT_MODEL
    with _NARR_LOCK:
        return jsonify(warm=EX.warm(key))


@app.post("/api/explain")
def explain_pair():
    """One checked paragraph for one pair, from the pair record the page already holds. model: 'biomistral' | 'medgemma2'."""
    body = request.get_json(silent=True) or {}
    pair = body.get("pair")
    if not isinstance(pair, dict) or len(pair.get("names") or []) != 2:
        return jsonify(error="pair required"), 400
    with _NARR_LOCK:
        return jsonify(explanation=EX.explain(pair, str(body.get("model") or EX.DEFAULT_MODEL)))


@app.post("/api/summarise")
def summarise_section():
    """One summary section's paragraph, from the section record the report already holds (facts + the drug names)."""
    body = request.get_json(silent=True) or {}
    sec, names = body.get("section"), [str(n)[:80] for n in (body.get("names") or [])][:8]
    if not isinstance(sec, dict) or not sec.get("facts") or len(names) < 2:
        return jsonify(error="section and names required"), 400
    with _NARR_LOCK:
        return jsonify(result=EX.write_section(sec, names, str(body.get("model") or EX.DEFAULT_MODEL)))


@app.post("/api/summary")
def summary():
    body = request.get_json(silent=True) or {}
    digest = body.get("digest")
    if not isinstance(digest, dict) or not digest.get("groups"):
        return jsonify(error="digest required"), 400
    with _NARR_LOCK:
        summ = summarise_cached(digest)
    return jsonify(summary=summ, html=summary_html(digest, summ))


@app.post("/api/redact")
def redact_for_export():
    """The report with Stockley's and DrugBank text withheld: what the JSON and CSV exports are built from."""
    from .redact import export_safe
    return jsonify(export_safe(request.get_json(silent=True) or {}))


@app.post("/api/render")
def render_standalone():
    data = request.get_json(silent=True) or {}
    return Response(standalone_html(data), mimetype="text/html")


def main(port: int = 8100) -> None:
    A.warm_up()
    print(f"Morgan-DDI+ report running at http://127.0.0.1:{port}", flush=True)
    app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False, threaded=True)


if __name__ == "__main__":
    main()
