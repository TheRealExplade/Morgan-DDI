"""D4 store-wide audit: the Gate 1 checks over every drug in the store.

    python -m ddi.data.chem.audit           # -> reports/d4_audit.json

1. determinism   two fresh processes, different PYTHONHASHSEED, no cache:
                 SHA-256 over every drug's bits must match
2. salt/parent   drugs sharing a salt parent (differ only by counter-ion or
                 solvent) must have identical fingerprints
3. stereo        drugs sharing an InChIKey skeleton but not the full key
                 (stereoisomers) must have DIFFERENT fingerprints
4. coverage      every featurisable drug yields a Representation
5. None          biologics, mixtures, unknown modality, no structure -> None

Also reports every fingerprint-identical group (ECFP4 bits), classified,
because E1 groups by exactly that.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

from rdkit import Chem
from sqlalchemy import select

from ddi.contracts.records import Drug, Representation
from ddi.data import store as S
from ddi.data.chem.features import (
    REPRESENTATION_VERSION,
    featurizable,
    featurize,
    representation_from_smiles,
    feature_smiles,
)
from ddi.data.chem.standardize import StandardizationError, salt_parent
from ddi.data.store import Store, default_store

REPORTS = Path("reports")


def all_drugs(store: Store) -> list[Drug]:
    with store.engine.connect() as c:
        keys = c.execute(select(S.drugs.c.drug_key).order_by(S.drugs.c.drug_key)).scalars().all()
    return [store.get_drug(k) for k in keys]


def fp_bytes(rep: Representation) -> bytes:
    return json.dumps([rep.ecfp4_bits, rep.ecfp4_counts, rep.fcfp4_bits,
                       sorted(rep.descriptors.items())], separators=(",", ":")).encode()


def fresh_digest(store_url: str) -> str:
    """SHA-256 over every featurisable drug, computed from SMILES, no cache."""
    store = Store(store_url)
    h = hashlib.sha256()
    for d in all_drugs(store):
        if featurizable(d):
            h.update(d.drug_key.encode())
            h.update(fp_bytes(representation_from_smiles(d.drug_key, feature_smiles(d))))
    return h.hexdigest()


def _digest_in_subprocess(store_url: str, seed: str) -> str:
    env = {**os.environ, "PYTHONHASHSEED": seed}
    out = subprocess.run(
        [sys.executable, "-c",
         "import sys; from ddi.data.chem.audit import fresh_digest; "
         "print(fresh_digest(sys.argv[1]))", store_url],
        env=env, capture_output=True, text=True, check=True)
    return out.stdout.strip()


def run(store: Store | None = None, store_url: str | None = None) -> dict:
    store = store or default_store()
    store_url = store_url or str(store.engine.url)
    drugs = all_drugs(store)
    rep: dict = {"representation_version": REPRESENTATION_VERSION}

    # 4 + 5: coverage, and None for everything without a usable structure.
    t0 = time.perf_counter()
    reps: dict[str, Representation] = {}
    failures, none_wrong, none_by = [], [], defaultdict(int)
    for d in drugs:
        try:
            r = featurize(d, store=store)
        except Exception as exc:     # a raise is itself a failure of criterion 5
            failures.append({"drug_key": d.drug_key, "name": d.canonical_name,
                             "error": f"{type(exc).__name__}: {exc}"})
            continue
        if featurizable(d):
            if r is None:
                failures.append({"drug_key": d.drug_key, "name": d.canonical_name,
                                 "error": "None for a featurisable drug"})
            else:
                reps[d.drug_key] = r
        else:
            none_by[f"{d.identity_status}/{d.modality}/{d.structure_status}"] += 1
            if r is not None:
                none_wrong.append(d.drug_key)
    n_feat = sum(featurizable(d) for d in drugs)
    rep["coverage"] = {"featurisable": n_feat, "represented": len(reps),
                       "failures": failures, "seconds": round(time.perf_counter() - t0, 1)}
    rep["none"] = {"returned_none_by_kind": dict(none_by), "non_none_for_unfeaturisable":
                   none_wrong, "raised": len([f for f in failures if "None" not in f["error"]])}

    # 1: determinism across processes and hash seeds, cache bypassed.
    d1 = _digest_in_subprocess(store_url, "1")
    d2 = _digest_in_subprocess(store_url, "12345")
    h = hashlib.sha256()
    for d in drugs:
        if d.drug_key in reps:
            h.update(d.drug_key.encode())
            h.update(fp_bytes(reps[d.drug_key]))
    rep["determinism"] = {"process_seed_1": d1, "process_seed_12345": d2,
                          "stored": h.hexdigest(), "identical": d1 == d2 == h.hexdigest()}

    by_key = {d.drug_key: d for d in drugs}
    feat = [by_key[k] for k in reps]

    # 2: salt/parent groups.
    parent: dict[str, str] = {}
    for d in feat:
        try:
            parent[d.drug_key] = salt_parent(d.smiles_std)
        except StandardizationError:
            pass
    groups = defaultdict(list)
    for k, sp in parent.items():
        groups[sp].append(k)
    def organic(smi: str) -> bool:
        m = Chem.MolFromSmiles(smi)
        return m is not None and any(a.GetAtomicNum() == 6 for a in m.GetAtoms())

    shared = [(sp, ks) for sp, ks in groups.items()
              if len({by_key[k].smiles_std for k in ks}) > 1]
    # An inorganic "salt parent" (nitrate, a bare cation) is not the drug: the
    # metal is. Those drugs are distinct by design (feat-v2) and must differ.
    salt_groups = [ks for sp, ks in shared if organic(sp)]
    inorganic = [ks for sp, ks in shared if not organic(sp)]
    salt_bad = [[by_key[k].canonical_name for k in ks] for ks in salt_groups
                if len({fp_bytes(reps[k]) for k in ks}) > 1]
    inorg_merged = [[by_key[k].canonical_name for k in ks] for ks in inorganic
                    if len({fp_bytes(reps[k]) for k in ks}) < len(ks)]
    rep["salt_parent"] = {
        "groups": len(salt_groups), "drugs": sum(map(len, salt_groups)),
        "groups_not_identical": salt_bad,
        "examples": [[by_key[k].canonical_name for k in ks] for ks in salt_groups[:15]],
        "inorganic_kept_distinct": [[by_key[k].canonical_name for k in ks] for ks in inorganic],
        "inorganic_wrongly_merged": inorg_merged}

    # 3: stereoisomers = same skeleton, different full key, different salt parent.
    sk = defaultdict(list)
    for d in feat:
        sk[d.inchikey_skeleton].append(d.drug_key)
    stereo_pairs, same_fp = [], []
    for ks in sk.values():
        for i, a in enumerate(ks):
            for b in ks[i + 1:]:
                if by_key[a].inchikey == by_key[b].inchikey:
                    continue
                if parent.get(a) is not None and parent.get(a) == parent.get(b):
                    continue          # a salt/protonation variant, covered by check 2
                pair = (by_key[a].canonical_name, by_key[b].canonical_name)
                stereo_pairs.append(pair)
                if fp_bytes(reps[a]) == fp_bytes(reps[b]):
                    same_fp.append({"pair": pair, "smiles": [parent.get(a), parent.get(b)]})
    rep["stereo"] = {"pairs": len(stereo_pairs), "identical_fingerprints": same_fp,
                     "examples": stereo_pairs[:20]}

    # Fingerprint-identical groups (ECFP4 bits), as E1 will see them.
    fg = defaultdict(list)
    for k, r in reps.items():
        fg["".join(map(str, r.ecfp4_bits))].append(k)
    ident = [ks for ks in fg.values() if len(ks) > 1]
    classes = defaultdict(list)
    for ks in ident:
        names = [by_key[k].canonical_name for k in ks]
        if len({parent.get(k) for k in ks}) == 1:
            classes["same_salt_parent"].append(names)
        elif len({by_key[k].inchikey_skeleton for k in ks}) == 1:
            classes["stereoisomers_same_bits"].append(names)
        else:
            classes["different_structures_same_bits"].append(names)
    rep["fingerprint_identical_groups"] = {
        "groups": len(ident), "drugs": sum(map(len, ident)),
        "by_class": {c: {"groups": len(v), "examples": v[:15]} for c, v in classes.items()}}
    return rep


def main() -> None:
    r = run()
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "d4_audit.json").write_text(json.dumps(r, indent=2, default=str), encoding="utf-8")
    print(json.dumps({k: (v if k != "salt_parent" else {x: v[x] for x in ("groups", "drugs",
                      "groups_not_identical")}) for k, v in r.items()}, indent=2, default=str))


if __name__ == "__main__":
    main()
