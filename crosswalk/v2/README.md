# Stockley's crosswalk, version 2 (frozen)

Maps book names to store drugs, and class names to member lists, for the class-level
headings of the interaction reference. Research prototype, not for clinical use.

## Files

| file | content |
|---|---|
| `name_to_key.csv` | token (a drug or class name), kind, store drug keys (drugs) or class (classes), the reviewer's final decision where one was recorded, and an open flag |
| `class_members.json` | per class: members (name and store key), status `open` or `closed`, held edits, adds that could not be applied |
| `rescue_list.csv` | reviewed list of drugs kept in a class although they appear in the source class only inside combination products |
| `step7_counts.json` | aggregate counts for the class-expansion comparison of v1 against v2 |
| `scripts/` | the scripts that built the tables (`build_xw.py` applies the combination-product rule) |
| `MANIFEST.sha256` | SHA-256 of every file above; checked by `tests/test_crosswalk_v2.py` |

## Rules applied

* **Combination products** (rule B). Only single-ingredient entries define class
  membership. A combination entry keeps an ingredient only if the class code is itself a
  combination group with no plain sibling, or the ingredient is also a single-ingredient
  member. The rest is dropped; `rescue_list.csv` restores reviewed exceptions.
* **Antiretrovirals** contain HIV agents only (35 members). Ritonavir is in; cobicistat is out.
* Class edits (remove and add lists) come from a clinical reviewer's decisions and were
  applied only for drugs present in the store.

## Open, not decided

Classes `anthracyclines`, `azoles`, `barbiturates`, `immunoglobulins` (their proposed edits
are held; status `open` in `class_members.json`). Name mappings `diclofenac topical` and
`sodium edetate` (unsure) and `topical minoxidil` (kept unsure, mapped to minoxidil, pairs
not suppressed).

## Known gaps

Ergoloid mesylates, tropisetron, cilazapril, spirapril, zofenopril and imidapril are not in
the store.

Choline salicylate is deliberately absent from the `salicylates` class (6 members). Its own
key, `dk_rx_20974`, exists only in an unapplied candidate store, so a frozen entry would
point at a key the committed store does not have. Add it when the store is rebuilt.

## What is not here

No book text, no heading text, no DrugBank identifiers and no interaction text. The scripts
are kept as they ran; they read intermediate files and the store from a local working
folder that is not part of this repository, so they document the method and are not
runnable from a clean checkout. The tables are the result.
