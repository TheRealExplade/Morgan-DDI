# Unified DDI dashboard — demonstration guide

**Research prototype. Not for clinical use.** Every figure shown is a laboratory property
prediction for a single molecule, a retrieved record, or an experimental benchmark score. None is
an interaction probability, a severity grade or a patient risk. Method:
[UNIFIED_DDI_INTEGRATION.md](UNIFIED_DDI_INTEGRATION.md).

Every command and output below was run and confirmed.

## Launch

```powershell
Set-Location 'C:\Users\amand\Desktop\CollegeStuff\Capstone\Morgan\.cache\unified-ddi-dashboard'
python -X utf8 -m webapp.app
```

Then open **<http://127.0.0.1:5055/>**.

No virtual environment or install step is needed: Flask 3.1, RDKit, scikit-learn and XGBoost are
already present, and the app adds no dependency. Startup prints the exact artifacts it will use
and refuses to start if any is missing — it never creates a database.

```
Unified DDI research dashboard - research prototype, not for clinical use.
  store      ...\Morgan\data\ddi.sqlite (read-only)
  P1 model   ...\unified-ddi-dashboard\models\p1-chembl-cyp3a4-v1\model.joblib
  groups     ...\unified-ddi-dashboard\models\drug-groups-v1\model.joblib
  offline    True
  listening  http://127.0.0.1:5055/
```

Everything is configurable; nothing depends on your shell's working directory:

```powershell
$env:DDI_UNIFIED_PORT   = '5080'          # default 5055
$env:DDI_UNIFIED_HOST   = '127.0.0.1'
$env:DDI_UNIFIED_DB     = 'C:\path\to\ddi.sqlite'
$env:DDI_UNIFIED_P1     = 'C:\path\to\p1\model.joblib'
$env:DDI_UNIFIED_GROUPS = 'C:\path\to\drug-groups-v1\model.joblib'
$env:DDI_UNIFIED_MAX_DRUGS = '8'
$env:DDI_UNIFIED_OFFLINE   = '1'          # 0 allows live registry lookups
```

Check it is healthy before presenting:

```powershell
(Invoke-WebRequest 'http://127.0.0.1:5055/api/health' -UseBasicParsing).Content
```

Expect `"ok":true`, `"missing_artifacts":[]` and `"store_mode":"read-only (sqlite mode=ro)"`.

## Entering drug names

Type a name and press **Enter** (or click Add) to make a chip; the × removes it. Two to eight
drugs; the hint under the buttons shows how many pairs that makes. Then click **Analyze**.

The seven buttons under *Verified examples* only fill the input box — the analysis that follows is
always a live model run. Identity resolution is offline by default, so a name outside the cached
registry is reported as *not in the cached offline registry* rather than guessed at, and the
remaining resolvable pairs are still analysed.

**First Analyze click takes about ten seconds** while P2 loads its frozen benchmark split. Later
runs are a fraction of a second. Click one example before the audience arrives to warm it.

## Inspecting each stage

Seven tabs, left to right in pipeline order:

| Tab | What to point at |
| --- | --- |
| **Input & overview** | Eight counts, each printed with the statement it measures, plus a subsystem table showing live / unavailable / disabled / evaluation-only, with versions and timings. |
| **Molecular processing** | Resolved identity, drug key, InChIKey, standardised SMILES, and the **real** ECFP4 bit grid. The grid folds the actual 1,024-bit vector for display; expand *Set bit indices* to show the true positions. Descriptors and identity provenance expand too. |
| **Model inference** | Three separate blocks — P1, the six drug-group classes, P2 — each with its own score, its own threshold and its own applicability rule. The **Gate** column is the v1.1 verdict per premise. |
| **Pairwise findings** | One expandable card per pair, in five numbered stages: documented record → mechanistic reasoning → group rules and gate → experimental P2 → research summary. Contradictions get their own stage when present. |
| **Pipeline trace** | Pick a pair and read its ten recorded stages, each with expandable raw detail. |
| **Evidence & conflicts** | Every source with its licence and as-of date, contradicted predictions, and why each prediction was withheld. |
| **Research evaluation** | Frozen metrics with the exact task each one measures. |

## Five-minute presentation flow

**0:00 — Frame it.** Read the red banner aloud. "Research prototype. The models predict
laboratory properties of single molecules. We have not measured DDI accuracy, and the dashboard
never combines scores."

**0:30 — Documented interaction.** Click **Documented interaction** (itraconazole + midazolam),
Analyze, open the pair card.

> Stage 1 shows a retrieved DDInter record, severity **Major**, quoted verbatim with its record
> id. Stage 2 shows R2 rule **R-007** deriving a directional mechanism, itraconazole →
> midazolam, from two *retrieved* FDA premises — a tier-2 finding with its Stockley citation and
> four rule exceptions. Note P2 scores this documented Major pair **0.13324**, below its own
> threshold. Two subsystems disagree, and we show both rather than averaging them.

**1:30 — ML contribution.** Click **ML-supported CYP3A4 hypothesis** (econazole + triazolam).

> No record in the frozen DDInter snapshot. Open *Model inference* → P1: econazole scores
> **0.96087** against threshold **0.64434**, nearest training Tanimoto **0.71429**, in domain, so
> a claim was emitted. Triazolam shows *missing independent substrate* — P1 was not asked, because
> the validated pipeline only asks when the partner has a retrieved FDA substrate premise. Back in
> the pair card, R-007 now fires at **tier 3**, and the premise badge reads **predicted** rather
> than retrieved. This mechanism exists only because the ML model supplied one premise. Say the
> distinction aloud: *not indexed in the frozen snapshot* is not *not documented anywhere*.

**2:30 — Group route and the gate.** Click **Filtered drug-group hypothesis** (ondansetron +
meclizine).

> Meclizine's six classes are all visible. hERG **0.81027** is *eligible*; SERT **0.79375** is
> *excluded* with check **GATE-3**. The gate is per premise, not per drug. DG-002 matches on
> meclizine's predicted hERG premise plus ondansetron's retrieved hERG evidence, scope
> **class-level hypothesis**. Two disclosures: ondansetron is a development identity, so its
> membership is retrieved from the same corpus the model was fitted on — shared-source, not
> independent — and no published hERG measurement exists for meclizine. This is a hypothesis
> worth a bench assay, not a finding.

**3:30 — A rejected alert.** Click **Withheld class-based hypothesis** (imipramine + apixaban).

> The v1 route produced **DG-004**; the gate withholds it because the imipramine premise is a
> predicted SERT score, and that classifier has **17.4%** specificity on a 90.2%-positive panel.
> The withheld candidate stays on screen with its reason. Then be honest about the cost:
> imipramine is one of the few SERT premises with genuinely documented transporter activity, so
> this blunt class-level filter suppresses a plausible candidate along with the implausible ones.

**4:15 — Abstention, then scale.** Click **Abstention** (caffeine + apixaban): caffeine is a
development identity, so its scores are withheld; R-007 and R-008 matched only in part and were
discarded. *Insufficient evidence is not proof that nothing happens.* Finish with **Six-drug
screening**: fifteen pairs, 6 documented, 1 group hypothesis, 3 withheld, 6 insufficient, 4 P2
signals — no combined risk score, by design.

## Confirmed example outputs

| Input | Result |
| --- | --- |
| itraconazole + midazolam | documented **Major** + R2 **R-007** tier 2 (retrieved premises); P2 0.13324 below threshold |
| econazole + triazolam | not documented; R2 **R-007** tier 3 via P1 (econazole 0.96087 / thr 0.64434); P2 0.16970 below threshold |
| ondansetron + meclizine | not documented; **DG-002** on meclizine hERG 0.81027 (predicted) + ondansetron hERG (retrieved); P2 0.42986 **experimental signal** |
| imipramine + apixaban | not documented; DG-004 **withheld**, excluded premise `imipramine sert`; P2 0.11302 below threshold |
| caffeine + apixaban | not documented; **insufficient evidence**; caffeine withheld as a development identity |
| 4 drugs (fluoxetine, imipramine, apixaban, caffeine) | 6 pairs: 2 documented, 1 retrieved mechanism, 2 withheld, 3 insufficient |
| 6 drugs (+ ondansetron, meclizine) | 15 pairs: 6 documented, 1 group hypothesis, 3 withheld, 6 insufficient, 4 P2 signals |

## Talking about accuracy

| What was measured | Figure | Task |
| --- | ---: | --- |
| CYP3A4 P1 | AUROC .845 / AUPRC .811 | one molecule's laboratory CYP3A4 inhibition, scaffold-held-out |
| Drug groups, macro AP | **.803** | one molecule's assay class membership, scaffold/analogue-held-out |
| Tanimoto neighbour baseline | .791 | same rows — most of the signal is in the fingerprint |
| Descriptor-only baseline | .619 | same rows |
| hERG class | AUROC .908, selective precision .885 at 90.9% abstention | one molecule's hERG activity |
| Direct P2 | S0 AUROC ≈ .786–.812 | recorded DDInter label discrimination on a frozen benchmark |
| **Pair-level DDI precision / recall** | **not measured** | — |
| **Verified exact-pair outcomes** | **0 positive, 0 negative** | — |

Four sentences worth having ready:

- "These are **property-level** metrics for single molecules. They are not DDI accuracy, and we
  have not measured DDI accuracy."
- "A parameter-free similarity lookup scores .791 against our .803, so most of the signal is in
  the fingerprint. The fitted model wins clearly on two of six classes, and its advantage
  concentrates on chemistry unlike the training set."
- "Filtering 331 candidates to 23 is an **auditability** gain, not a precision gain."
- "P2 is experimental. Its independent human-exposure evaluation showed weak generalization, and
  we never combine its score with the mechanistic routes."

Never say: *safe*, *no interaction*, *clinically confirmed*, *X% accurate at predicting
interactions*, or *hERG block means QT prolongation*.

## Fallback CLI commands

If the browser or the server misbehaves, every result is reachable from the command line.

```powershell
$env:DDI_OFFLINE = '1'; $env:DDI_CACHE_DIR = '../http'
$env:DDI_DB = 'sqlite:///C:/Users/amand/Desktop/CollegeStuff/Capstone/Morgan/data/ddi.sqlite'
$env:DDI_PROPERTY_MODEL = "$PWD\models\p1-chembl-cyp3a4-v1\model.joblib"

# baseline: identity + DDInter + P1 + R2 + X1
python -X utf8 -m ddi check econazole triazolam

# drug groups, filtered mode
$g = @('--db','../../data/ddi.sqlite','--model','models/drug-groups-v1/model.joblib')
python -X utf8 -m ddi.drug_groups demo @g --filtered ondansetron meclizine

# the static drug-group dashboard built in the previous milestone
python -X utf8 -m ddi.drug_groups dashboard @g --out .cache/dg.html
```

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| `Missing required artifacts` at startup | A configured path is wrong. The message lists each one. Nothing is created automatically, by design. |
| First Analyze takes ~10 s | P2 loading its frozen benchmark. Warm it with one run before presenting. |
| `429 Another analysis is still running` | Analyses are serialised on purpose. Wait and retry. |
| A name reports `not_in_offline_registry` | Not in the cached registry and lookups are offline. Use a verified example, or set `DDI_UNIFIED_OFFLINE=0` to allow a live lookup. |
| `direct-p2 unavailable` in the subsystem table | P2 failed to load. Everything else still works and the card says so — a P2 failure is never a negative result. |
| Port already in use | `$env:DDI_UNIFIED_PORT = '5080'` and relaunch. |
| Five test failures in the inherited suite | The known empty-store artefact, not a regression. Delete `data\ddi.sqlite` from this worktree; see [DRUG_GROUP_NEXT_STEPS.md](DRUG_GROUP_NEXT_STEPS.md). |

## Verification to run before presenting

```powershell
python -m ddi.drug_groups.integrity verify reports/drug_group_v1/frozen_sha256.json
python -m pytest -q -p no:cacheprovider --basetemp .cache/pytest-demo `
  tests/test_unified_parity.py tests/test_unified_api.py tests/test_unified_ui.py
```

Expect **369 protected files** verified and **74 passed**. Running the integrity check in front
of the audience is the cleanest answer to "did you change the validated system?" — it is checked,
not asserted.
