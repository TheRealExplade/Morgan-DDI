# PHASE 2 AUDIT CHECKLIST — Morgan-DDI

**Phase 1 baseline established:** 2026-12-05
**Companions:** `BASELINE_AUDIT.md`, `LITERATURE_REVIEW.md`, `EXPERIMENTAL_GAP_ANALYSIS.md`
**Purpose:** fix the baseline so a second audit can objectively compare the updated project against today's state, and specify exactly what evidence must be produced for the in-flight work to be auditable at all.

> **Rule 0.** This document is a snapshot, not a living file. Phase 2 must not edit §A or §B. Phase 2 writes its own document and cites this one. If Phase 1's conclusions change, the change is recorded in Phase 2's document with its reason — never by revising Phase 1.

---

## A. Baseline snapshot

### A.1 Git state (authoritative — core system)

| Item | Value |
|---|---|
| Repository | `/Users/kelyon/Documents/capstone/Morgan-DDI` |
| Remote | `https://github.com/TheRealExplade/Morgan-DDI.git` |
| **HEAD commit** | **`438f2cdaabc181131851a5f25e40757deb4c0457`** (short `438f2cd`) |
| **Branch** | **`feat/stockleys-cyp-ingest`** |
| HEAD commit date | 2026-12-04T11:45:19+05:30 |
| Working tree | **clean** (`git status --porcelain` empty) |
| Untracked files | **0** |
| Local tags | **none** (note: `reports/RESULTS.md` cites a tag `v1.0-measured` at commit `394f508` which **does not exist in this clone** — Finding B-1) |
| Remote branches at baseline | `main`, `feat/stockleys-cyp-ingest` (HEAD), `research/p1-cyp2d6`, `research/xgboost-drug-groups` |

**Last 8 commits at baseline** (Phase 2: `git log --oneline 438f2cd` to reconstruct):

```
438f2cd Merge pull request #4 from TheRealExplade/research/p1-cyp2d6
d34b827 Note that the Veith file's licence is unconfirmed
a62d18b Add an optional graph extra (torch) for the P1-v2 graph model
d989240 Add A-series ablation stage 4: P1-v2 with the Veith CYP3A4 screen, graph model and ensemble, and the A9, A7, A10 re-run
4db0b42 Add A-series ablation stage 3: A7 with predicted-property features and A10 reconciliation through X1
b171657 Add A-series ablation stage 2: A9 with a leakage-safe CYP3A4 property model
49e442f Add A-series ablation stage 1 (A0-A6, A8), CLSDEG control and collapse figure
9689540 Add point AP gain for the multi-seed and split-only P1 gate checks
```

**Phase 2 reconstruction command:**
```bash
cd /Users/kelyon/Documents/capstone/Morgan-DDI && git diff --stat 438f2cd..HEAD
```

### A.2 Git state — `Morgan-DDI-plus` (the audited working directory)

| Item | Value |
|---|---|
| Path | `/Users/kelyon/Documents/capstone/Morgan-DDI-plus` |
| **Version control** | **NONE.** `git rev-parse --is-inside-work-tree` → `fatal: not a git repository` |
| Consequence | **No commit hash can be recorded for this tree.** Phase 2 has no git baseline for `ddiplus/`, `webapp/`, `ui/`, `mockups/`, `deployment/`, `docs/REPORT.md`, `README_PLUS.md`, or the `results/*_eval.json` files |
| Severity | **P0 (Finding B-2).** ~1,900 LOC with no history and no recovery path, actively edited during the audit window |

**Mitigation Phase 1 recorded instead** — file inventory with sizes and mtimes, to serve as the only available baseline:

| File | Size | Modified |
|---|---|---|
| `ddiplus/analyse.py` | 22 KB | 2026-12-05 18:25 |
| `ddiplus/digest.py` | 26 KB | 2026-12-05 18:24 |
| `ddiplus/literature.py` | 11 KB | 2026-12-04 21:22 |
| `ddiplus/summarise.py` | 11 KB | 2026-12-05 17:14 |
| `ddiplus/names.py` | 9.1 KB | 2026-12-04 21:51 |
| `ddiplus/narrate.py` | 8.0 KB | 2026-12-05 01:55 |
| `ddiplus/ground.py` | 6.8 KB | 2026-12-05 00:54 |
| `ddiplus/effects.py` | 5.9 KB | 2026-12-05 18:26 |
| `ddiplus/render.py` | 5.9 KB | 2026-12-05 18:24 |
| `ddiplus/sources.py` | 5.6 KB | 2026-12-05 13:04 |
| `ddiplus/corpus.py` | 5.4 KB | 2026-12-04 21:05 |
| `ddiplus/supplement.py` | 3.7 KB | 2026-12-04 21:27 |
| `ddiplus/app.py` | 2.6 KB | 2026-12-05 18:24 |
| `ddiplus/redact.py` | 2.5 KB | 2026-12-05 18:24 |
| `ddiplus/cli.py` | 1.1 KB | 2026-12-05 00:56 |
| `ddiplus/__init__.py`, `__main__.py` | 175 B, 154 B | 2026-12-04 21:42 |
| plus `ddiplus/templates/`, `ddiplus/static/` | — | 2026-12-05 15:27 / 15:32 |

**Required before Phase 2 (blocking):** `git init`, commit this tree, push it. Without this, Phase 2 cannot distinguish "changed" from "was always like that" for any file above.

### A.3 Filesystem and scale

| Metric | Baseline value |
|---|---|
| Total size | 838 MB |
| Total files | 14,261 |
| Python files / LOC | 217 / 40,001 |
| Test files / test functions | 46 / ~800 |
| Markdown documents | 55 |
| CSV result files | 75 |
| Model artifact directories | 14 |
| JSON files | 13,798 (mostly `.cache/`, gitignored) |

### A.4 Datasets and versions

| Dataset | Baseline state |
|---|---|
| `data/ddi.sqlite` | **157 MB**, built 2026-12-04 21:04. Gitignored. Rebuilt by `make data` |
| `data/drugbank_supplement.sqlite` | **125 MB**, built 2026-12-04 21:27. Gitignored |
| `data/literature/` | Chroma index of Stockley's passages, **55,593 chunks**. Gitignored (licensed text) |
| `splits/v1/` | Frozen, committed. Seed **20261120**. Representation version **`std-v2/rdkit-2026.09.2+feat-v2`** |
| Split universe | **1,510 drugs; 203,414 documented pairs** |
| `recorded_fingerprint` | `cdbee9b274c86a9ebd6a600172c203ebbd67e68f7ac5a6618e0d52257af382d4` |
| `s0_audit_fingerprint` (butina) | `b25de66b061bd92e40d4397a78f7833b1fdc12550961e5f0e175f0c1623a2639` |
| `s0_audit_fingerprint` (fpident) | `9252a3bfe4092a7be8662680279eaf377a79ae1549a65e2bb9696973d3a5cfa6` |
| Butina config | cutoff **0.5**; 1,060 groups; largest cluster 20 drugs (1.32%) |
| fpident config | 1,506 groups; 1,502 singletons (99.47%) |
| ChEMBL input (CYP3A4) | `data/raw/chembl/cyp3a4_v37_api_r2_activities_raw.csv`, SHA-256 `f27c603cb809424bc6cdd1327271b4bba6c999b8c594950295ad2f40c9da4f7a`; 12,326 rows, 9,921 compounds, 2,801 assays; target CHEMBL340, IC50, cutoff 10,000 nM |
| Primary sources | DDInter 2.0 (CC BY-NC-SA 4.0), FDA CYP tables, RxNorm/RxClass, PubChem, ChEMBL v37, Stockley's 9th ed. (derived triples only), Veith CYP3A4 screen (**licence unconfirmed** per commit `d34b827`) |

### A.5 Environment

| Item | Baseline |
|---|---|
| Python used for verification | 3.12.7 (`scratchpad/plus_venv`) |
| scikit-learn | 1.6.1 |
| XGBoost | 3.4.1 |
| Declared requirement | Python ≥ 3.11; pydantic ≥ 2.6; rdkit ≥ 2024.3; sqlalchemy ≥ 2.0; typer ≥ 0.12 |
| Optional `graph` extra | torch ≥ 2.5 (stage 4 ran on 2.15.0+cpu per `pyproject.toml`) |
| Hardware constraint | Laptop, RTX 4050 (6 GB), 16 GB RAM. **GPU not required anywhere** |

### A.6 Model checkpoints at baseline

```
models/p1-chembl-cyp3a4-v1/              model.joblib, metadata.json, evaluation.json,
                                         curation.json, coverage.json, model_comparison.csv,
                                         demo_cases.json, comparison.png, reliability.png
models/p1-chembl-v37-api-r2-cyp3a4/      (same shape)
models/p1-chembl-v37-api-r2-cyp3a4-svm/  (same shape)
models/p1-chembl-v37-api-r2-cyp2d6/      (same shape)
models/p1-chembl-v37-api-r2-cyp2d6-svm/  (same shape)
models/drug-groups-v1/                   model.joblib, evaluation.json, split_manifest.csv,
                                         test_predictions.csv
models/drug-groups-xgb/                  evaluation.json, test_predictions.csv
models/drug-groups-xgb-control/          evaluation.json, test_predictions.csv
models/drug-groups-xgb-deep/             evaluation.json, test_predictions.csv
models/drug-groups-xgb-deep-control/     evaluation.json, test_predictions.csv
models/drug-groups-rerun/                evaluation.json, split_manifest.csv, test_predictions.csv
models/direct-ddi-followup/              butina/, fpident/, benchmark.json, examples.json,
                                         external.json, external_pairs.csv, manifest.json
reports/p1-chembl-v37-api-r1-defective/  RETAINED AND LABELLED DEFECTIVE — good practice, keep
```

Plus the 12 P2 XGBoost boosters + 12 calibrator/metadata pickles (~47 MB) committed deliberately, because per `.gitignore`: *"Retraining (`runner final`) would overwrite results/ and has not been shown to reproduce them bit for bit."*

**Phase 2 must check:** are these the same files? Compute `shasum -a 256` on every `model.joblib` and booster at baseline-equivalent paths and compare. **Phase 1 did not record these hashes** — a gap; Phase 2 should record them going forward.

### A.7 Baseline metrics — the numbers Phase 2 compares against

All verified by Phase 1 against the named committed file. **These are the comparison anchors.**

**P2 pairwise, AUROC, `controlled` stratum, `label_major`** — `results/p2_results_v1.csv`, `results/p2_paired_v1.csv`, `results/baselines_ci_v1.csv`:

| setting | grouping | n pairs | P2 [95% CI] | B1 | P2 − B1 (seeds 0/1/2) |
|---|---|---:|---|---:|---|
| S0 | butina | 48,743 | 0.748 [0.724, 0.770] | **0.795464** | −0.0477 [−0.0798, −0.0167]; −0.0560 [−0.0872, −0.0264]; −0.0453 [−0.0761, −0.0149] |
| S0 | fpident | 51,232 | 0.773 [0.752, 0.794] | **0.807179** | −0.034 [−0.062, −0.004]; −0.031 [−0.059, −0.002]; −0.035 [−0.062, −0.005] |
| S1 | butina | 92,874 | 0.674 [0.633, 0.715] | 0.733586 | −0.049 [−0.098, −0.002]; −0.023 [−0.070, +0.021]; −0.040 [−0.090, +0.005] |
| S1 | fpident | 102,290 | 0.735 [0.703, 0.766] | 0.7494 | −0.014 [−0.058, +0.024]; −0.018 [−0.064, +0.023]; −0.012 [−0.057, +0.026] |
| S2 | butina | 6,540 | 0.625 [0.552, 0.700] | **0.500 [0.500, 0.500]** | +0.125; +0.129; +0.126 |
| S2 | fpident | 7,614 | 0.681 [0.621, 0.738] | **0.500 [0.500, 0.500]** | +0.181; +0.157; +0.169 |

**P2 abstention** — `results/p2_abstention_v1.json`: S0 **0.0000** (`min_pair_tanimoto` 1.0, `median_pair_tanimoto` 1.0, n=76,461); S1 butina **0.343739** (min 0.1477, median 0.3636); S1 fpident 0.2701; S2 butina 0.5731; S2 fpident 0.4689. Identical across 3 seeds.

**P2 chosen config** — `results/p2_chosen_config.json`: radius 2, max_depth 6, lr 0.1, mean val AUPRC **0.387788**.

**P2 vs SETBIT** — `results/p2_setbit_paired_run2_v1.csv`: all **108** intervals exclude zero; smallest lower bound +0.0032; S0/controlled +0.210 [+0.171, +0.249] butina, +0.234 [+0.200, +0.267] fpident.

**P1 ChEMBL CYP3A4** — `models/p1-chembl-v37-api-r2-cyp3a4/model_comparison.csv`:

| split | model | n | prev | AUROC | AUPRC | ECE | AP gain vs descriptor [95% CI] |
|---|---|---:|---:|---:|---:|---:|---|
| compound | random_forest | 1,356 | 0.3982 | **0.8495** | 0.7966 | 0.0404 | [+0.1568, +0.2876] |
| compound | xgboost | 1,356 | 0.3982 | 0.8371 | 0.7909 | 0.0210 | [+0.1601, +0.2687] |
| compound | descriptor | 1,356 | 0.3982 | 0.6699 | 0.5761 | 0.0429 | — |
| scaffold | random_forest | 1,286 | 0.4152 | **0.8449** | 0.8111 | 0.0497 | [+0.1446, +0.2790] |
| **patent_source** | **random_forest** | **599** | **0.4558** | **0.6507** | **0.6071** | **0.1378** | **[−0.1100, +0.0913]** |
| patent_source | descriptor | 599 | 0.4558 | 0.7057 | 0.5920 | 0.0871 | — |

**P1 ChEMBL CYP2D6** — `models/p1-chembl-v37-api-r2-cyp2d6/evaluation.json`: compound split RF AUROC **0.8877**, AUPRC 0.7995; descriptor 0.7476 / 0.4888.

**P1 admission gate** — `results/p1-gate-multiseed/SUMMARY.md`: **CYP3A4 passes 5/5** (precision 0.752–0.885, lower bound 0.688–0.816). **CYP2D6 passes 1/5** (only seed 20261125); not admitted. Reproduction check at seed 20261123 matches committed values to full precision (CYP3A4 RF, 262 emitted, precision 0.8855, lower 0.8159; CYP2D6 XGB, 71 emitted, precision 0.7606, lower 0.5820).

**R2 reach** — `reports/r2_reach.md`: 304 characterised drugs, 285 in the DDInter graph, **23,569 undocumented pairs**; risk findings **1,525/17,983 (8.5%)** where DDInter covers both, **949/5,586 (17.0%)** where it does not, 2,474/23,569 (10.5%) overall; Path A 7,852/22,487 (34.9%).

**R2 odds ratios** — `reports/group_routes_table.md`: all 8 S0/S1 intervals exclude 1; OR 4.88–8.41 on 83–1,820 fired pairs.

**E2 sampler diagnostic** — `results/b1_sampler_check_v1.csv` (also printed by `tests/test_negatives.py`): deciles 1–6 **0.4905–0.5073**; d7 0.524–0.548; d8 0.6149–0.6465; d9 **0.7127–0.7828**. Decile-9 pool: 415/5,460 unrecorded vs **41,687** slots demanded (butina); 521/5,460 vs 40,314 (fpident).

**Realised test prevalence** (verified from the live store during Phase 1's test run):

| grouping | setting | label | pos | neg | excluded | prevalence |
|---|---|---|---:|---:|---:|---:|
| butina | S0 | label_major | 12,289 | 67,507 | 3,177 | 0.1540 |
| butina | S1 | label_major | 29,230 | 195,120 | 9,638 | 0.1303 |
| butina | S2 | label_major | 2,583 | 20,852 | 1,096 | 0.1102 |
| fpident | S0 | label_major | 11,796 | 68,801 | 3,414 | 0.1464 |
| fpident | S1 | label_major | 33,047 | 198,196 | 9,753 | 0.1429 |
| fpident | S2 | label_major | 3,499 | 21,327 | 1,052 | 0.1409 |

**ddiplus evals** — `results/rag_eval.json`, `llm_eval.json`, `supplement_eval.json`, `summary_eval.json`:
- RAG: right monograph 0.908 → **0.999**; false context 0.535 → **0.045** pair-level (+0.077 class); typo recall 0.492 → **0.852**; class reach 0.285 → **1.000**; latency p50 15 ms / p95 36 ms
- LLM: 0.903 of sentences BioMistral-written; mean 66.2 words; **0 ungrounded, 0 incomplete shown**
- Supplement: documented reach 0.764 → 0.891 union; **mechanism reach rules 0.117 vs DrugBank 0.583**; **enzyme recall rules 0.386 (prec 0.944) vs DrugBank 0.818 (prec 0.931)**

**Rule inventory** — `rules/pk_rules.v1.yaml`: 19 rules; **3 active** (R-004, R-007, R-008); 15 draft; 5 blocked (R-019, R-020–R-023); 1 closed (R-900).

### A.8 Test suite baseline

| Run | Result |
|---|---|
| Core scientific (`test_contracts`, `test_metrics`, `test_splits`, `test_negatives`, `test_tiering`, `test_engine`) | **415 passed, 0 failed, 38.5 s** |
| Full suite excluding `test_ddiplus.py` | **1,107 passed, 124 skipped, 0 failed, 2 warnings, 150.7 s** |
| `test_ddiplus.py` | **Not run by Phase 1** — a teammate's run was in progress; contention avoided |
| Skip reason (nearly all 124) | *"needs the populated read-only store and the configured model artifacts"* — concentrated in `test_unified_api.py`, `test_unified_parity.py`, `test_unified_ui.py`, `test_mechanism_exploration.py` (Finding T-8) |

**Phase 2 reproduction command:**
```bash
cd /Users/kelyon/Documents/capstone/Morgan-DDI-plus && python -m pytest tests/ -q -p no:cacheprovider
```

### A.9 Phase 1's open findings (the comparison targets)

| ID | Severity | Finding |
|---|---|---|
| B-1 | P1 | `v1.0-measured` tag cited by `RESULTS.md` does not exist |
| B-2 | **P0** | `Morgan-DDI-plus` not under version control (~1,900 LOC) |
| B-3 | — | Reported ~25-hour training **unverifiable** on this machine |
| S-1 | P1 | Rule base 16% operational: 3 of 19 rules fire |
| S-5 | P1 | `ddiplus` is the X3 layer that `CLAUDE.md` declares out of scope |
| T-1 | P3 | Degenerate bootstrap resamples discarded uncounted in the marginal path |
| T-2 | P3 | Node-bootstrap within-copy pair bias (immaterial; document it) |
| T-3 | P2 | ECE on equal-width bins at prevalence 0.11–0.19 |
| T-4 | P2 | Applicability domain inert on the primary setting (S0 abstention 0.0000) |
| T-5 | P1 | F1-maximising threshold is the wrong loss for a safety screen |
| T-6 | **P2→P0** | ChEMBL `cyp_inhibitor` label semantics: IC50 < 10 µM, pooled assay formats, 43% right-censored |
| T-7 | P3 | 13,798 JSON files (cache) dominate repo size |
| T-8 | P1 | 124 tests skip silently; the integration/parity surface does not run by default |
| E-1 | **P0** | **No published model reimplemented — the decisive gap** |
| E-2 | **P0** | `patent_source` collapse (0.6507, AP gain [−0.110, +0.091]) unreported in any results document |
| E-3 | **P0** | Rule engine outperformed by DrugBank lookup, 0.386 vs 0.818 enzyme recall |
| E-4 | **P0** | Documentation confound not separated from pharmacology |
| E-5 | P1 | No external validation beyond DDInter 2.0 |
| E-6 | P1 | P2 not reproducible from source, by the project's own admission |
| **Priority** | — | **Headline claim independently preprinted 23 Oct 2026 (Wable & Chimbalkar, rs-11400981); uncited** |

---

## B. Outstanding and ongoing work at baseline

### B.1 The in-flight training — UNVERIFIED

The audit brief states a model training process is underway, expected to take ~25 hours, with implementation changes and experimental results to be pushed afterwards.

**What Phase 1 could verify:** nothing. `ps aux` showed no training process on this machine — no XGBoost, torch, or sklearn training job, and no growing training log. The only project processes were `pytest tests/test_ddiplus.py` (PID 97169) and `python -B -m ddiplus` (PID 96910, the web app on port 8100).

**Phase 1's position:** the training is recorded as **unverified**. It is given **no credit**. No prediction is made about its outcome. Phase 2 must not treat its existence at baseline as established — only §C's artifacts can establish what was actually run.

**What Phase 1 can infer about its likely subject** (interpretation, not fact): the `research/p1-cyp2d6` and `research/xgboost-drug-groups` branches, the five `p1-chembl-*` model directories, and the `drug-groups-*` family are the active research fronts. A ~25-hour job is consistent with a ChEMBL-scale P1 sweep or a multi-seed drug-group run. **This is a guess and Phase 2 must verify rather than assume it.**

### B.2 Known incomplete work at baseline

| Item | State |
|---|---|
| 15 draft rules (R-001–R-003, R-005, R-006, R-009, R-011–R-018) | Premise fields are not `PropertyClaim` fields; no ingested source populates them. **Phase 1 recommends not pursuing** |
| 5 blocked rules (R-019, R-020–R-023) | Inexpressible in the contract (direction of action; symmetric additive findings) |
| `data/curated/pd_flags.csv` | **No rows.** Human curation never done; PD route measured and correctly closed |
| `data/curated/intended_coadministration.csv` | 8 rows, all marked *"assistant-seeded; awaiting human review"* |
| `rules/pk_rules.v1.yaml` header | Records that **a pharmacologist has not verified** the mechanism/exception pairings |
| `PropertyClaim.needs_review` | 230 Stockley-derived claims marked `needs_review`; 4 CYP2E1 rows held (enzyme outside the frozen vocabulary) |
| `patent_source` P1 result | Run and committed; **not reported** in `RESULTS.md` or `docs/REPORT.md` |
| A-series ablations (23 CSVs) | Committed; mostly not surfaced in any results document |
| SVM P1 variants | Committed; not in any results document |
| Cross-encoder RAG reranker | Not tested — a ~90 MB model download was not approved |
| `reports/RESULTS.md` | Dated 2026-11-23; **predates all ChEMBL P1 work.** Stale relative to the model directories |

### B.3 Work Phase 1 recommends stopping

All further `ddiplus`/RAG/LLM work; the 15 draft rules; the PD rule programme; further P2 hyperparameter search; any new in-house GNN before a published comparator exists. Rationale in `BASELINE_AUDIT.md` §8 and `EXPERIMENTAL_GAP_ANALYSIS.md` §5.

**Phase 2 should check whether this advice was taken, and if not, what was built instead and at what cost to the P0 gaps.**

---

## C. Evidence to collect after training

**This is the contract.** Any result not accompanied by the items below is **unauditable**, and Phase 2 must record it as unverified rather than accept it. A checkpoint existing is not evidence that training succeeded.

### C.1 Mandatory for every training run

| # | Artifact | Specification | Why |
|---|---|---|---|
| C-1 | **Full training log** | stdout/stderr captured to a file, with start and end timestamps, per-epoch/round metrics, early-stopping decisions, and the exit code | A checkpoint without a log cannot be distinguished from a crashed run that left a partial file |
| C-2 | **Final checkpoint + SHA-256** | The model file and `shasum -a 256` of it | Identity; lets Phase 2 confirm the evaluated model is the trained model |
| C-3 | **Complete configuration** | Every hyperparameter as actually used (not as intended), serialised from the run itself — not retyped | Retyped configs drift from what ran |
| C-4 | **All random seeds** | Split seed, model seed, calibrator seed, bootstrap seed, negative-resampling seed — each named and each value given | The project already does this well (`evaluate.SEED`). Keep it |
| C-5 | **Dataset and split identity** | Dataset name and version; input file path **and SHA-256**; which split artifact was used (`splits/v1` or a new one); if new, its manifest and fingerprints | Prevents the single most common invalid comparison: different splits treated as comparable |
| C-6 | **Environment capture** | `pip freeze` (or lockfile), Python version, OS, and whether a GPU was used | Reproducibility; `pyproject.toml` pins loosely (`>=`) |
| C-7 | **Wall-clock time and hardware** | Actual duration and the machine | Lets Phase 2 check the "~25 hours" claim and judge cost |
| C-8 | **Git commit of the training code** | The commit hash the run was launched from, and `git status` at launch time | If the tree was dirty, say so — a run from uncommitted code is not reproducible |

### C.2 Mandatory evaluation evidence

| # | Artifact | Specification |
|---|---|---|
| C-9 | **Validation results** | Metrics on the validation fold, plus any selection decision made on them. Selection must be shown to have happened on validation **before** test was touched |
| C-10 | **Test results** | AUROC and AUPRC **with prevalence**, in the project's existing `MetricRow` shape. Never AUPRC without its base rate |
| C-11 | **Confidence intervals** | Drug-level (or group-level) clustered bootstrap, with `n_drugs_effective` and `n_boot_used`. **Not pair-resampled intervals** |
| C-12 | **Paired differences vs every baseline** | B1, B2, SETBIT, and CLSDEG where applicable — paired clustered bootstrap on identical test pairs, per the existing decision rule |
| C-13 | **Per-seed results, all seeds, none dropped** | If a seed was dropped, say which and why. The P1 gate's multi-seed reporting is the standard to match |
| C-14 | **Abstention rate reported *before* any performance figure** | Per the pre-registration, which names abstention as a headline number. Include `min_pair_tanimoto` and `median_pair_tanimoto` |
| C-15 | **Calibration** | ECE with **quantile** bins (and equal-width for continuity with the baseline), plus the reliability curve |
| C-16 | **Stratum breakdown** | `full`, `controlled`, `controlled_p70`, and per-decile — as the existing harness already emits |
| C-17 | **Leakage audit for any new split** | `groups_spanning_a_split`, `held_out_drugs_appearing_in_a_train_pair`, `group_pairs_spanning_folds`, and a fingerprint. The v1 manifest is the template |
| C-18 | **Negative-construction statement** | Whether evaluation negatives were exhaustive, whether every recorded pair was excluded regardless of grade, and the realised prevalence. **Any balanced test set must be flagged as non-comparable to baseline** |
| C-19 | **Pre-registration status** | For any new claim: was the decision rule fixed in advance? If a choice was made after seeing results, it is **exploratory** and must be labelled so, following the Amendment 2 precedent |
| C-20 | **Label definition, in full** | Especially for ChEMBL endpoints: target ID, activity type, cutoff, assay formats included/excluded, organism filter, and censoring handling. Finding T-6 exists because this was pooled |

### C.3 Additional experiments — report whether run

Phase 2 should check each against `EXPERIMENTAL_GAP_ANALYSIS.md` §4:

| Gap | Experiment | Expected Phase 2 question |
|---|---|---|
| G-1 | Published model reimplemented in-harness | **Was any published architecture run? Which? SSP? A DDI-Ben method? What was its paired delta vs B1?** |
| G-2 | Documentation-propensity analysis | Was recordedness modelled? How much of B1's AUROC survives conditioning on it? |
| G-3 | External validation | Any label source other than DDInter 2.0? |
| G-4 | Temporal split | Built? Frozen? Audited? |
| G-5 | Error analysis (P2 right / B1 wrong) | Run? What characterises the P2-only set? |
| G-6 | ChEMBL P1 vs published CYP models | Compared against CypRules / CYPlebrity? |
| G-7 | `patent_source` collapse reported | Now in the main results? |
| G-10 | ChEMBL label fixed | Assay formats restricted? Censoring handled? Re-run? |
| G-11 | Reproducible P2 retrain | Demonstrated? To what tolerance? |
| G-16 | Integration tests unskipped | Do the 124 skips still skip? |

### C.4 Repository hygiene evidence

| # | Item |
|---|---|
| C-21 | `Morgan-DDI-plus` under version control, with a commit hash Phase 2 can record |
| C-22 | Tag `v1.0-measured` created at `394f508` and pushed |
| C-23 | New HEAD commit hash and branch; `git diff --stat 438f2cd..HEAD` |
| C-24 | Any new/changed/deleted files under `results/`, `reports/`, `models/`, `splits/`, `rules/`, `data/curated/` |
| C-25 | Whether `splits/v1/` was regenerated — **it must not have been.** Verify the fingerprints in §A.4 are unchanged |
| C-26 | Full test suite result, including the skip count |
| C-27 | Citations to Wable & Chimbalkar (rs-11400981) and DDI-Ben (btaf569) present in the drafts |

---

## D. Phase 2 comparison criteria

Phase 2 must answer each of these ten questions explicitly, with evidence.

| # | Question | How to answer it | What "no" or "unclear" means |
|---|---|---|---|
| 1 | **What changed?** | `git diff --stat 438f2cd..HEAD` for the core repo; for `ddiplus`, only possible if C-21 was done — otherwise compare against §A.2's file inventory and state the limitation | An unversioned tree means Phase 2 reports "cannot determine" rather than guessing |
| 2 | **What improved?** | Compare metrics only against §A.7, only where §E's compatibility rules permit | A metric with no §A.7 counterpart is new evidence, not an improvement |
| 3 | **What regressed?** | Same comparison, both directions. Check especially: did the full test suite's pass count fall below 1,107, or the skip count rise above 124? Did any §A.4 fingerprint change? | A changed split fingerprint invalidates every metric comparison — report it as a blocking finding |
| 4 | **Which Phase 1 weaknesses were resolved?** | Walk §A.9 item by item. Resolution requires evidence, not an assertion that it was addressed | Partial fixes are recorded as partial |
| 5 | **Which remain?** | The complement of (4). **Carry each unresolved P0 forward unchanged** | A P0 open across both phases should be stated as such, prominently |
| 6 | **Did model performance improve?** | Only via paired differences on identical test pairs under identical splits (C-12). Point-estimate comparisons across runs are not evidence | Improvement without an interval excluding zero is not improvement |
| 7 | **Are the improvements scientifically valid?** | Check C-9 (selection on validation), C-18 (negative construction), C-17 (leakage), C-19 (pre-registration status). An improvement obtained by changing the evaluation is not an improvement | Flag any gain that coincides with a change to splits, negatives, prevalence, or strata |
| 8 | **Did the methodology improve?** | Against §A.9: T-3 (ECE bins), T-5 (threshold objective), T-8 (skipped tests), E-6/G-11 (reproducibility), G-17/C-20 (label definition) | — |
| 9 | **Did research novelty improve?** | Against `LITERATURE_REVIEW.md` §4's 16-dimension matrix. **Re-run the literature search** — more concurrent work may have appeared, and the three blocking retrievals (especially **ColdDDI**) may already have narrowed the claim | Novelty can *decrease* between phases without any code changing. Phase 2 must check this |
| 10 | **Did publication readiness improve?** | Against `BASELINE_AUDIT.md` §11 and §14's three blocking reasons: (a) no published comparator, (b) uncited concurrent preprint, (c) unresolved documentation confound | Readiness has improved only if a blocking reason was actually removed |

### D.1 Phase 2's own obligations

1. **Re-run the literature search.** Novelty is time-dependent. Phase 1's assessment was made on 2026-12-05 and could be wrong by Phase 2 through no fault of the team.
2. **Retrieve the three blocking sources** (`LITERATURE_REVIEW.md` §6): ColdDDI (arXiv 2610.05590), the full text of Wable & Chimbalkar, and DeepDDI's evaluation methodology. Phase 1 could not, and flagged every dependent claim as unverified.
3. **Independently re-verify a sample of §A.7's numbers** against the committed files, as Phase 1 did. Do not trust Phase 1's transcription.
4. **Record SHA-256 hashes of all model artifacts** — Phase 1 did not, and this is a gap in the baseline.
5. **Run `test_ddiplus.py`**, which Phase 1 skipped to avoid contention.

---

## E. Rules for comparison

**E-1. Never compare metrics across incompatible datasets, splits or configurations as though they were directly comparable.** Specifically, a Phase 2 number is comparable to §A.7 only if **all** of the following hold:
- same split artifact (verify the §A.4 fingerprints are unchanged);
- same grouping (`butina` or `fpident`) and same stratum (`full`, `controlled`, `controlled_p70`);
- same label (`label_major` / `label_all`);
- same negative construction — exhaustive, with every recorded pair excluded regardless of grade;
- comparable realised prevalence (§A.7's table);
- same abstention policy, or abstention reported so the scored subsets can be reconciled.

If any differs, report both numbers side by side and **state explicitly that they are not comparable.** The baseline itself models this discipline: `RESULTS.md` notes that on S1 and S2 the B1 values in `p2_results_v1.csv` differ from the committed `baselines_ci_v1.csv` values because P2's in-domain subset is smaller (butina S1/controlled 0.7232 on 92,874 pairs vs 0.733586 on 145,954). **Phase 2 must be at least this careful.**

**E-2. Distinguish implementation improvements from demonstrated performance improvements.** "Refactored", "added", "now supports", "pipeline built", "training completed" are implementation. Only a paired difference with an interval excluding zero on comparable data is a performance improvement. A completed 25-hour training run is, by itself, neither.

**E-3. Do not change the baseline assessment retroactively.** §A and §B are frozen. Phase 1's scores, verdicts and findings stand as the record of what was true on 2026-12-05. If Phase 2 disagrees, it says so in its own document and explains why.

**E-4. Preserve disagreements and explain them.** If Phase 2 reaches a different conclusion, record: what Phase 1 concluded, what Phase 2 concludes, what new evidence or reasoning caused the change, and whether the change is due to (a) new work by the team, (b) new evidence Phase 1 lacked, (c) an error by Phase 1, or (d) a change in the external literature. **These are four different situations and conflating them destroys the value of having two audits.**

**E-5. A checkpoint is not a result.** Never infer that training succeeded because a model file exists. Require C-1 (the log) and C-2 (the hash).

**E-6. Absence of evidence is recorded as such.** If the C-series artifacts are missing, the result is *unauditable* — not *unimpressive* and not *accepted*. Say which artifact is missing and what claim it would have supported.

**E-7. Do not give credit for planned work.** The Phase 1/2 distinction between existing, ongoing and planned work applies to Phase 2 as well. Phase 2 will have its own in-flight work; it must apply the same rule to that work.

**E-8. Novelty is time-dependent and can regress.** Phase 1's novelty assessment rests on a literature search performed on 2026-12-05 which found a concurrent preprint posted 23 October 2026. Phase 2 must re-search. **Research novelty can fall between phases with no change to the project**, and Phase 2 must report that as an external change (cause (d) under E-4), not as a team failure.

---

## F. Phase 2 quick-start

```bash
# 1. Core repo: what changed since baseline
cd /Users/kelyon/Documents/capstone/Morgan-DDI
git log --oneline 438f2cd..HEAD
git diff --stat 438f2cd..HEAD
git rev-parse HEAD && git rev-parse --abbrev-ref HEAD
git status --porcelain
git tag -l                       # did C-22 happen?

# 2. The plus tree: is it versioned yet? (C-21)
cd /Users/kelyon/Documents/capstone/Morgan-DDI-plus
git rev-parse --is-inside-work-tree 2>&1

# 3. CRITICAL: splits must be unchanged (E-1)
python -c "import json;m=json.load(open('splits/v1/manifest.json'));print(m['seed'],m['representation_version'],m['universe'])"
python -c "import json;print(json.load(open('splits/v1/eval_pairs/manifest.json'))['recorded_fingerprint'])"
# expect: 20261120  std-v2/rdkit-2026.09.2+feat-v2  {'drugs': 1510, 'documented_pairs': 203414}
# expect: cdbee9b274c86a9ebd6a600172c203ebbd67e68f7ac5a6618e0d52257af382d4

# 4. Test suite vs baseline 1107 passed / 124 skipped / 0 failed
python -m pytest tests/ -q -p no:cacheprovider

# 5. Re-verify baseline anchors (§A.7)
awk -F, 'NR==1||($1=="B1"&&$4=="controlled"&&$5=="label_major")' results/baselines_ci_v1.csv | cut -d, -f1-11
awk -F, '$10=="S0"&&$9=="butina"&&$11=="controlled"&&$1=="auroc"&&$13=="label_major"' results/p2_paired_v1.csv

# 6. New or changed artifacts
ls -la results/ reports/ models/
find models -name "*.joblib" -exec shasum -a 256 {} \;   # record these (Phase 1 did not)

# 7. Is the reported training verifiable now?
ps aux | grep -iE "train|xgb|torch" | grep -v grep
```

---

## G. One-page summary for the Phase 2 auditor

**What Phase 1 found.** An exceptionally well-engineered evaluation harness — exhaustive natural-prevalence negatives, correct dyadic cluster bootstrap, frozen fingerprinted splits with machine-checked leakage audits, an honoured pre-registration, 1,107 passing tests, and documentation faithful to its artifacts (every number spot-checked matched exactly). Four well-controlled negative results. Two genuinely novel narrow methods findings.

**And:** a research contribution much weaker than the engineering. The headline claim was independently preprinted six weeks before the audit. No published architecture was ever run, so the claim about *reported* performance is unsupported. The winning baseline may be measuring documentation rather than pharmacology. The rule engine runs 3 of 19 rules and is outperformed by database lookup. ~1,900 lines of out-of-scope LLM code sit in an unversioned directory.

**Phase 1 verdicts.** (A) Do not submit as framed — three independent blocking reasons. A narrow methods note is viable now. (B) Yes, worth investing — on condition the claim is re-scoped. Unweighted scorecard mean 6.3/10, with experimental rigor at 9 and research novelty at 3.

**The one question that decides Phase 2.** Did anyone run a published model inside the harness (G-1 / C.3)? Phase 1 judged this the decisive gap, and all three simulated reviewers identified it independently. If the answer is yes and the paired comparison against B1 is sound, publication readiness has genuinely moved. If no, it has not — however much else was built, and however good the new training results look.

**The question Phase 1 would most like answered.** How much of B1's 0.795 is documentation propensity (G-2 / C.3)? DDInter's labels were NLP-extracted from PubMed; negatives are unrecorded pairs; 96% of mechanistically obvious pharmacodynamic pairs are already documented. If recordedness explains most of that 0.795, the project has a bigger and better paper than the one it set out to write — and one that subsumes the preprint that scooped it.

---

*Phase 1 was conducted read-only. No source file, configuration, dataset, checkpoint or git ref was modified; no running process was interrupted. The only files created are the four documents in `audit/`. §A and §B of this document are frozen as the baseline record.*
