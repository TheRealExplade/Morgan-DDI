"""Build crosswalk/v3 from crosswalk/v2 by applying the seven decisions of a medical student, AI-assisted.

Reads crosswalk/v2 and the store (read-only); writes crosswalk/v3. Runnable from a
checkout that has data/ddi.sqlite. Nothing else changes: every other class and token is
copied from v2 byte for byte (the test checks this).

A candidate drug is added only if it resolves, through the store's own names and
synonyms, to exactly one drug key that is not already a member. A name that resolves only
to a key the class already holds (levoketoconazole -> ketoconazole) is reported as an
alias, not added.
"""
import csv
import hashlib
import json
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
V2, V3 = ROOT / "crosswalk" / "v2", ROOT / "crosswalk" / "v3"
STORE = ROOT / "data" / "ddi.sqlite"


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


# decision id -> class edits. `add` entries are candidates; only those in the store apply.
CLASS_EDITS = {
    "anthracyclines": dict(id="C1", add=["aclarubicin", "amrubicin"], remove=[]),
    "azoles": dict(id="C2", add=["levoketoconazole"], remove=[]),
    "barbiturates": dict(id="C3", add=["butalbital", "butabarbital", "hexobarbital", "aprobarbital"],
                         remove=[]),
    "immunoglobulins": dict(id="C4", add=[], remove=["bezlotoxumab", "palivizumab", "sotrovimab",
                                                     "diphtheria antitoxin"]),
}
# Name mappings. sodium edetate: salts first, edetic acid only as the fallback, calcium edetate never.
EDETATE_SALTS = ["tetrasodium edetate", "edetate disodium", "disodium edetate", "edetate tetrasodium"]
EDETATE_NEVER = {"edetate calcium", "calcium disodium edetate", "edetate calcium disodium"}


def load_store():
    db = sqlite3.connect(f"file:{STORE}?mode=ro", uri=True)
    syn, name = {}, {}
    for k, n in db.execute("select drug_key, canonical_name from drugs"):
        name[k] = n
        syn.setdefault(norm(n), set()).add(k)
    for n, k in db.execute("select name_norm, drug_key from drug_synonyms"):
        syn.setdefault(n, set()).add(k)
    return syn, name


def main():
    syn, name = load_store()
    if V3.exists() and any(V3.glob("*.csv")):
        raise SystemExit("crosswalk/v3 already exists; refusing to overwrite")
    (V3 / "scripts").mkdir(parents=True, exist_ok=True)

    cm = json.loads((V2 / "class_members.json").read_text(encoding="utf-8"))
    report = {}
    for cls, ed in CLASS_EDITS.items():
        c = cm[cls]
        held_before = list(c["held"])
        members = list(c["members"])
        keys = {m["key"] for m in members}
        rec = dict(decision=ed["id"], before=len(members), added=[], removed=[], not_in_store=[],
                   alias_of_existing_member=[], remove_not_a_member=[])
        for n in ed["remove"]:
            ks = syn.get(norm(n), set()) & set(name)
            hit = ks & keys
            if not hit:
                rec["remove_not_a_member"].append(n)
                continue
            members = [m for m in members if m["key"] not in hit]
            keys -= hit
            rec["removed"].append(dict(name=n, key=sorted(hit)[0]))
        for n in ed["add"]:
            ks = syn.get(norm(n), set()) & set(name)
            if not ks:
                rec["not_in_store"].append(n)
            elif ks <= keys:
                rec["alias_of_existing_member"].append(dict(name=n, key=sorted(ks)[0],
                                                            member=name[sorted(ks)[0]]))
            else:
                assert len(ks) == 1, (n, ks)
                (k,) = ks
                members.append(dict(key=k, name=name[k]))
                keys.add(k)
                rec["added"].append(dict(name=n, key=k, store_name=name[k]))
        members.sort(key=lambda m: m["name"].lower())
        rec["after"] = len(members)
        c["members"] = members
        c["n_members"] = len(members)
        c["status"] = "closed"
        c["held"] = []
        c["adds_not_applied"] = []
        c["decision"] = ed["id"]
        c["decision_adds"] = [a["key"] for a in rec["added"]]     # lets a run leave C2/C3 adds out
        c["decision_added_names"] = [a["store_name"] for a in rec["added"]]
        rec["held_in_v2"] = held_before
        report[cls] = rec
    cm["_notes"] = {
        "version": "crosswalk-v3",
        "decisions": "the seven decisions of a medical student, AI-assisted (C1-C4, N1-N3) are applied; see medical_student_ai_assisted_decisions.csv",
        "choline_salicylate": cm["_notes"]["choline_salicylate"],
        "known_gaps": cm["_notes"]["known_gaps"],
    }

    rows = list(csv.DictReader((V2 / "name_to_key.csv").open(encoding="utf-8", newline="")))
    # N2: look for a sodium edetate salt in the store; fall back to edetic acid; never calcium edetate.
    salt = {k for n in EDETATE_SALTS for k in syn.get(norm(n), set()) & set(name)}
    never = {k for n in EDETATE_NEVER for k in syn.get(norm(n), set()) & set(name)}
    edetic = syn[norm("edetic acid")] & set(name)
    n2_keys = sorted(salt) if salt else sorted(edetic)
    assert not (set(n2_keys) & never)
    n2_basis = "sodium edetate salt in store" if salt else "fallback: edetic acid (no sodium edetate salt in store)"
    out_rows = []
    for r in rows:
        r = dict(r, route_caveat="")
        t = r["token"]
        if r["kind"] == "class" and t in CLASS_EDITS:
            r["status"] = "closed"
            r["workbook_final_decision"] = CLASS_EDITS[t]["id"]
        elif t in ("diclofenac topical", "diclofenac topical nsaids"):
            r["store_keys"] = ""
            r["workbook_final_decision"] = "N1: do not map"
            r["status"] = "closed: excluded, not mapped"
        elif t == "sodium edetate":
            r["store_keys"] = ";".join(n2_keys)
            r["workbook_final_decision"] = "N2: map to sodium edetate salt, edetic acid only as fallback"
            r["status"] = "closed: " + n2_basis
        elif t == "topical minoxidil":
            r["workbook_final_decision"] = "N3: keep mapping with topical-route caveat"
            r["status"] = "closed: caveat flag"
            r["route_caveat"] = "topical"
        out_rows.append(r)
    fields = ["token", "kind", "store_keys", "class", "workbook_final_decision", "status", "route_caveat"]
    with (V3 / "name_to_key.csv").open("w", encoding="utf-8", newline="") as h:
        w = csv.DictWriter(h, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(out_rows)
    (V3 / "class_members.json").write_text(json.dumps(cm, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    (V3 / "rescue_list.csv").write_bytes((V2 / "rescue_list.csv").read_bytes())
    report["_names"] = dict(
        N1=dict(unmapped=["diclofenac topical", "diclofenac topical nsaids"]),
        N2=dict(mapped_to=[dict(key=k, name=name[k]) for k in n2_keys], basis=n2_basis,
                salt_candidates_in_store=sorted(name[k] for k in salt),
                calcium_edetate_in_store_and_excluded=sorted(name[k] for k in never)),
        N3=dict(token="topical minoxidil", route_caveat="topical",
                mapped_to=[dict(key=k, name=name[k]) for k in sorted(syn[norm("minoxidil")] & set(name))]))
    (V3 / "change_report.json").write_text(json.dumps(report, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
