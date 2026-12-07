# Stockley's crosswalk, version 3 (frozen)

v2 with the seven decisions of a medical student, AI-assisted applied. Same files as v2 plus:

| file | content |
|---|---|
| `medical_student_ai_assisted_decisions.csv` | decision ID, choice, one-line paraphrased reason |
| `change_report.json` | per item: drugs added, removed, and candidates not in the store |
| `name_to_key.csv` | v2 columns plus `route_caveat` (`topical` for topical minoxidil) |
| `class_members.json` | the four classes are `closed`; `decision_adds` lists the keys a decision added |
| `scripts/build_v3.py` | builds v3 from v2 and the store |

Reviewer: one medical student, AI-assisted, single rater. The pooled immune globulins kept in `immunoglobulins`
were not checked against the book by the reviewer. Research prototype, not for clinical use.
No book text; no reviewer workbook.
