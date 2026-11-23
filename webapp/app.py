"""Flask backend for the unified research dashboard.

Read-only by construction: the store is opened through `ui.readonly.ReadOnlyStore`, which uses
SQLite `mode=ro` and refuses to create a database that does not exist. There are no write
endpoints and no migrations. Model artifacts are opened read-only by joblib and never written.
"""

from __future__ import annotations

import logging
import threading
import time
import unicodedata
from collections import deque

from flask import Flask, jsonify, render_template, request

from .adapters import evaluation as evaluation_adapter
from .analysis import Engine, InputError
from .config import CONFIG, Config
from .presets import PRESETS, PUBLIC_PRESETS

log = logging.getLogger("unified-ddi")

# One analysis at a time. The CLI bridge swaps a process-global services factory and the P2
# scorer caches a large frozen split, so serialising requests is correctness, not caution.
_RUN_LOCK = threading.Lock()


def create_app(config: Config | None = None) -> Flask:
    config = config or CONFIG
    config.apply_environment()
    app = Flask(__name__)
    app.config.update(DEBUG=False, MAX_CONTENT_LENGTH=4096)
    app.config["DDI"] = config
    engine = Engine(config)
    app.config["ENGINE"] = engine
    evaluation = evaluation_adapter.EvaluationAdapter(config)
    examples = PUBLIC_PRESETS if config.public_demo else PRESETS
    recent_runs: deque[float] = deque()

    @app.after_request
    def security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'"
        )
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(413)
    def too_large(_error):
        return jsonify(error="Analysis payload exceeds 4096 bytes."), 413

    @app.get("/")
    def index():
        return render_template("index.html", presets=examples, config={
            "max_drugs": config.max_drugs, "offline": config.offline,
            "public_demo": config.public_demo})

    @app.get("/api/health")
    def health():
        missing = config.missing()
        if config.public_demo:
            return jsonify(ok=not missing), (200 if not missing else 503)
        return jsonify({
            "ok": not missing, "missing_artifacts": missing,
            "store": str(config.store), "store_mode": "read-only (sqlite mode=ro)",
            "offline": config.offline, "max_drugs": config.max_drugs,
            "p1_model": str(config.p1_model), "group_model": str(config.group_model),
        }), (200 if not missing else 503)

    @app.get("/api/presets")
    def presets():
        return jsonify(examples)

    @app.get("/api/evaluation")
    def evaluation_view():
        return jsonify(evaluation.bundle())

    @app.post("/api/analyse")
    def analyse():
        payload = request.get_json(silent=True)
        names = payload.get("drugs") if isinstance(payload, dict) else None
        if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
            return jsonify({"error": "Send {\"drugs\": [\"name\", ...]} with string names."}), 400
        if config.public_demo and (
            len(names) > config.max_drugs
            or any(len(name) > 100 or any(unicodedata.category(c) in {"Cc", "Cs"} for c in name)
                   for name in names)
        ):
            return jsonify(error=f"Enter up to {config.max_drugs} names of at most 100 characters "
                                 "each, without control characters."), 400
        lock_timeout = 0 if config.public_demo else config.subsystem_timeout_s
        if not _RUN_LOCK.acquire(timeout=lock_timeout):
            return jsonify(error="Another analysis is running. Try again shortly."), 429, {"Retry-After": "5"}
        try:
            if config.public_demo:
                now = time.monotonic()
                while recent_runs and now - recent_runs[0] >= 60:
                    recent_runs.popleft()
                if len(recent_runs) >= 30:
                    return jsonify(error="Analysis limit reached. Try again in a minute."), 429, {
                        "Retry-After": str(max(1, 60 - int(now - recent_runs[0])))}
                recent_runs.append(now)
            result = engine.analyse(names)
        except InputError as exc:
            return jsonify({"error": str(exc), "kind": "input"}), 400
        except FileNotFoundError as exc:
            message = "A required inference artifact is unavailable." if config.public_demo else str(exc)
            return jsonify({"error": message, "kind": "artifact"}), 503
        except Exception as exc:                               # noqa: BLE001
            if config.public_demo:
                log.error("Analysis failed (%s)", type(exc).__name__)
                return jsonify(error="Analysis failed. Try again shortly.", kind="internal"), 500
            log.exception("analysis failed")
            return jsonify({"error": "%s: %s" % (type(exc).__name__, exc),
                            "kind": "internal"}), 500
        finally:
            _RUN_LOCK.release()
        return jsonify(result.to_dict())

    return app


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    config = CONFIG
    missing = config.missing()
    if missing:
        raise SystemExit("Missing required artifacts (nothing is created automatically):\n  "
                         + "\n  ".join(missing))
    app = create_app(config)
    print("Unified DDI research dashboard - research prototype, not for clinical use.")
    print("  store      %s (read-only)" % config.store)
    print("  P1 model   %s" % config.p1_model)
    print("  groups     %s" % config.group_model)
    print("  offline    %s" % config.offline)
    print("  listening  http://%s:%d/" % (config.host, config.port))
    app.run(host=config.host, port=config.port, debug=False, threaded=True, use_reloader=False)


if __name__ == "__main__":
    main()
