"""Prepare, train, audit or demonstrate the isolated drug-group research model."""

import argparse
import json
from pathlib import Path

from ddi.property_ml.train import write_json
from . import data, fit, neighbour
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
    for name in ("demo", "coverage"):
        command = commands.add_parser(name)
        command.add_argument("--db", required=True, type=Path)
        command.add_argument("--model", required=True, type=Path)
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
    else:
        study = Study(args.db, args.model)
        if args.command == "demo":
            print(json.dumps(study.demo(args.names), indent=2))
        elif args.out.exists():
            raise FileExistsError(args.out)
        else:
            write_json(args.out, study.coverage(args.db))


if __name__ == "__main__":
    main()
