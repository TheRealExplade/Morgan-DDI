"""Which registry drugs are named in the India H&WC EML (2020), NLEM 2022 and the WHO EML 24th list (2025).

A drug counts as "named" when its canonical name or a registry synonym appears as a whole word in the list's text. That is a text match, not a
reading of the list's structure: a drug that only appears in a footnote or as part of a combination is counted too, and a drug listed under a
different name that the registry has no synonym for is missed. Output: results/essential_lists.csv and results/essential_lists_coverage.md.
Run: python scripts/essential_lists.py [pdf_dir]   (default ../reference_pdfs, with the H&WC PDF one level above that)
"""
import csv, re, sqlite3, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PDFS = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "reference_pdfs"
LISTS = {"who_eml_2025": PDFS / "WHO_EML_2025_B09474.pdf", "nlem_2022": PDFS / "NLEM_2022.pdf",
         "hwc_eml_2020": PDFS.parent / "H&WC SHC and PHC updated EML as on March 2020 -.pdf"}


def text(p: Path) -> str:
    return re.sub(r"\s+", " ", subprocess.run(["pdftotext", str(p), "-"], capture_output=True, text=True, check=True).stdout.lower())


db = sqlite3.connect(f"file:{ROOT / 'data' / 'ddi.sqlite'}?mode=ro", uri=True)
cols = [r[1] for r in db.execute("pragma table_info(drug_synonyms)")]
syn_col = next(c for c in cols if c not in ("drug_key", "source"))
names: dict[str, set[str]] = {}
for k, n in db.execute("select drug_key, canonical_name from drugs where identity_status = 'verified'"): names.setdefault(k, set()).add(n.lower())
for k, n in db.execute(f"select drug_key, {syn_col} from drug_synonyms"):
    if k in names and n and len(n) > 4: names[k].add(n.lower())
canon = dict(db.execute("select drug_key, canonical_name from drugs"))

texts = {k: text(p) for k, p in LISTS.items()}
rows = []
for k in sorted(names, key=lambda x: canon[x]):
    rx = re.compile(r"\b(" + "|".join(re.escape(n) for n in sorted(names[k])) + r")\b")
    rows.append([canon[k], k] + [int(bool(rx.search(t))) for t in texts.values()])
out = ROOT / "results"
with (out / "essential_lists.csv").open("w", newline="") as f:
    w = csv.writer(f); w.writerow(["drug", "drug_key", *LISTS]); w.writerows(rows)
n = len(rows)
lines = ["# Essential-list coverage of the drug registry", "", f"{n} verified registry drugs checked by whole-word text match (see scripts/essential_lists.py for the limits).", "",
         "| List | Registry drugs named | Share |", "|---|---|---|"]
for i, k in enumerate(LISTS):
    c = sum(r[2 + i] for r in rows); lines.append(f"| {k} | {c} | {100 * c / n:.1f}% |")
any_ = sum(any(r[2:]) for r in rows); lines += ["", f"Named in at least one list: {any_} ({100 * any_ / n:.1f}%). Named in all three: {sum(all(r[2:]) for r in rows)}."]
(out / "essential_lists_coverage.md").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
