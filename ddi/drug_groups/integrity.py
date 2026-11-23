"""Capture and compare protected artifact hashes for the isolated experiment."""

import argparse
import json
import subprocess
from pathlib import Path

from .data import digest
from ddi.property_ml.train import write_json

BASE = "8134c98f5078480b7d481efc6793fa2676c792b5"
AREAS = ("models", "results", "splits", "ui", "reports", "ddi/evalh", "ddi/models")
OLD = ("models", "results", "splits", "reports", "ui")


def capture():
    tracked = subprocess.check_output(["git", "ls-tree", "-r", "-z", "--name-only", BASE, "--", *AREAS])
    paths = {Path(s.decode("utf-8")) for s in tracked.split(b"\x00") if s}
    for repo in (Path("../.."), Path("../direct-ddi-generalization")):
        for area in OLD:
            paths.update(p for p in (repo / area).rglob("*") if p.is_file() and "__pycache__" not in p.parts)
        for path in ("ddi/property_ml/web.py", "ddi/direct_ddi/__main__.py"):
            if (repo / path).is_file():
                paths.add(repo / path)
    paths.update(Path("../..").glob("data/ddi.sqlite*"))
    paths.update(Path("../../data/raw/chembl").glob("cyp3a4_activities_raw.csv"))
    paths.update(Path("../../data/raw/chembl/p1-chembl-cyp3a4-v1").glob("*.csv"))
    return {p.as_posix(): digest(p) for p in sorted(paths)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("capture", "verify"))
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    observed = capture()
    if args.action == "capture":
        if args.manifest.exists():
            raise FileExistsError(args.manifest)
        write_json(args.manifest, {"baseline": BASE, "sha256": observed})
        print(f"Captured {len(observed)} protected files")
    else:
        wanted = json.loads(args.manifest.read_bytes())["sha256"]
        changed = [p for p, h in wanted.items() if observed.get(p) != h]
        if changed:
            raise ValueError(f"Protected bytes changed: {changed}")
        print(f"Verified {len(wanted)} protected files")


if __name__ == "__main__":
    main()
