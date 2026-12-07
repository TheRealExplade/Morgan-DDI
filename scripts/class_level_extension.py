"""Class-level extension of the Stockley validation: expand class headings through a crosswalk
and run the engine on the pairs no pair-level or earlier engine run already covers.

Outcome per pair: A documented only, B rules finding only, C neither, D both (engine route
tiers, as in scripts/stockley_validation.py). Intervals: 1,000 resamples, seed 0, clustered
by drug (the validation script's own bootstrap) and by heading (resampling headings, a pair
is kept if any of its headings is drawn). Headings appear only as opaque ids; no book text is
read into any output.

Local inputs that are not in the repository (as for the v2 run): ~/stockleys-meta/lookup_index.json
(heading structure) and ~/stockleys-meta/crosswalk_v2/_step7_engine.json (the earlier 93-pair
engine sample, excluded as before). The store is opened through a copy.

  --crosswalk crosswalk/v3        the crosswalk to expand through
  --book-only                     leave out the C2/C3 decision additions (book-named drugs only)
  --legacy-exclusions             v2 protocol: drop headings that touch the four then-open classes or
                                  the three then-unsure names. Used only to reproduce the v2 run.
  --sets-only                     build the pair set and counts, no engine, no intervals
"""
import argparse
import collections
import csv
import gzip
import importlib.util
import json
import shutil
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
META = Path.home() / "stockleys-meta"
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location("sv", ROOT / "scripts" / "stockley_validation.py")
sv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sv)

LEGACY_OPEN = {"anthracyclines", "azoles", "barbiturates", "immunoglobulins"}
LEGACY_UNSURE = {"diclofenac topical", "sodium edetate", "topical minoxidil"}
BOOK_ONLY_DROP = ("azoles", "barbiturates")                 # C2 and C3 additions
pk = lambda p: tuple(sorted(p))                                # noqa: E731


def load_crosswalk(cw, book_only):
    cm = json.loads((cw / "class_members.json").read_text(encoding="utf-8"))
    members = {}
    for c, v in cm.items():
        if c.startswith("_"):
            continue
        keys = [m["key"] for m in v["members"]]
        if book_only and c in BOOK_ONLY_DROP:
            drop = set(v.get("decision_adds", []))
            keys = [k for k in keys if k not in drop]
        members[c] = set(keys)
    toks = {}
    for r in csv.DictReader((cw / "name_to_key.csv").open(encoding="utf-8", newline="")):
        toks[r["token"]] = dict(kind=r["kind"], cls=r["class"],
                                keys={k for k in r["store_keys"].split(";") if k},
                                caveat=r.get("route_caveat", ""))
    return members, toks


def side(tokens, members, toks):
    """('class'|'drug', class names, member keys, caveat) or None when the side is not purely
    mapped classes or purely mapped drugs (unmapped or unmapped-by-decision tokens give None)."""
    info = [toks.get(t) for t in tokens]
    if any(i is None for i in info):
        return None
    kinds = {i["kind"] for i in info}
    if kinds == {"class"}:
        ks = set().union(*(members[i["cls"]] for i in info))
        return "class", {i["cls"] for i in info}, ks, ""
    if kinds == {"drug"} and all(i["keys"] for i in info):
        return "drug", set(), set().union(*(i["keys"] for i in info)), "".join(sorted({i["caveat"] for i in info}))
    return None


def build_units(cw, book_only):
    members, toks = load_crosswalk(cw, book_only)
    mono = json.load(open(META / "lookup_index.json"))["monographs"]
    heads, hclass, hcav, hsides = collections.defaultdict(set), {}, {}, {}
    for mid, v in mono.items():
        if len(v["sides"]) != 2:
            continue
        s = [side(x, members, toks) for x in v["sides"]]
        if None in s or not any(x[0] == "class" for x in s):
            continue
        hclass[mid] = s[0][1] | s[1][1]
        hcav[mid] = s[0][3] or s[1][3]
        hsides[mid] = {t for x in v["sides"] for t in x}
        for a in s[0][2]:
            for b in s[1][2]:
                if a != b:
                    heads[pk((a, b))].add(mid)
    return heads, hclass, hcav, hsides, members


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--crosswalk", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--label", default="")
    ap.add_argument("--book-only", action="store_true")
    ap.add_argument("--legacy-exclusions", action="store_true")
    ap.add_argument("--sets-only", action="store_true")
    ap.add_argument("--before", type=Path, help="earlier class_level_pairs.csv, for the exact pair diff")
    ap.add_argument("--before-summary", type=Path)
    a = ap.parse_args()
    cw = (ROOT / a.crosswalk) if not a.crosswalk.is_absolute() else a.crosswalk
    if a.out.exists():
        raise FileExistsError(a.out)

    heads, hclass, hcav, hsides, members = build_units(cw, a.book_only)
    if a.legacy_exclusions:
        ex = {m for m, c in hclass.items() if (c & LEGACY_OPEN) or (hsides[m] & LEGACY_UNSURE)}
    else:
        ex = set()
    all_pairs = set(heads)
    primary = {p for p in all_pairs if heads[p] - ex}

    tmp = Path(tempfile.mkdtemp(prefix="classlevel-"))
    copy = tmp / "ddi.sqlite"
    shutil.copyfile(ROOT / "data/ddi.sqlite", copy)
    db = sqlite3.connect(f"file:{copy}?mode=ro", uri=True)
    resolve = sv.build_resolver(db)
    p882 = set()
    for r in csv.DictReader((ROOT / "ddi_data_package/stockley_validation_pairs.csv").open(encoding="utf-8-sig")):
        ka, _ = resolve(r["drug_a_name"])
        kb, _ = resolve(r["drug_b_name"])
        if ka and kb and ka != kb:
            p882.add(pk((ka, kb)))
    s7 = {pk((x["a"], x["b"])) for x in json.load(open(META / "crosswalk_v2/_step7_engine.json"))}
    rec = {pk((r[0], r[1])) for r in list(csv.reader(gzip.open(ROOT / "splits/v1/eval_pairs/recorded.csv.gz", "rt")))[1:]}
    ov = dict(p882_resolved=len(p882), ov_882=len(primary & p882), ov_step7_engine_sample=len(primary & s7),
              ov_splits_recorded_informational=len(primary & rec))
    final = primary - p882 - s7
    unres = {q for q in final if any(k.startswith("dk_unresolved_") for k in q)}
    ov["dropped_dk_unresolved"] = len(unres)
    final -= unres
    in_store = {r[0] for r in db.execute("select drug_key from drugs")}
    missing = {q for q in final if not set(q) <= in_store}
    ov["dropped_key_not_in_store"] = len(missing)
    ov["distinct_keys_not_in_store"] = len({k for q in missing for k in q if k not in in_store})
    final -= missing
    counts = dict(all_pairs=len(all_pairs), excluded_headings=len(ex), primary=len(primary),
                  only_excluded=len(all_pairs - primary), **ov, final=len(final))
    caveat_pairs = sorted(p for p in final if any(hcav.get(h) for h in heads[p]))
    counts["route_caveat_pairs"] = len(caveat_pairs)
    counts["headings_expanded"] = len(hclass)
    print(counts, flush=True)
    if a.sets_only:
        a.out.mkdir(parents=True)
        json.dump(dict(label=a.label, counts=counts), open(a.out / "sets_only.json", "w"), indent=1)
        with gzip.open(a.out / "pairs.csv.gz", "wt", newline="") as h:
            w = csv.writer(h)
            w.writerow(["drug_key_a", "drug_key_b"])
            for p in sorted(final):
                w.writerow(p)
        shutil.rmtree(tmp, ignore_errors=True)
        return

    from ddi.cli import Services
    from ddi.data.store import Store
    svc = Services(store=Store(f"sqlite:///{copy}"), registry=None, property_predictor=None)
    todo = sorted(final)
    res, t0 = {}, time.time()
    for i, (x, y) in enumerate(todo):
        d, h, _tier, _f, _fr = sv.run_engine(svc, x, y)
        res[(x, y)] = "D" if d and h else "A" if d else "B" if h else "C"
        if i % 10000 == 0:
            print(i, round(time.time() - t0), flush=True)
    shutil.rmtree(tmp, ignore_errors=True)
    print("engine seconds", round(time.time() - t0), flush=True)

    def drug_boot(pairs):
        return {o: sv.boot([(x, y, int(res[(x, y)] == o), 1) for x, y in pairs]) for o in "ABCD"}

    def head_boot(pairs, n_boot=sv.N_BOOT, seed=sv.SEED):
        hs = sorted({h for p in pairs for h in heads[p] - ex})
        hi = {h: i for i, h in enumerate(hs)}
        mem = [np.array([hi[h] for h in heads[p] - ex]) for p in pairs]
        lab = np.array([res[p] for p in pairs])
        rng = np.random.default_rng(seed)
        flat = np.concatenate(mem)
        ptr = np.repeat(np.arange(len(pairs)), [len(m) for m in mem])
        st = {o: [] for o in "ABCD"}
        for _ in range(n_boot):
            drawn = np.zeros(len(hs), bool)
            drawn[rng.integers(0, len(hs), len(hs))] = True
            inc = np.zeros(len(pairs), bool)
            inc[ptr[drawn[flat]]] = True
            n = inc.sum()
            for o in "ABCD":
                st[o].append(((lab == o) & inc).sum() / n)
        return {o: dict(p=float((lab == o).mean()), lo=float(np.quantile(st[o], .025)),
                        hi=float(np.quantile(st[o], .975)), n=len(pairs), k=int((lab == o).sum()),
                        headings=len(hs)) for o in "ABCD"}

    def conc(pairs):
        hp, cp = collections.defaultdict(set), collections.defaultdict(set)
        for p in pairs:
            for h in heads[p] - ex:
                hp[h].add(p)
                for c in hclass[h]:
                    cp[c].add(p)

        def top(d):
            k = sorted(d, key=lambda z: (-len(d[z]), z))[:5]
            return dict(top5=[(z, len(d[z])) for z in k], union_share=len(set().union(*(d[z] for z in k))) / len(pairs))
        return dict(by_heading=top(hp), by_class=top(cp))

    fin = sorted(res)
    out = dict(label=a.label, crosswalk=str(a.crosswalk), book_only=a.book_only,
               legacy_exclusions=a.legacy_exclusions, counts=counts,
               drug_clustered=drug_boot(fin), heading_clustered=head_boot(fin), concentration=conc(fin),
               members={c: len(members[c]) for c in ("anthracyclines", "azoles", "barbiturates", "immunoglobulins")})
    # exact diff against the earlier run
    if a.before:
        old = {(r["drug_key_a"], r["drug_key_b"]): r["outcome"] for r in csv.DictReader(a.before.open())}
        both = set(old) & set(res)
        added, removed = sorted(set(res) - set(old)), sorted(set(old) - set(res))
        out["diff_vs_before"] = dict(
            before_pairs=len(old), after_pairs=len(res), added=len(added), removed=len(removed),
            common=len(both), common_outcome_changed=sum(old[p] != res[p] for p in both),
            added_outcomes=dict(collections.Counter(res[p] for p in added)),
            removed_outcomes=dict(collections.Counter(old[p] for p in removed)))
    if a.before_summary:
        b = json.load(open(a.before_summary))
        out["before"] = dict(final=b["counts"]["final"], drug_clustered=b["primary"]["drug_clustered"],
                             heading_clustered=b["primary"]["heading_clustered"])
    a.out.mkdir(parents=True)
    json.dump(out, open(a.out / "summary.json", "w"), indent=1)
    with gzip.open(a.out / "pairs.csv.gz", "wt", newline="") as h:
        w = csv.writer(h)
        w.writerow(["drug_key_a", "drug_key_b", "outcome", "n_headings", "route_caveat"])
        cav = set(caveat_pairs)
        for p in fin:
            w.writerow([*p, res[p], len(heads[p] - ex), "topical" if p in cav else ""])
    print(json.dumps({o: round(v["p"], 4) for o, v in out["drug_clustered"].items()}))


if __name__ == "__main__":
    main()
