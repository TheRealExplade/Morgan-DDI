# P1 expansion: results

Research prototype, not for clinical use. Branch `research/p1-expansion`. Nothing is pushed. The protocol
`docs/protocols/P1_expansion.md` (SHA-256 `0350cb4582ba9aee8de16f0cd8800c49532cfbfdaeb78714213abdf0b9779a39`) was
binding throughout; the E2 design `docs/protocols/P1_expansion_E2.md` (SHA-256
`076f3b22e1e1a5426d7ba19964c7fa23964bffbffe47d7596ff23f509c50ead0`) was committed before any E2 fit. The gate, thresholds,
seeds, leakage rule and admission rule were not changed. Every number below is generated from the committed files in
`results/p1_expansion_*` and `docs/data/*_counts.json` by `python -m ddi.evalh.p1_expansion_report`; none is typed in.
"Admitted" in this report means only that the pre-registered rule was met. It is not a statement that the model is
useful, and each use is followed by the source-composition wording where it applies.

## 1. What was run

* **Phase 3, data.** ChEMBL curation at the recorded release and the public Veith screen (TDC `*_Veith`, PubChem AID 1851,
  CC BY 4.0, page accessed 4 December 2026) for CYP2D6, CYP2C9, CYP2C19 and CYP1A2. Pool rule: pooled if ChEMBL has at
  least 500 labelled structures with at least 75 positives and 75 negatives, else Veith only. All four enzymes are pooled.
  The Veith label cannot be verified as a 10 µM threshold (the file carries no potency); it is mapped as given.

| Enzyme | ChEMBL labelled (pos / neg) | Veith rows (active) | Shared structures: agree / disagree | Pool decision | Table structures (positive) |
|---|---|---|---|---|---|
| CYP2D6 | 4,233 (1,093 / 3,140) | 13,130 (2,514) | 22: 19 / 3 | pooled | 17,335 (3,595) |
| CYP2C9 | 4,108 (1,380 / 2,728) | 12,092 (4,045) | 19: 13 / 6 | pooled | 16,177 (5,420) |
| CYP2C19 | 2,684 (712 / 1,972) | 12,665 (5,819) | 14: 9 / 5 | pooled | 15,331 (6,526) |
| CYP1A2 | 3,459 (960 / 2,499) | 12,579 (5,829) | 20: 15 / 5 | pooled | 16,015 (6,771) |

* **E6, control.** The generalised code was run on CYP3A4, where the answer is already committed.
* **E1, CYP2D6 pooled.** The committed split, five split-only splits and five all-vary splits, with three repeats for every
  graph-dependent verdict.
* **E2, CYP2D6 data volume.** Fixed test folds, nested group-respecting training subsamples, three arms. See section 5.
* **E3, E4, E5: CYP2C9, CYP2C19, CYP1A2.** The same E1 pipeline, one enzyme at a time.
* **Step 3 (downstream), CYP2C9, CYP1A2 and CYP2C19.** Leakage re-check, A9, A7, A10 and a reach count. CYP2C9 and CYP1A2 were
  run first and CYP2C19 later, on the same code and protocol.
* **E2 late fits.** The four E2 split-dependence fits that missed the six-hour stop were run on 6 December under a recorded
  amendment (section 4 and 5).
* **Model artefacts and wiring (section 7b).** Final pooled models saved outside git for all four isoforms, and the three
  admitted ones wired behind a default-off flag on a separate branch `research/p1-expansion-wired`. The wiring is NOT on the
  branch of this report; the committed engine here is unchanged.

## 2. The pre-registered decision for each enzyme

Rule (protocol section 9): **admitted** if the committed gate passes on the committed split and on at least 4 of the 5
split-only splits, with every graph-dependent verdict stable across four fits; **split-dependent** if the committed split
passes and the rest of the rule is not met; a graph-dependent verdict whose four fits disagree is **graph-unstable** and
counts as not passing. A pass whose ChEMBL rows alone reach precision under 0.75 or fewer than 15 emissions is labelled
**pass driven by screen rows**.

| Enzyme | Labelled structures (positive) | Emitted | Precision | Clustered lower bound | Committed split | Split-only passes (of 5) | All-vary passes (of 5) | Label | ChEMBL-row precision (emitted) | Screen-row precision |
|---|---|---|---|---|---|---|---|---|---|---|
| CYP2D6 | 17,335 (3,595) | 258 | 0.7674 | 0.7092 | pass | 3 | 5 | split-dependent (not admitted); holds on ChEMBL rows | 0.8161 (87) | 0.7427 |
| CYP2C9 | 16,177 (5,420) | 537 | 0.8436 | 0.7958 | pass | 5 | 4 | admitted; pass driven by screen rows | 0.7113 (97) | 0.8727 |
| CYP2C19 | 15,331 (6,526) | 1165 | 0.7614 | 0.7289 | pass | 4 | 4 | admitted; pass driven by screen rows | 0.5378 (119) | 0.7868 |
| CYP1A2 | 16,015 (6,771) | 1311 | 0.8162 | 0.7805 | pass | 5 | 5 | admitted; pass driven by screen rows | 0.6816 (223) | 0.8438 |

Split-only means the split seed varies and every model seed stays fixed; all-vary also varies the model, calibrator and
graph seeds. The committed split counts once in both columns.

* **CYP2D6: split-dependent.** The committed split passes. Split-only passes on 3 of 5 splits: seed 20261124 is
  graph-unstable and seed 20261127 fails. All-vary passes on 5 of 5. The rule is not met, so the model is not admitted.
  The ChEMBL rows alone hold up on the committed fold (the table above).
* **CYP2C9: admitted, pass driven by screen rows.** Split-only 5 of 5; all-vary 4 of 5 (seed 20261127 fails).
* **CYP2C19: admitted at the minimum margin, pass driven by screen rows.** Split-only 4 of 5, because seed 20261127 is
  graph-unstable and counts as not passing; all-vary 4 of 5 (seed 20261127 fails). Every verdict is graph-dependent. The
  ChEMBL rows alone reach precision 0.538 on the committed fold, the lowest of the four.
* **CYP1A2: admitted, pass driven by screen rows.** Split-only 5 of 5 and all-vary 5 of 5, all graph-dependent verdicts stable.
* **CYP3A4 (control, E6).** The control run reproduces the committed stage-1 gate and the committed pooling with no
  differences. The depth-3 graph model is exempt from exact reproduction (protocol section 3.3), which is why the S0 re-run
  emits a slightly different count from the committed run. The ChEMBL rows alone are under 0.75 in all three cells:

| Cell | Family (depth) | Emitted | Precision | Lower bound | Committed stage 4: emitted / precision / lower bound | ChEMBL-row precision (emitted) | Screen-row precision | Screen share of fold |
|---|---|---|---|---|---|---|---|---|
| S0 | graph (5) | 1187 | 0.7540 | 0.7146 | 1181 / 0.7646 / 0.7292 | 0.6962 (372) | 0.7804 | 0.644 |
| butina | graph (5) | 1087 | 0.7902 | 0.7524 | 1087 / 0.7902 / 0.7524 | 0.7461 (256) | 0.8039 | 0.668 |
| fpident | ensemble (5) | 1147 | 0.7890 | 0.7539 | 1147 / 0.7890 / 0.7539 | 0.7289 (380) | 0.8188 | 0.653 |

Per-run detail for every enzyme (first fit of each run; the verdict column is the result after the three repeats):

### CYP2D6

| Run | Verdict | Family | Emitted | Precision | Lower bound | AP-gain lower | ChEMBL-row prec (n) | Screen-row prec | Screen share |
|---|---|---|---|---|---|---|---|---|---|
| all:20261124 | pass (graph-dependent) | graph | 302 | 0.7781 | 0.7239 | 0.2373 | 0.7606 (71) | 0.7835 | 0.800 |
| all:20261125 | pass (graph-dependent) | graph | 279 | 0.8244 | 0.7576 | 0.1671 | 0.6944 (72) | 0.8696 | 0.752 |
| all:20261126 | pass | ensemble | 237 | 0.8945 | 0.8437 | 0.1764 | 0.8764 (89) | 0.9054 | 0.741 |
| all:20261127 | pass | ensemble | 290 | 0.7759 | 0.7227 | 0.1925 | 0.7500 (108) | 0.7912 | 0.758 |
| both:20261123 | pass | ensemble | 258 | 0.7674 | 0.7092 | 0.1538 | 0.8161 (87) | 0.7427 | 0.757 |
| split:20261124 | graph-unstable (graph-dependent) | graph | 313 | 0.7508 | 0.6613 | 0.1778 | 0.6705 (88) | 0.7822 | 0.800 |
| split:20261125 | pass (graph-dependent) | graph | 322 | 0.8137 | 0.7509 | 0.1987 | 0.7209 (86) | 0.8475 | 0.752 |
| split:20261126 | pass | ensemble | 263 | 0.8821 | 0.8369 | 0.1843 | 0.8692 (107) | 0.8910 | 0.741 |
| split:20261127 | fail (graph-dependent) | graph | 388 | 0.7139 | 0.6461 | 0.2047 | 0.6972 (142) | 0.7236 | 0.758 |

### CYP2C9

| Run | Verdict | Family | Emitted | Precision | Lower bound | AP-gain lower | ChEMBL-row prec (n) | Screen-row prec | Screen share |
|---|---|---|---|---|---|---|---|---|---|
| all:20261124 | pass (graph-dependent) | graph | 301 | 0.8140 | 0.7671 | 0.1378 | 0.7368 (57) | 0.8320 | 0.740 |
| all:20261125 | pass | rbf_svm | 639 | 0.7637 | 0.7258 | 0.1239 | 0.7303 (178) | 0.7766 | 0.740 |
| all:20261126 | pass (graph-dependent) | graph | 584 | 0.7740 | 0.7348 | 0.1423 | 0.6667 (105) | 0.7975 | 0.737 |
| all:20261127 | fail (graph-dependent) | graph | 558 | 0.7419 | 0.6940 | 0.0921 | 0.7065 (92) | 0.7489 | 0.732 |
| both:20261123 | pass (graph-dependent) | graph | 537 | 0.8436 | 0.7958 | 0.1569 | 0.7113 (97) | 0.8727 | 0.744 |
| split:20261124 | pass (graph-dependent) | graph | 330 | 0.7788 | 0.7134 | 0.1354 | 0.6667 (66) | 0.8068 | 0.740 |
| split:20261125 | pass | ensemble | 712 | 0.7570 | 0.7241 | 0.1403 | 0.7268 (194) | 0.7683 | 0.740 |
| split:20261126 | pass (graph-dependent) | graph | 648 | 0.7701 | 0.7369 | 0.1527 | 0.6348 (115) | 0.7992 | 0.737 |
| split:20261127 | pass (graph-dependent) | graph | 545 | 0.7651 | 0.7237 | 0.1120 | 0.7108 (83) | 0.7749 | 0.732 |

### CYP2C19

| Run | Verdict | Family | Emitted | Precision | Lower bound | AP-gain lower | ChEMBL-row prec (n) | Screen-row prec | Screen share |
|---|---|---|---|---|---|---|---|---|---|
| all:20261124 | pass (graph-dependent) | graph | 1130 | 0.7912 | 0.7634 | 0.1397 | 0.2941 (68) | 0.8230 | 0.861 |
| all:20261125 | pass (graph-dependent) | graph | 1072 | 0.8172 | 0.7919 | 0.1091 | 0.5909 (110) | 0.8430 | 0.825 |
| all:20261126 | pass (graph-dependent) | graph | 943 | 0.8452 | 0.8187 | 0.1315 | 0.6506 (83) | 0.8640 | 0.817 |
| all:20261127 | fail (graph-dependent) | graph | 1400 | 0.7086 | 0.6634 | 0.1519 | 0.3064 (173) | 0.7653 | 0.850 |
| both:20261123 | pass (graph-dependent) | graph | 1165 | 0.7614 | 0.7289 | 0.1174 | 0.5378 (119) | 0.7868 | 0.808 |
| split:20261124 | pass (graph-dependent) | graph | 1066 | 0.8039 | 0.7722 | 0.1488 | 0.3750 (56) | 0.8277 | 0.861 |
| split:20261125 | pass (graph-dependent) | graph | 1033 | 0.8103 | 0.7834 | 0.1055 | 0.5660 (106) | 0.8382 | 0.825 |
| split:20261126 | pass (graph-dependent) | graph | 929 | 0.8493 | 0.8200 | 0.1300 | 0.6585 (82) | 0.8678 | 0.817 |
| split:20261127 | graph-unstable (graph-dependent) | graph | 1297 | 0.7487 | 0.7157 | 0.1521 | 0.3710 (124) | 0.7886 | 0.850 |

### CYP1A2

| Run | Verdict | Family | Emitted | Precision | Lower bound | AP-gain lower | ChEMBL-row prec (n) | Screen-row prec | Screen share |
|---|---|---|---|---|---|---|---|---|---|
| all:20261124 | pass | ensemble | 1391 | 0.8390 | 0.8054 | 0.0504 | 0.7663 (261) | 0.8558 | 0.753 |
| all:20261125 | pass (graph-dependent) | graph | 1535 | 0.8293 | 0.7988 | 0.0702 | 0.6431 (297) | 0.8740 | 0.761 |
| all:20261126 | pass (graph-dependent) | graph | 1224 | 0.8243 | 0.7943 | 0.0592 | 0.6912 (204) | 0.8510 | 0.769 |
| all:20261127 | pass (graph-dependent) | graph | 1162 | 0.7917 | 0.7565 | 0.0470 | 0.6948 (154) | 0.8065 | 0.811 |
| both:20261123 | pass | ensemble | 1311 | 0.8162 | 0.7805 | 0.0633 | 0.6816 (223) | 0.8438 | 0.783 |
| split:20261124 | pass | ensemble | 1407 | 0.8330 | 0.8040 | 0.0487 | 0.7481 (266) | 0.8528 | 0.753 |
| split:20261125 | pass | ensemble | 1470 | 0.8306 | 0.8004 | 0.0830 | 0.6850 (273) | 0.8638 | 0.761 |
| split:20261126 | pass (graph-dependent) | graph | 1186 | 0.8137 | 0.7784 | 0.0512 | 0.6422 (204) | 0.8493 | 0.769 |
| split:20261127 | pass (graph-dependent) | graph | 1225 | 0.7763 | 0.7418 | 0.0489 | 0.5912 (181) | 0.8084 | 0.811 |

For CYP1A2, ChEMBL calls 0 structures active that the screen calls inactive and 5 the other way, and 12 are active in
both. The pool builder keeps the ChEMBL label on shared structures. Dropping the 5 disagreeing structures and refitting the
committed split is an exploratory check outside the admission rule; it also passes in all four fits. The same exploratory
check was run for CYP2C19 (5 structures) and CYP2C9 (6 structures) and also passes; the files are
`results/p1_expansion_e1_<enzyme>_exploratory_drop_conflicts.json`.

## 3. Surprises

* A pooled model that passes on the pooled fold does not pass on the fold the ChEMBL-only model failed on (section 5).
* For CYP2D6, all-vary passes more splits (5 of 5) than split-only (3 of 5). Extra randomness did not make it worse; I did
  not investigate why.
* In three of four expansion enzymes (CYP2C9, CYP2C19, CYP1A2) the pass is driven by screen rows: on the committed fold the
  ChEMBL rows alone are under 0.75, and in the CYP2C19 case far under.
* Every CYP2C19 verdict was graph-dependent, so its result rests on the depth-3 graph model's behaviour more than the others.
* The downstream additions were small for CYP2C9 and larger for CYP1A2, as the protocol said before any run: reach is limited
  by the number of independent retrieved substrate partners (5 for CYP2C9, 11 for CYP1A2).

## 4. Failures and deviations

* **E2 sub-study cut short, then run late (recorded deviation).** A machine stall of about two hours (about 12:55 to 14:50 UTC
  on 5 December) used the 6-hour budget, so four fits were not run: the first fit for split seed 20261127 at 50 percent, and
  the three repeats of the graph-dependent fit for split seed 20261124 at 50 percent. They were run on 6 December (about
  15:52 to 17:12 UTC) with the same runner under Amendment 1 of the E2 design; nothing else changed and the earlier E2 files
  were not overwritten (the new ones carry `_late`).
* **E2 runner bug.** After the no-new-fits cutoff the batch function reported success instead of "skipped", so the runner
  waited. I stopped it by hand and ran the summary function on the finished fits; fixed afterwards with a test. The results
  are unaffected.
* **E1 stall.** A machine stall of about 1 h 45 min (about 05:00 to 06:45 UTC on 5 December) inflated three E1 fits for CYP2D6.
* **Graph-model nondeterminism.** The depth-3 graph model is not bit-for-bit repeatable, which is why E6's S0 cell is exempt
  from exact reproduction and why every graph-dependent verdict was repeated three times.
* **Reporting errors, corrected.** My first report of the overlap agreement counts for CYP2C9, CYP2C19 and CYP1A2 had the
  label order wrong (the data cards were right). Several DECISIONS entries used truncated instead of rounded digits; they
  were corrected against the result files. A cache-file name clash between two pool builders was fixed. The two E6 CSVs had
  CRLF line endings and were rewritten with LF before their hashes were reported.
* **Process, 6 December.** The late E2 fits ran from about 15:52 to 17:12 UTC (graph repeats in parallel, at most three fits at
  once). CYP2C19 step 3 ran in parallel: its three leakage-safe cells finished between about 16:08 and 16:51 UTC, and the
  downstream stages (A9, A7, A10, reach) ended after about 17:27 UTC. The chain was
  run without pauses; nothing failed and nothing was skipped.
* **Step 3 graph cells are single draws.** The graph-dependent leakage-safe cells (CYP2C9 butina, CYP1A2 butina) were not
  repeated three times in step 3.

## 5. The CYP2D6 volume-curve answer (E2)

Question 1: does training-set size explain the failure of the ChEMBL-only model (clustered lower bound 0.582 against the
required 0.65)? Question 2: does the pooled model's split-dependence shrink with more data? Test folds were fixed: T_C, the
790-structure ChEMBL-only committed test fold (primary), and T_P, the pooled committed-split test fold (secondary).

**Fold chembl_test** (seed-mean lower bound; min to max over three subsamples; fits passing the gate)

| Arm | Size label | Training size | Lower bound | Min to max | Passing |
|---|---|---|---|---|---|
| chembl | f0.0625 | 602 | 0.409 | 0.319 to 0.515 | 0/3 |
| chembl | f0.125 | 1202 | 0.588 | 0.533 to 0.639 | 0/3 |
| chembl | f0.1875 | 1803 | 0.528 | 0.424 to 0.584 | 0/3 |
| chembl | full | 2140 | 0.628 | 0.628 to 0.628 | 0/1 |
| pooled | f0.0625 | 601 | 0.227 | 0.000 to 0.491 | 0/3 |
| pooled | f0.125 | 1202 | 0.452 | 0.302 to 0.616 | 0/3 |
| pooled | f0.1875 | 1803 | 0.560 | 0.493 to 0.675 | 1/3 |
| pooled | f0.25 | 2405 | 0.539 | 0.422 to 0.634 | 0/3 |
| pooled | f0.5 | 4809 | 0.625 | 0.570 to 0.729 | 1/3 |
| pooled | full | 9619 | 0.573 | 0.573 to 0.573 | 0/1 |
| screen | f0.0625 | 603 | 0.583 | 0.250 to 1.000 | 0/3 |
| screen | f0.125 | 1203 | 0.164 | 0.000 to 0.292 | 0/3 |
| screen | f0.1875 | 1804 | 0.307 | 0.200 to 0.414 | 0/3 |
| screen | f0.25 | 2405 | 0.143 | 0.000 to 0.250 | 0/3 |
| screen | f0.5 | 4809 | 0.272 | 0.000 to 0.536 | 0/3 |
| screen | full | 7479 | 0.384 | 0.384 to 0.384 | 0/1 |

**Fold pooled_test** (seed-mean lower bound; min to max over three subsamples; fits passing the gate)

| Arm | Size label | Training size | Lower bound | Min to max | Passing |
|---|---|---|---|---|---|
| chembl | f0.0625 | 602 | 0.409 | 0.245 to 0.675 | 1/3 |
| chembl | f0.125 | 1202 | 0.646 | 0.604 to 0.670 | 2/3 |
| chembl | f0.1875 | 1803 | 0.565 | 0.351 to 0.710 | 1/3 |
| chembl | full | 2140 | 0.659 | 0.659 to 0.659 | 1/1 |
| pooled | f0.0625 | 601 | 0.672 | 0.637 to 0.738 | 1/3 |
| pooled | f0.125 | 1202 | 0.675 | 0.652 to 0.704 | 3/3 |
| pooled | f0.1875 | 1803 | 0.673 | 0.653 to 0.713 | 2/3 |
| pooled | f0.25 | 2405 | 0.705 | 0.689 to 0.721 | 3/3 |
| pooled | f0.5 | 4809 | 0.703 | 0.693 to 0.723 | 3/3 |
| pooled | full | 9619 | 0.697 | 0.697 to 0.697 | 1/1 |
| screen | f0.0625 | 603 | 0.625 | 0.598 to 0.643 | 0/3 |
| screen | f0.125 | 1203 | 0.640 | 0.577 to 0.696 | 1/3 |
| screen | f0.1875 | 1804 | 0.656 | 0.624 to 0.690 | 0/3 |
| screen | f0.25 | 2405 | 0.629 | 0.610 to 0.662 | 1/3 |
| screen | f0.5 | 4809 | 0.693 | 0.654 to 0.726 | 2/3 |
| screen | full | 7479 | 0.688 | 0.688 to 0.688 | 0/1 |

Q1 (primary fold): not explained by volume; conditions {"rise_at_least_0.05": true, "no_step_drop_over_0.02": false, "largest_size_lb_at_least_0.60": true, "matched_screen_only_margin_below_0.05": true}.
Q1 (secondary fold): not explained by volume; conditions {"rise_at_least_0.05": true, "no_step_drop_over_0.02": false, "largest_size_lb_at_least_0.60": true, "matched_screen_only_margin_below_0.05": true}.
Q2 (original run, 5 December, before the late fits): pending; split-only passes {"25pct": 5, "50pct": 2, "100pct_from_E1": 3}; pending fits 2.

**Answer to question 1: not explained by volume.** The ChEMBL-only lower bound on T_C rises from about 0.41 at about 600
structures to 0.63 at its full 2,140, which meets the rise condition and the "at least 0.60" condition, and the screen-only
arm is far lower on that fold. The label is "not explained by volume" because one condition failed: the curve is not
monotone (0.588 at about 1,200, then 0.528 at about 1,800). No ChEMBL-only point passes the gate on T_C (0 of 10 fits), and
the full pooled model, with all 9,619 training structures, does not pass there either (0.573), while it passes on T_P
(0.697). The ChEMBL pool cannot grow past 2,140, so the data cannot test larger ChEMBL-only sizes. Seed ranges at the small
sizes are wide (the table gives min to max).

Late fits (split-dependence sub-study, 50 percent, pooled test fold):

| Split seed | Repeat | Family | Emitted | Precision | Lower bound | Gate | Graph-dependent |
|---|---|---|---|---|---|---|---|
| 20261124 | 0 | graph | 192 | 0.7604 | 0.6899 | True | True |
| 20261124 | 1 | graph | 217 | 0.7419 | 0.6779 | False | True |
| 20261124 | 2 | graph | 238 | 0.7059 | 0.5989 | False | True |
| 20261124 | 3 | graph | 217 | 0.7419 | 0.6779 | False | True |
| 20261127 | 0 | graph | 314 | 0.7229 | 0.6592 | False | True |
| 20261127 | 1 | graph | 314 | 0.7229 | 0.6592 | False | True |
| 20261127 | 2 | graph | 314 | 0.7229 | 0.6592 | False | True |
| 20261127 | 3 | graph | 330 | 0.7485 | 0.6971 | False | True |

Q2 after the late fits: not shown to shrink with volume; split-only passes {"25pct": 5, "50pct": 2, "100pct_from_E1": 3}; pending fits 0.

**Answer to question 2: not shown to shrink with volume.** After the late fits, split-only passes are 5 of 5 at 25 percent of
training, 2 of 5 at 50 percent, and 3 of 5 at 100 percent (E1). The rule needs `p100 >= p50 >= p25`, which cannot hold with 3
against 5 whatever the verdicts were, so the rule's own residual label applies; no replacement label was invented. Question 1
is unchanged by the late fits. CYP2D6 stays not admitted (split-dependent).

## 6. Source-composition caveats

* The screen rows are 74 to 81 percent of the committed test fold in the four enzymes (73 to 86 percent across all splits;
  the screen-share column in the run tables). A pooled gate is largely a gate on screen labels.
* On the committed fold the ChEMBL rows alone do not reach precision 0.75 for CYP2C9, CYP2C19 and CYP1A2. The pooled models
  are therefore labelled "pass driven by screen rows"; CYP2D6 is the exception on its committed fold (0.816), but not in every split
  (four other splits have ChEMBL-row precision of 0.67 to 0.72).
* The Veith label is a qHTS inhibition call, not the 10 µM IC50 threshold used for ChEMBL. Its meaning against the ChEMBL
  definition cannot be checked from the files; it is likely noisier and biased toward the active class.
* Shared structures disagree in 3 to 6 cases per enzyme; the pool keeps the ChEMBL label. For the three enzymes where the
  exploratory drop-conflicts refit was run (CYP1A2, CYP2C19, CYP2C9) it gives the same verdict as the committed split. It was
  not run for CYP2D6.
* The test-fold leakage rule was applied everywhere. The highest test-to-training Tanimoto over all E1 runs of the four
  enzymes is 0.8491, below the 0.85 bound (the `max_tanimoto_test_to_train` column of each runs file).

## 7. Reach, A9 and A10 (step 3, CYP2C9, CYP1A2 and CYP2C19)

Definitions. The leakage-safe P1 for each grouping (butina, fpident) is fitted on the pooled table without the grouping's
held-out drugs (same skeleton or Tanimoto of 0.85 or above); S0 is fitted on the whole table. **A9** counts the extra rule
firings that accepted predicted premises add over A8 (rules on retrieved premises) on labelled DDInter pairs; precision is
against DDInter labels, with 95% drug-clustered bootstrap intervals. **A7** adds three predicted-claim columns to the
pairwise model; **A10** puts the rule route and the model route side by side. **Reach** counts undocumented pairs of drugs a
rule on this enzyme can act on, before and after the predicted premises of the whole-table model. Those pairs are
unvalidated hypotheses: no interaction is claimed, and nothing was written to the store.

### CYP2C9

**CYP2C9 leakage re-check** (bound 0.85): maximum held-out-to-export Tanimoto over cells 0.8485

| Cell | Family | Gate | Emitted | Precision | Lower bound | Held-out drugs | Export before | Dropped (skeleton / similarity only) | Max held-out Tanimoto |
|---|---|---|---|---|---|---|---|---|---|
| S0 | graph (graph-dependent) | pass | 537 | 0.8436 | 0.7958 | 0 | 16177 | 0 / 0 | 0.0 |
| butina | graph (graph-dependent) | pass | 566 | 0.8074 | 0.7539 | 456 | 16177 | 119 / 17 | 0.8485 |
| fpident | rbf_svm | pass | 649 | 0.7827 | 0.7366 | 453 | 16177 | 138 / 22 | 0.8182 |

**CYP2C9 A9** (extra firings over A8, in-domain pairs; interval = 95% drug-clustered bootstrap)

| Grouping | Setting | Stratum | Gate | P1-eligible pairs | A8 fired | Extra firings | Extra positive | Extra precision (interval) | Eligible prevalence | Lift (interval) |
|---|---|---|---|---|---|---|---|---|---|---|
| butina | S0 | full | True | 398 | 699 | 8 | 5 | 0.625 (0.000 to 1.000) | 0.324 | 1.93 (0.00 to 4.89) |
| butina | S0 | controlled | True | 0 | 83 | 0 | 0 | none | n/a | none |
| butina | S1 | full | True | 1345 | 635 | 22 | 7 | 0.318 (0.000 to 1.000) | 0.302 | 1.05 (0.00 to 2.82) |
| butina | S1 | controlled | True | 792 | 84 | 13 | 1 | 0.077 (0.000 to 0.250) | 0.207 | 0.37 (0.00 to 1.18) |
| butina | S2 | full | True | 135 | 10 | 2 | 1 | 0.500 (0.000 to 1.000) | 0.296 | 1.69 (0.00 to 3.88) |
| butina | S2 | controlled | True | 108 | 0 | 1 | 1 | 1.000 (1.000 to 1.000) | 0.222 | 4.50 (3.34 to 6.61) |
| fpident | S0 | full | True | 250 | 651 | 4 | 1 | 0.250 (0.000 to 1.000) | 0.392 | 0.64 (0.00 to 3.08) |
| fpident | S0 | controlled | True | 0 | 104 | 0 | 0 | none | n/a | none |
| fpident | S1 | full | True | 1175 | 1300 | 26 | 7 | 0.269 (0.000 to 1.000) | 0.329 | 0.82 (0.00 to 2.56) |
| fpident | S1 | controlled | True | 0 | 141 | 0 | 0 | none | n/a | none |
| fpident | S2 | full | True | 136 | 73 | 2 | 0 | 0.000 (0.000 to 0.000) | 0.287 | 0.00 (0.00 to 0.00) |
| fpident | S2 | controlled | True | 0 | 7 | 0 | 0 | none | n/a | none |

**CYP2C9 A10** (controlled stratum, label_major; mean over seeds 0 to 2)

| Grouping | Setting | Partition | Pairs flagged (mean) | Precision (mean) | Precision lower (mean) | Prevalence |
|---|---|---|---|---|---|---|
| butina | S0 | both_routes | 49.333 | 0.872 | 0.657 | 0.083 |
| butina | S0 | model_route_only | 1047.000 | 0.417 | 0.339 | 0.083 |
| butina | S0 | rule_route_only | 33.667 | 0.416 | 0.142 | 0.083 |
| butina | S1 | both_routes | 65.000 | 0.836 | 0.602 | 0.063 |
| butina | S1 | model_route_only | 1264.667 | 0.339 | 0.226 | 0.063 |
| butina | S1 | rule_route_only | 32.000 | 0.426 | 0.082 | 0.063 |
| butina | S2 | both_routes | 0.000 | none | none | none |
| butina | S2 | model_route_only | 141.000 | 0.090 | 0.002 | 0.048 |
| butina | S2 | rule_route_only | 1.000 | 1.000 | 1.000 | 0.048 |
| fpident | S0 | both_routes | 75.333 | 0.788 | 0.561 | 0.080 |
| fpident | S0 | model_route_only | 1430.333 | 0.426 | 0.361 | 0.080 |
| fpident | S0 | rule_route_only | 28.667 | 0.337 | 0.048 | 0.080 |
| fpident | S1 | both_routes | 106.667 | 0.888 | 0.769 | 0.081 |
| fpident | S1 | model_route_only | 1600.333 | 0.460 | 0.350 | 0.081 |
| fpident | S1 | rule_route_only | 34.333 | 0.475 | 0.132 | 0.081 |
| fpident | S2 | both_routes | 5.667 | 1.000 | 1.000 | 0.085 |
| fpident | S2 | model_route_only | 107.667 | 0.398 | 0.170 | 0.085 |
| fpident | S2 | rule_route_only | 1.333 | 1.000 | 1.000 | 0.085 |

**CYP2C9 A7 minus A6** (controlled, in-domain, label_major; paired difference, mean over seeds 0 to 2; intervals excluding zero counted over seeds)

| Grouping | Setting | Metric | Mean difference | Seeds with interval excluding zero (of 3) |
|---|---|---|---|---|
| butina | S0 | auprc | +0.0010 | 0 |
| butina | S0 | auroc | +0.0015 | 0 |
| butina | S1 | auprc | -0.0031 | 2 |
| butina | S1 | auroc | -0.0083 | 2 |
| butina | S2 | auprc | +0.0022 | 0 |
| butina | S2 | auroc | -0.0019 | 0 |
| fpident | S0 | auprc | +0.0021 | 0 |
| fpident | S0 | auroc | +0.0013 | 0 |
| fpident | S1 | auprc | +0.0072 | 1 |
| fpident | S1 | auroc | +0.0094 | 1 |
| fpident | S2 | auprc | +0.0043 | 0 |
| fpident | S2 | auroc | +0.0160 | 0 |

**CYP2C9 reach** (UNVALIDATED HYPOTHESES: the rules act on predicted premises; no interaction is claimed)

| Quantity | Value |
|---|---|
| Characterised drugs | 304 |
| Partners with an independent retrieved substrate premise | 5 |
| Accepted predicted inhibitor claims (whole-table model) | 25 |
| Undocumented pairs a rule on this enzyme acts on, before | 93 |
| Candidate undocumented pairs with a predicted premise | 76 |
| New pairs a rule acts on, after | 76 |
| of which the predicted drug was not previously characterised | 70 |
| New pairs by rule | {"R-007": 76} |
| Assessment status counts | {"below_threshold": 758, "near_training_duplicate": 27, "seen_in_curated_export": 393, "accepted": 25, "outside_domain": 317, "no_structure": 764} |

### CYP1A2

**CYP1A2 leakage re-check** (bound 0.85): maximum held-out-to-export Tanimoto over cells 0.8305

| Cell | Family | Gate | Emitted | Precision | Lower bound | Held-out drugs | Export before | Dropped (skeleton / similarity only) | Max held-out Tanimoto |
|---|---|---|---|---|---|---|---|---|---|
| S0 | ensemble | pass | 1311 | 0.8162 | 0.7805 | 0 | 16015 | 0 / 0 | 0.0 |
| butina | graph (graph-dependent) | pass | 1282 | 0.7956 | 0.7559 | 456 | 16015 | 111 / 12 | 0.8305 |
| fpident | ensemble | pass | 1097 | 0.8104 | 0.7789 | 453 | 16015 | 144 / 16 | 0.8182 |

**CYP1A2 A9** (extra firings over A8, in-domain pairs; interval = 95% drug-clustered bootstrap)

| Grouping | Setting | Stratum | Gate | P1-eligible pairs | A8 fired | Extra firings | Extra positive | Extra precision (interval) | Eligible prevalence | Lift (interval) |
|---|---|---|---|---|---|---|---|---|---|---|
| butina | S0 | full | True | 973 | 699 | 62 | 24 | 0.387 (0.088 to 0.706) | 0.226 | 1.71 (0.62 to 2.80) |
| butina | S0 | controlled | True | 567 | 83 | 29 | 1 | 0.034 (0.000 to 0.176) | 0.067 | 0.51 (0.00 to 1.99) |
| butina | S1 | full | True | 2969 | 635 | 253 | 64 | 0.253 (0.090 to 0.442) | 0.171 | 1.48 (0.88 to 2.11) |
| butina | S1 | controlled | True | 2170 | 84 | 160 | 19 | 0.119 (0.014 to 0.264) | 0.089 | 1.34 (0.38 to 2.76) |
| butina | S2 | full | True | 288 | 10 | 34 | 10 | 0.294 (0.090 to 0.500) | 0.125 | 2.35 (0.83 to 5.82) |
| butina | S2 | controlled | True | 228 | 0 | 26 | 5 | 0.192 (0.000 to 0.424) | 0.079 | 2.44 (0.00 to 7.49) |
| fpident | S0 | full | True | 727 | 651 | 48 | 19 | 0.396 (0.000 to 0.800) | 0.239 | 1.65 (0.00 to 2.78) |
| fpident | S0 | controlled | True | 361 | 104 | 19 | 0 | 0.000 (0.000 to 0.000) | 0.069 | 0.00 (0.00 to 0.00) |
| fpident | S1 | full | True | 4619 | 1300 | 319 | 102 | 0.320 (0.183 to 0.485) | 0.227 | 1.41 (1.01 to 1.84) |
| fpident | S1 | controlled | True | 2787 | 141 | 168 | 24 | 0.143 (0.047 to 0.232) | 0.104 | 1.38 (0.56 to 2.20) |
| fpident | S2 | full | True | 594 | 73 | 72 | 23 | 0.319 (0.068 to 0.619) | 0.251 | 1.27 (0.46 to 2.00) |
| fpident | S2 | controlled | True | 364 | 7 | 38 | 5 | 0.132 (0.000 to 0.374) | 0.146 | 0.90 (0.00 to 2.13) |

**CYP1A2 A10** (controlled stratum, label_major; mean over seeds 0 to 2)

| Grouping | Setting | Partition | Pairs flagged (mean) | Precision (mean) | Precision lower (mean) | Prevalence |
|---|---|---|---|---|---|---|
| butina | S0 | both_routes | 54.333 | 0.798 | 0.537 | 0.083 |
| butina | S0 | model_route_only | 995.333 | 0.429 | 0.347 | 0.083 |
| butina | S0 | rule_route_only | 57.667 | 0.254 | 0.075 | 0.083 |
| butina | S1 | both_routes | 83.000 | 0.707 | 0.411 | 0.063 |
| butina | S1 | model_route_only | 1382.667 | 0.331 | 0.225 | 0.063 |
| butina | S1 | rule_route_only | 161.000 | 0.169 | 0.065 | 0.063 |
| butina | S2 | both_routes | 7.667 | 0.312 | 0.000 | 0.048 |
| butina | S2 | model_route_only | 162.667 | 0.082 | 0.007 | 0.048 |
| butina | S2 | rule_route_only | 18.333 | 0.147 | 0.000 | 0.048 |
| fpident | S0 | both_routes | 74.333 | 0.812 | 0.595 | 0.080 |
| fpident | S0 | model_route_only | 1412.667 | 0.426 | 0.359 | 0.080 |
| fpident | S0 | rule_route_only | 48.667 | 0.178 | 0.020 | 0.080 |
| fpident | S1 | both_routes | 106.667 | 0.838 | 0.666 | 0.081 |
| fpident | S1 | model_route_only | 1333.000 | 0.499 | 0.386 | 0.081 |
| fpident | S1 | rule_route_only | 202.333 | 0.226 | 0.121 | 0.081 |
| fpident | S2 | both_routes | 6.333 | 0.952 | 0.667 | 0.085 |
| fpident | S2 | model_route_only | 83.667 | 0.434 | 0.183 | 0.085 |
| fpident | S2 | rule_route_only | 38.667 | 0.155 | 0.000 | 0.085 |

**CYP1A2 A7 minus A6** (controlled, in-domain, label_major; paired difference, mean over seeds 0 to 2; intervals excluding zero counted over seeds)

| Grouping | Setting | Metric | Mean difference | Seeds with interval excluding zero (of 3) |
|---|---|---|---|---|
| butina | S0 | auprc | -0.0011 | 0 |
| butina | S0 | auroc | +0.0016 | 0 |
| butina | S1 | auprc | -0.0005 | 2 |
| butina | S1 | auroc | +0.0005 | 2 |
| butina | S2 | auprc | +0.0063 | 0 |
| butina | S2 | auroc | +0.0101 | 0 |
| fpident | S0 | auprc | -0.0003 | 0 |
| fpident | S0 | auroc | +0.0001 | 0 |
| fpident | S1 | auprc | +0.0111 | 3 |
| fpident | S1 | auroc | +0.0095 | 3 |
| fpident | S2 | auprc | +0.0128 | 0 |
| fpident | S2 | auroc | +0.0160 | 0 |

**CYP1A2 reach** (UNVALIDATED HYPOTHESES: the rules act on predicted premises; no interaction is claimed)

| Quantity | Value |
|---|---|
| Characterised drugs | 304 |
| Partners with an independent retrieved substrate premise | 11 |
| Accepted predicted inhibitor claims (whole-table model) | 97 |
| Undocumented pairs a rule on this enzyme acts on, before | 134 |
| Candidate undocumented pairs with a predicted premise | 715 |
| New pairs a rule acts on, after | 714 |
| of which the predicted drug was not previously characterised | 588 |
| New pairs by rule | {"R-007": 714} |
| Assessment status counts | {"accepted": 97, "near_training_duplicate": 20, "below_threshold": 683, "seen_in_curated_export": 362, "outside_domain": 356, "no_structure": 764} |

### CYP2C19

CYP2C19 is admitted with the label "pass driven by screen rows"; its ChEMBL-only precision on the committed fold is 0.538 on
119 emitted, the weakest of the three, and every one of its cells selects the graph model (graph-dependent, single draw).

**CYP2C19 leakage re-check** (bound 0.85): maximum held-out-to-export Tanimoto over cells 0.8163

| Cell | Family | Gate | Emitted | Precision | Lower bound | Held-out drugs | Export before | Dropped (skeleton / similarity only) | Max held-out Tanimoto |
|---|---|---|---|---|---|---|---|---|---|
| S0 | graph (graph-dependent) | pass | 1165 | 0.7614 | 0.7289 | 0 | 15331 | 0 / 0 | 0.0 |
| butina | graph (graph-dependent) | pass | 1376 | 0.7696 | 0.7384 | 456 | 15331 | 122 / 15 | 0.8125 |
| fpident | graph (graph-dependent) | pass | 1159 | 0.8128 | 0.7883 | 453 | 15331 | 150 / 18 | 0.8163 |

**CYP2C19 A9** (extra firings over A8, in-domain pairs; interval = 95% drug-clustered bootstrap)

| Grouping | Setting | Stratum | Gate | P1-eligible pairs | A8 fired | Extra firings | Extra positive | Extra precision (interval) | Eligible prevalence | Lift (interval) |
|---|---|---|---|---|---|---|---|---|---|---|
| butina | S0 | full | True | 492 | 699 | 33 | 10 | 0.303 (0.000 to 0.625) | 0.246 | 1.23 (0.00 to 3.20) |
| butina | S0 | controlled | True | 118 | 83 | 9 | 2 | 0.222 (0.000 to 0.500) | 0.144 | 1.54 (0.00 to 3.81) |
| butina | S1 | full | True | 482 | 635 | 50 | 11 | 0.220 (0.000 to 0.471) | 0.210 | 1.05 (0.00 to 2.00) |
| butina | S1 | controlled | True | 114 | 84 | 12 | 2 | 0.167 (0.000 to 0.397) | 0.061 | 2.71 (0.00 to 7.27) |
| butina | S2 | full | True | 0 | 10 | 0 | 0 | none | n/a | none |
| butina | S2 | controlled | True | 0 | 0 | 0 | 0 | none | n/a | none |
| fpident | S0 | full | True | 583 | 651 | 38 | 13 | 0.342 (0.076 to 0.625) | 0.189 | 1.81 (0.52 to 3.36) |
| fpident | S0 | controlled | True | 113 | 104 | 6 | 2 | 0.333 (0.000 to 0.750) | 0.106 | 3.14 (0.00 to 8.13) |
| fpident | S1 | full | True | 591 | 1300 | 30 | 15 | 0.500 (0.105 to 0.889) | 0.259 | 1.93 (0.47 to 3.81) |
| fpident | S1 | controlled | True | 125 | 141 | 7 | 4 | 0.571 (0.138 to 1.000) | 0.264 | 2.16 (0.51 to 3.79) |
| fpident | S2 | full | True | 0 | 73 | 0 | 0 | none | n/a | none |
| fpident | S2 | controlled | True | 0 | 7 | 0 | 0 | none | n/a | none |

**CYP2C19 A10** (controlled stratum, label_major; mean over seeds 0 to 2)

| Grouping | Setting | Partition | Pairs flagged (mean) | Precision (mean) | Precision lower (mean) | Prevalence |
|---|---|---|---|---|---|---|
| butina | S0 | both_routes | 52.667 | 0.837 | 0.594 | 0.083 |
| butina | S0 | model_route_only | 1049.000 | 0.411 | 0.335 | 0.083 |
| butina | S0 | rule_route_only | 39.333 | 0.381 | 0.133 | 0.083 |
| butina | S1 | both_routes | 64.667 | 0.826 | 0.603 | 0.063 |
| butina | S1 | model_route_only | 1299.667 | 0.341 | 0.230 | 0.063 |
| butina | S1 | rule_route_only | 31.333 | 0.500 | 0.116 | 0.063 |
| butina | S2 | both_routes | 0.000 | none | none | none |
| butina | S2 | model_route_only | 137.667 | 0.111 | 0.008 | 0.048 |
| butina | S2 | rule_route_only | 0.000 | none | none | none |
| fpident | S0 | both_routes | 78.000 | 0.799 | 0.584 | 0.080 |
| fpident | S0 | model_route_only | 1268.000 | 0.434 | 0.364 | 0.080 |
| fpident | S0 | rule_route_only | 32.000 | 0.271 | 0.036 | 0.080 |
| fpident | S1 | both_routes | 105.667 | 0.883 | 0.754 | 0.081 |
| fpident | S1 | model_route_only | 1353.000 | 0.483 | 0.369 | 0.081 |
| fpident | S1 | rule_route_only | 42.333 | 0.512 | 0.219 | 0.081 |
| fpident | S2 | both_routes | 5.333 | 1.000 | 1.000 | 0.085 |
| fpident | S2 | model_route_only | 88.000 | 0.467 | 0.208 | 0.085 |
| fpident | S2 | rule_route_only | 1.667 | 1.000 | 1.000 | 0.085 |

**CYP2C19 A7 minus A6** (controlled, in-domain, label_major; paired difference, mean over seeds 0 to 2; intervals excluding zero counted over seeds)

| Grouping | Setting | Metric | Mean difference | Seeds with interval excluding zero (of 3) |
|---|---|---|---|---|
| butina | S0 | auprc | -0.0012 | 0 |
| butina | S0 | auroc | -0.0012 | 0 |
| butina | S1 | auprc | +0.0045 | 1 |
| butina | S1 | auroc | +0.0023 | 1 |
| butina | S2 | auprc | +0.0031 | 0 |
| butina | S2 | auroc | +0.0091 | 0 |
| fpident | S0 | auprc | +0.0025 | 0 |
| fpident | S0 | auroc | +0.0005 | 0 |
| fpident | S1 | auprc | +0.0095 | 1 |
| fpident | S1 | auroc | +0.0088 | 1 |
| fpident | S2 | auprc | +0.0049 | 0 |
| fpident | S2 | auroc | +0.0064 | 0 |

**CYP2C19 reach** (UNVALIDATED HYPOTHESES: the rules act on predicted premises; no interaction is claimed)

| Quantity | Value |
|---|---|
| Characterised drugs | 304 |
| Partners with an independent retrieved substrate premise | 6 |
| Accepted predicted inhibitor claims (whole-table model) | 99 |
| Undocumented pairs a rule on this enzyme acts on, before | 55 |
| Candidate undocumented pairs with a predicted premise | 289 |
| New pairs a rule acts on, after | 289 |
| of which the predicted drug was not previously characterised | 230 |
| New pairs by rule | {"R-007": 289} |
| Assessment status counts | {"below_threshold": 659, "accepted": 99, "outside_domain": 345, "seen_in_curated_export": 396, "near_training_duplicate": 22, "no_structure": 764} |

### What these show

* The leakage re-check holds: every cell is below the 0.85 bound (highest 0.8485 for CYP2C9, 0.8305 for CYP1A2, 0.8163 for CYP2C19), the in-code
  assertions held, and all 12 A7 audits per enzyme passed. All nine cell gates pass, and the S0 cells reproduce the E1
  committed-split fits.
* **CYP2C19:** extra firings are few (6 to 84 in the 16 A9 rows that have any), and in every one of those rows the lift
  interval includes 1. Reach is 289 new pairs, all by R-007, 230 of them with a predicted drug that is
  not metabolically characterised; only 6 partners have an independent retrieved substrate premise.
* **CYP2C9:** the extra firings are few (0 to 26 per cell) and their precision is close to or below the eligible pairs'
  prevalence in the larger cells; no cell with at least 4 extra firings has a lift interval that excludes 1. Reach is 76 new
  pairs, all by rule R-007, which is small because only 5 partners have an independent retrieved substrate premise.
* **CYP1A2:** more extra firings (19 to 319 per cell). Point estimates of lift are above 1 in the full stratum, one interval
  (fpident S1, full stratum) lies above 1, and the controlled-stratum extras have precision 0.000 to 0.192. Reach is 714 new
  pairs, all by R-007.
* A8's own precision is far higher than the A9 extras' (full stratum 0.82 to 0.90). The predicted premises add reach, and the
  precision of what they add is mostly not distinguishable from the base rate in these data.
* A7 minus A6 differences are small (within 0.02 in AUROC and AUPRC in every cell) and the intervals exclude zero in few
  seeds, in both directions. The tables above give each cell.
* There is no committed ChEMBL-only model for these enzymes, so there is no before-and-after comparison of P1 versions as
  there is for CYP3A4. "Before" here is A8, rules on retrieved premises alone.
* These pooled models carry the "pass driven by screen rows" label into every number in this section.

## 8. What was not done

* Wiring into the engine on the branch of this report, the rule base, the store or a release file. The flag-gated wiring
  exists only on `research/p1-expansion-wired` and is default off; reach pairs are not in any store. CYP2D6 is not wired.
* Three repeats of the graph-dependent leakage-safe cells in step 3.
* Any check of the reach pairs against the literature or a clinician; they are unvalidated.
* Any check of the Veith label against a 10 µM threshold (the potency is not in the file).
* Any ChEMBL release other than the recorded one, and any enzyme other than the five named.
* Any edit to the paper, any push, and any commit of data files, ChEMBL exports, Veith files or joblib caches.

## 7b. Model artefacts and wiring (late jobs)

**Model artefacts.** The final pooled model of each isoform is the S0 fit of step 3 (whole table, committed settings, seed
20261123), saved under `models/p1-expansion-<enzyme>-v1/` and kept out of git. CYP2D6 needed one fresh fit. Each matches the
E1 committed-split fit in emitted count and family. The manifest `results/p1_expansion_model_artefacts.json` is committed.

| Enzyme | Directory | model.joblib SHA-256 | Selected family | Matches E1 committed fit | Label |
|---|---|---|---|---|---|
| CYP2D6 | `models/p1-expansion-cyp2d6-v1` | `91e4954b5220d84d5568266edfb5789a2df5cf96e95efaead570a52810d277e0` | ensemble | True | split-dependent: not admitted; stored for reference only |
| CYP2C9 | `models/p1-expansion-cyp2c9-v1` | `8327f471fffd007a87094b99846c89a7017ada466dbb5c57233e6e16d553efd6` | graph | True | passes the gate with screen help |
| CYP2C19 | `models/p1-expansion-cyp2c19-v1` | `d806e8a2c7d7d509d12eb426ebbaa63ef30e195f20ffbaa3ea25676a95af37b2` | graph | True | passes the gate with screen help |
| CYP1A2 | `models/p1-expansion-cyp1a2-v1` | `6c2c726d1e4fb0049c4d61a013e9d028d80b1e1721d1998509c3fbc38a06ee24` | ensemble | True | passes the gate with screen help |

**Wiring (branch `research/p1-expansion-wired`, commit `a34d44b`).** With `DDI_P1_EXPANSION=1` the three admitted
isoforms add predicted `cyp_inhibitor` premises under the committed CYP3A4 rules (partner must have an independent retrieved
FDA substrate premise, pair undocumented). Each assessment and claim carries the label "passes the gate with screen help";
X1 still assigns the tier (3 at most for these). Flag unset: identical behaviour. CYP2D6 is not wired.

Reach, undocumented pairs on which the committed rules return a risk finding (universe of this script; NOT the frozen 826 / 1,563 universe, whose code is not in the repository):

| Mode | Pairs acted on | Added by predicted premises | Of those, predicted drug not metabolically characterised |
|---|---|---|---|
| off | 2,474 | 0 | 0 |
| cyp3a4 | 3,211 | 737 | 730 |
| expansion | 3,550 | 1,076 | 888 |
| on | 4,287 | 1,813 | 1,618 |

Added pairs by predictor: cyp3a4 737; CYP1A2 714; CYP2C9 76; CYP2C19 289. The CYP3A4 increment of 737 equals the frozen 1,563 minus 826. Modes: off = retrieved only; cyp3a4 = plus the committed CYP3A4 P1; expansion = plus CYP1A2, CYP2C9, CYP2C19; on = all four.

Stockley's 813-pair run, flag off versus on (clustered bootstrap, 1,000 resamples, seed 0):

| Set | Outcome | Off: k (proportion, interval) | On: k (proportion, interval) |
|---|---|---|---|
| without_lithium_alias (784) | A_documented_only | 508 (0.6480, 0.5767 to 0.7238) | 508 (0.6480, 0.5767 to 0.7238) |
| without_lithium_alias (784) | D_documented_and_rules | 86 (0.1097, 0.0475 to 0.1773) | 86 (0.1097, 0.0475 to 0.1773) |
| without_lithium_alias (784) | B_rules_no_record | 9 (0.0115, 0.0016 to 0.0250) | 13 (0.0166, 0.0035 to 0.0354) |
| without_lithium_alias (784) | C_no_evidence | 181 (0.2309, 0.1654 to 0.3057) | 177 (0.2258, 0.1596 to 0.2950) |
| with_lithium_alias (813) | A_documented_only | 535 (0.6581, 0.5787 to 0.7398) | 535 (0.6581, 0.5787 to 0.7398) |
| with_lithium_alias (813) | D_documented_and_rules | 86 (0.1058, 0.0478 to 0.1729) | 86 (0.1058, 0.0478 to 0.1729) |
| with_lithium_alias (813) | B_rules_no_record | 9 (0.0111, 0.0017 to 0.0252) | 13 (0.0160, 0.0034 to 0.0346) |
| with_lithium_alias (813) | C_no_evidence | 183 (0.2251, 0.1585 to 0.3010) | 179 (0.2202, 0.1564 to 0.2922) |

Pairs whose outcome changed (all C to B, rule R-007, tier 3, premises FDA plus model): Theophylline with Tadalafil (CYP1A2); Theophylline with Tegaserod (CYP1A2); Theophylline with Pyrantel (CYP1A2); Diazepam with Papaverine (CYP2C19). Nothing else changed.

## 9. Proposed paper additions (not applied; the paper was not edited)

| Enzyme | ChEMBL labelled structures | Pooled structures | Committed-split clustered lower bound | Passes on 5 split-only splits | ChEMBL-row precision on the committed fold | Wording |
|---|---|---|---|---|---|---|
| CYP2D6 | 4,233 | 17,335 | 0.709 | 3 | 0.816 (87 emitted) | split-dependent (not admitted); holds on ChEMBL rows |
| CYP2C9 | 4,108 | 16,177 | 0.796 | 5 | 0.711 (97 emitted) | admitted; pass driven by screen rows |
| CYP2C19 | 2,684 | 15,331 | 0.729 | 4 | 0.538 (119 emitted) | admitted; pass driven by screen rows |
| CYP1A2 | 3,459 | 16,015 | 0.780 | 5 | 0.682 (223 emitted) | admitted; pass driven by screen rows |

Sentences for the evaluation section, worded to match the evidence:

1. Pooling the public Veith CYP inhibition screen with ChEMBL labels, the property-model gate was met on the committed
   split for CYP2D6, CYP2C9, CYP2C19 and CYP1A2; under the pre-stated rule CYP2C9, CYP2C19 and CYP1A2 were admitted and
   CYP2D6 was split-dependent (3 of 5 split-only splits).
2. In the three admitted enzymes the ChEMBL rows alone gave precision below 0.75 on the committed test fold (0.54 to 0.71),
   so these passes are driven by screen rows, whose labels are not verifiable as a 10 µM threshold.
3. For CYP2D6, increasing the ChEMBL-only training size raised the lower bound from about 0.41 to 0.63 on its own test fold
   but never met the gate, and the full pooled model did not meet it on that fold (0.573); training-set size alone is not
   shown to explain the failure.
4. Downstream, accepted predicted premises let the rules act on 76 additional undocumented pairs for CYP2C9, 714 for
   CYP1A2 and 289 for CYP2C19, as unvalidated hypotheses; the extra firings were not distinguishable from the base rate in most cells and their
   intervals were wide.

## 10. Commits and hashes

SHA-256 of every committed result artefact of this expansion (`git ls-files results/p1_expansion_*`) at the time this
report was written:

| File | SHA-256 |
|---|---|
| `results/p1_expansion_e1_cyp1a2_exploratory_drop_conflicts.json` | `a277697fb381275b4bcce10507b45f012b8e05d917a9537ecb534dfc8e506b55` |
| `results/p1_expansion_e1_cyp1a2_runs.csv` | `6f2b934617c0422a8939b7e5ac5033fc8adf7caf5e80a27a06bf1493189f205c` |
| `results/p1_expansion_e1_cyp1a2_summary.json` | `3b3078746a1d81d9c4111a15422ea9b28aa97d3bcc53287944033e34fe36e414` |
| `results/p1_expansion_e1_cyp2c19_exploratory_drop_conflicts.json` | `15b1b2adf71e8a35dd815f9a6ec319222f2681996e5734274c74840426791e02` |
| `results/p1_expansion_e1_cyp2c19_runs.csv` | `95167949984969d4768a4d84268f25830cde464ba612eae6d071e6339925b492` |
| `results/p1_expansion_e1_cyp2c19_summary.json` | `fbc256729b48642a11a04cfc4a213962e811b2b43b9f132690a3eedb0a514d99` |
| `results/p1_expansion_e1_cyp2c9_exploratory_drop_conflicts.json` | `8fee8a0696bf6572b987d9009a3ba96b73b9f92a71e339b83cfa767b4660e3e7` |
| `results/p1_expansion_e1_cyp2c9_runs.csv` | `aa8332603bfab4e51ad6bb9a5debbab1076a25672110bfcc6b2c514fce3d470f` |
| `results/p1_expansion_e1_cyp2c9_summary.json` | `33a407ff7264a61a6e1e768679c983d5362a4d470d115833e1261900e84845f4` |
| `results/p1_expansion_e1_cyp2d6_runs.csv` | `f64b32f00e250ede92ddde03884a9b11ea7e9118a06f7672e9d869f6035f2226` |
| `results/p1_expansion_e1_cyp2d6_summary.json` | `0c073df84bdecf100bf1de5bd9b99671e51adc628381dfebcce500269b8bd4fa` |
| `results/p1_expansion_e2_cyp2d6_figure_data.csv` | `cfb186fbd8499fad9b6413db8732839736275264df4ebbcb229ac778cc118ecc` |
| `results/p1_expansion_e2_cyp2d6_figure_data_late.csv` | `cfb186fbd8499fad9b6413db8732839736275264df4ebbcb229ac778cc118ecc` |
| `results/p1_expansion_e2_cyp2d6_runs.csv` | `3384f50e966e85843fde192fd680275fc152f142d28950dc9017deb509ca2291` |
| `results/p1_expansion_e2_cyp2d6_runs_late.csv` | `d26cd6bb2d4dda6e29680deacf911dabaefc529ef18399200c136b4678a410d2` |
| `results/p1_expansion_e2_cyp2d6_summary.json` | `bdbd1661186b969d13c23c9da2a4b4c0f1d06d8bc72d711b896b14d97d6be6a8` |
| `results/p1_expansion_e2_cyp2d6_summary_late.json` | `be8389aae7572f20c6b877efc0fe60ec0274fc0cc5ca37f3c893ca35da8c0d90` |
| `results/p1_expansion_e6_cells.csv` | `1e1d6b6aa84e06b466f37c0b278ecf54efa6cdbc3a49c01678cc826b59531994` |
| `results/p1_expansion_e6_reproduction.csv` | `3d96060c384c55d259c57366e6d6e68433817b9cef03f0cb0693a674fd5089c8` |
| `results/p1_expansion_e6_summary.json` | `37d0319a72f06f6a5b767530c86e3ccc60f6f2b58c7cb31bca1a5413ea06df0e` |
| `results/p1_expansion_model_artefacts.json` | `47c93f97552a822ab5d429453e37c3c63b077c13ea88a32cee510ac63b555ba4` |
| `results/p1_expansion_pool_equivalence_cyp3a4.json` | `603f96af396a37dbcf84e8d786ceb714f82bba5dfbba99a6c3c3fb8d4429b042` |
| `results/p1_expansion_regress_cyp2d6.json` | `54dcecd1ad9312d21fcc34462c6c373d169ed822c6b8fc12ac625006f6d9c09d` |
| `results/p1_expansion_step3_cyp1a2_a10.csv` | `13615d08c032e82f50beb45ec5e94117c3da5e8ad2c51d9d7d4e6727638f4247` |
| `results/p1_expansion_step3_cyp1a2_a10_tiers.csv` | `1e3e34f9e3bcf5e8660c26a3a4c614d828176dde6c90d79ad7eb084c626a3c67` |
| `results/p1_expansion_step3_cyp1a2_a7.csv` | `b2e8e3d49b97ad45daf15449eea05f5a6e93f67b9dd62c908a7f24e7077c8671` |
| `results/p1_expansion_step3_cyp1a2_a7_paired.csv` | `30c5d516ff919647cf8876b515a2d6c224ecc496a544f53f57094299ba520a74` |
| `results/p1_expansion_step3_cyp1a2_a7_vs_a9.csv` | `c537d1af28c264764e5ead05c8a469d7d04102512002325058145e18e1bf580f` |
| `results/p1_expansion_step3_cyp1a2_a9.csv` | `d5cecd0d8743b3f2c616a34c97bb2deb958c40df5bcd25e0b0df5d4c6996b427` |
| `results/p1_expansion_step3_cyp1a2_audit.csv` | `bc58c45b0d7c4113f19035541f6160ab3f81d4dab0fcf861a83e4a618f6572ec` |
| `results/p1_expansion_step3_cyp1a2_p1_gate.csv` | `4df7da0bc816c7da7f0c604ca596f6ae9633c6ae813fc6b519dc04e4cf8abf47` |
| `results/p1_expansion_step3_cyp1a2_reach.json` | `2688669d0f770852a0676758283134eb86724b370c5416d53563ccc5928a4502` |
| `results/p1_expansion_step3_cyp1a2_summary.json` | `657beb805f38428562aaa5ef1550ceb61114df179ed415ffe15a94a6aa01b574` |
| `results/p1_expansion_step3_cyp2c19_a10.csv` | `61de7cd38df09ceafe081f8ec915867b556288fc98385feb59bb57f43094a22c` |
| `results/p1_expansion_step3_cyp2c19_a10_tiers.csv` | `18c089b9af25266519569fe9bc4e337bb335f1d8909d18be5a7fb6e4d6c329b6` |
| `results/p1_expansion_step3_cyp2c19_a7.csv` | `43d63d9282dca84e1b74693a3611b11d354e3e8e0d08b9e684c81b7bfbd671ea` |
| `results/p1_expansion_step3_cyp2c19_a7_paired.csv` | `fcaf2bc0f4f166c60f077adb98e674f7bda44cdd9e62239dcc2c75519ea1a1a8` |
| `results/p1_expansion_step3_cyp2c19_a7_vs_a9.csv` | `dece5e26d7fd8cc67c0ca2007b376ed1dc37d092582dd03d7b5221adc58e2680` |
| `results/p1_expansion_step3_cyp2c19_a9.csv` | `5ddcbc41b4dcd287c134f1732638446a6cd67231d3d4b40ae016b18611492a47` |
| `results/p1_expansion_step3_cyp2c19_audit.csv` | `ce73a0a330b84f855548c8af0531bfb509bd5bff24e4eff743171ed8f0587b7a` |
| `results/p1_expansion_step3_cyp2c19_p1_gate.csv` | `2dcc026d809dd53b81ba7cea33d6de54c1261c3f0f3bb929961e208a6ef783a1` |
| `results/p1_expansion_step3_cyp2c19_reach.json` | `0c9a199077dc654914e79df5ddc13b94ddeee13f1dd31209c9b967040e8c0b87` |
| `results/p1_expansion_step3_cyp2c19_summary.json` | `600db244835ca7d4157dc3f4f9b37ffafcb59b99fbf4053f55fce41d6392bafb` |
| `results/p1_expansion_step3_cyp2c9_a10.csv` | `600e797471b896e591539d4fbbe758778b05a405cfb301133eea07a87cae6e4a` |
| `results/p1_expansion_step3_cyp2c9_a10_tiers.csv` | `4512267626db8e8682e582b15a68864e644b6784a395f4bc5cbf93b76502cd5d` |
| `results/p1_expansion_step3_cyp2c9_a7.csv` | `348a68719fe9c9c9be9e15c7754b3e07271128e55e11d579f8dd54e349c33b21` |
| `results/p1_expansion_step3_cyp2c9_a7_paired.csv` | `e518805846d743e07ed14461734042cafce21a37bd1518b8ad50de45337cee90` |
| `results/p1_expansion_step3_cyp2c9_a7_vs_a9.csv` | `2132d9420ff425d8fcb9a0fbdbaa080109dda0422edb73e5d6521872509c0891` |
| `results/p1_expansion_step3_cyp2c9_a9.csv` | `4526174a79851410bbbe3f54bf859e82488083d8f3fce5056bada3b8c98be5b3` |
| `results/p1_expansion_step3_cyp2c9_audit.csv` | `bddbc4b9072b8705bd6500f9f4063e5b132e4728d09f56d40d349cdb26ad2779` |
| `results/p1_expansion_step3_cyp2c9_p1_gate.csv` | `4db712a57db03b55c9540b73cff8bcb0d7c2ab36eeddcf4eed4e10d8d186a6d9` |
| `results/p1_expansion_step3_cyp2c9_reach.json` | `814ee8c038068bd31fa271dc7c083815c0ef46a44af845782408a6581efed645` |
| `results/p1_expansion_step3_cyp2c9_summary.json` | `f05329335842d0adfde0c7289f26f771e1667425e083da6378f3eb7610bfa146` |

Commits (oldest first) on `research/p1-expansion` since the E2 amendment, then on `research/p1-expansion-wired`:

* `9fd7a9a` Amend the E2 design: run the four unrun split-dependence fits late, as a recorded deviation
* `4c2421d` Add a late mode to the E2 runner that runs only the unfinished sub-study fits and writes _late files
* `fdd29d7` Record the late E2 split-dependence fits: Q2 cannot be satisfied, label stays 'not shown to shrink with volume'
* `07aa073` Add step 3 results for CYP2C19: leakage re-check, A9, A7, A10 and reach
* `2ceae21` Save versioned final models for the four expansion enzymes (kept out of git) with a hash and provenance manifest
* on `research/p1-expansion-wired`:
  * `a34d44b` Wire the admitted expansion isoforms behind DDI_P1_EXPANSION (default off) and measure reach and the Stockley's run in both modes

Inputs that stay local and are not committed: the four ChEMBL exports, the five Veith files (in
`/home/banu/external-data/tdc_veith_expansion/`) and the joblib caches. Their SHA-256 values are recorded in the data cards
under `docs/data/` and in the `pooled_input_sha256` field of each run.
