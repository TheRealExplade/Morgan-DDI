# Results — the single source the paper is written from

Research prototype, not for clinical use. Status as of 2026-11-23, branch
`feat/stockleys-cyp-ingest`. Primary label
`label_major` (DDInter Moderate/Major) throughout, unless a line says otherwise.

**Rules for this document.** Every number carries a tag naming the file it was
read from (key below). A number that is in no such file is not in this
document: nothing here comes from DECISIONS.md prose, a chat report or a prior
summary. Where a file supports a narrower claim than the one we expected, the
narrower claim is written and the gap is said out loud.

> **Every figure here is committed at git tag `v1.0-measured`** (commit
> 394f508). The artifact files below (in `results/`, `reports/`, `rules/`,
> `data/curated/`, `splits/v1/` and the P2 boosters in `models/`) are under
> version control at that tag, and "committed" in this document means
> committed there. To check a number, check out the tag and read the file its
> tag names. Not in git, by design: the store (`data/ddi.sqlite`, rebuilt by
> `make data`), raw downloads and the HTTP cache (see .gitignore).
>
> **On this branch,** Stockley's ch.1 Tables 1.2–1.4 are ingested as a second
> retrieved property source, and every figure that depends on the
> characterised (metabolic) population has moved. Those figures are listed old
> → new in "Changes from v1.0-measured" below; every other figure is as at the
> tag. Counting FDA claims only, the enlarged store reproduces every v1.0
> metabolic figure exactly (DECISIONS.md, 2026-11-23).

| tag | file | produced by |
|---|---|---|
| [CI] | results/baselines_ci_v1.csv | `make eval` (Gate 5 baselines, clustered CIs) |
| [CIrun] | reports/baselines_ci_run.txt | the same run, as a table |
| [P2] | results/p2_results_v1.csv | run 1, `python -m ddi.evalh.runner final` |
| [PD] | results/p2_paired_v1.csv | run 1 paired deltas (n_boot 1000) |
| [AB] | results/p2_abstention_v1.json | run 1 abstention |
| [RUN1] | reports/p2_final_run.txt | run 1 log |
| [SB] | results/p2_setbit_paired_run2_v1.csv, reports/p2_setbit_run2_table.txt | run 2, `python -m ddi.evalh.final setbit` |
| [PRE] | results/preregistration.md | written before P2; three amendments + one clarification |
| [RULES] | rules/pk_rules.v1.yaml | R1 rule base |
| [REACH] | reports/r2_reach.md | `make reach` |
| [CONC] | reports/r2_ddinter_concordance.md | `make reach` |
| [ROUTES] | reports/group_routes_table.md | scripts/group_routes_table.py |
| [ATC] | reports/atc_ceiling.md (+ .json) | `make atc-ceiling` |
| [P1] | reports/p1_cyp3a.md | `make train-p1` |
| [OVL] | reports/p2_r2_overlap.md | scripts/p2_r2_overlap.py |
| [INT] | data/curated/intended_coadministration.csv | curated; loader ddi/data/intended.py |
| [POOL] | reports/eval_pairs_build.txt | `make negatives` (E2 build log) |
| [SAMP] | results/b1_sampler_check_v1.csv | E3 sampler diagnostic |
| [BW] | reports/bootstrap_widths.md (+ .json) | `make bootstrap-widths` (run 1's saved boosters, gated; never retrained) |
| [PDS] | reports/pd_flag_survey.md (+ .json) | `make pd-survey` (RxClass EPC/MoA → PD flags, measured; nothing ingested) |
| [STK] | reports/stockley_ingest.json; data/curated/stockleys_ch1_cyp_properties.csv | `make stockley` (Stockley's ch.1 T1.2–1.4, derived triples + page citations) |
| [TM] | tests/test_metrics.py | test suite (assertions only; no numbers quoted from it) |

## Changes from v1.0-measured (this branch)

The Stockley ingest [STK] adds 230 claims (all retrieved, ungraded, marked
`needs_review`). 177 drug names resolved, 172 already in the store and 5 new.
4 CYP2E1 rows are held because the enzyme is outside the frozen vocabulary.

| figure | v1.0-measured | this branch | file |
|---|---:|---:|---|
| characterised (metabolic) drugs | 228 | 304 | [REACH] |
| of which in the DDInter graph | 214 | 285 | [REACH] |
| undocumented pairs between them | 12,670 | 23,569 | [REACH] |
| risk findings, DDInter covers both | 586 / 9,583 (**6.1%**) | 1,525 / 17,983 (**8.5%**) | [REACH] |
| risk findings, DDInter does not cover both | 540 / 3,087 (**17.5%**) | 949 / 5,586 (**17.0%**) | [REACH] |
| risk findings, all undocumented | 1,126 / 12,670 (8.9%) | 2,474 / 23,569 (10.5%) | [REACH] |
| any finding, all undocumented | 1,127 | 2,476 | [OVL] |
| Path A risk findings | 4,077 / 13,208 (30.9%) | 7,852 / 22,487 (34.9%) | [REACH] |
| "metabolism" where R-007 fires | 85.0% of 2,568 | 79.6% of 5,145 | [CONC] |
| "metabolism" where R-008 fires | 88.9% of 1,367 | 87.5% of 2,763 | [CONC] |
| "metabolism" base rate | 55.4% | 49.7% | [CONC] |
| intended-effect pairs, undocumented | 1 | 2 | [REACH] |
| R2 odds ratios and fired counts | §1.3 | §1.3 | [ROUTES] |
| P(P2 above threshold \| R2 risk finding), butina / fpident | 0.280 / 0.188 | 0.241 / 0.199 | [OVL] |
| P(P2 above threshold \| R2 silent), butina / fpident | 0.146 / 0.151 | 0.129 / 0.142 | [OVL] |

Nothing in §2.1–2.3 or §3 moves: P1, ATC, P2 and the methods findings do not
read the property population.

**Settings.** S0 holds out drug *pairs*; both endpoints of every test pair are
training drugs. S1 holds out one endpoint. S2 holds out both. Each is reported
under two groupings of fingerprint-similar drugs, `butina` and `fpident`. **Strata:**
`full`; `controlled` = both endpoints in E1 degree decile ≤ 7 (below the 80th
percentile), where the matched training negatives remove the degree signal;
`controlled_p70` = decile ≤ 6. **Baselines:** B1 = sum of the two drugs' training
degrees; B2 = nearest-training-analogue transfer; SETBIT = sum of the two drugs'
ECFP4 set-bit counts (a size control); CLSDEG = mean training degree of the
drugs sharing each endpoint's ATC class (popularity at class resolution, no
interaction labels).

---

## 1. The working system

The mechanistic route (R2) reasons over **retrieved** drug properties. Today
these are the FDA DDI tables and Stockley's ch.1 Tables 1.2–1.4. It works
wherever both drugs are characterised, and that coverage bounds its reach.

### 1.1 Rule inventory [RULES]

| status | rules | why |
|---|---|---|
| **active** (fire) | R-004 transporter inhibition (pp.3, 8); R-007 CYP inhibition (pp.5, 7); R-008 CYP induction (p.5) | every premise field is populated by the FDA ingest |
| draft | R-001, R-002, R-003 (absorption); R-006 (protein binding); R-009 (gut-wall CYP3A); R-011, R-012 (renal) | their premise fields are not PropertyClaim fields and no ingested source populates them |
| draft | R-005 (transporter induction) | `transporter_inducer` is not a field. Its mechanism is also coded as `transporter_inhibition`, because MechanismCode has no induction code |
| draft | R-010 (renal transporter competition) | two of three premises are populated; `renally_cleared` is not. It matches in part and is discarded |
| draft | R-013 – R-018 (pharmacodynamic, Table 1.7) | `pd_flag` exists but data/curated/pd_flags.csv has no rows yet (human curation) |
| **blocked** (kept, not loaded) | R-019 (pharmacodynamic opposition, p.10, Table 1.8) | its premises qualify a target by direction of action (agonist/antagonist), which PropertyClaim cannot carry; loosening it would fire on any shared target |
| **blocked** (kept, not loaded) | R-020 – R-023 (additive bleeding; ch.12 p.407, ch.19 p.813) | additive, with no perpetrator or victim, while findings are directional in the contract, so no direction is invented; they also use flags outside the pd_flag vocabulary and a disjunctive constant |
| **closed** | R-900 (uncited ATC group-rule shape) | the ATC group route is a closed negative result (§2.2); kept only so the class-level shape stays on record and under test |

Nineteen rules were transcribed from Stockley's 9th ed., chapter 1. Eighteen are
loaded as templates: 3 active and 15 draft. R-019 is held under `blocked:`
and not loaded, as are R-020 – R-023, four cross-flag bleeding rules supplied
later from chapters 12 and 19. R-900 is not a Stockley rule. A rule fires only when it is
active, cited with a page or table reference, and its whole premise set matches;
a partial match is discarded. The file header records that a pharmacologist has
not yet verified the mechanism/exception pairings.

### 1.2 Reach on undocumented pairs (Path B) [REACH]

There are 304 characterised drugs, 285 of them in the DDInter graph. Between
them lie **23,569 undocumented pairs**. A **risk finding** counts a pair with
at least one finding not annotated as an intended co-administration effect. It
is the headline definition, because a risk finding is what the system claims.

| population | risk findings | rate |
|---|---:|---:|
| DDInter covers both drugs (D2: `not_documented`) | **1,525** of 17,983 | **8.5%** |
| DDInter does not cover both (D2: `unavailable`) | **949** of 5,586 | **17.0%** |
| all undocumented | 2,474 of 23,569 | 10.5% |

Counting *any* finding, which adds the two intended-effect pairs (cobicistat +
darunavir, atazanavir + cobicistat), gives 2,476 [OVL]. On documented pairs
(Path A), where R2 can only corroborate, risk findings cover 7,852 of 22,487
(34.9%) [REACH]. Part of this growth rests on ungraded Stockley premises: R-007
and R-008 set no minimum grade, and every such premise is marked as awaiting
pharmacologist review wherever it is rendered.

### 1.3 Signal that degree does not explain [ROUTES]

R2 makes no claim when it is silent, so it has no AUROC. Instead, on the
harness's test pairs whose two drugs are both characterised, we use a
Mantel-Haenszel odds ratio: the odds that a pair is documented when a rule
fires against when it does not, within deciles of B1.

| setting | stratum | butina: fired / characterised, OR [95% CI] | fpident: fired / characterised, OR [95% CI] |
|---|---|---|---|
| S0 | controlled | 83 / 465, 5.19 [1.951, 20.397] | 104 / 540, 4.88 [1.598, 19.100] |
| S0 | full | 699 / 2,418, 5.66 [3.498, 10.239] | 651 / 2,420, 5.51 [3.210, 10.023] |
| S1 | controlled | 268 / 1,887, 8.33 [3.683, 28.421] | 245 / 1,352, 8.41 [3.229, 44.239] |
| S1 | full | 1,368 / 6,473, 6.73 [3.681, 15.071] | 1,820 / 7,602, 6.41 [3.675, 12.383] |

All eight S0/S1 intervals exclude 1, on 83–1,820 fired pairs. The point
estimates are lower than at v1.0-measured (S0/controlled was 13.87 and 13.07 on
27 and 51 fired pairs) and the intervals much tighter: the larger population
gives a more stable and more modest estimate. S2 (stratified by CLSDEG deciles,
since B1 is degenerate there) remains too small to read: butina controlled
7.96 [0.000, 111.977] on 25 fired pairs; fpident controlled 38.94
[1.962, 95.862] on 23.

### 1.4 Concordance with DDInter's mechanism labels [CONC]

On the 22,487 documented pairs with both drugs characterised:

| rule | pairs with a risk finding | labelled "metabolism" by DDInter | base rate |
|---|---:|---:|---:|
| R-007 (CYP inhibition) | 5,145 | **79.6%** | **49.7%** |
| R-008 (CYP induction) | 2,763 | **87.5%** | 49.7% |

R-004 (transporter inhibition) is the contrast. Where it fires, "absorption"
(0.297 vs base 0.030) and "excretion" (0.185 vs 0.009) are over-represented, and
"metabolism" is under-represented (0.338 vs 0.497), as a transporter route
predicts. **This is overlap with DDInter's labels, not accuracy** (§4).

### 1.5 Intended co-administration [INT], [REACH]

Some interactions are the therapy: cobicistat is given *to* inhibit CYP3A and
raise darunavir exposure. R2 still reports the mechanism, because the premises
are true. X1 then marks the matching finding as `framing: intended_effect`,
replacing its risk conclusion with the curated rationale. It never suppresses a
finding and never changes its tier. The annotation is **scoped**: it covers a
finding only when the enhancer is the perpetrator, the mechanism matches, and
the bound target matches when one is set. Every other finding on the same pair
stays a risk.

Each curated row needs **two citations, both from RxNorm/RxClass**, and the loader
refuses a row missing either:

1. an RxNorm multiple-ingredient concept of exactly the two drugs, showing the
   combination is deliberate;
2. the enhancer's FDA Established Pharmacologic Class naming an inhibition,
   showing that its labelled role is that inhibition.

The file holds 8 rows, all marked "assistant-seeded; awaiting human review".
Four are CYP inhibitions (cobicistat/darunavir, atazanavir/cobicistat,
lopinavir/ritonavir, dextromethorphan/quinidine) and four are `other_unknown`
(carbidopa/levodopa, cilastatin/imipenem, amoxicillin/clavulanate,
clavulanate/ticarcillin) [INT]. On current data the annotation applies to two
undocumented pairs (cobicistat + darunavir, atazanavir + cobicistat) and one
documented pair (dextromethorphan + quinidine) [REACH].

---

## 2. Four negative results, each with the control that killed it

### 2.1 P1 — structure → CYP3A property prediction. Killed by molecular size [P1]

Universe: the 227 drugs the FDA has characterised (`any_claim` pool: 60 CYP3A
substrates, 45 CYP3A inhibitors). The median drug's nearest neighbour is at
Tanimoto **0.282**. Only 102 of 227 drugs have any neighbour ≥ 0.3.

- **Control: size-only (set-bit count).** With the domain filter off, it
  **equals or beats P1 in 8 of 8 strata: it beats it in 6 and ties in 2**
  (substrate/fpident/same_field 0.9206 = 0.9206; inhibitor/butina/same_field
  0.5 = 0.5).
- Unfiltered, 3 of 8 strata have an AUROC interval excluding 0.5, all CYP3A
  substrate (e.g. fpident/any_claim 0.7917 [0.6217, 0.9306], against size-only
  0.8426).
- No stratum beats the nearest-analogue baseline with a paired interval
  excluding zero, in any domain mode.
- The fixed 0.3 domain threshold abstains on 67% of test drugs. A threshold at
  the 10th percentile of training nearest-neighbour similarity
  (0.1739–0.1999) abstains on 11%, and the result does not change.

**Reading:** among characterised drugs, structure carries a CYP3A-substrate
signal that molecular size alone reproduces. The universe is too sparse to
support a structure-based property model. That is a finding about the data,
not the classifier.

### 2.2 ATC class-pair transfer. Killed by class-level popularity [ATC], [ROUTES]

This measures a **ceiling**, not a classifier. Each drug gets its true RxClass
ATC codes (1,431 of 1,510 drugs have one [ATC]), and class-pair interaction
rates are fit on the training fold only. A model that *predicted* ATC classes
could at best match this.

- **On S0 and S1, control B1: never cleared.** Across levels 1 and 2, both
  groupings and both strata (`/covered` rows), every ATC-mean Δ vs B1 is
  negative, and 15 of 16 intervals exclude zero. The exception is
  S1/butina/controlled L2, −0.026 [−0.066, +0.013]. Level 2 reaches
  0.706–0.736 on S0 and 0.691–0.708 on S1, against B1 0.731–0.845 on the
  same pairs [ATC].
- **On S2, control CLSDEG: matched, not beaten.** Against B1, ATC appears to
  gain +0.059 to +0.222 (every S2 row) [ATC]. But B1 is 0.500 there by
  construction (§3.1). Against CLSDEG, no S2 interval at either level lies
  above zero.
  - Level 2, every interval spans zero. On `full` the point estimates are
    within 0.007: −0.005 [−0.066, +0.055] butina and −0.007 [−0.061, +0.043]
    fpident [ATC].
  - Level 2 on `controlled`: +0.021 [−0.060, +0.105] and +0.040 [−0.014,
    +0.103] [ATC].
  - Level 2 scored on all pairs (abstentions at the training prior): −0.021
    to +0.034 [ROUTES].
  - Level 1 is worse. Its covered-row intervals all span zero [ATC], but three
    of its four all-pairs intervals lie entirely *below* zero (e.g. butina
    `full` −0.103 [−0.160, −0.041]) [ROUTES].
  - The apparent S2 gain is class popularity.
- Every row of [ATC] states whether its B1 is the committed value of [CI]: 24 `/all`
  rows match [CI] exactly; 48 `/covered` rows are recomputed on the covered
  subset, as a paired comparison requires.

### 2.3 P2 — pairwise structure model. Killed by degree [P2], [PD], [CI]

P2 is XGBoost over both drugs' ECFP4 fingerprints and descriptors, trained on
degree-matched negatives, with 3 seeds, scored exhaustively on test. The
preregistered decision rule [PRE]: P2 beats a baseline when the paired 95%
interval excludes zero on the decision stratum under both groupings, with the
sign consistent across all three seeds.

AUROC, `controlled` stratum, seed 0 (marginal CI for P2; B1 on the same pairs):

| setting | grouping | n pairs | P2 [95% CI] | B1 | P2 − B1, seeds 0/1/2 |
|---|---|---:|---|---:|---|
| **S0** (exploratory primary) | butina | 48,743 | 0.748 [0.724, 0.770] | 0.795 | −0.048 [−0.080, −0.017]; −0.056 [−0.087, −0.026]; −0.045 [−0.076, −0.015] |
| **S0** | fpident | 51,232 | 0.773 [0.752, 0.794] | 0.807 | −0.034 [−0.062, −0.004]; −0.031 [−0.059, −0.002]; −0.035 [−0.062, −0.005] |
| **S1** (preregistered primary) | butina | 92,874 | 0.674 [0.633, 0.715] | 0.723 | −0.049 [−0.098, −0.002]; −0.023 [−0.070, +0.021]; −0.040 [−0.090, +0.005] |
| **S1** | fpident | 102,290 | 0.735 [0.703, 0.766] | 0.749 | −0.014 [−0.058, +0.024]; −0.018 [−0.064, +0.023]; −0.012 [−0.057, +0.026] |
| S2 | butina | 6,540 | 0.625 [0.552, 0.700] | 0.500 | +0.125 [+0.052, +0.200]; +0.129 [+0.055, +0.208]; +0.126 [+0.048, +0.199] |
| S2 | fpident | 7,614 | 0.681 [0.621, 0.738] | 0.500 | +0.181 [+0.121, +0.238]; +0.157 [+0.095, +0.222]; +0.169 [+0.110, +0.228] |

B1 here is computed on P2's in-domain pairs. On S0 these equal the committed
values in [CI], because S0 abstention is 0.0000 (§3.4; [CI]: 0.795464, 0.807179). On S1
and S2 they do not: butina S1/controlled 0.7232 on 92,874 pairs [P2] vs 0.733586
on 145,954 [CI].

- **S0 (exploratory primary, declared in Amendment 2): B1 beats P2.**
  - P2 is below B1 in all 18 S0 cells (3 strata × 2 groupings × 3 seeds).
  - The interval lies entirely below zero in all 12 `full` and `controlled`
    cells, and in 1 of 6 `controlled_p70` cells [PD].
- **S1/controlled (preregistered primary): P2 beats neither baseline.**
  - P2 − B1 is negative in all six seed × grouping cells, but only butina
    seed 0 excludes zero. So "P2 does not beat B1" holds; "B1 beats P2" on S1
    is not established.
  - P2 − B2 is negative in all six, and five of six exclude zero. The
    exception is fpident seed 2, −0.039 [−0.077, +0.001], which touches zero
    [PD].
- **Elsewhere on S1** P2 is not uniformly below B1. On fpident `full` the
  point estimate is above B1 on all three seeds (+0.003 to +0.011), and on
  fpident `controlled_p70` too (+0.004 to +0.007). Every one of those intervals
  spans zero [PD]. The accurate summary: **P2 never clears B1 with an interval
  excluding zero in any S0 or S1 cell, and is below B1 on the controlled
  stratum in both settings, both groupings, all seeds.**
- **S2: above B1, which tests nothing** (B1 = 0.500 by construction, §3.1).
  - Against B2, every S2/controlled interval spans zero [PD].
  - No group-level popularity control was run for P2, because class-degree
    is not in the P2 harness: ATC ingest was declined [PRE].
  - CLSDEG on all S2 test pairs reaches 0.648–0.713 [ROUTES], and P2 on its
    in-domain subset 0.608–0.705 (seed 0, `full`/`controlled`) [P2]. These are
    different pair sets, so no paired comparison exists and none is claimed.
- **Set-bit (run 2): P2 clears it in every cell.** All 108 P2 − SETBIT
  intervals exclude zero (3 settings × 2 groupings × 3 strata × 3 seeds ×
  AUROC/AUPRC; smallest lower bound +0.0032) [SB]. On S0/controlled AUROC it
  is +0.210 [+0.171, +0.249] butina and +0.234 [+0.200, +0.267] fpident. This
  is the weak direction: P2's descriptors already include molecular size, so it
  rules out "P2 is only a size detector" and nothing more.
- On S0, P2 clears B2 (+0.055 to +0.247 across all 18 strata × grouping ×
  seed cells, every interval excluding zero) [PD]. But B2 has an S0 score at all only through its
  second-best-analogue fallback, since an S0 pair's own drugs are training drugs.

#### What this measures

P2 is the instrument; the finding is about evaluation.

- **S0** (pairs held out, every drug seen in training): B1, a baseline that
  sees no chemistry and only counts how many recorded partners each drug has,
  outranks a reasonable structure-based model in every cell.
- **S1** (one drug unseen): the model never clears it.
- **S2** (both drugs unseen): the same baseline is 0.500 for every pair by
  construction, so a gain over it there is uninterpretable. Our own S2 margin
  over B1, +0.108 to +0.205 [PD], is exactly such a gain. A different grouping
  (ATC) shows the trap concretely: +0.059 to +0.222 over B1 on S2, none of it
  beyond class-level popularity (§2.2).

Two implications follow, for any evaluation built this way.

- **Pair-held-out (S0-type) and one-drug-held-out (S1-type) comparisons:**
  a structure-based DDI result reported without a per-drug degree baseline
  cannot separate learned chemistry from drug promiscuity.
- **Drug-disjoint (S2-type) comparisons:** the per-drug degree baseline is
  degenerate, so a group-level popularity control (here CLSDEG) is required
  in its place.

These statements describe what our measurements imply for comparisons that omit
such a baseline. They make no claim about any specific published study.

### 2.4 The pharmacodynamic route. Killed by documentation coverage [PDS], [RULES]

Measured, then closed. R-013..R-018 stay draft and the cross-flag bleeding rules
R-020..R-023 (Stockley ch.12 p.407, ch.19 p.813) stay blocked permanently. PD
flags were derived from RxClass FDA EPC/MoA classes and measured; they were
never ingested.

- **Control: what DDInter already documents.** Over every identified drug
  carrying the flags, the cross-flag rules reach 496 pairs, of which **475
  (96%) are already documented** [PDS]. The shared-flag rules' flagged pairs
  are mostly documented too: serotonergic 866 of 903, CNS depressant 423 of
  528, hyperkalaemic 271 of 325 [PDS].
- **The 21 undocumented cross-flag pairs carry no clean signal.** 13 run only
  through trazodone or nefazodone, which FDA files under "Serotonin Reuptake
  Inhibitor" although they are not selective. **Through an actual SSRI there
  are 0.** Several of the remaining 8 are deliberate cardiac combinations
  around PCI (aspirin, bivalirudin, cangrelor, ticagrelor), and two involve
  bromfenac, an ophthalmic NSAID [PDS].
- **The flag source was not clean** (config/pd_flag_map.v1.yaml):
  - the FDA EPC "Anti-coagulant" also holds citric acid, edetic acid (EDTA)
    and protein C;
  - through FDA's EPC the only thrombolytic is urokinase, and the MED-RT
    classes that carry the others also misfile plasminogen and defibrotide;
  - the "Serotonin Reuptake Inhibitor" EPC is not selective.

**Reading:** pharmacodynamic interactions are predominantly already
documented, because they are the mechanistically obvious ones, so a PD rule
engine has little novel to contribute. The undocumented gaps are concentrated
in non-obvious metabolic interactions, which is where R-007 and R-008 already
operate (§1.2). No symmetric finding type was added to the contract and the
pd_flag vocabulary was not extended.

---

## 3. Four methods findings

### 3.1 B1 is structurally 0.500 on S2 [CI], [CIrun]

Under S2 both endpoints are held-out drugs, and a held-out drug has training
degree 0. B1 is therefore 0 for every pair, so its AUROC is 0.500 with interval
[0.500, 0.500], and its AUPRC equals prevalence. That holds in all six S2 rows
(2 groupings × 3 strata) [CI]. Under S1 the held-out endpoint contributes 0 and
B1 reduces to the known drug's degree. It stays informative there (0.712–0.769
[CI]). Consequence: on drug-disjoint evaluation, "beats the degree baseline"
is satisfied by any score with AUROC above 0.5.

### 3.2 Degree matching cannot be satisfied at the top of the degree distribution [POOL], [SAMP]

E2 draws training negatives matched to each positive's endpoint degrees. The
supply of unrecorded pairs *within* a degree decile falls short of the endpoint
slots demanded **from decile 4 upward** (`pool_covers_demand: false`) [POOL].

| decile | butina: unrecorded within-decile pairs / endpoint slots demanded | fpident: same |
|---|---|---|
| 4 | 4,607 / 12,300 | 4,782 / 11,462 |
| 8 | 2,120 / 31,262 | 2,389 / 29,582 |
| 9 | 415 / 41,687 | 521 / 40,314 |

The sampler compensates by widening its degree window, and where that works is
measured by B1 scoring training positives against their matched negatives
(chance = 0.5). S1/S2 rows, `degree_full`, both labels [SAMP]:

- deciles 1–6: 0.4905–0.5073 (matching holds);
- decile 7: 0.524–0.548;
- decile 8: 0.6149–0.6465;
- decile 9: 0.7127–0.7828.

So matching holds through decile 6 and **fails above the 80th percentile**
(deciles 8–9), where it is arithmetically out of supply. The `controlled`
stratum (decile ≤ 7) is drawn at that boundary. It controls the confound P2
could learn in training. It does **not** make the test set degree-free, since
test negatives are exhaustive: B1 is still 0.734–0.807 inside it [CI]. The S0
rows of [SAMP] predate the 2026-11-21 sampler fix and are stale, so they are
not used here.

### 3.3 The clustered bootstrap is wider than the naive pair bootstrap in every cell [BW]

Pairs that share a drug are not independent, so the harness resamples **drugs**
and weights each pair by its endpoints' multiplicity. Measured on the real
evaluation: every cell P2 was scored in (3 settings × 2 groupings × 3 strata),
on P2's in-domain test pairs, for P2 on each seed and for B1 and B2 once. That
gives 90 cells; AUROC, 1,000 resamples, bootstrap seed 0 [BW].

- **The clustered interval is wider than the naive pair interval in all 84
  cells that have a ratio. There is no exception.**
- The other 6 cells are B1 on S2, where the score is constant (§3.1), so both
  intervals have zero width and there is no ratio. They are degenerate, not
  exceptions.
- Ratio of clustered to naive width: **2.28× to 10.67×**, median 3.55×. By
  setting: S0 2.32×–3.87×, S1 3.89×–10.67×, S2 2.28×–4.30×.
- By scorer, S1 is widest for B2 (5.70×–10.67×), then P2 (3.97×–8.02×), then B1
  (3.89×–5.52×) [BW].
- Smallest: P2, S2/fpident/controlled_p70, seed 2 (5,391 pairs, 105 drugs).
  Largest: B2, S1/fpident/full (161,772 pairs, 1,205 drugs) [BW].

**What the file guarantees.** P2's scores come from run 1's saved boosters,
reloaded and never retrained. No per-pair predictions were ever written to
disk, so the saved models are the closest thing to saved predictions, and
reloading them is gated. Two gates passed before the file was written:

1. P2's AUROC in every cell equals run 1's in [P2] to 6 dp.
2. All 54 seed-0 clustered intervals (P2, B1, B2) equal the committed
   `auroc_lo`/`auroc_hi` in [P2] to 6 dp.

So the clustered half of every ratio is the interval this document already
reports. Only the naive half is new.

**Reading.** A naive pair bootstrap on this data would understate the interval
by a factor of 2.3 to 10.7, most on S1. A difference "significant" under a
pair bootstrap can therefore be nothing of the kind. This is why every
interval in this document, and the preregistered decision rule [PRE], uses the
clustered version. The synthetic checks in [TM] (the clustered interval tracks
the true sampling spread of a simulated drug population; the multiplicity
weighting matches an independent reimplementation) show the clustered interval
is the *right* width, not merely a wider one.

### 3.4 The applicability-domain check is inert by construction on S0 [AB], [RUN1]

P2 abstains on a pair when either drug's nearest training drug is below
Tanimoto 0.3. On every S0 record (2 groupings × 3 seeds), `n_abstained` is 0
and `min_pair_tanimoto` and `median_pair_tanimoto` are both exactly 1.0 [AB].
S0 holds out pairs, so each endpoint is a training drug and its own nearest
training drug. **The 0.0000 abstention rate is a property of the split, not a
measurement of chemical coverage**, and no part of the S0 result is guarded by a
domain check. The same check abstains on 0.3437 (butina) / 0.2701 (fpident) of
S1 test pairs and 0.5731 / 0.4689 of S2, identically across seeds [AB].

---

## 4. Limitations, and what is not claimed

- **Cold start is not claimed.** The claim targets undocumented interactions
  between *characterised* drugs (S0 and Path B). S1 and S2 are reported in
  full but labelled out of scope. Every route to an undocumented drug failed
  here: structure → property (P1, §2.1), therapeutic class (ATC, §2.2),
  pairwise structure (P2, §2.3) and pharmacodynamic class flags (§2.4). P2's S1/S2 figures describe in-domain subsets
  after 27–57% abstention [AB].
- **Severity is not predicted.** DDInter's severity grade is read only to
  define `label_major` and is never modelled. Severity and management text are
  passed through verbatim with their citation.
- **Nothing outside the characterised universe.** R2 reasons only over retrieved
  properties: 304 characterised drugs, 23,569 undocumented pairs [REACH].
  Absence of a property record is never read as absence of the property, and
  R2's silence is never read as absence of an interaction. Its only permitted
  wording is "No mechanistic route identified from the available properties."
- **Concordance is overlap, not accuracy.** DDInter's action labels are not a
  mechanism gold standard, and a pair may carry several [CONC]. The FDA tables
  and DDInter can also derive from the same drug labels, and Stockley's is a
  standard secondary reference that interaction compilers also read, so R2's
  agreement is with partly overlapping sources, not independent validation.
- **R2's odds ratios rest on modest fired-pair counts** (83 at the smallest S0
  cell) and establish direction more firmly than magnitude (§1.3).
- **The rule base and the curated list await human review.** The chapter-1
  page references and mechanism/exception pairings are marked for pharmacologist
  verification [RULES]. All 8 intended co-administration rows are marked
  "awaiting human review" [INT]. All 230 Stockley-derived property claims are
  ungraded and `needs_review` [STK], and they now support part of the reach
  in §1.2.
- **Stockley's tables are 2010 and not exhaustive.** Every claim is tagged
  `Stockley2010:T1.x` so its age stays visible. The tables' lists are not
  mutually exclusive (p.7). Four CYP2E1 rows are held out, because the enzyme
  is not in the frozen property vocabulary [STK].
- **P2 and R2 agreeing is not corroboration.** P2 is largely a popularity
  signal (§2.3), and R2 fires more on well-characterised drugs.
  - On undocumented characterised pairs P2 can score, P(P2 above its
    validation threshold | R2 risk finding) is 0.241 (butina) and 0.199
    (fpident), against 0.129 and 0.142 when R2 is silent [OVL].
  - The top agreeing pair, aprepitant + fosaprepitant, is a prodrug and its
    active drug [OVL].
- **Reproducibility bound.** Two re-runs of the ATC measurement each reproduced
  every value except a few (eight, then three), each differing by exactly
  0.000001 in the sixth decimal, so exact reproduction is not claimed beyond
  ±0.000001 [ATC]. `make atc-ceiling` has been run end-to-end since its
  console-print fix and exits 0.
- **The mechanistic route documents five outcomes; three are reachable today.**
  X1 defines five (ddi/report/reconcile.py):
  1. no premises matched;
  2. matched in part and discarded;
  3. fully matched on retrieved premises (tier 2, or tier 3 for a class-level
     rule);
  4. fully matched with a predicted premise at or above TAU_RULE (tier 3);
  5. fully matched with a predicted premise below TAU_RULE (no claim, a note
     ending in phrasing 3).

  Outcomes 4 and 5 are unreachable because no predicted property claim exists
  in the store: P1, the only property predictor, is parked as a negative
  result (§2.1), so every premise is retrieved. The tier-3 class-level variant
  of outcome 3 is also unreachable, since every group rule is draft or closed
  [RULES]. Outcome 1 occurs only on pairs where neither drug carries a
  property claim. **Outcomes 4 and 5 become live only when a predictor emits
  predicted property claims, in its applicability domain, into the store.**
  That needs a revived P1 or another predictor, and the characterised-universe
  sparsity that parked P1 (§2.1) is what stands in the way. The code paths
  for 4 and 5 are covered by unit tests, not by data.
- **No pharmacodynamic rule fires** (§2.4). On the 304-drug metabolic
  population no undocumented pair has both drugs flagged for the same
  shared-flag rule [PDS]. QT prolongation and nephrotoxicity are adverse effects
  that no pharmacologic class names. warfarin + aspirin stays silent by design.
- **Known gaps in the record.**
  - The committed run-1 files predate the S0
    abstention annotation now emitted
    by ddi/evalh/final.py; that is why §3.4 states it.
  - The S0 rows of [SAMP] are stale (§3.2).
  - Identity resolution covers US clinical nomenclature only (README).
- **Out of scope by design:** patient-specific risk; combined scores for three
  or more drugs; management advice beyond verbatim source text; food, herb and
  disease interactions; the structure-based path for biologics.
