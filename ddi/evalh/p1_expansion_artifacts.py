"""Versioned model artefacts for the P1 expansion enzymes (Job 4). Models stay out of git.

    python -m ddi.evalh.p1_expansion_artifacts build     # CYP2D6 is fitted once if its S0 model is missing
    python -m ddi.evalh.p1_expansion_artifacts verify    # re-hash and compare with the manifest

The final model of an enzyme is the pooled fit on the whole table at the committed settings and seeds (the "S0"
cell: committed split, seed 20261123, the stage-4 family set, validation-selected family, calibrator and
threshold). Nothing is re-selected: the S0 artefact written by ``p1_expansion_down`` is copied, versioned and
documented. Research prototype, not for clinical use.
"""

from __future__ import annotations

import csv
import hashlib
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import joblib

from ddi.evalh import p1_expansion as X
from ddi.evalh import p1_expansion_down as D

MODELS = X.ROOT / "models"
MANIFEST = X.RESULTS / "p1_expansion_model_artefacts.json"
KEYS = ("cyp2d6", "cyp2c9", "cyp2c19", "cyp1a2")
NOT_WIRED = {"cyp2d6": "not admitted (split-dependent); never wired"}


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def build_one(key: str) -> dict:
    enz = X.ENZYMES[key]
    src = D.EXPORT / key / "S0"
    if not (src / "audit.json").exists():
        D.fit_one(key, "S0")
    art = joblib.load(src / "model.joblib")
    audit = json.loads((src / "audit.json").read_text())
    with (X.RESULTS / f"p1_expansion_e1_{key}_runs.csv").open(encoding="utf-8") as h:
        e1 = next(r for r in csv.DictReader(h) if r["variant"] == "both" and r["seed"] == "20261123" and r["rep"] == "0")
    version = f"p1-expansion-{key}-v1"
    art["version"], art["as_of"] = version, date.today().isoformat()
    art["eligible_for_rule_hypotheses"] = key != "cyp2d6"      # not admitted: never offered to the rule layer
    d = MODELS / version
    d.mkdir(parents=True, exist_ok=True)
    art["provenance"] = {
        "built": date.today().isoformat(), "enzyme": key, "git_sha": subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(),
        "protocol_sha256": "0350cb4582ba9aee8de16f0cd8800c49532cfbfdaeb78714213abdf0b9779a39",
        "chembl_export_sha256": X.sha256_file(enz.chembl_csv), "veith_file_sha256": enz.veith_sha256,
        "settings": "committed stage-4 family set (descriptor, RF, XGBoost, RBF SVM, D-MPNN depth 3 and 5, ensemble); "
                    "validation-selected family, Platt calibrator and threshold; scaffold split seed 20261123; "
                    "model, calibrator and graph seeds 20261123; gate unchanged",
        "selected_family": audit["selected_family"], "threshold": audit["threshold"],
        "gate_on_its_own_test_fold": {k: audit[k] for k in ("emitted", "precision", "precision_lower",
                                                           "ap_gain_over_descriptor_lower", "gate_pass")},
        "chembl_only_test": audit["chembl_only_test"], "screen_only_test": audit["screen_only_test"],
        "label": ("passes the gate with screen help" if key in ("cyp2c9", "cyp2c19", "cyp1a2")
                  else "split-dependent: not admitted; stored for reference only"),
        "wired": NOT_WIRED.get(key, "behind DDI_P1_EXPANSION on branch research/p1-expansion-wired only"),
        "graph_model_note": "the depth-3 graph model is not bit-for-bit repeatable; a refit can differ slightly"}
    joblib.dump(art, d / "model.joblib", compress=3)
    (d / "provenance.json").write_text(json.dumps(art["provenance"], indent=2, default=float))
    (d / "evaluation.json").write_text((src / "evaluation.json").read_text())
    sums = {f.name: _sha(f) for f in sorted(d.iterdir()) if f.name != "SHA256SUMS"}
    (d / "SHA256SUMS").write_text("".join(f"{h}  {n}\n" for n, h in sums.items()))
    return {"path": str(d.relative_to(X.ROOT)), "sha256": sums, "provenance": art["provenance"],
            "matches_e1_committed_fit": (int(e1["emitted"]) == audit["emitted"]
                                         and e1["selected_family"] == audit["selected_family"])}


def build() -> dict:
    out = {k: build_one(k) for k in KEYS}
    MANIFEST.write_text(json.dumps({"models_are_not_in_git": True, "artefacts": out}, indent=2, default=float))
    return out


def verify() -> None:
    m = json.loads(MANIFEST.read_text())["artefacts"]
    for k, v in m.items():
        for name, h in v["sha256"].items():
            assert _sha(X.ROOT / v["path"] / name) == h, (k, name)
    print("verified", list(m))


def main(argv=None) -> None:
    a = list(sys.argv[1:] if argv is None else argv)
    if a == ["build"]:
        for k, v in build().items():
            print(k, v["path"], v["sha256"]["model.joblib"], "e1_match", v["matches_e1_committed_fit"])
    elif a == ["verify"]:
        verify()
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
