"""Flask backend for the unified research dashboard.

Read-only by construction: the store is opened through `ui.readonly.ReadOnlyStore`, which uses
SQLite `mode=ro` and refuses to create a database that does not exist. There are no write
endpoints and no migrations. Model artifacts are opened read-only by joblib and never written.
"""

from __future__ import annotations

import gzip
import logging
import os
import threading
import time
import unicodedata
from collections import deque

from flask import Flask, jsonify, render_template, request

from ddi.data.cache import NetworkDisabled

from . import subsystems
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
    original_p2 = None

    @app.after_request
    def security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            f"img-src 'self'{'' if config.public_demo else ' data:'}; "
            "connect-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'"
        )
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        if not config.public_demo and response.is_json and (response.content_length or 0) >= 65_536:
            response.vary.add("Accept-Encoding")
            if request.accept_encodings["gzip"] > 0:
                response.set_data(gzip.compress(response.get_data(), compresslevel=3))
                response.headers["Content-Encoding"] = "gzip"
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
        store_error = None
        if not missing:
            try:
                from ui.readonly import ReadOnlyStore
                store = ReadOnlyStore(config.store)
                with store.engine.connect() as conn:
                    if not conn.exec_driver_sql("SELECT 1 FROM drugs LIMIT 1").first():
                        store_error = "The SQLite identity index is empty."
                store.engine.dispose()
            except Exception as exc:
                store_error = f"{type(exc).__name__}: {exc}"
        ready = not missing and store_error is None
        return jsonify({
            "ok": ready, "missing_artifacts": missing, "store_error": store_error,
            "store": str(config.store), "store_mode": "read-only (sqlite mode=ro)",
            "offline": config.offline, "max_drugs": config.max_drugs,
            "p1_model": str(config.p1_model), "group_model": str(config.group_model),
            "subsystems": {
                "database": "ready" if ready else "unavailable",
                "p1": "unavailable" if engine.baseline.p1_error or not config.p1_model.is_file()
                      else "ready" if engine.baseline.p1_version else "load_on_first_use",
                "groups": "load_on_first_use" if config.group_model.is_file() else "unavailable",
                "direct_p2": "unavailable" if engine.pairwise.error else
                             "ready" if engine.pairwise.load_seconds is not None else "load_on_first_use",
                "human_pk_reference": "load_on_first_use" if (
                    config.research_root / "reports/poorly_documented_ddi/summary.json"
                ).is_file() else "unavailable",
                "substrate_replay": "on_demand" if (
                    config.research_root / "ddi/substrate_ml/coverage.py"
                ).is_file() else "unavailable",
            },
        }), (200 if ready else 503)

    @app.get("/api/presets")
    def presets():
        return jsonify(examples)

    @app.get("/api/evaluation")
    def evaluation_view():
        return jsonify(evaluation.bundle())

    @app.get("/api/subsystems")
    def subsystems_view():
        """The architecture catalogue. Descriptions are editorial; every number is read from
        the same frozen artifacts the Research evaluation view uses."""
        if config.public_demo:
            return jsonify(error="The subsystem catalogue requires the local workbench."), 404
        live = {
            "d4": "available",
            "p1": "unavailable" if engine.baseline.p1_error or not config.p1_model.is_file()
                  else "available",
            "p1-diagnostic": "unavailable" if engine.baseline.p1_error else "available",
            "groups": "available" if config.group_model.is_file() else "unavailable",
            "herg": "available" if config.group_model.is_file() else "unavailable",
            "sert": "disabled_for_candidate_generation",
            "p2": "unavailable" if engine.pairwise.error else "available",
            "pk-reference": "available" if (
                config.research_root / "reports/poorly_documented_ddi/summary.json").is_file()
                else "unavailable",
            "substrate-overlay": "on_demand" if (
                config.research_root / "ddi/substrate_ml/coverage.py").is_file() else "unavailable",
        }
        return jsonify(subsystems.bundle(evaluation.bundle(), live))

    @app.get("/api/local-replay")
    def local_replay():
        nonlocal original_p2
        if config.public_demo:
            return jsonify(error="This replay requires the local workbench."), 404
        names = request.args.getlist("drug")
        mode = request.args.get("mode")
        if (mode not in {"original-p2", "substrate"} or len(names) != 2
                or any(not n.strip() or len(n) > 100 or not n.isprintable() for n in names)):
            return jsonify(error="Select a replay and two valid drug names."), 400
        if not _RUN_LOCK.acquire(blocking=False):
            return jsonify(error="An analysis or replay is running. Try again shortly."), 429
        started = time.perf_counter()
        try:
            if mode == "substrate":
                result = engine.research.substrate_replay(tuple(n.strip() for n in names))
            else:
                from ui.p2panel import Panel
                resolved, _, _ = engine._prescreen(names)
                if len(resolved) != 2:
                    return jsonify(error="Two verified identities are required."), 400
                svc = engine.baseline.services()
                keys = tuple(svc.resolve(n).drug_key for n in names)
                if len(set(keys)) != 2:
                    return jsonify(error="Select two distinct drug identities."), 400
                if original_p2 is None:
                    original_p2 = Panel(svc.store)
                result = {"status": "available", "result": original_p2.score(keys)}
        except Exception as exc:
            result = {"status": "unavailable", "error": f"{type(exc).__name__}: {exc}"}
        finally:
            _RUN_LOCK.release()
        return jsonify({**result, "elapsed_s": time.perf_counter() - started})

    @app.post("/api/explore")
    def explore():
        """Optional research-only mechanism exploration for one pair.

        Separate from /api/analyse on purpose: the baseline result is produced without this
        code path ever running, so enabling exploration cannot change what the pipeline
        reports. It is local-only and never part of the public deployment profile.
        """
        if config.public_demo:
            return jsonify(error="Mechanism exploration requires the local workbench."), 404
        payload = request.get_json(silent=True)
        names = payload.get("drugs") if isinstance(payload, dict) else None
        if (not isinstance(names, list) or len(names) != 2
                or not all(isinstance(n, str) and n.strip() and len(n) <= 100
                           and n.isprintable() for n in names)):
            return jsonify(error="Send {\"drugs\": [\"name\", \"name\"]} with two valid names.",
                           kind="input"), 400
        if not _RUN_LOCK.acquire(blocking=False):
            return jsonify(error="An analysis or replay is running. Try again shortly."), 429, {
                "Retry-After": "5"}
        try:
            return jsonify(engine.exploration.explore([n.strip() for n in names]))
        except (InputError, ValueError) as exc:
            # UnresolvedInput is a ValueError, so an unknown drug name reports the name
            # rather than surfacing a registry exception as a 500.
            return jsonify(error=str(exc), kind="input"), 400
        except NetworkDisabled as exc:
            return jsonify(error=f"A lookup needed the network, which is disabled: {exc}",
                           kind="input"), 400
        except Exception as exc:                                   # noqa: BLE001
            log.exception("exploration failed")
            return jsonify(error=f"{type(exc).__name__}: {exc}", kind="internal"), 500
        finally:
            _RUN_LOCK.release()

    @app.post("/api/analyse")
    def analyse():
        payload = request.get_json(silent=True)
        names = payload.get("drugs") if isinstance(payload, dict) else None
        if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
            return jsonify({"error": "Send {\"drugs\": [\"name\", ...]} with string names."}), 400
        if len(names) > config.max_drugs:
            return jsonify(error=f"At most {config.max_drugs} drug names per analysis.", kind="input"), 400
        if any(any(unicodedata.category(c) in {"Cc", "Cs"} for c in name) for name in names):
            return jsonify(error="Drug names cannot contain control characters.", kind="input"), 400
        if not _RUN_LOCK.acquire(blocking=False):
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
            return jsonify(error=str(exc), kind="input", unresolved=exc.unresolved or []), 400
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
    os.chdir(config.worktree)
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
