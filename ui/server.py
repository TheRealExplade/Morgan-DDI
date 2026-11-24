"""Local, read-only browser view of the DDI CLI."""

from collections.abc import Callable
from pathlib import Path

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException

from ddi import cli, phrases
from ddi.data.cache import NetworkDisabled
from scripts.demo import CASES

from . import bridge, ladder, p2panel, readonly

PAGE = Path(__file__).with_name("index.html")
URL = "http://127.0.0.1:8000"
PRESET_LABELS = (
    "Documented and derived", "The case the system exists for", "Derived CYP3A mechanism",
    "Derived CYP1A2 mechanism", "Induction", "Intended therapy", "A property data gap",
    "A pharmacodynamic record",
)
MODEL_CONTEXT = {"result": p2panel.MEASURED, "source": p2panel.RESULTS_SECTION}


def guard_view(value: object) -> None:
    """Use the CLI guard on each decoded string destined for the browser."""
    if isinstance(value, str):
        phrases.assert_no_forbidden(value)
    elif isinstance(value, dict):
        for item in value.values():
            guard_view(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            guard_view(item)


def response(value: dict):
    guard_view(value)
    return jsonify(value)


def names_from(body: dict) -> list[str] | None:
    names = body.get("names")
    mode = body.get("mode")
    size = (2, 2) if mode == "pair" else (3, 8) if mode == "list" else None
    if (size and isinstance(names, list) and size[0] <= len(names) <= size[1]
            and all(isinstance(name, str) and 0 < len(name.strip()) <= 200 for name in names)):
        return [name.strip() for name in names]
    return None


def create_app(services: cli.Services | None = None, *,
               score: Callable[[tuple[str, str]], dict] | None = None,
               annotate_ladder: Callable[[dict], None] | None = None) -> Flask:
    app = Flask(__name__, static_folder=None)
    app.config.update(MAX_CONTENT_LENGTH=16 * 1024, TRUSTED_HOSTS=["127.0.0.1", "localhost"])
    svc = services or readonly.services()
    score_pair = score or p2panel.Panel(svc.store).score
    page = phrases.assert_no_forbidden(PAGE.read_text(encoding="utf-8"))

    @app.after_request
    def headers(result):
        result.headers["Cache-Control"] = "no-store"
        result.headers["X-Content-Type-Options"] = "nosniff"
        result.headers["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
            "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
        return result

    @app.errorhandler(HTTPException)
    def http_error(exc):
        return response({"error": "The server could not accept this request."}), exc.code

    @app.errorhandler(AssertionError)
    @app.errorhandler(ladder.LadderMismatch)
    def evidence_error(exc):
        app.logger.error("DDI evidence check failed: %s", exc)
        return response({"error": "The evidence checks failed. See the server log."}), 500

    @app.errorhandler(NetworkDisabled)
    def cache_miss(_):
        return response({"error": "The identity request is missing from the local cache. "
                                  "Try a demo preset or enable live identity lookup."}), 503

    @app.get("/")
    def index():
        return page

    @app.get("/api/demo")
    def presets():
        return response({
            "presets": [{"id": i, "names": [case.a, case.b], "label": label}
                        for i, (case, label) in enumerate(zip(CASES, PRESET_LABELS, strict=True), 1)],
            "model": MODEL_CONTEXT,
        })

    @app.post("/api/check")
    def check():
        body = request.get_json(silent=True)
        names = names_from(body) if isinstance(body, dict) else None
        if names is None:
            return response({"error": "Enter two drug names in Pair mode or three to eight in List mode."}), 400
        with bridge.lock():
            result = bridge.run_check(svc, names)
            output = result.output
            pairs = [{"cell": ladder.cell(pair), "ladder": ladder.pair_ladder(svc, output, pair)}
                     for pair in output["pairs"]]
            if annotate_ladder is not None:
                for pair in pairs:
                    annotate_ladder(pair["ladder"])
            view = {"coverage": ladder.header(output), "exit_code": result.exit_code,
                    "model": MODEL_CONTEXT,
                    "identities": ladder.identities(svc, output), "pairs": pairs}
        return response(view)

    @app.post("/api/score")
    def score_view():
        body = request.get_json(silent=True)
        keys = body.get("pair_key") if isinstance(body, dict) else None
        if (not isinstance(keys, list) or len(keys) != 2
                or not all(isinstance(k, str) and k.startswith("dk_")
                           and not k.startswith("dk_unresolved_") and len(k) <= 100 for k in keys)
                or keys[0] == keys[1]):
            return response({"error": "Select a pair with two identified drugs."}), 400
        return response(score_pair(tuple(sorted(keys))))

    return app


def main() -> None:
    app = create_app()
    print(f"DDI research viewer running at {URL}", flush=True)
    app.run(host="127.0.0.1", port=8000, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
