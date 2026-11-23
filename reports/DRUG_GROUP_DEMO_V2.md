# Demonstration guide v2 — filtered drug-group prototype

**Research prototype. Not for clinical use.** Every probability below is calibrated *laboratory
group membership* for one molecular structure. None is an interaction probability, a severity, or
a validated DDI. Full method in [DRUG_GROUP_FILTERED_POC.md](DRUG_GROUP_FILTERED_POC.md).

All outputs here were produced by the commands as written and are reproducible. Nothing is
hardcoded.

## Setup — once per shell

```powershell
Set-Location 'C:\Users\amand\Desktop\CollegeStuff\Capstone\Morgan\.cache\drug-group-classification'
$env:DDI_OFFLINE = '1'
$env:DDI_CACHE_DIR = '../http'
$common = @('--db','../../data/ddi.sqlite','--model','models/drug-groups-v1/model.joblib')
```

`DDI_OFFLINE=1` forces identity resolution through the cached registry, so no demo can quietly
depend on a live network call. `--filtered` selects the v1.1 evidence gate; omit it for the
unchanged v1 mode. Both modes read the production store **read-only**.

## Launch the dashboard

```powershell
python -X utf8 -m ddi.drug_groups dashboard @common --out reports/drug_group_v1_1/dashboard.html
Start-Process reports/drug_group_v1_1/dashboard.html
```

One self-contained HTML file, no server and no framework. It runs the five demo inputs live at
build time and prints the command beside each panel, so the audience can see that the numbers on
screen come from the model rather than from the page. Rebuild time is about a minute.

The four panels: **1** resolved identity, SMILES, fingerprint spec, every emitted group with its
model family, calibrated score, nearest-training Tanimoto, status and gate verdict; **2** every
unique pair with matched rules in both modes, premises by kind, and what the gate withheld;
**3** the six-label evaluation with baselines and similarity bands; **4** the 331 → 23 audit,
rule by rule, with contradicted premises, exposure warnings and limitations.

## The presentation sequence — five commands, about six minutes

### 1. Classification of a structure held out of training

```powershell
python -X utf8 -m ddi.drug_groups demo @common fluoxetine
```

Fluoxetine is a **test-partition identity**: its measured labels were withheld from training,
calibration and validation, and its whole chemical group (exact connectivity, Tanimoto ≥.85
neighbours, shared Murcko scaffold) was held out with it.

| Group | Probability | Nearest training Tanimoto | Status |
| --- | ---: | ---: | --- |
| SERT | .95165 | .38776 | accepted |
| MAO-B | .71384 | .35417 | accepted |
| MAO-A, COX-1, COX-2, hERG | — | .278 / .268 / .290 / .292 | outside_domain |

**Say this:** four of six groups refuse to produce a probability at all, because the nearest
training structure is below the .30 similarity floor. The abstention is the feature. A single
drug creates no pair, so `pairs` is empty.

### 2. A hERG hypothesis that survives the gate

```powershell
python -X utf8 -m ddi.drug_groups demo @common --filtered ondansetron meclizine
```

Returns `documented_status: not_documented` and one **DG-002** candidate in **both** modes.

- **Predicted premise** — meclizine, hERG **.81027**, `kind: predicted`. Meclizine also scores
  SERT .79375 and MAO-B .62253, both accepted by the model; the gate excludes its SERT premise
  and keeps its hERG premise. **This is the point:** the gate is selective per premise, not a
  blanket mute on the drug.
- **Retrieved premise** — ondansetron, hERG, `kind: retrieved`, a ChEMBL assay record.
- **Rule DG-002** — shared block of the hERG repolarizing potassium current, cited to ICH
  E14/S7B, `evidence_scope: class_level_hypothesis`, `pair_level_claim_permitted: false`.

**Disclose two things aloud.** First, **training overlap**: ondansetron is a development
identity, so its hERG membership is a *retrieved* assay row from the same corpus the model was
fitted on — shared-source, not independent, and not a generalization claim. The generalization
claim is the meclizine side. Second, **the predicted side is uncorroborated**: no published hERG
or QT measurement was located for meclizine, and one cardiotoxicity review tabulates it with "?"
and no reported cases, which is absence of evidence rather than evidence of absence. Clinically
ondansetron carries a genuine FDA QT warning — dose-dependent prolongation, the 32 mg IV dose
withdrawn in 2012 — and both drugs are marketed antiemetics plausibly given together, which is
precisely why this pair is worth a bench assay. **It is a hypothesis, not a finding.**

### 3. The gate preventing an unreliable alert

```powershell
python -X utf8 -m ddi.drug_groups demo @common imipramine apixaban            # v1
python -X utf8 -m ddi.drug_groups demo @common --filtered imipramine apixaban # v1.1
```

| Mode | Result |
| --- | --- |
| v1 | `DG-004` candidate — predicted imipramine SERT .90614 + retrieved apixaban anticoagulant |
| filtered | `insufficient_evidence_for_group_mechanism`, `excluded_premises: [["imipramine","sert"]]`, `candidates_withheld_by_gate: 1` |

**Say this:** GATE-3 withholds predicted SERT premises because that classifier's specificity is
**17.4%** on a 90.2%-positive panel — it calls serotonin uptake inhibition for triptans, ACE
inhibitors, benzodiazepines and oncology agents. Then be honest about the cost: imipramine is one
of the few SERT premises with genuinely documented transporter activity, so this blunt
class-level filter suppresses a plausible candidate along with the implausible ones. The v1
record keeps the original finding and the gate reports exactly why it declined to use the premise.

### 4. Abstention on an identity the model must not score

```powershell
python -X utf8 -m ddi.drug_groups demo @common --filtered caffeine apixaban
```

Caffeine's status is **`seen_in_development`** — its connectivity appeared during model
development, so every probability is withheld rather than reported as a generalization result.
No group hypothesis fires, and the pair is `insufficient_evidence_for_group_mechanism`.

### 5. Multi-drug screening

```powershell
$r = python -X utf8 -m ddi.drug_groups demo @common --filtered fluoxetine imipramine apixaban caffeine | ConvertFrom-Json
$r.distinct_resolved_drugs
$r.pairs | Select-Object names, documented_status, status
```

Four ingredients → **six** unique pairs, N(N−1)/2. Two carry stored DDInter records
(imipramine·fluoxetine, apixaban·fluoxetine) and stay visibly separate from hypotheses; the two
v1 DG-004 candidates are withheld with recorded reasons. For fifteen pairs, add two cached names,
e.g. `... warfarin phenelzine`.

**Say this:** enumerating pairs is not higher-order interaction modelling. There is no combined
risk score, by design.

## Expected output categories

Every pair lands in exactly one:

| Status | Meaning |
| --- | --- |
| `documented` / `partial` | A stored DDInter record. Retrieved, cited, never modelled. |
| `candidate` | A rule matched on eligible premises. A **class-level hypothesis**. |
| `insufficient_evidence_for_group_mechanism` | No rule matched, or the gate withheld a premise. |

Per premise, the gate records `eligible`, `uncertain` or `excluded` with the check IDs that
fired. `uncertain` means route or exposure is unestablished — kept and flagged, never dropped,
because an unstated exposure is a gap in the sources rather than a pharmacological finding.

## Talking about accuracy without overclaiming

The one slide that matters, and the one place demos usually go wrong:

| What we measured | Figure |
| --- | ---: |
| Group-membership classification, macro AP, held-out chemistry | **.803** |
| Tanimoto nearest-neighbour baseline, same rows | .791 |
| Descriptor-only baseline, same rows | .619 |
| hERG class AUROC / selective precision / abstention | .908 / .885 / 90.9% |
| **Pair-level DDI precision or recall** | **not measured** |
| **Independently verified exact-pair outcomes** | **0 positive, 0 negative** |

Four sentences to have ready:

- "These are **property-level** metrics — how well the model predicts an assay class for a
  molecule. They are **not** DDI accuracy, and we have not measured DDI accuracy."
- "A parameter-free similarity lookup scores .791 against our .803, so most of this signal is in
  the fingerprint. The supervised fit wins clearly on two of six classes, and its advantage
  concentrates on chemistry unlike the training set: +.038 AP on the most distant band, +.001 on
  close analogues."
- "Pooled numbers flatter us. Released AP falls from .952 to .786 as the nearest training
  neighbour recedes, and the distant band is the honest number for unfamiliar drugs."
- "Filtering 331 candidates to 23 is an **auditability** improvement, not a precision
  improvement. We cannot claim the 23 are more likely to be real."

Never say: "safe", "no interaction", "predicts interactions with 80% accuracy", "clinically
confirmed", or "hERG block means QT prolongation". If asked why the 23 might still be wrong, the
best answer is the verapamil case: four of them rest on a true hERG premise but verapamil's
calcium-channel block offsets the effect, so it carries low torsade risk — the rule's own caveat,
demonstrated by its own output.

## Verification to run before presenting

```powershell
python -m ddi.drug_groups.integrity verify reports/drug_group_v1/frozen_sha256.json
python -m pytest -q -p no:cacheprovider --basetemp .cache/pytest-demo tests/test_drug_groups.py tests/test_drug_group_gate.py tests/test_drug_group_filtered.py
```

Expect **369 protected files** verified and **42 passed**. Run the integrity check in front of
the audience if the question of "did you change the validated system?" comes up — it is checked,
not asserted.

**Test-environment note.** A bare `pytest tests/` in this worktree leaves an empty
`data/ddi.sqlite` behind, which makes the *next* full-suite run fail five store-dependent tests
against a zero-row schema. That is an environment artefact, not a model regression. The three
test files above gate on a store that actually contains rows, so they are unaffected. Details and
the one-line fix are in [DRUG_GROUP_NEXT_STEPS.md](DRUG_GROUP_NEXT_STEPS.md); if you have run the
full suite, delete `data/ddi.sqlite` from this worktree before presenting.

## If something goes wrong mid-demo

| Symptom | Cause and response |
| --- | --- |
| `identity_missing_from_offline_sources` | The name is not in the cached registry. Use one of the five verified inputs above. |
| Every group `outside_domain` | Expected for a structure unlike the training set. It is the abstention working; say so. |
| Dashboard looks stale | Rebuild it; it regenerates from artifacts plus live runs in about a minute. |
| Five test failures | The empty-store artefact above, not a regression. |
