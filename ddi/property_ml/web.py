"""Run the existing UI against an explicit model and read-only database snapshot."""

import gzip
import hashlib
import json
import sys
from pathlib import Path
from unittest.mock import patch

from ddi.contracts.records import PairPrediction
from ddi.report.reconcile import reconcile

from .review_evidence import annotate_frozen_findings
from .runtime import load


def create_app(db: Path, model_path: Path, ui_dir: Path):
    from flask import request

    ui_dir = ui_dir.resolve()
    if not (ui_dir / "ui" / "server.py").exists():
        raise FileNotFoundError(f"Morgan UI source unavailable at {ui_dir / 'ui'}")
    if str(ui_dir) not in sys.path:
        sys.path.append(str(ui_dir))
    from ui import p2panel, readonly, server

    # The front end and CLI share this connection and predictor for every request.
    with patch.dict("os.environ", {"DDI_DB": f"sqlite:///{db.resolve().as_posix()}"}):
        svc = readonly.services()
    svc.property_predictor = load(model_path)
    model = svc.property_predictor.artifact
    panel = p2panel.Panel(svc.store)

    def score(keys):
        result = panel.score(keys)
        for row in result["rows"]:
            if row["prediction"]:
                prediction = PairPrediction.model_validate(row["prediction"])
                model_only = reconcile(keys, prediction=prediction)
                row["experimental_tier"] = next((c.tier for c in model_only.claims), None)
        return result

    app = server.create_app(services=svc, score=score, annotate_ladder=annotate_frozen_findings)

    @app.after_request
    def compress_large_json(response):
        # Lists carry full, cited rule ladders for each cell. Keep that payload
        # compact on the wire while keeping every ladder from the same CLI run.
        if response.mimetype == "application/json" and len(response.get_data()) >= 16_384:
            response.vary.add("Accept-Encoding")
            if request.accept_encodings["gzip"] > 0:
                response.set_data(gzip.compress(response.get_data(), compresslevel=3))
                response.headers["Content-Encoding"] = "gzip"
        return response

    page = app.view_functions["index"]()
    if 'id="p1-experiment"' not in page:
        raise RuntimeError("The UI worktree needs the P1 display adapter for this review.")
    app.view_functions["index"] = lambda: page.replace(
        "</head>", '<meta name="ddi-p1" content="enabled">\n</head>', 1)
    evaluations = json.loads(model_path.with_name("evaluation.json").read_text(encoding="utf-8"))
    manifest_path = model_path.with_name("demo_cases.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    snapshot_hash = hashlib.sha256(db.read_bytes()).hexdigest()
    if manifest.get("snapshot_sha256") != snapshot_hash or manifest.get("model_version") != model["version"]:
        manifest = {}
    models = []
    for setting, info in evaluations.items():
        for name, row in info["models"].items():
            metrics = row["test"]["all"]
            models.append({"split": setting, "model": name, "n": metrics["n"],
                           "prevalence": metrics["prevalence"], "auroc": metrics["auroc"],
                           "auprc": metrics["auprc"], "brier": metrics["brier"],
                           "coverage": row["test"]["domain_coverage"]})
    labels = {"tier1": "Documented lookup", "tier2": "Retrieved-premise mechanism",
              "tier3": "P1-supported mechanism", "abstention": "P1 abstention"}

    @app.get("/api/experiment")
    def experiment():
        return server.response({
            "model_version": model["version"], "as_of": model["as_of"],
            "snapshot_sha256": snapshot_hash, "model_family": model["family"],
            "threshold": model["threshold"], "rows": models,
            "cases": [{"kind": c["category"], "label": labels[c["category"]], "names": c["names"]}
                      for c in manifest.get("cases", [])],
            "regimen": manifest.get("regimen", [])})

    return app
