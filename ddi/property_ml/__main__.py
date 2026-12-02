"""Reproduce the CYP3A4 benchmark, inspect P1, or run the local review."""

import argparse
import hashlib
import json
import os
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    fit = modes.add_parser("train", help="Curate the export and train the held-out benchmark")
    fit.add_argument("--endpoint", choices=("cyp3a4", "cyp2d6"), default="cyp3a4")
    fit.add_argument("--csv", type=Path, default=None,
                     help="defaults to data/raw/chembl/<endpoint>_activities_raw.csv")
    fit.add_argument("--out", type=Path, required=True)
    fit.add_argument("--families", default=None,
                     help="comma-separated families; default is the committed grid "
                          "(descriptor,random_forest,xgboost). 'rbf_svm' is the opt-in "
                          "comparison family and is OFF unless named here.")
    fit.add_argument("--version", default=None,
                     help="artifact version string; defaults to p1-chembl-<endpoint>-v1. "
                          "Set it for a re-run so the identity cannot collide with a "
                          "frozen artifact's.")
    for mode in ("predict", "check", "study", "demo", "web"):
        command = modes.add_parser(mode)
        command.add_argument("--db", type=Path, default=Path("data/ddi.sqlite"))
        command.add_argument("--model", type=Path, default=Path("models/p1-chembl-cyp3a4-v1/model.joblib"))
        if mode in {"predict", "check"}:
            command.add_argument("names", nargs="+")
        if mode == "check":
            command.add_argument("--json", action="store_true")
            command.add_argument("--retrieved-only", action="store_true")
        if mode == "web":
            command.add_argument("--ui-dir", type=Path, default=Path("../Morgan-ui"))
            command.add_argument("--port", type=int, default=8001)
    args = parser.parse_args()
    if args.mode == "train":
        from .curate import ENDPOINTS
        from .train import train
        endpoint = ENDPOINTS[args.endpoint]
        csv_path = args.csv or Path(f"data/raw/chembl/{args.endpoint}_activities_raw.csv")
        from .train import DEFAULT_FAMILIES
        families = (tuple(f.strip() for f in args.families.split(",") if f.strip())
                    if args.families else DEFAULT_FAMILIES)
        train(csv_path, args.out, endpoint=endpoint,
              version=args.version or f"p1-chembl-{args.endpoint}-v1",
              families=families)
        return
    os.environ.setdefault("DDI_OFFLINE", "1")
    if args.mode == "web":
        from .web import create_app
        app = create_app(args.db, args.model, args.ui_dir)
        print(f"DDI experimental review at http://127.0.0.1:{args.port}", flush=True)
        app.run(host="127.0.0.1", port=args.port, debug=False, use_reloader=False)
        return

    from .runtime import load
    from .study import check_case, demo_and_coverage, invoke_check, read_only_store, run_check

    predictor = None if getattr(args, "retrieved_only", False) else load(args.model)
    if args.mode == "study":
        from .train import write_json
        coverage, manifest = demo_and_coverage(args.db, predictor)
        write_json(args.model.with_name("coverage.json"), coverage)
        write_json(args.model.with_name("demo_cases.json"), manifest)
        print(json.dumps(coverage, indent=2))
        return
    store = read_only_store(args.db)
    if args.mode == "demo":
        manifest = json.loads(args.model.with_name("demo_cases.json").read_text(encoding="utf-8"))
        if (hashlib.sha256(args.db.read_bytes()).hexdigest() != manifest["snapshot_sha256"]
                or predictor.artifact["version"] != manifest["model_version"]):
            parser.error("The database or model version differs from the demo manifest")
        for case in manifest["cases"]:
            reproduced = check_case(store, case["names"], predictor, case["category"])
            print(f'\n{case["category"].upper()} · {" + ".join(case["names"])}\n{reproduced["text"]}')
        result = run_check(store, manifest["regimen"], predictor)
        assert result["pairs_analysed"] == manifest["pair_count"]
        print(f'\nREGIMEN · {result["pairs_analysed"]} unordered pairs\n')
        print(run_check(store, manifest["regimen"], predictor, as_json=False))
    elif args.mode == "check":
        if len(args.names) < 2:
            parser.error("give at least two names")
        result = invoke_check(store, args.names, predictor, as_json=args.json)
        print(result.output, end="")
        if result.exit_code:
            raise SystemExit(result.exit_code)
    else:
        from ddi import cli, phrases
        from ddi.data.registry import default_registry
        from .runtime import assessment_lines
        services = cli.Services(store, default_registry())
        drugs = [services.resolve(name) for name in args.names]
        if any(d.identity_status != "verified" for d in drugs):
            parser.error("one or more names could not be verified")
        assessments = predictor.assess(drugs, store)
        print(phrases.assert_no_forbidden("\n".join(assessment_lines(assessments))))


if __name__ == "__main__":
    main()
