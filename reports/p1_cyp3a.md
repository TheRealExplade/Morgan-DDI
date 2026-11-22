# P1 — CYP3A property prediction

Scoped to CYP3A: the only enzyme with label support in the tens. The universe is the drugs FDA has characterised; drugs FDA never mentions are **uncharacterised, not negative** (invariant 2), so they are not in this experiment at all.

The question this answers is therefore the narrow one: *among drugs FDA has characterised, does structure predict CYP3A status?* The effective sample size is dozens of drugs and the intervals say so.

## Universe

| label | pool | drugs | positives | negatives | in splits/v1 | train-only | median nearest-neighbour Tanimoto | with a neighbour ≥ 0.3 |
|---|---|---|---|---|---|---|---|---|
| cyp_substrate CYP3A | any_claim | 227 | 60 | 167 | 213 | 14 | 0.282 | 102 |
| cyp_substrate CYP3A | same_field | 106 | 60 | 46 | 100 | 6 | 0.267 | 43 |
| cyp_inhibitor CYP3A | any_claim | 227 | 45 | 182 | 213 | 14 | 0.282 | 102 |
| cyp_inhibitor CYP3A | same_field | 84 | 45 | 39 | 79 | 5 | 0.237 | 17 |

`train-only` drugs are characterised but absent from splits/v1 (no documented interaction, so E1 never saw them). They can train, never score: their absence from the test set was not a decision anyone made.

## Results

Abstention first, as the contract requires: a drug whose nearest training neighbour is below Tanimoto 0.3 is **not assessed**, and is excluded from every metric below rather than scored.

| label | pool | grouping | AD | thr | status | test | abst. | scored | prev | AUROC [95%] | AUPRC [95%] | NN-analogue | size-only | Δ vs NN [95%] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cyp_substrate CYP3A | any_claim | butina | off | — | ok | 29 | 0 | 29 | 0.2759 | 0.619 [0.3927, 0.8189] | 0.4449 [0.1781, 0.7335] | 0.5179 | 0.7381 | 0.1012 [-0.1211, 0.3333] |
| cyp_substrate CYP3A | any_claim | butina | fixed | 0.3 | ok | 29 | 20 | 9 | 0.2222 | 0.2857 [0.0, 0.6667] | 0.2262 [0.125, 0.6] | 0.0 | 0.8929 | 0.2857 [0.0, 0.6667] |
| cyp_substrate CYP3A | any_claim | butina | percentile | 0.1999 | ok | 29 | 2 | 27 | 0.2963 | 0.6316 [0.3947, 0.8519] | 0.487 [0.1999, 0.7949] | 0.5 | 0.8158 | 0.1316 [-0.0929, 0.3643] |
| cyp_substrate CYP3A | any_claim | fpident | off | — | ok | 33 | 0 | 33 | 0.2727 | 0.7917 [0.6217, 0.9306] | 0.6218 [0.3356, 0.8697] | 0.5394 | 0.8426 | 0.2523 [-0.0214, 0.5139] |
| cyp_substrate CYP3A | any_claim | fpident | fixed | 0.3 | ok | 33 | 18 | 15 | 0.3333 | 0.68 [0.3077, 1.0] | 0.6566 [0.1944, 1.0] | 0.74 | 0.72 | -0.06 [-0.4318, 0.2696] |
| cyp_substrate CYP3A | any_claim | fpident | percentile | 0.1965 | ok | 33 | 4 | 29 | 0.2069 | 0.8261 [0.6231, 0.9801] | 0.6429 [0.2174, 0.9338] | 0.7536 | 0.8188 | 0.0725 [-0.2, 0.35] |
| cyp_substrate CYP3A | same_field | butina | off | — | ok | 12 | 0 | 12 | 0.6667 | 0.9062 [0.6667, 1.0] | 0.9594 [0.8336, 1.0] | 0.5625 | 1.0 | 0.3438 [0.0, 0.7242] |
| cyp_substrate CYP3A | same_field | butina | fixed | 0.3 | single_class_after_domain | 12 | 11 | 1 | 0.0 | not assessed | — | — | — | — |
| cyp_substrate CYP3A | same_field | butina | percentile | 0.1785 | ok | 12 | 0 | 12 | 0.6667 | 0.9062 [0.6667, 1.0] | 0.9594 [0.8336, 1.0] | 0.5625 | 1.0 | 0.3438 [0.0, 0.7242] |
| cyp_substrate CYP3A | same_field | fpident | off | — | ok | 16 | 0 | 16 | 0.5625 | 0.9206 [0.7333, 1.0] | 0.9603 [0.854, 1.0] | 0.619 | 0.9206 | 0.3016 [-0.0635, 0.6667] |
| cyp_substrate CYP3A | same_field | fpident | fixed | 0.3 | ok | 16 | 10 | 6 | 0.3333 | 0.75 [0.2, 1.0] | 0.75 [0.2425, 1.0] | 1.0 | 0.75 | -0.25 [-0.8, 0.0] |
| cyp_substrate CYP3A | same_field | fpident | percentile | 0.1885 | ok | 16 | 6 | 10 | 0.5 | 0.88 [0.5238, 1.0] | 0.925 [0.6429, 1.0] | 0.96 | 0.92 | -0.08 [-0.4375, 0.1667] |
| cyp_inhibitor CYP3A | any_claim | butina | off | — | ok | 29 | 0 | 29 | 0.1034 | 0.3462 [0.1417, 0.5618] | 0.1017 [0.0435, 0.2542] | 0.2436 | 0.3974 | 0.1026 [-0.22, 0.3704] |
| cyp_inhibitor CYP3A | any_claim | butina | fixed | 0.3 | single_class_after_domain | 29 | 20 | 9 | 0.0 | not assessed | — | — | — | — |
| cyp_inhibitor CYP3A | any_claim | butina | percentile | 0.1999 | ok | 29 | 2 | 27 | 0.1111 | 0.375 [0.1534, 0.6] | 0.1137 [0.0455, 0.278] | 0.2361 | 0.4306 | 0.1389 [-0.16, 0.4035] |
| cyp_inhibitor CYP3A | any_claim | fpident | off | — | ok | 33 | 0 | 33 | 0.1818 | 0.5679 [0.2592, 0.8642] | 0.4683 [0.0869, 0.8323] | 0.5247 | 0.571 | 0.0432 [-0.25, 0.335] |
| cyp_inhibitor CYP3A | any_claim | fpident | fixed | 0.3 | ok | 33 | 18 | 15 | 0.1333 | 0.6538 [0.1429, 1.0] | 0.5909 [0.0769, 1.0] | 0.7692 | 0.6538 | -0.1154 [-0.5385, 0.1667] |
| cyp_inhibitor CYP3A | any_claim | fpident | percentile | 0.1965 | ok | 33 | 4 | 29 | 0.1724 | 0.5167 [0.24, 0.8077] | 0.3525 [0.0728, 0.7222] | 0.4833 | 0.5542 | 0.0333 [-0.2593, 0.3052] |
| cyp_inhibitor CYP3A | same_field | butina | off | — | ok | 7 | 0 | 7 | 0.4286 | 0.5 [0.0, 1.0] | 0.5317 [0.1429, 1.0] | 0.25 | 0.5 | 0.25 [-0.25, 0.8333] |
| cyp_inhibitor CYP3A | same_field | butina | fixed | 0.3 | single_class_after_domain | 7 | 6 | 1 | 0.0 | not assessed | — | — | — | — |
| cyp_inhibitor CYP3A | same_field | butina | percentile | 0.1802 | ok | 7 | 0 | 7 | 0.4286 | 0.5 [0.0, 1.0] | 0.5317 [0.1429, 1.0] | 0.25 | 0.5 | 0.25 [-0.25, 0.8333] |
| cyp_inhibitor CYP3A | same_field | fpident | off | — | ok | 12 | 0 | 12 | 0.5 | 0.6944 [0.3333, 1.0] | 0.7792 [0.4318, 1.0] | 0.5 | 0.8333 | 0.1944 [-0.1111, 0.5714] |
| cyp_inhibitor CYP3A | same_field | fpident | fixed | 0.3 | single_class_after_domain | 12 | 11 | 1 | 1.0 | not assessed | — | — | — | — |
| cyp_inhibitor CYP3A | same_field | fpident | percentile | 0.1739 | ok | 12 | 0 | 12 | 0.5 | 0.6944 [0.3333, 1.0] | 0.7792 [0.4318, 1.0] | 0.5 | 0.8333 | 0.1944 [-0.1111, 0.5714] |

Three applicability-domain modes, side by side, because **"cannot be assessed" and "has no signal" are different findings**. `off` scores every test drug and asks whether the model learned anything at all; `fixed` is P2's borrowed Tanimoto 0.3; `percentile` sets the threshold at the 10th percentile of the TRAINING drugs' own nearest-neighbour similarities, so it adapts to how dense this chemical space actually is. `off` is an evaluation mode only — claims are never emitted without a domain check.


### 1. Unfiltered: is there signal at all?

With the domain filter OFF every test drug is scored, and 3 of 8 strata have an AUROC interval that excludes 0.5 — **all of them CYP3A substrate**:

- substrate / butina / any_claim: **0.619** [0.3927, 0.8189] (nearest-analogue 0.5179, size-only 0.7381)
- substrate / fpident / any_claim: **0.7917** [0.6217, 0.9306]  ← excludes 0.5 (nearest-analogue 0.5394, size-only 0.8426)
- substrate / butina / same_field: **0.9062** [0.6667, 1.0]  ← excludes 0.5 (nearest-analogue 0.5625, size-only 1.0)
- substrate / fpident / same_field: **0.9206** [0.7333, 1.0]  ← excludes 0.5 (nearest-analogue 0.619, size-only 0.9206)
- inhibitor / butina / any_claim: **0.3462** [0.1417, 0.5618] (nearest-analogue 0.2436, size-only 0.3974)
- inhibitor / fpident / any_claim: **0.5679** [0.2592, 0.8642] (nearest-analogue 0.5247, size-only 0.571)
- inhibitor / butina / same_field: **0.5** [0.0, 1.0] (nearest-analogue 0.25, size-only 0.5)
- inhibitor / fpident / same_field: **0.6944** [0.3333, 1.0] (nearest-analogue 0.5, size-only 0.8333)

Every CYP3A **inhibitor** stratum spans 0.5 unfiltered (0.35–0.69), so there is nothing there to certify. For substrate there is something — and the comparator column says what it is.

### 2. The signal is molecular size, not chemistry

**The size-only comparator — set-bit count, a molecular-size proxy — equals or beats P1 in 8 of the 8 unfiltered strata**, including every substrate stratum (0.74 vs 0.62, 0.84 vs 0.79, 1.00 vs 0.91, 0.92 vs 0.92). CYP3A prefers large lipophilic molecules, so a model that has learned 'big molecule' reproduces much of the label without having learned any chemistry. No stratum beats the nearest-analogue baseline with a paired interval excluding zero, in any mode. A fingerprint model that cannot beat bit-count has not earned its place in the pipeline.

### 3. The 0.3 threshold was too strict for this space

The percentile threshold lands at 0.1739–0.1999, not 0.3, and abstains on 11% of test drugs against 67% for the fixed 0.3. So the borrowed constant was removing roughly two thirds of an already tiny test set — a real methodological error, now measured rather than assumed. It does not rescue the model: under the percentile threshold the substrate strata read 0.63–0.91 with size-only still at 0.82–1.00, the same picture as unfiltered.

### What this means

Three findings, and they are separable, which is why all three modes are reported:

1. **Can it be certified per prediction?** No — at the fixed 0.3 threshold the sample collapses to 1–15 drugs and three strata have one class left.
2. **Is there signal when everything is scored?** For CYP3A substrate, yes: 0.79–0.92 with intervals above 0.5. For inhibitor, no.
3. **Is that signal worth anything?** No: molecular size alone matches or beats it, and chemical analogy is never beaten with a paired interval excluding zero.

So P1 is parked as a measured negative result, and the mechanistic route runs on retrieved properties (Path B) where no prediction is needed. The data fix is a denser characterised universe — chemically clustered drugs, which is what Stockley's drug-class tables supply — not a different classifier.

**Controls are mandatory, not optional.** `NN-analogue` scores a drug by similarity to the most similar known positive; `size-only` by set-bit count (a molecular-size proxy); `chance` is a constant score (AUROC 0.5, AUPRC equal to the base rate). Every stratum of every future P1 variant reports all three: the no-chemistry control is what caught this model, and it is kept to catch the next one. The paired delta is bootstrapped on the same resampled drugs for both models, so the drug-level noise cancels — the same convention as P2's (results/preregistration.md).
