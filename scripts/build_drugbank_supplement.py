"""Extract the DrugBank-derived supplement from the ddi/ data build.

    python scripts/build_drugbank_supplement.py [path/to/ddi/build/v1.0]

Writes data/drugbank_supplement.sqlite (local only, gitignored) with
  pk(drug_key, kind, gene, actions)       enzyme / transporter annotations of the linked drugs
  pairs(a_key, b_key, description)        DrugBank's interaction statements between linked drugs
  meta(k, v)                              counts and provenance

Why it exists: on the 132 Stockley's pairs whose monograph names a CYP enzyme, this route names a
supported enzyme for 83% of them against 39% for Morgan's rules at equal precision (results/channels_eval.json).

LICENCE: DrugBank is not redistributable. This file stays local, and everything derived from it is shown as
"supplementary" and labelled with its source; the paper's validated path (DDInter + FDA + Stockley's) is untouched.
"""
import json, sqlite3, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ddiplus.names import get_index, norm

SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "ddi" / "build" / "v1.0"
OUT = ROOT / "data" / "drugbank_supplement.sqlite"
names = get_index()
store = sqlite3.connect(f"file:{ROOT / 'data' / 'ddi.sqlite'}?mode=ro", uri=True)
skeleton_to_key = {}
for key, skel in store.execute("select drug_key, inchikey_skeleton from drugs where inchikey_skeleton is not null"):
    skeleton_to_key.setdefault(skel, set()).add(key)

t0 = time.time()
link, how = {}, {"name": 0, "skeleton": 0, "synonym": 0}
records = [json.loads(l) for l in open(SRC / "drugs.jsonl")]
for d in records:
    nm = d.get("names") or {}
    primary = [d.get("name"), d.get("common_name"), nm.get("inn"), nm.get("us_generic"), nm.get("drugbank_name")]
    keys = {names.name_key.get(norm(x)) for x in primary if x}
    keys.discard(None)
    if len(keys) == 1:
        link[d["drugbank_id"]] = keys.pop(); how["name"] += 1; continue
    ik = (d.get("structure") or {}).get("inchikey")
    if ik and len(skeleton_to_key.get(ik[:14], ())) == 1:
        link[d["drugbank_id"]] = next(iter(skeleton_to_key[ik[:14]])); how["skeleton"] += 1; continue
    keys = {names.name_key.get(norm(x)) for x in (d.get("synonyms") or [])}
    keys.discard(None)
    if len(keys) == 1:
        link[d["drugbank_id"]] = keys.pop(); how["synonym"] += 1
print(f"linked {len(link)} of {len(records)} DrugBank drugs to {len(set(link.values()))} store drugs {how}", flush=True)

OUT.unlink(missing_ok=True)
con = sqlite3.connect(OUT)
con.executescript("create table pk(drug_key text, kind text, gene text, actions text);"
                  "create table pairs(a_key text, b_key text, description text);"
                  "create table meta(k text, v text); create index pk_k on pk(drug_key); create index pairs_ab on pairs(a_key, b_key);")
n_pk = 0
for d in records:
    key = link.get(d["drugbank_id"])
    if not key: continue
    for kind, block in (("enzyme", d.get("enzymes") or []), ("transporter", d.get("transporters") or [])):
        for e in block:
            if e.get("gene"):
                con.execute("insert into pk values (?,?,?,?)", (key, kind, e["gene"], json.dumps(sorted(set(e.get("actions") or [])))))
                n_pk += 1
n_pairs = 0
for line in open(SRC / "interactions.jsonl"):
    r = json.loads(line)
    ka, kb = link.get(r["a"]), link.get(r["b"])
    if ka and kb and ka != kb:
        a, b = sorted((ka, kb))
        con.execute("insert into pairs values (?,?,?)", (a, b, " | ".join(r.get("descriptions") or [])[:600])); n_pairs += 1
meta = json.load(open(SRC / "MANIFEST.json")) if (SRC / "MANIFEST.json").exists() else {}
con.executemany("insert into meta values (?,?)", [("source", "DrugBank (academic export) via ddi/build/v1.0"), ("linked_drugs", str(len(set(link.values())))),
                                                  ("pk_rows", str(n_pk)), ("pair_rows", str(n_pairs)), ("manifest", json.dumps(meta)[:500])])
con.commit(); con.close()
print(f"pk rows {n_pk}, pair rows {n_pairs}, wrote {OUT} ({OUT.stat().st_size / 1e6:.1f} MB) in {time.time() - t0:.0f}s")
