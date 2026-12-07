# Auditability rates and failure taxonomy on the 813 Stockley's pairs: protocol (Job C)

Research prototype, not for clinical use. Written and committed BEFORE any rate or count of this job was measured and before any
result of it was seen. If a definition changes after results are seen, the report says so and keeps both versions. No person rates
anything in this job: whatever needs a person is listed as **not done**.

## 1. Scope

* The 813 resolved pairs of `ddi_data_package/stockley_validation_pairs.csv` (882 rows, 69 unresolved names), exactly as
  `scripts/stockley_validation.py` resolves them (lithium alias included; the 784-pair set without the alias is also given).
* Two modes: **flag off** (committed engine, no property predictor) and **flag on** (`DDI_P1_EXPANSION` behaviour: the predicted
  premises of CYP1A2, CYP2C9, CYP2C19). Flag-on runs use the code of branch `research/p1-expansion-wired` (commit `a34d44b`)
  through a git worktree, with **no change to any code there**. The result files are committed on `research/p1-expansion`, and
  every output file records the branch and commit of the code that produced it.
* **The three X3 report sets are not part of this job: not done.** They belong to Kalyan and are being redone.

## 2. Unit

The unit of the three rates is a **reported claim**: a claim in the reconciled record of a pair (`ReconciledPair.claims`),
which is either the documented claim (tier 1) or a rule claim (one per rule finding that X1 reports). Claims that X1 routed to
a note (sub-threshold) are not claims and are not counted. Rates are given as counts `k / n` per mode, with the denominators
stated; no interval is attached (the claims of one pair are not independent and a clustered interval is not part of this design).

## 3. Rates

**Provenance rate.** The share of claims whose provenance traces to a stored claim and a locator. A **documented** claim passes if
its provenance has kind `retrieved`, source `DDInter`, and the store holds an interaction record for the pair with status
`documented`. A **rule** claim passes if it has an `inferred` provenance `rule:<id>` that exists in `rules/pk_rules.v1.yaml`, and
every premise claim of its finding passes its own check: (a) a retrieved FDA premise passes if a fresh `properties(drug_key)` call
for the drug returns a claim with the same field and value and source prefix `FDA`; (b) a retrieved Stockley premise passes if
`data/curated/stockleys_ch1_cyp_properties.csv` has a row for that drug (or its class heading, via `parent_class`) with the same
field and value, and that row's citation carries a printed page (`p.<number>`); (c) a predicted premise passes if its provenance
has `kind = predicted`, a confidence in [0, 1], a `model_version` that matches a model directory in `models/`, and, for the
expansion models, the label token `passes-the-gate-with-screen-help` in its source. A rule claim with no premise fails.

**Citation rate.** The share of rule claims whose citation exists and matches. The citation is the finding's `citation` string.
It passes if (a) it contains a page reference (`p.<number>` or `Table <n>.<n>`), (b) it is not a placeholder (no `TODO`, `TBD`,
`XX`, empty), (c) it is identical to the `citation` of the rule template with that `rule_id` in `rules/pk_rules.v1.yaml`, and (d)
the page number lies inside the printed page range the rule file declares for its source (chapter 1, printed pages 1 to 11).
**Whether the cited page says what the rule says is not checked: the book is not in the repository and is under licence. Not
done; it needs a person with the book.**

**Tier consistency.** The share of claims whose output tier equals the tier X1 assigns. A documented claim passes if its tier is 1.
A rule claim passes if its tier equals `ddi.report.tiering.assign_tier("rule", premise_kind = finding.weakest_premise_kind,
evidence_class = the rule's evidence class, min_confidence = finding.min_premise_confidence)` recomputed from the finding's own
fields; and, per pair, the section tier equals the smallest tier among the pair's claims. A claim that no module other than X1
could have tiered cannot fail this by construction in the code path; the rate checks that the stored output agrees with a
recomputation, not that the tier is clinically right.

## 4. Failure taxonomy

Every pair that ends in **no evidence** (outcome C: no documented record and no rule claim) or in a **mismatch** (a rule claim
whose `tag_decision` in `scripts/stockley_validation.py` is `mismatch`) gets exactly one category, by the first rule that applies,
in this order. The Stockley tags (`genes_named`, `mechanism_cues`) and the engine's own outputs are the only inputs.

No-evidence pairs:

1. **Unresolved name.** The row was not resolved to two distinct drugs (the 69 unresolved rows of the file). They never reach
   the engine, so they are counted on their own line, outside the 813.
2. **Tag cannot express the mechanism.** The pair's tags contain no gene in the engine's vocabulary
   (`GENE_TO_VALUE`) and no cue in `CUE_TO_MECHANISM`, or have no tags at all (`addressability` is `not_addressable_by_rule_base`
   or `untagged`). The rule base cannot say what the book says about this pair, whatever the data.
3. **No premise.** The tags are expressible, and neither drug carries any retrieved or predicted claim in a field that an active
   rule template reads (the fields in `rules/pk_rules.v1.yaml`).
4. **Gate held back** (flag on only; zero by construction with the flag off). The tags name an expansion enzyme
   (CYP1A2, CYP2C9, CYP2C19); one drug has an independent retrieved substrate premise for it; the other drug has no retrieved
   inhibitor premise for it; and that other drug's P1 assessment for that enzyme was not accepted (any status other than
   `accepted`: below threshold, outside the applicability domain, near-duplicate of training, seen in the curated export, or no
   structure). The status is reported.
5. **Premise not characterised.** At least one drug carries a rule-relevant claim, but no rule fires, and none of the above applies:
   the counterpart premise (or the other drug's characterisation) is missing.
6. **Other.** Anything left. It is reported, not hidden; a large count here means the taxonomy was incomplete.

Mismatch pairs (a rule claim exists, but the tag disagrees): **wrong enzyme** (the tagged enzymes and the claim's enzymes are
disjoint, mechanism agrees), **wrong mechanism** (the tagged cue and the claim's mechanism disagree, enzyme agrees), **both**.
Pairs with a rule claim that the tags cannot judge (`not checkable`) are counted for information and are not failures.

## 5. Outputs

`results/auditability_pairs.csv` (one row per pair and mode: outcome, claims, per-claim check results, category),
`results/auditability_summary.json` (rates and category counts per mode, and the branch and commit that produced the flag-on
numbers) and the report `docs/reports/auditability_taxonomy.md`, every table generated from those files.

## 6. Not done / limits

No person rates any claim, citation, explanation or category. The cited page is not compared with the book. Severity, management
text and clinical correctness are out of scope. The X3 report sets are not done. Categories 2 to 5 use the Stockley tags, which
were assigned by a person earlier and are used as given; their own accuracy is not measured here. Results are for these 813 pairs
only.
