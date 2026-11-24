# Filtered drug-group proof of concept (v1.1)

Research branch `research/drug-group-classification` · 23 November 2026 · **research prototype,
not for clinical use.**

Consolidation pass over the v1 experiment. No model was trained, no threshold moved, and no v1
artifact changed. The pipeline gained an evidence gate between property inference and rule
matching, a rule-quality audit, a filtered re-run over the identical pair universe, and a
standalone dashboard.

**Headline.** The filtered mode reduces 331 prediction-dependent candidates to **23**, and the
23 are *exactly* the set the independent curated triage had retained — two different mechanisms,
one applied post hoc to recorded findings and one applied live during a fresh full-universe
re-run, agreeing pair for pair. Fewer alerts is not better precision, and no pair here is a
validated interaction. What improved is auditability: every suppression now carries a named
check and a citation, and every v1 finding remains recoverable.

## 1. What was preserved

Verified, not assumed: **369 protected file hashes** check out before and after, and the
committed v1 artifacts are byte-identical.

| Preserved | Evidence |
| --- | --- |
| v1 coverage audit (331 candidates) | `reports/drug_group_v1/coverage.json`, untouched; a test re-asserts 331 |
| v1 model, splits, thresholds, evaluation | `models/drug-groups-v1/*`, untouched; no training code ran |
| v1 unfiltered inference mode | default path; `Study(db, model)` with no gate behaves as before |
| Curated triage and its 23 | `reports/drug_group_v1/candidate_triage.json`, untouched |
| Frozen P1/P2 artifacts, splits, results, validated UI, production SQLite | integrity manifest, 369 files |
| Original demo cases | re-run and reproduced; see §6 |

All v1.1 output is written to a **new** directory, `reports/drug_group_v1_1/`. Nothing overwrites
a v1 path.

## 2. Exactly what changed

Six additions and two narrowly scoped edits inside the research module.

| File | Change |
| --- | --- |
| `config/drug_group_gate.v1.json` | **new.** The gate policy: seven checks, three outcomes, non-goals. |
| `ddi/drug_groups/gate.py` | **new.** Pure deterministic gate, one function per check. |
| `ddi/drug_groups/dashboard.py` | **new.** Static dashboard builder. |
| `tests/test_drug_group_gate.py` | **new.** 14 tests, each check in isolation. |
| `tests/test_drug_group_filtered.py` | **new.** 15 tests: universe equality, monotonicity, traceability, live inference, dashboard smoke. |
| `reports/drug_group_v1_1/*` | **new.** Filtered coverage, captured demo runs, dashboard. |
| `ddi/drug_groups/runtime.py` | **edited.** `Study(..., gate=None)`; `evidence()` returns a fifth element holding gate decisions; `demo()` and `coverage()` report them. Default behaviour unchanged. |
| `ddi/drug_groups/__main__.py` | **edited.** `--filtered` and `--policy` flags, `dashboard` subcommand. |

The interception point is deliberate and single: `evidence()` produces the `active` premise set
that both `demo()` and `coverage()` feed to `rules_for()`. Gating there covers every inference
path without touching the rule engine.

## 3. Rule-by-rule scientific audit

All four rules, as they actually exist in `config/drug_group_rules.v1.json`. Candidate counts are
from the two full-universe runs over the identical denominator.

### DG-001 · SERT + MAO-A

- **Premises required:** one SERT membership, one MAO-A membership. Symmetric.
- **Relationship / mechanism:** pharmacodynamic overlap — serotonin reuptake inhibition plus
  reduced monoamine breakdown.
- **Source:** FDA Zoloft prescribing information (2023), §5.2 and §7.1.
- **Evidence scope:** class-level hypothesis. **Strength:** a label documents the interaction
  between the therapeutic reuptake-inhibitor and MAO-inhibitor *classes*, including a
  contraindication and a washout. It speaks about established therapeutic agents, not about a
  membership predicted from structure.
- **Exceptions:** brain exposure, MAO-A selectivity, reversibility, dose and timing; an in vitro
  transporter hit does not establish SSRI treatment or serotonin toxicity.
- **Candidates: 27 → 0.** Every one of the 27 paired a *predicted* SERT premise with the *same*
  retrieved MAO-A premise, phenelzine, because MAO-A never clears the release gate. With
  predicted SERT withheld, the rule has no predicted side left.

### DG-002 · hERG + hERG

- **Premises required:** two hERG memberships. Symmetric, same group on both sides.
- **Relationship / mechanism:** shared ion-channel target — concurrent block of the
  hERG-mediated repolarizing potassium current.
- **Source:** ICH E14/S7B Q&A (2022).
- **Evidence scope:** class-level hypothesis. **Strength:** the weakest rule in the table for
  pair purposes. Guidance establishes hERG block as a mechanistic signal to be read against
  unbound exposure and integrated clinical data; the additivity of two blockers is an assumption
  this experiment does not test.
- **Exceptions:** individual hERG block does not establish QT prolongation or arrhythmia;
  exposure, concurrent ion-channel effects, electrolytes and susceptibility matter.
- **Candidates: 50 → 23.** Of the 27 removed, **21** rest on benzalkonium, a preservative
  excipient with no systemic therapeutic dose, and **6** on a premise an independent measurement
  contradicts — five chlorpheniramine, one hydroxyzine. (Benzalkonium carries a premise in 23
  candidates in all; two of those also involve a contradicted premise and are counted under
  GATE-4.)
- **Live demonstration of its own caveat:** four retained pairs involve verapamil, which blocks
  hERG but is the textbook *balanced blocker* — concurrent L-type calcium and sodium block
  offsets the effect, it does not alter T-wave morphology where pure block does, and CiPA
  classifies it low torsade risk. A true premise with low consequence, exactly as the rule's
  third exception warns.

### DG-003 · COX-1 + anticoagulant

- **Premises required:** one COX-1 membership, one anticoagulant membership. Symmetric.
- **Relationship / mechanism:** pharmacodynamic overlap — platelet or gastric prostaglandin
  effects alongside anticoagulation.
- **Source:** FDA Eliquis prescribing information, §7.3.
- **Evidence scope:** class-level hypothesis. **Strength:** an anticoagulant label documents
  bleeding risk with antiplatelet agents and NSAIDs *as classes*. The unclosed gap is from a
  COX-1 enzyme inhibition value to a clinically relevant platelet or mucosal effect.
- **Exceptions:** COX-1 assay inhibition alone establishes neither platelet effects nor GI
  injury nor a risk grade; isoform selectivity, dose, route and duration matter.
- **Candidates: 0 → 0.** The COX-1 classifier never cleared the release gate, so this rule has
  produced nothing in either mode. Recorded as structurally unavailable rather than silent.

### DG-004 · SERT + anticoagulant

- **Premises required:** one SERT membership, one anticoagulant membership. Symmetric.
- **Relationship / mechanism:** pharmacodynamic overlap — platelet serotonin uptake inhibition
  alongside anticoagulation.
- **Source:** FDA Eliquis §7.3 with Zoloft §5.3.
- **Evidence scope:** class-level hypothesis. **Strength:** both labels document the bleeding
  relationship for *established therapeutic* reuptake inhibitors. The extrapolation from any
  measured SERT hit to platelet serotonin depletion in a treated patient is a research
  extrapolation, and it was the single largest candidate source in v1.
- **Exceptions:** class evidence applies to established reuptake inhibitors; exposure and
  patient factors matter.
- **Candidates: 254 → 0.** Retrieved side was rivaroxaban (97), apixaban (96) or warfarin (61);
  the predicted side was always SERT.

**No rule was added, edited or reinterpreted.** Every scope remains `class_level_hypothesis` and
none carries pair-specific evidence, which GATE-7 asserts on every match.

## 4. Original versus filtered

Same universe, verified by test: **1,533** verified featurizable drugs, **1,174,278** unordered
pairs, **973,716** eligible after removing documented or partial records, **910,233** with both
endpoints DDInter-indexed, **144,517** with in-domain scores on both sides. Those five numbers
are identical in both runs; the filtered mode changed no denominator.

### Non-overlapping candidate accounting

Each candidate is assigned to exactly one bucket, by the first failing check in policy order, so
a pair removable on two grounds is counted once.

| Category | Pairs | Of which DG-001 | DG-002 | DG-004 |
| --- | ---: | ---: | ---: | ---: |
| **v1 prediction-dependent candidates** | **331** | 27 | 50 | 254 |
| — removed: predicted SERT route withheld (GATE-3) | 281 | 27 | 0 | 254 |
| — removed: excipient or diagnostic microdose (GATE-5) | 21 | 0 | 21 | 0 |
| — removed: independent assay contradicts the class (GATE-4) | 6 | 0 | 6 | 0 |
| — **retained, eligible for research-level matching** | **23** | 0 | 23 | 0 |
| — retained but flagged uncertain on exposure (GATE-6) | **0** | 0 | 0 | 0 |

281 + 21 + 6 + 23 = 331. The same candidates counted with **overlapping** flags, where one pair
may trip several checks: GATE-3 **281**, GATE-5 **27**, GATE-6 **18**, GATE-4 **6**. The GATE-5
difference (27 flagged, 21 first-assigned) is the six pairs that also carry a GATE-4
contradiction, which precedes it in policy order; the 18 GATE-6 flags all sit on pairs GATE-3
had already removed.

### Overlapping premise-level flags

Premise decisions, where one premise may trip several checks:

| | Count |
| --- | ---: |
| Active premises assessed across 1,533 molecules | 233 |
| Eligible | 116 |
| Excluded | 117 |
| GATE-3 flags (predicted SERT route) | 114 |
| GATE-6 flags (route/exposure unquantified) | 5 |
| GATE-5 flags (excipient or microdose) | 2 |
| GATE-4 flags (independent contradiction) | 2 |

**Why the uncertain bucket is empty, which is worth stating plainly.** GATE-6 flagged five
premises — naphazoline, cyclopentolate, tetracaine, levonordefrin, revefenacin — but all five
were SERT predictions, so GATE-3 had already excluded them. The exposure gate is live and
tested; in *this* run nothing reached it that was not already withheld. On a future run with
SERT rebuilt, those five would surface as uncertain rather than excluded.

### Per unique predicted property

**123 → 5** distinct predicted premises. The surviving five, with the candidates each carries:
phenyltoloxamine hERG (6), meclizine hERG (6), chlorcyclizine hERG (6), cyclizine hERG (5),
nefazodone hERG (3). **23 candidates are 5 premise claims**, so refuting one antihistamine
premise removes five or six candidates at once.

### Applicability coverage

Unchanged by filtering, because the gate acts after domain checks: 7,285 class assessments
outside domain, 369 withheld by the model's own release gate, 750 below threshold, 188 accepted,
and 101 molecule identities withheld as development connectivity. Per-label domain coverage
ranges .845 (hERG) to .967 (MAO-A).

### Independent corroboration

- **Independently corroborated predicted premises: 1 of 5.** Nefazodone hERG, IC50 **45.3 nM**
  by primary patch-clamp in HEK-293, from work outside the model's inputs, comfortably inside
  the ≤1 µM positive class.
- **Independently corroborated partner premises: 5 of 5**, at the regulatory level — ondansetron
  (FDA QT communication, 32 mg IV dose withdrawn), dofetilide (licensed IKr blocker, boxed
  torsade risk), cisapride and astemizole (withdrawn over QT/torsade), verapamil (documented
  block, offset by calcium block).
- **Independently verified exact-pair outcomes: 0.** Positive or negative. Unchanged from v1.

### Traceability of the 23

A test asserts the retained set from the curated triage and the candidate set from the live
filtered run are the *same pairs*. All 23 survive the new gate; the reasons are the gate's own
check results, recorded per premise. The v1 record retains all 331 with their original premises
and probabilities, and a test asserts every one maps to a recorded verdict.

**Not claimed:** that 23 is more precise than 331. Pair-level precision is unmeasured in both
modes. Absence from DDInter remains unknown, never a negative outcome.

## 5. Model-performance limitations

The six-label table is in [DRUG_GROUP_CLASSIFIER_RESEARCH.md](DRUG_GROUP_CLASSIFIER_RESEARCH.md)
and rendered in dashboard Panel 3. The limits that drive this pass:

- **SERT is not a specific predictor.** AP .978 beside specificity **.174** on a 90.2%-positive
  panel. Its emitted premises include 5-HT₁ receptor agonists that are not uptake inhibitors
  (sumatriptan .996), ACE inhibitors (enalapril .647), benzodiazepines (lorazepam .906),
  carbidopa (.634) whose peripheral restriction is the point of the molecule, and oncology agents
  (tamoxifen .968). Of 108 distinct emitted SERT premise drugs only the tricyclics and close
  relatives have independently documented transporter activity. **This is why GATE-3 exists.**
- **hERG is the one class worth building on:** AUROC .908 on a 17.9%-positive panel, in-domain
  selective precision .885 at 90.9% abstention — and even here two emitted premises were
  over-called against independent measurement.
- **Most supervised advantage over structural similarity is undemonstrated.** A parameter-free
  Tanimoto neighbour vote reaches .791 macro AP against .803; the released model wins with an
  interval clear of zero on two of six classes. The increment concentrates where it should:
  +.038 AP at nearest-training Tanimoto [.30,.40) versus +.001 at [.70,.85).
- **Pooled figures flatter the model.** Released AP falls .952 → .786 as the nearest training
  neighbour recedes. The distant band is the number that speaks to the project's actual claim.
- **No external source test was promotable.** Transfer beyond the ChEMBL-derived mix is unmeasured.

**None of these is a DDI accuracy.** They describe assay-class membership for a molecule.

## 6. The gate: checks and worked examples

| Check | Question | Applies to | Failing outcome |
| --- | --- | --- | --- |
| GATE-1 | Validated reporting threshold, release gate passed? | predicted | excluded |
| GATE-2 | Inside the applicability domain, with a probability? | predicted | excluded |
| GATE-3 | Is the group route reliable enough to raise an alert? | predicted | excluded |
| GATE-4 | Does independent direct assay evidence contradict the class? | predicted | excluded |
| GATE-5 | Excipient, microdose — no systemic dose to attach a hypothesis to? | both | excluded |
| GATE-6 | Route, formulation or exposure unknown or partly known? | both | **uncertain** |
| GATE-7 | Does the rule's cited evidence support the level claimed? | rule | uncertain |

GATE-2 keeps *outside domain*, *below threshold* and *seen in development* as three distinct
recorded reasons; a test asserts the messages do not collapse.

**Worked example — the gate prevents an unreliable alert.** `imipramine apixaban`. v1 fires
DG-004 from a predicted imipramine SERT premise at .90614 plus retrieved apixaban anticoagulant
pharmacology. Filtered mode withholds it: GATE-3 excludes the predicted SERT premise, the rule
loses a side, and the pair reports `insufficient_evidence_for_group_mechanism` with
`excluded_premises: [["imipramine","sert"]]`. **The honest cost is visible here:** imipramine is
one of the few SERT premises with genuinely documented transporter activity, so a blunt
class-level filter suppresses a plausible candidate along with the implausible ones. The policy
keeps and reports it rather than deleting it, and the v1 record still carries the finding.

**Worked example — the gate is selective, not blunt.** `ondansetron meclizine`. Meclizine scores
SERT .79375, MAO-B .62253 and hERG .81027, all accepted by the model. The gate excludes only its
SERT premise; the hERG premise survives, DG-002 matches against ondansetron's retrieved hERG
evidence, and the candidate is reported in both modes.

**Worked example — exposure is flagged, not assumed.** Topical and inhaled products are never
auto-excluded. Cyclopentolate is marked uncertain rather than excluded precisely because its
label directs lacrimal compression *because* systemic absorption occurs. An unstated exposure is
a gap in the sources, not a pharmacological finding.

## 7. How the filtered pathway compares with P1/R2

The three pathways stay logically separate and no score is merged into a combined probability.
Over the same 973,716 eligible pairs:

| Route | Pairs with a mechanism |
| --- | ---: |
| A · retrieved-only R2 rules | 2,426 |
| B · frozen P1 + R2 rules | 3,163 |
| C · group rules, v1 unfiltered | 345 |
| C · group rules, filtered | 35 |
| D · B ∪ C, v1 | 3,505 |
| D · B ∪ C, filtered | 3,197 |
| **Prediction-dependent addition beyond B, v1** | **331** |
| **Prediction-dependent addition beyond B, filtered** | **23** |

The filtered group route adds 23 hypotheses that P1 plus the existing mechanistic rules did not
reach, on a different mechanism class (ion-channel pharmacodynamics) from P1's CYP3A4 metabolic
route. That is a coverage statement about a different mechanism, not a quality comparison: P1's
own route is separately evaluated and is not re-litigated here.

## 8. Independent validation status

| Claim | Status |
| --- | --- |
| Morgan fingerprints predict assay group membership on held-out chemistry | **measured**, .803 macro AP vs .619 descriptors |
| The supervised fit beats structural similarity | **partly**: 2 of 6 classes, interval clear of zero |
| hERG premises for the four antihistamines | **not corroborated.** No published hERG or QT data located for meclizine, cyclizine, chlorcyclizine or phenyltoloxamine; one review tabulates cyclizine and meclizine with "?" and no reported cases, which is absence of evidence |
| Nefazodone hERG premise | **corroborated**, IC50 45.3 nM, independent primary study |
| Partner hERG premises | **corroborated** at regulatory level for all five |
| Any retained pair's clinical outcome | **unverified.** 0 positive, 0 negative |
| hERG block ⇒ QT prolongation | **not claimed**, and one retained partner actively contradicts the inference |

**Disclose when demonstrating:** ondansetron, cisapride, astemizole, dofetilide and verapamil are
development identities — their hERG memberships are *retrieved* ChEMBL assay rows from the same
corpus the model was fitted on, so they are shared-source, not independent of training, and they
are not generalization claims. The predicted side (meclizine and the other antihistamines) is
the generalization claim, and it is the uncorroborated one.

## 9. Remaining limitations

1. **No pair-level outcome evidence at all**, so no precision, recall or interval.
2. **23 candidates rest on 5 premise claims**, four of them uncorroborated. Dependence is the
   dominant fragility.
3. **GATE-3 is blunt by design.** It withholds a whole class rather than adjudicating drugs, so
   it suppresses the few genuinely serotonergic premises too.
4. **Exposure gating is curated, not computed.** Nine drugs are annotated. There is no route or
   modality field over the ~1,500-drug universe, and no dose or concentration is inferred.
5. **The uncertain bucket is untested on live data** in this run, for the reason in §4.
6. **Transfer to another lab or population is unmeasured.**
7. **Mechanism coverage is narrow:** one usable rule, one ion channel.
8. The filtered mode is **research-only** and is not wired into the production pipeline or UI.

## 10. Recommended next experiment

**Assay the four uncorroborated antihistamine premises.** A commercial hERG patch-clamp panel on
meclizine, cyclizine, chlorcyclizine and phenyltoloxamine would, for a few hundred dollars and
no project code, convert 20 of the 23 hypotheses from unverified into supported or refuted. It is
the single highest-information step available, and either outcome is publishable: if they come
back potent, the pipeline demonstrably surfaced undocumented mechanism-level pairs; if weak,
DG-002 collapses alongside DG-004 and the honest conclusion is that the group route adds coverage
but not knowledge.

Second, **rebuild SERT with assay-matched negatives** rather than retiring it permanently. The
present panel is 90.2% positive because ChEMBL's SERT assays are dominated by compounds screened
*because* activity was expected — the same selection problem the parent project corrects for pair
negatives, one level down. Third, add a **route and modality field** to the drug universe so
GATE-5 and GATE-6 are computed rather than curated.

Pair-level *outcome* data would need a QT cohort with matched exposure. That is beyond a 16-week
capstone and belongs in future work, stated as such.

## Reproduction

```powershell
Set-Location 'C:\Users\amand\Desktop\CollegeStuff\Capstone\Morgan\.cache\drug-group-classification'
$env:DDI_OFFLINE = '1'; $env:DDI_CACHE_DIR = '../http'
$common = @('--db','../../data/ddi.sqlite','--model','models/drug-groups-v1/model.joblib')

python -X utf8 -m ddi.drug_groups coverage @common --filtered --out .cache/filtered-replay.json
python -X utf8 -m ddi.drug_groups dashboard @common --out .cache/dashboard-replay.html
python -m ddi.drug_groups.integrity verify reports/drug_group_v1/frozen_sha256.json
python -m pytest -q tests/test_drug_groups.py tests/test_drug_group_gate.py tests/test_drug_group_filtered.py
```

The filtered coverage run takes a few minutes and writes a new file; it refuses to overwrite.
[Filtered coverage](drug_group_v1_1/coverage_filtered.json) ·
[Captured demo runs](drug_group_v1_1/demo_cases_v2.json) ·
[Dashboard](drug_group_v1_1/dashboard.html) · [Gate policy](../config/drug_group_gate.v1.json) ·
[Demo guide](DRUG_GROUP_DEMO_V2.md)
