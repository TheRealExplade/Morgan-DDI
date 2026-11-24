"""Create a fresh, allowlisted Render checkout from the frozen local research inputs."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

from deployment.public_store import build_snapshot

ROOT = Path(__file__).resolve().parent.parent
EXPECTED = {
    "snapshot": "200e6327d327b5a9760332630b0a9a12dc06cc955388d81dc2ea3f6f014f6e24",
    "models/p1-chembl-cyp3a4-v1/model.joblib":
        "3e59e1ae600a63deb199ef83d5bf2647ba36034f1085113ee1141600f7b4b31d",
    "models/drug-groups-v1/model.joblib":
        "294210d425a74c06cba18f0f4b1447ac3cc8bd7fed5e68cb39ac3e79c2881203",
}
FILES = (
    "Dockerfile", ".dockerignore", "render.yaml",
    "deployment/requirements.txt", "deployment/gunicorn.py", "deployment/wsgi.py",
    "deployment/public_store.py", "deployment/ATTRIBUTION.md", "deployment/smoke.py",
    "ui/__init__.py", "ui/bridge.py", "ui/readonly.py",
    "rules/pk_rules.v1.yaml",
    "config/property_rules.v1.yaml", "config/drug_group_rules.v1.json",
    "config/drug_group_anchors.v1.json", "config/drug_group_gate.v1.json",
    "config/drug_group_triage.v1.json", "data/curated/intended_coadministration.csv",
    "models/p1-chembl-cyp3a4-v1/model.joblib", "models/p1-chembl-cyp3a4-v1/metadata.json",
    "models/p1-chembl-cyp3a4-v1/evaluation.json",
    "models/drug-groups-v1/model.joblib", "models/drug-groups-v1/evaluation.json",
    "models/direct-ddi-followup/manifest.json", "models/direct-ddi-followup/external.json",
    "reports/drug_group_v1/nn_baseline.json", "reports/drug_group_v1/similarity_bands.json",
)


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path: Path, document: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def export(source: Path, output: Path) -> None:
    for name, expected in EXPECTED.items():
        if sha256(source if name == "snapshot" else ROOT / name) != expected:
            raise ValueError(f"Frozen artifact hash mismatch: {name}")
    output.mkdir(parents=True, exist_ok=False)
    paths = [ROOT / name for name in FILES]
    paths.extend((ROOT / "ddi").rglob("*.py"))
    paths.extend((ROOT / "webapp").rglob("*.py"))
    paths.extend(ROOT / "webapp" / name for name in
                 ("templates/index.html", "static/app.js", "static/app.css"))
    for path in sorted(paths):
        target = output / path.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)

    for name in ("reports/drug_group_v1/coverage.json",
                 "reports/drug_group_v1_1/coverage_filtered.json"):
        full = json.loads((ROOT / name).read_bytes())
        summary = {key: full[key] for key in ("verified_small_molecules", "pairs_screened", "coverage")}
        if "gate" in full:
            summary["gate"] = full["gate"]
        summary["new_candidates"] = [
            {"findings": [{"id": f["id"]} for f in candidate["findings"]]}
            for candidate in full["new_candidates"]
        ]
        write_json(output / name, summary)
    triage = json.loads((ROOT / "reports/drug_group_v1/candidate_triage.json").read_bytes())
    write_json(output / "reports/drug_group_v1/candidate_triage.json", {"verdicts": triage["verdicts"]})
    build_snapshot(source, output / "deployment/public.sqlite")
    artifacts = {path.relative_to(output).as_posix(): sha256(path)
                 for path in sorted(output.rglob("*")) if path.is_file()}
    write_json(output / "deployment/manifest.json", {
        "source_snapshot_sha256": EXPECTED["snapshot"], "files_sha256": artifacts,
    })
    print(f"Exported {len(artifacts)} files ({sum(p.stat().st_size for p in output.rglob('*') if p.is_file()):,} bytes)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-db", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="A new directory")
    args = parser.parse_args()
    export(args.source_db, args.output.resolve())
