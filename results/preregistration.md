# Pre-registration — P2 (pairwise structure-based model)

Written **before** P2 was trained or scored. Anything added later is an
amendment, dated, with its reason, and amendments made after seeing P2 results
are marked as such and treated as exploratory.

---

## The claim under test

Does a structure-based pairwise model beat the control baselines once
negatives are degree-matched and the split is drug-disjoint?

The honest null is live: B2 (nearest-analogue transfer) already reaches
AUROC 0.776 on fpident S1 and edges out B1 (0.769). "P2 does not clear
chemical analogy" is a publishable replication finding, and is reported in
exactly the same detail as a positive result.

## Fixed before any P2 number was seen

| Choice | Value |
|---|---|
| Primary label | `label_major` (Moderate/Major); `label_all` reported alongside |
| Primary setting for the decision rule | **S1** |
| Primary stratum | **`controlled`** (both endpoints E1 degree decile ≤ 7) |
| Groupings | **both** `butina` and `fpident` reported; neither is primary |
| Secondary strata, always reported | `full`, `controlled_p70`, per-decile |
| Seeds | 3 (negative resampling + model seed) |
| Metric for the decision | AUROC; AUPRC reported beside it with the base rate |
| Comparators | B1 and B2, same stratum, same line of the table |

**S1 is the decision setting** because S2's effective sample size is 222
drugs: its intervals are wide by construction, overlapping results are
expected there, and no configuration will be sought that separates them.

**The stratum and setting are fixed here precisely so they cannot be chosen
after the fact.** A result that holds only on one grouping, or only on `full`
and not `controlled`, is reported as that — not promoted.

## What "controlled" does and does not control

`controlled` restricts to pairs whose endpoints are both below the 80th degree
percentile, where E2's degree matching held (sampler-check AUROC 0.49–0.51 up
to decile 6, 0.51–0.55 at decile 7). It controls the confound **P2 could have
learned from its training data**.

It does **not** make the test set degree-free: test negatives are every
unrecorded pair, so B1 still scores 0.73–0.81 inside `controlled`. That signal
is real — hubs do interact more — and removing it would make the evaluation
unrealistic rather than cleaner. So B1 remains the floor inside the controlled
stratum, and the stratum answers one question only: *did P2 learn chemistry
rather than promiscuity during training?*

## Decision rule

P2 is said to beat a baseline when the **95% interval on the paired
difference excludes zero** on S1, `controlled`, `label_major`, under both
groupings, with the sign consistent across all three seeds.

Reported but not decisive: `full`, `controlled_p70`, S0, S2, per-decile
breakdowns, `label_all`.

## Hyperparameter sweep

Selected on the **validation** fold only, by AUPRC, before test is touched.

* ECFP radius ∈ {2, 3} at 1024 bits. **Bit length is not swept**: measured at
  Gate 2, more bits never separated the one true fingerprint collision in the
  store (trihexyphenidyl / procyclidine, identical at 1024, 2048 and 4096
  bits at radius 2) while radius 3 did. Spending runs on 2048 bits would be
  spending them on the variable already shown not to matter.
* XGBoost `max_depth` ∈ {4, 6}, `learning_rate` ∈ {0.1, 0.3}.
* Fixed: `tree_method="hist"`, built through `QuantileDMatrix`, early stopping
  on validation AUPRC.

## Abstention

A pair is not scored when `min(max_train_tanimoto(a), max_train_tanimoto(b))
< 0.3` — the weaker endpoint governs. Abstention rate is a headline number per
split, reported before any performance figure, and abstained pairs are
excluded from the metrics they would otherwise flatter.

## Amendments

### 2026-11-20 — paired-difference intervals replace non-overlapping marginal CIs
**Made before P2 was trained or scored.**

Was: P2 beats a baseline when their marginal clustered CIs do not overlap.

Two marginal intervals on S1 are each ≈ ±0.033 (clustered width 0.0657), so
separation would require a gap of roughly 0.066 — i.e. P2 above ~0.84 on
fpident S1, at the top of what the literature reports under far weaker
evaluation. That is a test that essentially cannot fire.

P2 and B2 are scored on **the same test pairs**, so comparing independent
intervals discards the pairing and is needlessly conservative. The difference
is now bootstrapped directly: within each iteration the same resampled drugs
and the same pair weights are applied to both models, and the statistic is
`metric(y, p2, w) - metric(y, baseline, w)`. The drug-level noise that
dominates both estimates cancels, so the paired interval is far tighter than
either marginal one.

Both are reported: marginal CIs in the results table, the paired delta and its
interval for the claim. The decision rule above is the paired version.

Amendment 1 — 2026-11-21. Made before any P2 result exists.

Primary setting changed from S1/controlled to S0/controlled. The project's scope was narrowed on 2026-11-21 to undocumented interactions between characterised drugs, with cold-start (S1, S2) reported as a limitation rather than claimed. S0 is the setting that matches that population. S1 and S2 remain pre-stated secondary settings and are reported in full in every results table, labelled as out-of-scope settings.

This amendment is made with knowledge that B1 reaches 0.846 on S0 (0.795464 controlled (butina), per results/baselines_ci_v1.csv) and that this is a harder bar than S1's 0.7336 (butina) and 0.7494 (fpident), per results/baselines_ci_v1.csv. The setting was chosen to match the claim, not to maximise the margin. If P2 does not clear B1 on S0, that result is reported as the primary outcome without substitution of another setting.

Comparators added: set-bit count (sum of both drugs' ECFP4 set bits), on all settings. It is the size control that outperformed P1 on all eight strata and belongs in every comparison permanently.

Comparator added: class-degree, on S1 and S2 only. B1 is structurally 0.500 on S2 because held-out drugs have no training degree, so a non-degenerate popularity control is required there. On S0 class-degree is a weaker form of B1 and is excluded as redundant. Class-degree remains computed by scripts/atc_ceiling.py against RxClass, and is reported in reports/atc_ceiling.md rather than the committed comparator set; ATC is deliberately not ingested into the store with provenance at this time.

Superseded in part by Amendment 2 on 2026-11-21: Amendment 2 restores S1/controlled as the preregistered primary setting and reclassifies the move to S0/controlled as a declared exploratory primary. This amendment's change of primary setting is not confirmatory and should be read only as the record of when the scope narrowing occurred.


Amendment 2 — 2026-11-21. Written after the abstention rates for P2's run were visible in reports/p2_final_run.txt (S0 0.0000, S1 0.3437, S2 0.5731) and before any AUROC, AUPRC or paired difference for P2 was written to disk. This preregistration names abstention as a headline number reported ahead of performance, so these count as partial results, and this amendment is therefore declared exploratory under the rule governing amendments made after P2 results are seen. Nothing about P2's discriminative performance was known when it was written.

S1/controlled remains the preregistered primary setting and is reported as such, in full.

S0/controlled is added as a declared exploratory primary, on three grounds:

The project's scope was narrowed on 2026-11-21 to undocumented interactions between characterised drugs. That is the S0 population. S1 holds out a drug entirely, which is the cold-start setting now explicitly out of scope.
S1 abstains on 34.37% of its test pairs, so its performance figures describe a filtered subset of the intended population.
The change moves to a higher baseline floor, not a lower one. B1 on S0/controlled is 0.795464 (butina) and 0.807179 (fpident), against 0.7336 (butina) and 0.7494 (fpident) on S1/controlled. B1 on S0/full is 0.846147, recorded here labelled as the full-stratum value and not as the primary floor. All four figures are read from results/baselines_ci_v1.csv.

Every baseline floor quoted in this preregistration is taken from a committed results file, named at the point of quotation. Figures from working notes or session reports are not admissible as floors.

If P2 does not clear B1 on S0/controlled, that result is reported as the primary outcome. No substitution of another setting or stratum is permitted after results exist.

Comparator added: set-bit count (sum of both drugs' ECFP4 set bits), on all settings. This requires changes to evalh/final.py and baselines.py and is therefore implemented as a separate change, run after the in-flight evaluation completes, and reported as a labelled second run.

Comparator added: class-degree, on S1 and S2 only. B1 is structurally 0.500 on S2 because held-out drugs have no training degree. On S0, class-degree is a weaker form of B1 and is excluded as redundant. It remains computed by scripts/atc_ceiling.py from RxClass and reported in reports/atc_ceiling.md. ATC is deliberately not ingested into the store with provenance at this time.


Clarification — 2026-11-22. Appended; not an amendment. It changes no choice, rule, setting, stratum or comparator, and no earlier text in this document has been edited.

(1) Figures in the body, verified against results/baselines_ci_v1.csv on 2026-11-22 and left without alteration. "B2 ... reaches AUROC 0.776 on fpident S1" matches B2, S1, fpident, `full`, label_major, 0.776227. "edges out B1 (0.769)" matches B1, S1, fpident, `full`, label_major, 0.768737. "B1 still scores 0.73–0.81 inside `controlled`" matches the B1 `controlled` rows for S0 and S1: 0.733586 (S1 butina), 0.7494 (S1 fpident), 0.795464 (S0 butina), 0.807179 (S0 fpident). The S2 `controlled` rows are 0.5 (butina and fpident), the value B1 takes there by construction because held-out drugs have no training degree; the range describes the settings where B1 is non-degenerate. Amendment 2's rule that every quoted baseline floor names its committed file at the point of quotation applies prospectively, from Amendment 2 onward. It is not applied retroactively to the body or to the 2026-11-20 amendment.

(2) Amendment 2's abstention rates, 0.3437 (S1) and 0.5731 (S2), are the butina rates. The fpident rates are 0.2701 (S1) and 0.4689 (S2). S0 is 0.0000 under both groupings. All are from reports/p2_final_run.txt and results/p2_abstention_v1.json, identical across the three seeds.

(3) This document contains three amendment entries, in this order:
  1. "2026-11-20 — paired-difference intervals replace non-overlapping marginal CIs" (unnumbered; made before P2 was trained or scored).
  2. Amendment 1 — 2026-11-21 (superseded in part by Amendment 2).
  3. Amendment 2 — 2026-11-21 (declared exploratory).
This clarification is not a fourth amendment. — A
