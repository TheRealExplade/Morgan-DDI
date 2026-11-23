"""Flask backend for the unified research dashboard.

Read-only by construction: the store is opened through `ui.readonly.ReadOnlyStore`, which uses
SQLite `mode=ro` and refuses to create a database that does not exist. There are no write
endpoints and no migrations. Model artifacts are opened read-only by joblib and never written.
"""

from __future__ import annotations

import logging
import threading

from flask import Flask, jsonify, render_template, request

from .adapters import evaluation as evaluation_adapter
from .analysis import Engine, InputError
from .config import CONFIG, Config
from .presets import PRESETS

log = logging.getLogger("unified-ddi")

# One analysis at a time. The CLI bridge swaps a process-global services factory and the P2
# scorer caches a large frozen split, so serialising requests is correctness, not caution.
_RUN_LOCK = threading.Lock()


def create_app(config: Config | None = None) -> Flask:
    config = config or CONFIG
    config.apply_environment()
    app = Flask(__name__)
    app.config["DDI"] = config
    engine = Engine(config)
    app.config["ENGINE"] = engine
    evaluation = evaluation_adapter.EvaluationAdapter(config)

    @app.get("/")
    def index():
        return render_template("index.html", presets=PRESETS, config={
            "max_drugs": config.max_drugs, "offline": config.offline,
            "store": str(config.store), "worktree": str(config.worktree)})

    @app.get("/api/health")
    def health():
        missing = config.missing()
        return jsonify({
            "ok": not missing, "missing_artifacts": missing,
            "store": str(config.store), "store_mode": "read-only (sqlite mode=ro)",
            "offline": config.offline, "max_drugs": config.max_drugs,
            "p1_model": str(config.p1_model), "group_model": str(config.group_model),
        }), (200 if not missing else 503)

    @app.get("/api/presets")
    def presets():
        return jsonify(PRESETS)

    @app.get("/api/evaluation")
    def evaluation_view():
        return jsonify(evaluation.bundle())

    @app.post("/api/analyse")
    def analyse():
        payload = request.get_json(silent=True) or {}
        names = payload.get("drugs")
        if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
            return jsonify({"error": "Send {\"drugs\": [\"name\", ...]} with string names."}), 400
        if not _RUN_LOCK.acquire(timeout=config.subsystem_timeout_s):
            return jsonify({"error": "Another analysis is still running. Try again shortly."}), 429
        try:
            result = engine.analyse(names)
        except InputError as exc:
            return jsonify({"error": str(exc), "kind": "input"}), 400
        except FileNotFoundError as exc:
            return jsonify({"error": str(exc), "kind": "artifact"}), 503
        except Exception as exc:                               # noqa: BLE001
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
