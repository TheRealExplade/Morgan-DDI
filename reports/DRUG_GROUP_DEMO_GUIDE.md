# Drug-group prototype — demonstration guide

**Research prototype. Not for clinical use.** Every probability below estimates *laboratory
group membership* for a molecular structure. None of them estimates an interaction
probability, an adverse-event rate or a severity. The research findings and their limits are in
[DRUG_GROUP_CLASSIFIER_RESEARCH.md](DRUG_GROUP_CLASSIFIER_RESEARCH.md).

The prototype is a CLI. It is isolated from the validated system: it opens the production
SQLite snapshot read-only, loads its own model from `models/drug-groups-v1/`, and never writes
to frozen P1/P2 artifacts, frozen splits or the existing viewer.

## Setup — run once per shell

```powershell
Set-Location 'C:\Users\amand\Desktop\CollegeStuff\Capstone\Morgan\.cache\drug-group-classification'
$env:DDI_OFFLINE = '1'
$env:DDI_CACHE_DIR = '../http'
$common = @('--db','../../data/ddi.sqlite','--model','models/drug-groups-v1/model.joblib')
```

`DDI_OFFLINE=1` is required: identity resolution must come from the cached registry, so the
demo cannot silently depend on a live network call. A name that is not in the cache is
reported as `identity_missing_from_offline_sources` rather than guessed.

Every command prints one JSON object. Each drug carries `retrieved` (group membership from a
source) separately from `predictions` (group membership from the classifier), and each pair
carries its matched rules with both premises and their `kind`. Nothing below is hardcoded —
the numbers come from the model at run time.

## Demo A — classification of a structure held out of training

```powershell
python -X utf8 -m ddi.drug_groups demo @common fluoxetine
```

Fluoxetine is a **test-partition identity**: its measured ChEMBL assay labels were withheld
from training, calibration and validation, and its whole chemical group (exact connectivity,
Tanimoto ≥.85 neighbours, shared Murcko scaffold) was held out with it.

Expected, and reproduced on this machine:

| Group | Probability | Nearest training Tanimoto | Status |
| --- | ---: | ---: | --- |
| SERT | .95165 | .38776 | accepted |
| MAO-B | .71384 | .35417 | accepted |
| MAO-A | — | .27778 | outside_domain |
| COX-1 | — | .26786 | outside_domain |
| COX-2 | — | .28986 | outside_domain |
| hERG | — | .29167 | outside_domain |

Four of six groups **abstain on applicability domain alone** — nearest training similarity
below the .30 floor, so no probability is produced at all. This is the intended behaviour and
the honest part of the demo. The independent reference label for the emitted SERT call is
fluoxetine's own measured ChEMBL functional uptake-inhibition record, which sits in the test
partition; held-out SERT discrimination for the released model is AUROC .850 and AP .978
[.942,.996], with the caveat that the SERT test panel is 90.2% positive and its specificity is
only 17.4%. Read the MAO-B call against its own panel (AP .887 [.818,.934]), not against SERT's.

To show that a single compound creates no pair, note that the `pairs` array is empty.

## Demo B — a group-mediated hypothesis the frozen route did not produce

```powershell
python -X utf8 -m ddi.drug_groups demo @common imipramine apixaban
```

Returns `documented_status: not_documented` for the pair in the frozen snapshot, and one
**DG-004** candidate. The evidence chain, visible in the output:

- **Predicted premise** — imipramine, group `sert`, probability **.90614**, `kind: predicted`,
  from a structure whose connectivity was never in development. Imipramine is a held-out
  identity.
- **Retrieved premise** — apixaban, group `anticoagulant`, `kind: retrieved`, from curated
  single-agent FDA label pharmacology in `config/drug_group_anchors.v1.json`. It was never a
  training label.
- **Rule DG-004** — potential platelet serotonin and haemostasis overlap, with its citation and
  its stated caveat that evidence for established therapeutic reuptake inhibitors does not
  extend automatically to every assay hit.

Both frozen routes (retrieved-only rules, and frozen P1 plus rules) were silent on this pair in
the fixed coverage audit, so it is a prediction-dependent addition. **It is a mechanistic
hypothesis with no verified exact-pair outcome.** An independent human DOAC/antidepressant
cohort includes imipramine and reports class-level results, but supplies no separately
identifiable imipramine–apixaban effect. Say that out loud when demonstrating it.

To show the pair's provenance fields directly:

```powershell
$b = python -X utf8 -m ddi.drug_groups demo @common imipramine apixaban | ConvertFrom-Json
$b.pairs.candidates.premises | Select-Object kind, name, group, probability, source
```

## Demo C — multi-compound screening

```powershell
$regimen = python -X utf8 -m ddi.drug_groups demo @common fluoxetine imipramine apixaban caffeine | ConvertFrom-Json
$regimen.distinct_resolved_drugs
$regimen.pairs | Select-Object names, documented_status, status
```

Four resolved ingredients produce **six unordered pairs** (N(N−1)/2), each assessed
independently:

| Pair | Documented status | Group route |
| --- | --- | --- |
| imipramine · apixaban | not_documented | DG-004 candidate |
| apixaban · fluoxetine | documented | DG-004 candidate, alongside the stored record |
| imipramine · fluoxetine | documented | insufficient_evidence_for_group_mechanism |
| imipramine · caffeine | not_documented | insufficient_evidence_for_group_mechanism |
| apixaban · caffeine | not_documented | insufficient_evidence_for_group_mechanism |
| fluoxetine · caffeine | not_documented | insufficient_evidence_for_group_mechanism |

Two things to point out. The apixaban–fluoxetine row shows a retrieved record and a group
hypothesis side by side with **separate provenance and no merged score** — agreement between
two correlated routes does not strengthen either. The four silent rows show that a pair with no
matched rule is reported as insufficient evidence, never as absence of interaction.

For six inputs and fifteen pairs, add two more cached names, e.g.
`... fluoxetine imipramine apixaban caffeine warfarin phenelzine`. Enumerating pairs is **not**
higher-order interaction modelling; there is no combined risk score, by design.

## Demo D — abstention and a challenged premise

Two separate failure modes. First, a withheld identity:

```powershell
python -X utf8 -m ddi.drug_groups demo @common caffeine apixaban
```

Caffeine's status is **`seen_in_development`**: its connectivity appeared during model
development, so the unseen-drug score is withheld entirely rather than reported as a
generalization result. No group hypothesis fires for the pair, which is reported as
`insufficient_evidence_for_group_mechanism`.

Second, a prediction contradicted by independent laboratory data:

```powershell
python -X utf8 -m ddi.drug_groups demo @common cisapride chlorpheniramine
```

The model emits chlorpheniramine hERG **.74747** (accepted) and a DG-002 candidate. A published
experiment on human hERG expressed in oocytes reports IC50 **15.6–25.5 µM**, which is on the
*low-activity* side of this experiment's ≤1 µM positive cutoff. That is concrete conflicting
laboratory evidence against the premise — it does not prove the pair is safe, and the saved
output deliberately retains the original probability rather than hiding it. Five candidate pairs
in the coverage audit reuse this one hERG premise, so the dependence matters.

A third failure mode worth naming aloud: naphazoline and benzalkonium produce candidates
(3 and 23 respectively) from ophthalmic or local-excipient products where the classifier
establishes no systemic target engagement. They remain counted, uncorrected, in the coverage
total as unsupported clinical extrapolations.

## Reproducing the measured results

Model comparison and per-class metrics, as released:

```powershell
python -X utf8 -c "import json; e=json.load(open('models/drug-groups-v1/evaluation.json')); print(json.dumps(e['masked_macro_micro'], indent=2))"
python -X utf8 -c "import json; e=json.load(open('models/drug-groups-v1/evaluation.json')); print({k:(v['selected'], v['research_gate']) for k,v in e['per_class'].items()})"
```

The Tanimoto nearest-neighbour baseline, re-scored on the frozen split and paired against the
released selection on identical test rows (writes a new file; it refuses to overwrite):

```powershell
python -X utf8 -m ddi.drug_groups neighbour-baseline --snapshot data/raw/drug-groups/curated-v1 --model-dir models/drug-groups-v1 --out .cache/nn-baseline-replay.json
python -X utf8 -m ddi.drug_groups similarity-bands --predictions .cache/nn-baseline-replay_test_predictions.csv --out .cache/nn-bands-replay.json
```

The baseline run takes roughly twenty minutes, nearly all of it re-featurizing the 15,287
structures. It prints each class's k and test AP against the released family as it goes, and it
checks its own split reconstruction against the frozen `nearest_train` column — that drift must
be `0.0`, or the comparison is not on identical rows and the numbers mean nothing.

To show the released-versus-baseline comparison without re-running it:

```powershell
python -X utf8 -c "import json; r=json.load(open('reports/drug_group_v1/nn_baseline.json')); print(json.dumps(r['masked_macro_micro'], indent=2))"
python -X utf8 -c "import json; r=json.load(open('reports/drug_group_v1/similarity_bands.json')); [print(b, round(m['released_minus_neighbour'], 3)) for b, m in r['pooled'].items()]"
```

Full dataset, training and coverage replay — including the pinned ChEMBL parquet download and
its SHA-256 — is in the research report's reproduction section. Training writes to a **new**
directory and fails if it exists, so a replay can never overwrite `models/drug-groups-v1/`.

## Integrity and tests — run before and after any demo

```powershell
python -m ddi.drug_groups.integrity verify reports/drug_group_v1/frozen_sha256.json
python -m pytest -q -p no:cacheprovider --basetemp .cache/pytest-dg tests/test_drug_groups.py tests/test_ui.py
```

The integrity command verifies **369 protected files** — frozen P1/P2 artifacts, frozen splits,
committed results and the validated UI — and fails on any modification. Run it before
presenting, so the claim that the existing system is untouched is checked rather than asserted.

## What not to say while demonstrating

- Not "this pair interacts" — say *candidate mechanism* or *hypothesis*.
- Not "no interaction" for a silent pair — it is *insufficient evidence for a group mechanism*,
  or *no record in the sources searched*.
- Not "88% accurate at predicting interactions" — the per-class figures are **assay group
  membership** on held-out chemistry. Pair-level precision and recall are **unestimated**;
  the purposive checks found zero verified exact positive and zero verified exact negative pair
  outcomes.
- Not "the SVM won" — RBF SVM was selected for three classes, random forest for two and
  logistic regression for one, on validation AP. Macro AUPRC is .821 for the random forest
  against .813 for RBF SVM; neither dominates.
- Not "the model beats a similarity lookup" without the qualifier. A parameter-free Tanimoto
  nearest-neighbour vote reaches **.791 macro AUPRC against .803** for the released selection,
  and the released model is demonstrably better on only **two of six** classes (SERT, MAO-B).
  If asked where the fitted model earns its place, the answer is the similarity bands: **+.038
  AP over the lookup on the most distant chemistry, +.001 on close analogues**. Both beat
  descriptor-only regression (.619) comfortably, so the signal is in the fingerprint.
- Not "it generalizes to novel drugs" from the pooled figures. Pooled AP is dominated by test
  structures that have a close training analogue; in the [.30,.40) similarity band the released
  model scores .786, not .952.
