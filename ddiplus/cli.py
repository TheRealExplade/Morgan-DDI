"""python -m ddiplus report warfarin fluconazole aspirin --out report.html [--narrate]"""
import argparse
from pathlib import Path


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ddiplus report")
    ap.add_argument("names", nargs="+")
    ap.add_argument("--out", default="ddi_report.html")
    ap.add_argument("--narrate", action="store_true", help="add BioMistral plain-words rewrites (about 10 s per passage)")
    ap.add_argument("--narrate-pairs", type=int, default=6, help="rewrite at most this many pairs")
    a = ap.parse_args(argv)
    from . import analyse as A
    from .render import standalone_html
    data = A.analyse(a.names)
    if a.narrate:
        from .summarise import summarise
        data["summary"] = summarise(data["digest"])
        done = 0
        for p in data["pairs"]:
            if done >= a.narrate_pairs: break
            if p["literature"]["passages"]:
                p["narrations"] = A.narrate_pair(*p["names"]); done += 1
    Path(a.out).write_text(standalone_html(data), encoding="utf-8")
    print(f"wrote {a.out} ({len(data['pairs'])} pairs)")
