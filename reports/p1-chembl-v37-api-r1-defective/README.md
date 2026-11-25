# v37-api r1 — DEFECTIVE FETCHER. History only; do not use these numbers.

Produced 2026-11-25 by the first version of
`scripts/fetch_chembl_activities.py`, which had three defects. Kept as a
record of the diagnosis, superseded by `reports/p1-chembl-v37-api-r2/`.

| Defect | Effect |
|---|---|
| `/activity` returns `action_type` as an object; it was written as a Python dict repr | `curate()` compared the repr to `"INHIBITOR"` and dropped **975** CYP3A4 and **421** CYP2D6 rows as `other_action`, all genuinely INHIBITOR. Frozen export: 0. |
| No `standard_flag=1` filter | ~523 CYP3A4 / 198 CYP2D6 rows arrived with no value, relation or units -> `invalid_measurement` 525 vs frozen 11. Also inflated `missing_structure` (38 vs 2). |
| Comma delimiter, so `curate()`'s `csv.Sniffer` inferred `doublequote=False` | 48 rows per target mis-parsed into shifted fields -> `wrong_target` 48 vs frozen 0. The frozen web export is SEMICOLON-delimited. |

The models trained from these CSVs are `models/p1-chembl-v37-api-cyp3a4/` and
`models/p1-chembl-v37-api-cyp2d6/`, and the CYP2D6 gate failure recorded there
is **provisional** for the same reason.
