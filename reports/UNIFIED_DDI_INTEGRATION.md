# Unified DDI research dashboard — integration report

Branch `research/unified-ddi-dashboard`, worktree `.cache/unified-ddi-dashboard`, branched from
`research/drug-group-classification` at **4a79574** · 23 November 2026.

**Research prototype, not for clinical use.** This is an integration and visualization
milestone. No model was trained, no threshold moved, no benchmark changed, and no combined
interaction probability exists anywhere in the system.

## 1. Architecture

A single Flask process with lazily-loaded in-process adapters onto the existing entry points.

```
browser ──► Flask (webapp/app.py) ──► Engine (webapp/analysis.py)
                                        ├─ BaselineAdapter  → ui.bridge.run_check → `ddi check --json`
                                        │                      (identity, DDInter, P1, R2, X1)
                                        ├─ GroupsAdapter    → ddi.drug_groups.runtime.Study.demo
                                        │                      (both v1 and v1.1-gated modes)
                                        ├─ PairwiseAdapter  → ddi.direct_ddi.runtime.Scorer.check
                                        └─ EvaluationAdapter → committed JSON artifacts (read-only)
```

**Why one process rather than subprocess adapters.** The brief was right to warn that the three
subsystems live in different worktrees and may be incompatible. Inspection showed they are not:
the drug-group worktree at 4a79574 already contains `ddi/property_ml` (P1), `ddi/reasoning` (R2),
`ddi/report` (X1), `ddi/direct_ddi` (P2) and `ddi/drug_groups` at **one mutually compatible
revision**, together with all three model artifacts. Commit `cf21fce` on its history is literally
"Combine the frozen P1 backend and viewer for research". Branching the integration worktree from
that commit therefore gives every subsystem at a revision already proven to work together, with
no package copied and no model version substituted. A probe confirmed all three run in one
interpreter: baseline 0.3 s, drug groups 0.2 s, P2 10 s on first call then cached, 405 MB peak
RSS.

Subprocess isolation was considered and rejected because it would have added IPC and a second
interpreter's load cost for no compatibility benefit. P2 is still *logically* isolated: it loads
lazily, its failure is caught and reported, and the orchestrator keeps every other subsystem's
results.

**One composition, stated plainly.** `ui.readonly.services()` omits `property_predictor`, so the
validated viewer runs with P1 off. The baseline adapter builds `cli.Services` the way
`ddi.cli.default_services` does — read-only store, registry, and the predictor from
`DDI_PROPERTY_MODEL` — so P1 participates exactly as the CLI intends. Nothing in `ui/` or `ddi/`
was modified.

## 2. Dependencies

Already present in the environment; no new package was introduced.

| Package | Version |
| --- | --- |
| Flask | 3.1.0 |
| RDKit | 2026.09.2 |
| scikit-learn | 1.6.1 |
| XGBoost | 3.4.1 |
| numpy / scipy | 1.26.4 / 1.15.2 |
| pydantic / typer / joblib | 2.13.4 / 0.24.1 / 1.4.2 |

The frontend is hand-written HTML, CSS and ES2020. No framework, no build step, no CDN.

## 3. Upstream versions and artifacts

| Item | Value |
| --- | --- |
| Integration base | `4a79574` (`research/drug-group-classification`) |
| Drug-group history | `927eb20` → `d67af3e` → `4a79574`, all verified present |
| Direct-P2 branch | `8134c98` (`research/direct-ddi-generalization`), verified |
| Validated P1 baseline tag | `v1.1-p1-validated` → `247785e`, verified |
| P1 artifact | `models/p1-chembl-cyp3a4-v1/model.joblib`, version `p1-chembl-cyp3a4-v1` |
| Group artifact | `models/drug-groups-v1/model.joblib`, version `drug-groups-v1` |
| P2 artifact | `models/direct-ddi-followup/`, version `p2-v1` |
| Store | the main repo's `data/ddi.sqlite`, **165,847,040 bytes**, opened `mode=ro` |
| Protected hashes | **369 files verified** before and after the work |

The store's last-modified timestamp was unchanged across the whole session, and the frozen-hash
manifest verified both before and after.

## 4. Adapter compatibility decisions

| Subsystem | Entry point called | Decision |
| --- | --- | --- |
| Identity, DDInter, P1, R2, X1 | `ui.bridge.run_check` | Reuse the validated seam. It invokes the real Typer command in-process and returns its JSON byte for byte, including the CLI's own forbidden-phrase guard. A parity test asserts `adapted == original` field for field. |
| Drug groups | `Study.demo` in both modes | Run v1 *and* v1.1-gated on the same input, so a withheld candidate can be shown beside the v1 finding it replaced. `Study` requires `Path` objects, not strings — the one API detail that cost a debugging round. |
| Direct P2 | `Scorer.check` | Called per pair. Loaded lazily and guarded; a load failure yields `subsystem_unavailable` with the error text. |
| Fingerprints | `ddi.data.chem.features` | The store's cached representation where one exists, else the same function computes it. A test asserts the displayed bit indices equal `representation_from_smiles` exactly. |
| Evaluation | committed JSON | Read-only. Nothing recomputed. |
| CYP3A substrate | — | **Evaluation only.** It lives in the other worktree, underperformed a descriptor baseline and was never promoted, so the dashboard reports its finding and offers no live inference. |

## 5. Backend and frontend structure

```
webapp/
  config.py      explicit paths from this file's location or env; no CWD reliance
  schema.py      the unified result schema and the five evidence kinds
  analysis.py    the orchestrator: validation, pre-resolution, assembly, the 10-step trace
  app.py         Flask: 4 GET endpoints, 1 POST, no write endpoints
  presets.py     seven verified example inputs
  adapters/      baseline.py, groups.py, pairwise.py, molecules.py, evaluation.py
  templates/index.html   seven tab panels
  static/app.css, app.js  theme and rendering
tests/
  test_unified_parity.py  37 tests — adapters vs the original entry points
  test_unified_api.py     27 tests — endpoints, validation, read-only safety, result semantics
  test_unified_ui.py      10 tests — assets, markup, and the render contract
```

Endpoints: `GET /`, `GET /api/health`, `GET /api/presets`, `GET /api/evaluation`,
`POST /api/analyse`. A test asserts the POST set is exactly `{"/api/analyse"}` and that no
`PUT`, `PATCH` or `DELETE` route exists.

**The unified schema** carries request id, inputs, resolved identities, SMILES, fingerprint
metadata, per-subsystem status and version, raw scores with their thresholds, applicability
decisions, property premises, retrieved evidence, rule IDs, gate outcomes, contradictions,
candidate mechanisms, abstention reasons, provenance, and each subsystem's untouched document
under `raw`. Evidence kind — retrieved, measured, predicted, rule-derived, hypothesis — is
preserved on every claim and rendered in distinct colours.

## 6. Live inference available

| Subsystem | Status | What runs |
| --- | --- | --- |
| Identity + DDInter retrieval | **live** | RxNorm/PubChem-derived cached registry, DDInter lookup |
| CYP3A4 P1 | **live** | Random Forest, probability vs its own threshold, domain floor .30 |
| R2 mechanistic rules + X1 tiering | **live** | directional findings, tiers 1–3, exceptions, citations |
| Drug groups (6 classes) | **live** | per-class calibrated probability, threshold, domain, gate verdict |
| v1.1 evidence gate | **live** | seven checks, three outcomes, per-premise |
| Direct P2 | **live, experimental** | frozen XGBoost, frozen threshold, S0/S1 setting, pair domain |

## 7. Evaluation-only and restricted pathways

- **Predicted SERT premises — `disabled_for_candidate_generation`.** Still scored and displayed
  as a diagnostic with its probability, because hiding the score would hide the reason. GATE-3
  withholds it from interaction candidates: specificity .174 on a 90.2%-positive panel. Retrieved
  SERT evidence is *not* suppressed.
- **MAO-A and COX-1** have no qualifying validation threshold, so they emit nothing. DG-003 has
  therefore never produced a candidate.
- **CYP3A substrate model — `evaluation_only`.** Recorded finding shown; no live inference.
- **Direct P2** is live but labelled experimental everywhere, and its score is never combined
  with any other subsystem's.

## 8. Tests and parity results

**1,133 passed, 20 skipped, 0 failed** across the whole worktree suite — 1,059 inherited plus 74
new. The 20 skips are the inherited store-dependent tests that skip without a populated store at
the default path.

Parity, 37 tests, all passing:

| Compared | Result |
| --- | --- |
| `ddi check --json` document, five fixture pairs | identical, field for field |
| P1 probability, threshold, domain, nearest-train Tanimoto | identical |
| R2 rule IDs, tiers, discarded-incomplete sets, documented record | identical |
| `Study.demo` in both modes, five fixture pairs | identical documents |
| Group probability, threshold, similarity, model status, gate outcome | identical |
| `Scorer.check` status, score, threshold, setting, fold, domain | identical |
| Fingerprint bits vs `representation_from_smiles` | identical indices and descriptors |

Fixture coverage required by the brief: documented pair, P1-supported candidate, group-rule
candidate, withheld candidate, abstention, multi-drug input, unknown/ambiguous name, and an
induced adapter failure.

Two defects the tests caught, both fixed:

1. An unknown drug name raised `NetworkDisabled` out of the CLI and surfaced as HTTP 500. The
   orchestrator now pre-resolves each name individually; an unknown name becomes an
   `unresolved` entry reading *not in the cached offline registry, and no identity was invented*,
   and the resolvable pairs are still analysed.
2. Retrieved-only group rows (`anticoagulant`) omitted fields `app.js` reads and dropped their
   gate verdict, which would have rendered blanks. Both row shapes now match.

A third finding was a test bug, not a code bug, and is worth recording because it is a real
property of the design: **the gate only judges premises that would otherwise be used.** A
prediction that is outside the applicability domain or below threshold never becomes active, so
it carries no gate verdict and the UI shows `—`. The parity test now asserts exactly that.

## 9. Database and artifact safety

- The store is opened through `ui.readonly.ReadOnlyStore`: SQLite `mode=ro`, no `create_all`, no
  migration. A test issues a `CREATE TABLE` and asserts SQLite itself refuses with *readonly*.
- A test asserts `ReadOnlyStore` raises `FileNotFoundError` on an absent path and creates nothing,
  so the app can never initialise a replacement production database.
- `webapp/config.py` resolves every path from the module's own location or an explicit
  environment variable, so no behaviour depends on the shell's working directory.
- Drug names reach subprocesses never, and the CLI bridge passes them as an argv array after
  `--`, so a name beginning with `-` is a name and not a flag. No shell string is built.
- The known empty-store hazard was handled rather than worked around: validated store code is
  untouched, the new tests gate on a store that actually contains rows, and the zero-row
  `data/ddi.sqlite` that a full `pytest` run leaves behind was verified empty and removed. The
  production store's size and timestamp are unchanged.

## 10. Known limitations

**Of the integration**

1. One analysis at a time. The CLI bridge swaps a process-global services factory, so requests are
   serialised under a lock; this is correctness, not caution.
2. P2's first call costs about ten seconds and a few hundred MB while the frozen split loads.
3. The Flask development server is used, which is right for a local demo and wrong for anything
   else.
4. No browser automation was available in this environment, so the UI is covered by a render
   contract test — every field `app.js` reads must exist in a real response — rather than by a
   click-through. That catches a renamed field but not a visual regression.
5. Identity resolution is offline-only by default; a name outside the cached registry is reported
   rather than fetched.

**Of the science, unchanged by this milestone**

6. **No pair-level DDI accuracy has been measured for any subsystem.** P1's AUROC .845 and the
   group model's macro AP .803 are single-molecule property metrics. P2's figures are
   DDInter-label discrimination on a frozen benchmark.
7. Zero independently verified exact-pair outcomes, positive or negative, for any candidate.
8. Group-rule findings are class-level hypotheses; none carries pair-specific evidence.
9. hERG block does not establish QT prolongation, and one frequently-matched partner (verapamil)
   is the textbook balanced blocker whose calcium-channel block offsets its hERG effect.
10. A retrieved group membership drawn from ChEMBL is from the same corpus family the group model
    was fitted on. It corroborates a premise but is **not independent of the training source**;
    the dashboard labels such premises *measured* and prints their assay reference.

## 11. Research-only claims

What this milestone demonstrates: that the existing implementations can be run together on
user-supplied drug names, and that every stage — identity, structure, fingerprint, model score,
threshold, applicability decision, rule premise, gate verdict, contradiction, abstention — can be
inspected from one interface, with each subsystem's output kept separate and labelled by evidence
kind.

What it does not demonstrate: that any pair interacts, that any score is a clinical probability,
or that the subsystems agree. They sometimes do not, visibly. In the six-drug run
`fluoxetine + ondansetron` carries a documented DDInter record graded *Major* while P2 scores it
0.06591, below its own reporting threshold; `imipramine + meclizine` is documented *Moderate*
with P2 at 0.89005. The dashboard shows both numbers beside each other and never averages them,
because averaging a documented record with a benchmark-label classifier would produce a figure
that means nothing.
