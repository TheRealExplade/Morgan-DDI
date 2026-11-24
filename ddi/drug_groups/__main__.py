"""Prepare, train, audit or demonstrate the isolated drug-group research model."""

import argparse
import json
from pathlib import Path

from ddi.property_ml.train import write_json
from . import dashboard, data, fit, gate, neighbour, triage
from .runtime import Study


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("--parquet", required=True, type=Path)
    prepare.add_argument("--targets", required=True, type=Path)
    prepare.add_argument("--out", required=True, type=Path)
    train = commands.add_parser("train")
    train.add_argument("--snapshot", required=True, type=Path)
    train.add_argument("--out", required=True, type=Path)
    nn = commands.add_parser("neighbour-baseline")
    nn.add_argument("--snapshot", required=True, type=Path)
    nn.add_argument("--model-dir", required=True, type=Path)
    nn.add_argument("--out", required=True, type=Path)
    bands = commands.add_parser("similarity-bands")
    bands.add_argument("--predictions", required=True, type=Path)
    bands.add_argument("--out", required=True, type=Path)
    dash = commands.add_parser("dashboard")
    dash.add_argument("--db", required=True, type=Path)
    dash.add_argument("--model", required=True, type=Path)
    dash.add_argument("--out", required=True, type=Path)
    dash.add_argument("--demos", type=Path, help="cache file for the captured live demo runs")
    tri = commands.add_parser("triage")
    tri.add_argument("--coverage", required=True, type=Path)
    tri.add_argument("--flags", type=Path, default=Path("config/drug_group_triage.v1.json"))
    tri.add_argument("--out", required=True, type=Path)
    for name in ("demo", "coverage"):
        command = commands.add_parser(name)
        command.add_argument("--db", required=True, type=Path)
        command.add_argument("--model", required=True, type=Path)
        command.add_argument("--filtered", action="store_true",
                             help="enable the v1.1 evidence gate; omit for the unchanged v1 mode")
        command.add_argument("--policy", type=Path, default=gate.POLICY)
        if name == "demo":
            command.add_argument("names", nargs="+")
        else:
            command.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if args.command == "prepare":
        data.mirror(args.parquet, args.targets)
        data.curate(args.targets, args.out)
    elif args.command == "train":
        fit.run(args.snapshot, args.out)
    elif args.command == "neighbour-baseline":
        neighbour.run(args.snapshot, args.model_dir, args.out)
    elif args.command == "similarity-bands":
        neighbour.strata(args.predictions, args.out)
    elif args.command == "dashboard":
        dashboard.run(args.out, args.db, args.model, args.demos)
    elif args.command == "triage":
        report = triage.run(args.coverage, args.flags, args.out)
        print(json.dumps({k: report[k] for k in
                          ("candidates_in", "verdicts", "by_rule", "retained_after_flagging")}, indent=2))
    else:
        study = Study(args.db, args.model, gate=gate.Gate(args.policy) if args.filtered else None)
        if args.command == "demo":
            print(json.dumps(study.demo(args.names), indent=2))
        elif args.out.exists():
            raise FileExistsError(args.out)
        else:
            write_json(args.out, study.coverage(args.db))


if __name__ == "__main__":
    main()
