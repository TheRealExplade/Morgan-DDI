# Crosswalk v3 (frozen before any outcome was re-run)

Applies the seven decisions of one medical student, AI-assisted (single rater; no inter-rater check) to
crosswalk v2. Choices and one-line paraphrased reasons: `crosswalk/v3/medical_student_ai_assisted_decisions.csv`.
Per-item drugs added, removed and absent from the store: `crosswalk/v3/change_report.json`.

* Anthracyclines unchanged (6); aclarubicin, amrubicin not in the store.
* Azoles unchanged (8); levoketoconazole is only a store alias of ketoconazole, already a member.
* Barbiturates 8 to 10: butalbital, butabarbital added; hexobarbital, aprobarbital not in the store.
* Immunoglobulins 11 to 7: three monoclonals and diphtheria antitoxin removed. The retained pooled
  immune globulins were not checked against the book by the reviewer.
* `diclofenac topical` (and its derived token) unmapped. `sodium edetate` stays on edetic acid as the
  fallback because no sodium edetate salt is in the store; calcium edetate is never used.
  `topical minoxidil` keeps its mapping with `route_caveat=topical`.

Nothing is pushed. No book text, and the reviewer's workbook is not committed.
