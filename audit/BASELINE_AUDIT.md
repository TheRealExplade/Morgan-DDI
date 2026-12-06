# BASELINE AUDIT — Morgan-DDI / Morgan-DDI+

**Audit date:** 2026-12-05
**Auditor:** independent review, read-only
**Phase:** 1 of 2 (baseline established before teammate's in-flight training lands)
**Status of this document:** conclusions are fixed as of the state recorded in §1. They are not to be revised retroactively when Phase 2 evidence arrives.

---

## 0. Executive summary

This is, on the engineering and evaluation-methodology axes, the strongest student research codebase I have audited. The evaluation harness is better than that of most published DDI papers: exhaustive (non-sampled) test negatives at natural prevalence, drug-disjoint grouping with machine-checked leakage audits, drug-level (clustered) bootstrap confidence intervals with paired differences, a written pre-registration with dated amendments, and a results document in which every number names the file it was read from. I verified a representative sample of those numbers against the committed CSVs and they match exactly.

The research contribution is much weaker than the engineering, for three reasons:

1. **The central claim has been independently preprinted by another group six weeks before this audit.** Wable & Chimbalkar, *"Structure-Based Drug–Drug Interaction Prediction from Morgan Fingerprints: A Degree-Controlled and Cold-Start Evaluation of a Random Forest Baseline"*, Research Square, posted 23 October 2026 (DOI 10.21203/rs.3.rs-11400981/v1). It makes essentially this project's headline claim with the same instrument class. See §5 and `LITERATURE_REVIEW.md`.
2. **No published model was reimplemented.** The project's structure model is XGBoost over concatenated ECFP4 + descriptors. The literature it is positioned against (DeepDDI, and the GNN/KG family) uses different architectures. Showing that *this* model loses to a degree baseline does not establish that *their* reported performance collapses. This is the objection that decides the paper's fate.
3. **The label is documentation, not pharmacology.** Negatives are unrecorded pairs. AUROC against unrecorded-as-negative measures propensity-to-have-been-studied at least as much as propensity-to-interact. The project states this but does not escape it, and the degree baseline's strength is the clearest symptom of it.

What *is* defensibly novel is narrower and more technical than the project's framing: the S2 degree-baseline degeneracy argument, the arithmetic impossibility of degree-matching at the top of the degree distribution, and the exhaustive-prevalence evaluation showing the degree baseline *beats* (not merely matches) the structure model. These are real methods findings. They are worth a methods/benchmarking paper, not a flagship ML venue paper.

**Verdict A (submit today?)** No. **Verdict B (keep investing?)** Yes, with a re-scoped claim.

Scorecard in §14.

---

## 1. Baseline snapshot (verified facts)

### 1.1 Version control state

| Item | Value |
|---|---|
| Git repository for the core system | `/Users/kelyon/Documents/capstone/Morgan-DDI` |
| HEAD commit | `438f2cdaabc181131851a5f25e40757deb4c0457` (`438f2cd`) |
| Branch | `feat/stockleys-cyp-ingest` |
| HEAD commit date | 2026-12-04T11:45:19+05:30 |
| Working tree | **clean** — `git status --porcelain` empty |
| Untracked files | **0** |
| Remote | `https://github.com/TheRealExplade/Morgan-DDI.git` |
| Local tags | **none** |
| Last 8 commits | `438f2cd` merge PR#4 research/p1-cyp2d6 · `d34b827` Veith licence note · `a62d18b` optional graph extra (torch) · `d989240` ablation stage 4 · `4db0b42` ablation stage 3 · `b171657` ablation stage 2 · `49e442f` ablation stage 1 + CLSDEG · `9689540` point AP gain for P1 gate |
| Remote branches | `main`, `feat/stockleys-cyp-ingest` (HEAD), `research/p1-cyp2d6`, `research/xgboost-drug-groups` |

**Finding B-1 (reproducibility defect, P1).** `reports/RESULTS.md` states: *"Every figure here is committed at git tag `v1.0-measured` (commit 394f508)… To check a number, check out the tag and read the file its tag names."* `git tag -l` returns nothing in this clone. The commit `394f508` ("v1.0 measured system…") does exist in the log, so the content is recoverable, but the tag the results document instructs a reader to check out does not exist locally and was not pushed as part of this clone's refs. A paper's central verification instruction must not be broken. Create and push the tag.

**Finding B-2 (engineering risk, P0).** The audited working directory, `/Users/kelyon/Documents/capstone/Morgan-DDI-plus`, **is not a git repository at all** (`git rev-parse --is-inside-work-tree` → fatal). It contains the entire `ddiplus/` layer (21 Python modules, ~1,900 LOC), `webapp/`, `ui/`, `mockups/`, `deployment/`, `docs/REPORT.md`, and the `results/*_eval.json` files for the RAG/LLM/supplement/summary work. None of it is under version control, has no history, no diff, and no recovery path. Several of these files were modified during this audit window (`ddiplus/analyse.py`, `digest.py`, `effects.py`, `render.py`, `redact.py`, `app.py` all timestamped 2026-12-05 18:24–18:26, i.e. minutes before/during the audit). This is the single highest-severity engineering issue in the project.

### 1.2 Filesystem scale

| Metric | Value |
|---|---|
| Total size | 838 MB |
| Total files | 14,261 |
| Python files | 217 |
| Python LOC | 40,001 |
| Test files | 46 |
| Test functions | ~800 (`grep -c "def test"`) |
| Markdown documents | 55 |
| CSV result files | 75 |
| Model artifact dirs | 14 |
| `DECISIONS.md` | 153 KB decision log |
| `CLAUDE.md` | 17 KB shared contract |

### 1.3 Datasets and versions

| Dataset | State |
|---|---|
| `data/ddi.sqlite` | 157 MB, built 2026-12-04 21:04. Gitignored by design (exceeds GitHub 100 MB limit; holds DDInter CC BY-NC-SA records). Rebuilt by `make data`. |
| `data/drugbank_supplement.sqlite` | 125 MB, built 2026-12-04 21:27. Gitignored (DrugBank academic data). |
| `data/literature/` | Chroma vector index of Stockley's passages. Gitignored (all-rights-reserved text). |
| `splits/v1/` | Committed frozen artifact. `drugs.csv`, `manifest.json`, `eval_pairs/manifest.json`, `eval_pairs/recorded.csv.gz`. Seed `20261120`. Representation version `std-v2/rdkit-2026.09.2+feat-v2`. |
| Split universe | 1,510 drugs, 203,414 documented pairs |
| `recorded_fingerprint` | `cdbee9b274c86a9ebd6a600172c203ebbd67e68f7ac5a6618e0d52257af382d4` |
| Primary data sources | DDInter 2.0 (CC BY-NC-SA 4.0, non-commercial), FDA CYP tables (public domain), RxNorm/RxClass, PubChem, ChEMBL v37, Stockley's 9th ed. (derived triples + page citations only), Veith CYP3A4 screen (licence noted as unconfirmed in commit `d34b827`) |

### 1.4 Existing model checkpoints (verified present)

| Directory | Contents | What it is |
|---|---|---|
| `models/p1-chembl-cyp3a4-v1` | `model.joblib`, `metadata.json`, `evaluation.json`, `curation.json`, `coverage.json`, `model_comparison.csv`, 2 PNGs | P1 CYP3A4 property model, ChEMBL-scale |
| `models/p1-chembl-v37-api-r2-cyp3a4` | same shape | CYP3A4, API run r2 |
| `models/p1-chembl-v37-api-r2-cyp3a4-svm` | same shape | SVM variant |
| `models/p1-chembl-v37-api-r2-cyp2d6` | same shape | CYP2D6, API run r2 |
| `models/p1-chembl-v37-api-r2-cyp2d6-svm` | same shape | SVM variant |
| `models/drug-groups-v1` | `model.joblib`, `evaluation.json`, `split_manifest.csv`, `test_predictions.csv` | drug-group classifier |
| `models/drug-groups-xgb{,-control,-deep,-deep-control}` | `evaluation.json`, `test_predictions.csv` | XGBoost drug-group variants + controls |
| `models/drug-groups-rerun` | `evaluation.json`, `split_manifest.csv`, `test_predictions.csv` | reproduction run |
| `models/direct-ddi-followup` | `butina/`, `fpident/`, `benchmark.json`, `examples.json`, `external.json`, `external_pairs.csv`, `manifest.json` | direct-DDI follow-up |
| `reports/p1-chembl-v37-api-r1-defective/` | retained | **a run kept and labelled defective** — good practice |

The 12 P2 XGBoost boosters + 12 calibrator/metadata pickles (~47 MB) referenced in `.gitignore` are committed deliberately: *"Retraining (`runner final`) would overwrite results/ and has not been shown to reproduce them bit for bit."* That is an honest and correct conservatism, but see Finding E-6.

### 1.5 Running processes (verified at audit time)

| PID | Process | Assessment |
|---|---|---|
| 97169 | `pytest tests/test_ddiplus.py -q` under `scratchpad/plus_venv` | teammate's active test run |
| 96910 | `python -B -m ddiplus` | the Morgan-DDI+ web app, port 8100 |
| 865 | `uvicorn server:app --port 2525` | unrelated |
| 73190, 22897 | `http.server` on 8793 / 4173 | unrelated |

**Finding B-3 (unverifiable claim).** The audit brief states a model training process is underway and expected to take ~25 hours. **I could find no such process on this machine.** `ps aux` shows no training job, no GPU/XGBoost/torch training process, and no training log being appended. The only project processes are a pytest run and the web app. The training is therefore either (a) running on another machine, (b) not yet started, or (c) already finished. I record this as *unverified* and attribute no credit to it. `PHASE_2_AUDIT_CHECKLIST.md` §C specifies exactly what must be produced for it to be auditable.

### 1.6 Verification I performed

| Check | Result |
|---|---|
| Core scientific test suite (`test_contracts`, `test_metrics`, `test_splits`, `test_negatives`, `test_tiering`, `test_engine`) | **415 passed, 0 failed, 38.5 s** |
| **Full suite** (all 46 files except `test_ddiplus.py`, which a teammate was running concurrently) | **1,107 passed, 124 skipped, 0 failed, 2 warnings, 150.7 s** |
| Do tests reproduce the committed manifest from the live store? | **Yes** — test output independently printed S0/S1/S2 pair counts and realised prevalences matching `splits/v1/manifest.json` |
| B1 baseline figures in `RESULTS.md` vs `results/baselines_ci_v1.csv` | **Exact match**: S0/butina/controlled 0.795464; S0/fpident 0.807179; S1/butina 0.733586; S1/fpident 0.7494; all six S2 rows exactly 0.500 with CI [0.500, 0.500] |
| P2−B1 paired deltas in `RESULTS.md` vs `results/p2_paired_v1.csv` | **Exact match**: S0/butina/controlled seeds 0/1/2 = −0.0477 [−0.0798, −0.0167], −0.0560 [−0.0872, −0.0264], −0.0453 [−0.0761, −0.0149] |
| Abstention rates vs `results/p2_abstention_v1.json` | **Exact match**: S0 0.0 with `min_pair_tanimoto` 1.0; S1/butina 0.343739 |
| P2 chosen config | `results/p2_chosen_config.json`: radius 2, max_depth 6, lr 0.1, mean val AUPRC 0.387788 — selected on validation, consistent with the pre-registration |

**This is the most important positive finding of the audit:** the documentation is faithful to the artifacts. I attempted to catch the project overstating itself and failed. Every number I spot-checked was where it said it was, with the value it said it had. Most projects fail this test.

### 1.7 What I could not inspect

- The in-flight training (§1.5, Finding B-3).
- `data/raw/` DDInter and ChEMBL source downloads (gitignored; not present as a tree I enumerated).
- The Stockley's book text and the `data/literature` Chroma index contents (licensed, correctly excluded).
- `DECISIONS.md` in full (153 KB); I read targeted sections only.
- `test_ddiplus.py` results (a teammate's run was in progress; I avoided contention).
- The full `webapp/`, `ui/`, `deployment/`, `crosswalk/` trees in detail.
- Whether `394f508`'s artifacts byte-match the current branch's.

---

## 2. The actual system

### 2.1 Problem and framing

**Problem.** Interaction checkers are lookup tables. For a drug pair nobody has studied — a newly approved drug, or two drugs never co-prescribed in a studied cohort — they return nothing, and nothing is indistinguishable from safe. The project's response is to route each pair through whichever evidence path its data supports, and to tag every emitted claim with how good that evidence is.

**Importance.** Real. Under-documented combinations are a genuine clinical blind spot and the "absence of record = absence of risk" conflation is a known harm pattern. The problem is well chosen.

**The four paths** (from `CLAUDE.md`, and the single best conceptual contribution in the project):

| Path | Pair documented? | Properties retrievable? | Route | Tier |
|---|---|---|---|---|
| A | yes | — | D2 returns the record | 1 |
| B | no | yes | R2 reasons over **retrieved** premises; no prediction fires | 2 |
| C | no | no | P1 predicts properties, R2 reasons over them | 3 |
| D | no | no structure either | rules may still fire, else abstain | 3 / abstain |

Separating "is the *pair* documented?" from "is the *drug* characterised?" is genuinely clarifying, and `CLAUDE.md` is right that Path B — both drugs fully characterised, pair simply never studied — is the common case and the one the ML-centric literature skips past. This is a conceptual contribution, though an organisational rather than a scientific one.

### 2.2 Architecture

```mermaid
graph TD
    subgraph L0["L0 — contracts (imports nothing)"]
        REC["records.py<br/>Drug, PropertyClaim, Provenance,<br/>DocumentedInteraction, RuleFinding,<br/>PairPrediction, Claim, ReconciledPair"]
    end

    subgraph D["Data layer"]
        D1["D1 registry<br/>name → Drug"]
        D2["D2 interactions<br/>pair_key → DocumentedInteraction"]
        D3["D3 properties<br/>drug_key → DrugProperties"]
        D4["D4 chemistry<br/>SMILES → Representation"]
        STD["chem/standardize.py<br/>PURE, rdkit only"]
    end

    subgraph E["Evaluation harness (ships before models)"]
        E1["E1 splits<br/>S0/S1/S2 × butina/fpident"]
        E2["E2 negatives<br/>exhaustive eval / degree-matched train"]
        E3["E3 baselines<br/>B1 degree, B2 analogue, SETBIT, CLSDEG"]
        E4["E4 metrics<br/>clustered + paired bootstrap"]
    end

    subgraph M["Models"]
        P1["P1 property model<br/>→ PropertyClaim[]"]
        P2["P2 pairwise<br/>XGBoost on ECFP4+desc"]
        DOM["domain.py<br/>Tanimoto applicability"]
    end

    subgraph R["Reasoning"]
        R1["R1 rule base<br/>~19 YAML templates"]
        R2["R2 engine<br/>claims+templates → RuleFinding[]"]
    end

    subgraph X["Reconciliation + output"]
        X1["X1 reconciler<br/>ONLY assigner of tier"]
        X2["X2 report"]
    end

    subgraph PLUS["ddiplus — OUT OF CORE SCOPE per CLAUDE.md"]
        LIT["literature.py RAG"]
        NAR["narrate.py BioMistral"]
        SUP["supplement.py DrugBank"]
        DIG["digest.py / summarise.py"]
    end

    REC --> D1 & D2 & D3 & D4
    STD --> D1 & D4
    D1 --> D2 & D3 & D4
    D2 --> E1 --> E2 --> E3 --> E4
    D4 --> E3
    D3 & D4 & E1 --> P1
    D2 & D4 & E1 & E2 --> P2
    DOM --> P1 & P2
    R1 --> R2
    D3 & P1 --> R2
    D2 & R2 & P1 & P2 --> X1 --> X2
    X2 --> PLUS
```

**Dependency discipline.** `contracts` imports nothing from `ddi.*`; everything imports contracts; `data/chem/standardize.py` is pure rdkit. `CLAUDE.md` states this is enforced by an import-linter test in CI. The layering is correct and unusually disciplined for a project this size.

**The harness-before-models ordering is the best architectural decision in the project.** E1–E4 were built and frozen before P1/P2 existed. The splits refuse to regenerate (`make splits` fails if they exist); the evaluation pair set is frozen with fingerprints so silent regeneration is *detectable* rather than merely discouraged. This is how you stop yourself from tuning the evaluation to the result, and almost nobody does it.

### 2.3 The four enforced invariants

From `CLAUDE.md`, and I confirmed these are code-enforced rather than conventions (415 passing tests over `test_contracts.py`, `test_tiering.py`):

1. `pair_key` always sorted — one record per unordered pair, enforced at construction.
2. `coverage: "none"` never means absence — it means no record found.
3. **Only X1 assigns `tier`** — no retrieval or prediction module may set one.
4. `confidence` set iff `kind == "predicted"` — DB CHECK constraint plus model validator.

Invariant 3 is the architectural heart of the honesty story and it is genuinely well enforced. Invariant 2 is the one that prevents the project's most dangerous possible bug (reading a missing CYP annotation as "does not involve CYP").

### 2.4 The four permitted negative phrasings

The system may only say: *no interaction record found in the sources searched (listed)*; *no mechanistic route identified from the available properties*; *below the model's reporting threshold*; *outside the model's applicability domain — not assessed*. Never "no interaction", "safe", or "no interaction expected". A test greps rendered output for forbidden phrasings and fails the build (`ddi/phrases.py`, `tests/test_render.py`, `tests/test_demo.py`).

This is a small thing that signals the right instincts throughout. It is also a genuine safety control, not decoration.

### 2.5 What is actually implemented vs. documented

| Component | Implemented | Validated | Notes |
|---|---|---|---|
| L0 contracts | yes | yes (16 tests) | exemplary |
| D1 registry | yes | yes (27 tests) | ambiguity → stop and ask; `dk_unresolved_` keys barred from analysed pairs |
| D2 interactions | yes | yes (12 tests) | records `sources_searched` |
| D3 properties | yes | yes (29 tests) | FDA + Stockley ch.1 T1.2–1.4 |
| D4 chemistry | yes | yes (16 tests) | deterministic fingerprints |
| E1–E4 harness | yes | yes (~106 tests) | best part of the codebase |
| P1 property model | yes | yes | FDA-universe version killed by size control; ChEMBL-scale version works — see §4.2 |
| P2 pairwise | yes | yes | killed by degree baseline — see §4.1 |
| R1 rule base | **partially** | — | **19 rules transcribed; only 3 ever fire** — see Finding S-1 |
| R2 engine | yes | yes (30 tests) | discards partial matches silently, as specified |
| X1 reconciler | yes | yes (29 tests) | sole tier assigner; never averages signals |
| X2 report | yes | yes (18 tests) | phrase guard enforced |
| ddiplus (X3) | yes | yes (29 tests) | **explicitly out of core scope per `CLAUDE.md`** — see Finding S-5 |

**Finding S-1 (scientific, P1) — the rule base is 16% operational.** `reports/RESULTS.md` §1.1 is admirably candid: of 19 rules transcribed from Stockley's ch.1, **3 are active** (R-004 transporter inhibition, R-007 CYP inhibition, R-008 CYP induction). 15 are draft because their premise fields *are not `PropertyClaim` fields and no ingested source populates them* (absorption, protein binding, renal clearance, gut-wall CYP3A). R-019 and R-020–R-023 are `blocked:` because the contract cannot represent direction-of-action (agonist/antagonist) or symmetric additive findings with no perpetrator/victim. R-900 is a closed negative result.

So the "mechanistic reasoning engine" is, operationally, **a CYP inhibition/induction rule plus a transporter rule.** Everything the architecture promises about multi-mechanism reasoning is unexercised. This is the largest honest gap between the system as described and the system as built, and a reviewer will find it immediately. The project's own documentation says so, which is to its credit — but the paper cannot be framed around a mechanistic reasoning engine that runs three rules.

Worse, the blocked rules are blocked by a **contract limitation the project chose**: `PropertyClaim` cannot qualify a target by direction of action, and `RuleFinding` requires a perpetrator and a victim. Pharmacodynamic interactions are overwhelmingly symmetric and direction-qualified. The contract that makes tiering honest also makes most of pharmacology inexpressible. That is a real design tension and the project has not resolved it; it has documented it and moved on.

---

## 3. Technical audit

### 3.1 What is genuinely good

**`ddi/evalh/metrics.py` — the clustered bootstrap.** This is correct, and correct in a way that requires knowing something. Drug pairs are dyadic and not independent; resampling pairs treats ~224,000 correlated observations as independent and yields intervals several times too narrow. The module resamples *drugs* and weights each pair by `mult[a] * mult[b]`, which is the right generalisation of the cluster bootstrap to dyadic data and feeds straight into sklearn's `sample_weight`. The docstring explains why the naive alternative ("keep the pair if both endpoints survive") is wrong — it silently discards roughly `1 − (1−1/e)²` of the sample each iteration. `n_drugs_effective` travels on every result row, so a reader sees that an S2 interval rests on 222 drugs, not 2,583 pairs. And `assert_clustered_is_wider()` exists as a self-check: if the clustered interval is not wider than the naive one, the drug index mapping is broken and the build fails.

I went looking for an error here and did not find one. Minor points in §3.2.

**`paired_clustered_bootstrap`.** The pre-registration was amended on 2026-11-20 — *before* P2 was trained — from "non-overlapping marginal CIs" to a paired difference interval, with the correct reasoning: two marginal intervals of ±0.033 each would require a gap of ~0.066 to separate, i.e. a test that essentially cannot fire, while the models are scored on the *same* pairs so the drug-level noise cancels in the difference. The same resampled drugs and the same weights are applied to both models in each iteration. This is right, and the fact that it was fixed before results existed is exactly what a pre-registration is for.

**`ddi/evalh/negatives.py` — two regimes, never confused.** Evaluation uses **no sampling at all**: every candidate pair is scored minus every recorded pair. The docstring states why: *"A 1:1 test set would sit at 50% prevalence and its AUPRC would look far better than the real ~13% base rate, comparable to nothing."* Realised prevalences are 0.110–0.186 (verified in the test output). Training alone uses degree-matched sampling, declared a convenience.

Equally important: **every recorded pair is excluded from the negative pool regardless of label.** Under `label_major`, Minor/Unknown-only pairs are neither positive nor negative — *"a recorded pair, whatever its grade, is never evidence of absence."* This is precisely the error the Wable & Chimbalkar preprint quantifies in the published literature (they find ~20.9% of conventional "non-interacting" pairs have recorded interactions). This project got it right by construction.

And the two degree functions are deliberately not interchangeable: `degree_full` (all recorded folds) for the sampler, `degree_train` (training pairs only) for B1 — *"Using the full degree there would hand B1 information about the test set."* Naming them apart to prevent the substitution error is good defensive design.

**Leakage auditing in the manifest.** `splits/v1/manifest.json` carries, per grouping and per setting: `groups_spanning_a_split: 0`, `held_out_drugs_appearing_in_a_train_pair: {val: 0, test: 0}`, `held_out_drugs_leaked_examples: []`, `group_pairs_spanning_folds: 0`, plus an `s0_audit_fingerprint`. The split is by *chemical group* (Butina at 0.5, or fingerprint-identity), not by drug, so stereoisomers cannot straddle a fold. Cluster degeneracy is checked (largest Butina cluster 1.32% of drugs, under a declared 20% limit). The S0 fold rule is a documented hash: `sha256('<seed>:s0:<min group>:<max group>')`.

I could not construct a leakage path through E1/E2. The ones I looked for (directed duplicates between lookup store and training set, stereoisomer straddling, val/test negative resampling, degree computed over test folds) are each explicitly closed.

**Retaining a defective run.** `reports/p1-chembl-v37-api-r1-defective/` is kept, named defective, with a README. Most projects delete these.

**The pre-registration itself.** `results/preregistration.md` fixes primary label, primary setting, primary stratum, groupings, seeds, decision metric and comparators before any P2 number existed; states explicitly that *"The honest null is live"* and that *"P2 does not clear chemical analogy" is a publishable replication finding, and is reported in exactly the same detail as a positive result*; and carries three dated amendments plus one clarification, with Amendment 2 **self-declared exploratory** because it was written after abstention rates (which the document itself names as headline numbers) were visible. That is unusually scrupulous. A reviewer will respect it.

### 3.2 Technical weaknesses

**Finding T-1 (minor, P3) — degenerate-resample handling biases intervals slightly.** In both `clustered_bootstrap` and `paired_clustered_bootstrap`, a resample whose kept subset is all-positive or all-negative is `continue`d. Dropping draws conditions the interval on non-degeneracy and will narrow it marginally. With `len(stats) < n_boot // 4` returning NaN, the guard is there, but the discarded draws are not counted in the reported output of `clustered_bootstrap` (`paired_clustered_bootstrap` does report `n_boot_used` — make the marginal version do the same).

**Finding T-2 (minor, P3) — node bootstrap and the within-copy pair problem.** When drug *a* is drawn *k* times, the induced-subgraph interpretation implies pairs among the *k* copies of *a*, which do not exist in the data. `mult[a] * mult[b]` is the standard and defensible node-bootstrap weight, but the estimator is known to be slightly biased for dyadic data for this reason. It is almost certainly immaterial at these sample sizes and in the *paired* statistic it largely cancels. Worth one sentence in a limitations section rather than a change.

**Finding T-3 (minor, P2) — ECE uses equal-width bins.** `calibration()` uses `np.linspace(0, 1, n_bins+1)`. At prevalence 0.11–0.19 nearly all predicted probabilities land in the low bins, so most bins are near-empty and ECE is dominated by one or two bins. Equal-frequency (quantile) bins are the standard fix; report both. The per-bin curve *is* returned, which mitigates this considerably — a reader can see the emptiness.

**Finding T-4 (moderate, P2) — the applicability domain is inert where it matters most, and the project says so.** `README.md` states it plainly: S0 holds out *pairs*, so both endpoints of every S0 test pair are also training drugs, their nearest-training-drug Tanimoto is exactly 1.0, and the S0 abstention rate of 0.0000 *"is a property of how the split is built, not a measurement of chemical coverage."* I verified this in `results/p2_abstention_v1.json`: S0 `min_pair_tanimoto` = 1.0, `median_pair_tanimoto` = 1.0, `n_abstained` = 0. The same mechanism discards 34.4% of S1 and 57.3% of S2 test pairs.

So **no part of the headline (S0) result is guarded by a domain check.** This is disclosed with unusual candour and it is the right disclosure. But it also means the domain machinery — a selling point of the architecture — is untested in the setting the project declared primary. And it raises a sharper question the project does not ask: if the domain check cannot fire on S0, what is it *for*? It is a cold-start safeguard in a system whose declared scope (Amendment 1/2) excludes cold start.

**Finding T-5 (moderate, P1) — `threshold_from_validation` maximises F1 for a screening tool.** The docstring concedes the point: *"recall at fixed precision is defensible for a screening tool."* For a DDI safety screen, F1 weights a missed interaction equal to a false alarm, which is the wrong loss. The choice is declared and applied consistently from validation to test, which is what matters for validity — but it is the wrong objective for the stated application and a clinical reviewer will say so.

**Finding T-6 (moderate, P2) — `ddiplus` label-semantics mismatch feeding the rule engine.** `models/p1-chembl-v37-api-r2-cyp3a4/curation.json` shows the P1 label is derived from ChEMBL target `CHEMBL340`, `activity_type: IC50`, `cutoff_nm: 10000.0`, mapped to `field: cyp_inhibitor`, `rule_value: CYP3A`. Three problems compound:
  - **A 10 µM IC50 cutoff is very loose** for calling a compound a CYP3A4 inhibitor. FDA's `cyp_inhibitor` is a clinically graded in-vivo concept (strong/moderate/weak by AUC ratio). These are not the same predicate, and the model's claims enter `PropertyClaim.field = cyp_inhibitor` alongside FDA claims.
  - **5,312 of 12,326 rows have `Standard Relation: ">"`** — right-censored observations ("no inhibition up to X"). Binarising censored data at a fixed threshold is a known source of label noise and the direction of the bias depends on each assay's top concentration.
  - **Assay heterogeneity is pooled**: 2,348 microsome-format, 1,284 assay-format, 559 tissue-based, 297 cell-based, 24 membrane, 15 organism-based, plus 13 non-human rows (guinea pig, dog, rat) and 2,431 rows with no assay organism. IC50 is not comparable across these formats.

The pipeline is transparent about its inputs — `curation.json` records all of this, with an input SHA-256 — which is why I could find it. But if these claims propagate into R-007/R-008 premises, the rule engine will fire on in-vitro-weak inhibitors as though they were clinical CYP3A inhibitors, and the tier system will label the result Tier 3 with a confidence, which looks like calibrated uncertainty about a clinical claim when it is actually certainty about a different claim. **This is the most serious scientific defect I found that the project has not already named.**

**Finding T-8 (moderate, P1) — 124 tests skip silently, and they are the integration tests.** The full suite reports 1,107 passed and **124 skipped**. Running with `-rs` shows nearly all skips carry the reason *"needs the populated read-only store and the configured model artifacts"* — concentrated in `test_unified_api.py`, `test_unified_parity.py`, `test_unified_ui.py` and `test_mechanism_exploration.py` (the latter: *"Requires the original local inference artifacts"*).

`data/ddi.sqlite` **is** present (157 MB), so the guard is keying on something else — an env var (`DDI_DB`) or a model-artifact path that is unset by default. The consequence is that **the end-to-end integration and parity surface does not run in the default configuration**, and a developer running `make test` sees green while roughly 10% of the suite, including the parity checks between the unified API and the CLI, never executes. Skips that are invisible in the default invocation are functionally equivalent to absent tests. Either make the guard report loudly, document the env setup in `README.md` next to `make test`, or add a CI mode that fails if the integration tests skip.

**Finding T-7 (minor, P3) — 13,798 JSON files.** 97% of the repository's file count is JSON, largely under `.cache/` (gitignored). Fine operationally; worth a note that `.cache/ablation` and `.cache/http` dominate the 838 MB and are not artifacts.

### 3.3 Testing and reliability

| Dimension | Assessment |
|---|---|
| Unit tests | **Strong.** ~800 test functions, 46 files; 1,107 pass, 0 fail. Contracts, splits, negatives, metrics, tiering, engine all heavily covered. |
| Integration tests | **Present but not running by default.** `test_integration.py`, `test_smoke.py`, `test_unified_api.py`, `test_unified_parity.py` exist, but 124 tests skip for want of store/artifact configuration — see Finding T-8. |
| End-to-end | **Present and distinctive.** `scripts/demo.py` / `make demo` runs eight fixed pairs through `ddi check`, verifies each outcome before showing it, and **fails on drift or on any forbidden phrasing**. This is a regression test on scientific output, not just code. |
| Determinism | **Checked explicitly.** `results/p1-gate-gain/SUMMARY.md`: *"for all 20 runs, emitted count, accepted precision, precision lower bound, AP-gain lower bound and the gate decision equal the committed per_seed.csv"*. `results/ablation_reproduction_check_v1.csv` exists. |
| Reproducibility | **Good within the harness, weak at the edges.** Splits frozen with fingerprints; seeds recorded; input SHA-256 in `metadata.json`. But: no `v1.0-measured` tag (B-1); `ddiplus` unversioned (B-2); P2 boosters committed *because* retraining was never shown to reproduce bit-for-bit (E-6). |
| Edge cases | Well covered in contracts (`dk_unresolved_`, mixtures, ambiguity, biologics bypassing the structure path). |
| Failure handling | `point_metrics` returns NaN rather than raising on degenerate strata — correct choice, documented. |

**Software correctness and scientific validity are clearly distinguished here, and that distinction is the project's own.** The tests verify the code does what the contract says. They do not — and are not claimed to — verify that a fired rule is pharmacologically correct. `rules/pk_rules.v1.yaml`'s header records that *a pharmacologist has not yet verified the mechanism/exception pairings*, and `PropertyClaim.needs_review` exists so curated rows awaiting expert sign-off are always rendered as such. The project knows the difference. That is rarer than it should be.

---

## 4. Existing experimental results

### 4.1 P2 — pairwise structure model (the headline)

**Setup.** XGBoost over both drugs' ECFP4 fingerprints and descriptors; order-invariant; trained on degree-matched negatives; 3 seeds; scored exhaustively on test at natural prevalence. Config selected on validation: radius 2, max_depth 6, lr 0.1 (val AUPRC 0.387788).

**Result (verified against `results/p2_paired_v1.csv`, `results/baselines_ci_v1.csv`):**

| setting | grouping | n pairs | P2 [95% CI] | B1 | P2 − B1, seeds 0/1/2 |
|---|---|---:|---|---:|---|
| **S0** (exploratory primary) | butina | 48,743 | 0.748 [0.724, 0.770] | **0.795** | −0.048 [−0.080, −0.017]; −0.056 [−0.087, −0.026]; −0.045 [−0.076, −0.015] |
| **S0** | fpident | 51,232 | 0.773 [0.752, 0.794] | **0.807** | −0.034 [−0.062, −0.004]; −0.031 [−0.059, −0.002]; −0.035 [−0.062, −0.005] |
| **S1** (preregistered primary) | butina | 92,874 | 0.674 [0.633, 0.715] | 0.723 | −0.049 [−0.098, −0.002]; −0.023 [−0.070, +0.021]; −0.040 [−0.090, +0.005] |
| **S1** | fpident | 102,290 | 0.735 [0.703, 0.766] | 0.749 | −0.014 [−0.058, +0.024]; −0.018 [−0.064, +0.023]; −0.012 [−0.057, +0.026] |
| S2 | butina | 6,540 | 0.625 [0.552, 0.700] | **0.500 by construction** | +0.125; +0.129; +0.126 |
| S2 | fpident | 7,614 | 0.681 [0.621, 0.738] | **0.500 by construction** | +0.181; +0.157; +0.169 |

**What this establishes.**
- On S0, a baseline that sees **no chemistry at all** — it counts how many recorded partners each drug has — outranks the structure model in all 18 cells (3 strata × 2 groupings × 3 seeds), with the interval entirely below zero in all 12 `full` and `controlled` cells.
- On S1, P2 never clears B1 with an interval excluding zero in any cell, and is below B1 on `controlled` in both groupings and all seeds. P2 − B2 is negative in all six S1/controlled cells, five excluding zero.
- On S2, P2 beats B1 by +0.125 to +0.181 — and this **tests nothing**, because B1 is exactly 0.500 there by construction. The project says so explicitly and refuses to claim it.
- P2 does clear the SETBIT size control in all 108 cells, which rules out "P2 is only a size detector" and, as `RESULTS.md` correctly notes, *"nothing more"* — P2's descriptors already include molecular size.

**What this does not establish, and the project's framing overreaches on.** `RESULTS.md` §2.3 draws the implication: *"a structure-based DDI result reported without a per-drug degree baseline cannot separate learned chemistry from drug promiscuity."* The document is careful to add that these statements *"make no claim about any specific published study."* Good. But the paper's research claim as stated in `CLAUDE.md` — *"how much of reported structure-based DDI performance survives degree-matched negatives and drug-disjoint evaluation"* — is a claim about reported performance, and **this experiment cannot support it, because no reported model was run.** See Finding E-1.

### 4.2 P1 — property prediction. Two eras, opposite results.

**Era 1 — FDA universe (227 drugs). Killed by molecular size.** Per `reports/p1_cyp3a.md` via `RESULTS.md` §2.1: median drug's nearest neighbour at Tanimoto 0.282; only 102/227 have any neighbour ≥ 0.3. A **size-only (set-bit count) control equals or beats P1 in 8 of 8 strata** (beats in 6, ties in 2). No stratum beats the nearest-analogue baseline with a paired interval excluding zero in any domain mode. Reading: *"the universe is too sparse to support a structure-based property model. That is a finding about the data, not the classifier."* Correct and well controlled.

**Era 2 — ChEMBL scale (~9,900 compounds). Structure works.** This is the project's strongest positive evidence and it is *newer* than `RESULTS.md`. From `models/p1-chembl-v37-api-r2-*/model_comparison.csv`:

| endpoint | split | model | n | prev | AUROC | AUPRC | AP gain over descriptor [95% CI] |
|---|---|---|---:|---:|---:|---:|---|
| CYP3A4 | compound | random_forest | 1,356 | 0.398 | **0.8495** | 0.7966 | +[0.157, 0.288] |
| CYP3A4 | compound | descriptor-only | 1,356 | 0.398 | 0.6699 | 0.5761 | — |
| CYP3A4 | **scaffold** | random_forest | 1,286 | 0.415 | **0.8449** | 0.8111 | +[0.145, 0.279] |
| CYP3A4 | **patent_source** | random_forest | 599 | 0.456 | **0.6507** | 0.6071 | **[−0.110, +0.091]** |
| CYP3A4 | patent_source | descriptor-only | 599 | 0.456 | 0.7057 | 0.5920 | — |
| CYP2D6 | compound | random_forest | 828 | 0.255 | **0.8877** | 0.7995 | — |
| CYP2D6 | compound | descriptor-only | 828 | 0.255 | 0.7476 | 0.4888 | — |

**Three things here matter.**

1. **The sparse-universe diagnosis was right and acting on it worked.** Enlarging the labelled universe from 227 FDA-characterised drugs to ~9,900 ChEMBL compounds turns a null into AUROC 0.85 with the descriptor control decisively beaten. This is a correctly diagnosed problem, a correct remedy, and a measured gain. It is the best scientific work in the project.

2. **It survives scaffold-disjoint splitting** (0.8449 vs 0.8495) — so it is not scaffold memorisation.

3. **It collapses under the hardest split, and the control is not beaten there.** Under `patent_source` (source-disjoint), RF falls to 0.6507 — *below* the descriptor-only model's 0.7057 — and the paired AP-gain interval **spans zero: [−0.110, +0.091]**. In-domain it is worse still (RF 0.6130 vs descriptor 0.7229). The same pattern as P2: under the most realistic generalisation test, the structure model loses its advantage over a near-trivial control. The team measured this and committed it. Nobody made them.

**Finding E-2 (P1).** The `patent_source` collapse is not in `reports/RESULTS.md` (which predates this work) and is not, as far as I can see, reported in `docs/REPORT.md` either. It is the single most important number in the ChEMBL P1 work and it belongs in the headline, not in a CSV. If the paper reports 0.85 without 0.65, that is selective reporting — and the project's own standards forbid it.

### 4.3 The P1 admission gate — exemplary

`results/p1-gate-multiseed/SUMMARY.md` defines a five-criterion pre-specified gate for admitting a P1 model into the system: a validation threshold exists, ≥15 in-domain emissions, precision ≥ 0.75, bootstrap precision lower bound ≥ 0.65, and a paired AP gain over the descriptor model with lower bound > 0. Run across five fixed-in-advance seeds, none dropped:

- **CYP3A4: passes 5 of 5.** Precision 0.752–0.885; lower bound 0.688–0.816.
- **CYP2D6: passes 1 of 5.** Fails on the precision lower bound at three seeds, and at seed 20261126 *nothing was emitted at all* because no validation threshold met the precision/support requirement.
- Conclusion as written: *"The CYP2D6 decision is therefore split-sensitive. The committed not-admitted outcome is the result on 4 of 5 splits."*

A gate that excludes the team's own model, reported with the seed at which it would have passed, is the behaviour of a group that wants the right answer rather than a good one. This is the strongest single piece of evidence about the project's scientific character.

### 4.4 ddiplus (Morgan-DDI+) results

| Eval | Result | Assessment |
|---|---|---|
| `rag_eval.json` | Right monograph found 90.8% → 99.9%; non-documented pairs wrongly given context 53.5% → 4.5%; typo recall 49.2% → 85.2%; class-pair reach 28.5% → 100% | Real engineering gain. **But `docs/REPORT.md` itself warns** the 813 positives come from Stockley monograph *titles* and the retriever reads titles, so 99.9% partly measures "finds the monograph whose title it just read". That self-criticism is correct and should be in any write-up. |
| `llm_eval.json` | BioMistral empty reply in 23/23 runs with the original prompt; after redesign, 59.7% shown as rewrite, 40.3% as verbatim quote, **0 unsupported sentences shown** | A grounding filter that provably admits nothing unsupported is a decent engineering result. The headline is a diagnosis of a broken integration, not a research finding. |
| `supplement_eval.json` | **Documented reach 0.764 → 0.891 (union). Mechanism reach: Morgan rules 0.117 vs DrugBank annotated routes 0.583. Enzyme recall: rules 0.386 (precision 0.944) vs DrugBank 0.818 (precision 0.931)** | **This is a problem for the project's thesis.** See Finding E-3. |
| `summary_eval.json` | 31 sentences, 90.3% BioMistral-written, mean 66 words, 0 ungrounded, 0 incomplete shown | Fine. |

**Finding E-3 (scientific, P0) — the rule engine is outperformed by lookup.** On 132 CYP-checkable pairs, the Stockley-derived rule engine identifies the enzyme route with recall 0.386; simply reading DrugBank's annotated enzyme/transporter routes achieves recall 0.818 at equal precision (0.931 vs 0.944). Mechanism reach across all 813 pairs: 11.7% for rules, 58.3% for DrugBank annotations.

If the mechanistic route's value proposition is "derive a mechanism where none is documented", and a different *retrieval* source documents five times as many mechanisms at the same precision, then the rule engine's remaining niche is only those pairs no database annotates — which is exactly the population where its premises are also missing (Finding S-1: 15 of 19 rules have no data source). The project's own measurement undercuts the mechanistic-reasoning contribution. To its credit, it published the number and shows DrugBank *beside* the tiers rather than suppressing it.

Note also a circularity risk: the "right/wrong/silent" adjudication is against DrugBank's own annotations as ground truth, while DrugBank is also the supplement's source. The supplement is being scored against itself. The 0.818 recall is therefore an upper bound on nothing in particular.

**Finding S-5 (scope, P1).** `CLAUDE.md` states: *"X3 (RAG + LLM explanation) is **out of the core plan**. The system must be complete and demonstrable with no LLM in the path."* and lists *"the RAG/LLM explanation layer"* under **Out of scope**. `ddiplus/` is precisely that layer: a Chroma RAG over Stockley's text, a BioMistral narrator, a DrugBank supplement, and an LLM-written opening summary — ~1,900 LOC plus a web app, built in the last two days of the audit window, on a project with *"~45–50 person-days total. There is no slack."*

This is the clearest scope-discipline failure in the project, and it is a failure against the project's own explicit constraint. `README_PLUS.md` argues each addition was measured before being kept, which is true and is not the issue. The issue is that the measured additions are to a layer the project declared out of scope while 15 of 19 rules have no data source, the `patent_source` collapse is unreported, and the central claim has been scooped. The opportunity cost is the problem.

### 4.5 Methods findings (§3 of `RESULTS.md`) — the most defensible research content

**(a) B1 is structurally 0.500 on S2.** Under S2 both endpoints are held out, so each has training degree 0, so B1 is 0 for every pair, so AUROC is exactly 0.500 with interval [0.500, 0.500]. I verified all six S2 rows in `results/baselines_ci_v1.csv` are exactly 0.5. **Consequence: on drug-disjoint evaluation, "beats the degree baseline" is satisfied by any score with AUROC above 0.5.** A group-level popularity control (the project uses CLSDEG, mean training degree of ATC-class-sharing drugs) is required in its place.

This is a clean, correct, checkable, and genuinely useful observation about an evaluation protocol in active use. It is my pick for the most publishable single item in the project.

**(b) Degree matching cannot be satisfied at the top of the degree distribution.** Per `reports/eval_pairs_build.txt` and `results/b1_sampler_check_v1.csv`, the supply of unrecorded within-decile pairs falls short of the endpoint slots demanded **from decile 4 upward** — at decile 9, 415 available against 41,687 demanded (butina). The sampler compensates by widening its degree window, and the residual leakage is then *measured* by scoring training positives against their matched negatives with B1: deciles 1–6 give 0.4905–0.5073 (matching holds), decile 7 0.524–0.548, decile 8 0.6149–0.6465, decile 9 0.7127–0.7828 (matching fails). Hence the `controlled` stratum at decile ≤ 7.

This is an *arithmetic impossibility result* about degree-matched negative sampling in dense interaction graphs, with a diagnostic that tells you where it breaks. I have not seen it stated this cleanly elsewhere. It is a real contribution and it is currently buried in §3.2 of an internal results document.

**(c) The `controlled` stratum controls training, not test.** The pre-registration is explicit: *"It controls the confound P2 could have learned from its training data. It does not make the test set degree-free: test negatives are every unrecorded pair, so B1 still scores 0.73–0.81 inside `controlled`. That signal is real — hubs do interact more — and removing it would make the evaluation unrealistic rather than cleaner."* Correct reasoning, correctly scoped.

**(d) R2 odds ratios.** Because R2 makes no claim when silent, it has no AUROC; instead a Mantel-Haenszel OR within B1 deciles. All eight S0/S1 intervals exclude 1 (ORs 4.88–8.41 on 83–1,820 fired pairs). Honestly caveated as *"overlap with DDInter's labels, not accuracy"*.

### 4.6 The deepest methodological problem, which the project circles but does not confront

**Finding E-4 (scientific, P0).** 203,414 documented pairs over 1,510 drugs gives mean degree ~270 — roughly 18% of all possible pairs are documented, and the manifest's `degree_by_fold` shows median training degree 251 (butina). In a graph this dense, with negatives defined as *unrecorded*, the target variable is substantially **"has this pair been studied and written up?"** rather than "does this pair interact?".

The project acknowledges the positive-unlabeled nature in the right places (`coverage: "none"` never means absence; the four permitted negative phrasings; `sources_searched`). But its headline metric is AUROC against unrecorded-as-negative, and under that metric B1's 0.795 has a reading the project does not adopt: **a well-studied drug has many recorded interactions, so degree predicts the label because degree predicts documentation.** `RESULTS.md` asserts the alternative — *"hubs do interact more — that signal is real"* — but offers no evidence to separate "hubs interact more" from "hubs are studied more". Those are different claims with different consequences, and the entire P2-vs-B1 comparison turns on which is true.

This matters for the paper in a specific way: if B1 beats P2 because degree encodes documentation propensity, then the finding is not "structure-based DDI prediction is weaker than reported" but "DDI benchmarks built from database records measure documentation, and any model is scored against a confounded target". The second claim is larger, more interesting, and better supported by the project's own evidence — including the PD finding (§2.4 of `RESULTS.md`) that **475 of 496 cross-flag pharmacodynamic pairs (96%) are already documented**, i.e. mechanistically obvious interactions are exactly the ones that get written down. That is direct evidence that documentation follows obviousness.

The project has the data to attack this and has not. See `EXPERIMENTAL_GAP_ANALYSIS.md` for the experiment (G-4) that would.

---

## 5. Literature and novelty

Full treatment with verified citations in `LITERATURE_REVIEW.md`. Summary of the decisive findings:

**5.1 The core claim has been independently preprinted.**

Wable, S. & Chimbalkar, S. *"Structure-Based Drug–Drug Interaction Prediction from Morgan Fingerprints: A Degree-Controlled and Cold-Start Evaluation of a Random Forest Baseline."* Research Square, posted **23 October 2026**. DOI `10.21203/rs.3.rs-11400981/v1`. CC BY 4.0. Preprint, not peer reviewed. 57 views at time of audit. **Different authors — this is not the team's own work.**

Verified abstract content: they show *"a common negative-sampling protocol, which screens random negatives only against the sampled positives, labels 20.9 ± 0.8% of its 'non-interacting' pairs with recorded interactions"*; build balanced benchmarks of 17,522 pairs with random vs degree-matched negatives; find that on random negatives *"a control that uses only drug identity, with no chemistry, reaches ROC-AUC 0.758, comparable to Random Forests on fingerprints (0.753–0.768)"*; and on the degree-matched benchmark *"the control falls to or below chance, the original concatenated-fingerprint model drops to AUC 0.572"*, with 0.615 when both drugs are unseen. DrugBank-derived, 1,701 drugs. Also ships a Streamlit prototype with an explicit "uncertain" output.

This is the same research question, the same instrument class (Morgan/ECFP fingerprints), the same two controls in spirit (a no-chemistry identity/degree control, and a cold-start setting), and a compatible conclusion — published six weeks before this audit.

**Morgan-DDI is not scooped outright, and the differences are real and favour it:**

| Dimension | Wable & Chimbalkar (Oct 2026) | Morgan-DDI | Who is stronger |
|---|---|---|---|
| Test-set construction | **Balanced**, 17,522 pairs (1:1) | **Exhaustive**, natural prevalence 0.110–0.186, 6.5k–240k pairs | Morgan-DDI, decisively. A balanced test set is the flaw `negatives.py` was written to avoid. |
| No-chemistry control | drug-identity only | **B1 training-degree**, plus B2 nearest-analogue, SETBIT size, CLSDEG class-popularity | Morgan-DDI |
| Headline relation | structure model *weakens* under degree matching (0.572) | degree baseline **beats** structure model at natural prevalence (0.795 vs 0.748) | Morgan-DDI — a stronger and different claim |
| Uncertainty | not evident from abstract | drug-level clustered bootstrap, paired differences, 3 seeds | Morgan-DDI |
| Pre-registration | none evident | yes, with dated amendments and self-declared exploratory status | Morgan-DDI |
| S2 baseline degeneracy | not addressed | identified and quantified | **Morgan-DDI only** |
| Degree-matching supply failure | not addressed | identified and quantified per decile | **Morgan-DDI only** |
| Model class | Random Forest | XGBoost | equivalent; both weak vs literature |
| Data | DrugBank-derived, 1,701 drugs | DDInter 2.0, 1,510 drugs | comparable |
| Mechanistic rule route, tiering | none | yes | Morgan-DDI only (but see S-1, E-3) |
| Peer review | preprint | unpublished | tie |

**Consequence for the paper.** "Structure-based DDI performance does not survive degree control" can no longer be presented as a new finding; it must be presented as **independent concurrent confirmation, with a stronger evaluation design**, citing Wable & Chimbalkar. That is a legitimate and publishable posture — concurrent replication with a better protocol has value — but it is a demotion from the framing in `CLAUDE.md`, and the team must make the change themselves before a reviewer makes it for them.

**5.2 The split taxonomy is prior art, and the relevant benchmark omits exactly this project's control.**

Shen, Z., Zhou, M., Zhang, Y. & Yao, Q. *"Benchmarking drug–drug interaction prediction methods: a perspective of distribution changes"* (**DDI-Ben**). *Bioinformatics* **41**(11), btaf569, November 2025. DOI `10.1093/bioinformatics/btaf569`. Peer reviewed. Code: `github.com/LARS-research/DDI-Bench`.

Verified: DDI-Ben defines **S1 (one drug unseen) and S2 (both drugs unseen)** and does **not** define S0. It uses a cluster-based drug split (similarity threshold, connected components, clusters assigned to known/new) — structurally the same device as this project's Butina grouping. It benchmarks ten methods (MLP, MSTE, Decagon, SSI-DDI, MRCGNN, EmerGNN, SAGAN, TIGER, TextDDI, DDI-GPT) on DrugBank (86 types) and TWOSIDES (209 types). Finding: *"most existing approaches suffer substantial performance degradation under distribution changes"*; LLM-based methods most robust.

Two things follow, and they cut in opposite directions:

- **Against novelty:** the S1/S2 taxonomy, the cluster-based drug-disjoint split, and the "structure models degrade under realistic splits" conclusion are all prior, peer-reviewed art. Morgan-DDI's S0/S1/S2 framing is not new.
- **For novelty:** DDI-Ben frames the task as **multiclass/multilabel interaction-type prediction**, so it has no negative-sampling step at all, and the subagent's verbatim search of its body found none of "negative", "uniform", "degree-matched" or "degree-controlled". **It includes no degree, popularity or node-degree baseline among its ten methods.** Drug-frequency and drug-usage appear only as *split strategies*, not controls.

So the most relevant peer-reviewed benchmark in the field (a) establishes the splits as standard and (b) **does not control for degree**. The gap Morgan-DDI addresses is genuinely open in the peer-reviewed literature — it has merely been filled, first, by an unreviewed preprint.

**5.3 The foil is real but was not run.**

Ryu, J. Y., Kim, H. U. & Lee, S. Y. *"Deep learning improves prediction of drug–drug and drug–food interactions."* **PNAS**, 2018. PMID 29666228. DeepDDI predicts 86 DDI types at **mean accuracy 92.4%** on a DrugBank gold standard of 192,284 DDIs over 191,878 drug pairs, using a structural similarity profile (SSP) + PCA + feed-forward network.

This is the archetype of the performance level Morgan-DDI argues is inflated. But **Morgan-DDI never ran DeepDDI, SSP features, or any published architecture.** See Finding E-1.

**5.4 Novelty classification of each claimed contribution**

| # | Claimed contribution | Classification | Reasoning |
|---|---|---|---|
| 1 | Structure-based DDI performance collapses under degree-matched negatives + drug-disjoint splits | **Incremental / concurrent replication** | Independently preprinted Oct 2026 (Wable & Chimbalkar); directionally prior in DDI-Ben. Morgan-DDI's version is methodologically stronger. |
| 2 | **B1 degree baseline is structurally 0.500 on drug-disjoint (S2) splits, so "beats degree" is vacuous there; a group-level popularity control is required** | **Genuinely novel (narrow)** | Clean, checkable, consequential for protocol design. Not in DDI-Ben, not in the preprint. My pick for the strongest item. |
| 3 | **Degree-matched negative sampling is arithmetically unsatisfiable above ~80th degree percentile in dense graphs, with a per-decile diagnostic** | **Genuinely novel (narrow)** | Constructive impossibility result + measurable diagnostic. Not seen elsewhere. |
| 4 | Exhaustive natural-prevalence evaluation showing degree *beats* structure (not merely matches) | **Meaningful methodological extension** | Stronger design than the preprint's balanced benchmarks; the relation it establishes is different and sharper. |
| 5 | Four-path routing (documented pair vs characterised drug as independent axes) | **Engineering / conceptual contribution** | Clarifying and useful; not a scientific result. |
| 6 | Provenance-tagged tiering where only X1 assigns a tier | **Engineering contribution** | Well executed. The literature search found rule-level traceability and grounding checks in prior work but **no comparable tier taxonomy**, so there is modest novelty in the design. Not a research result on its own. |
| 7 | Mechanistic rule engine extending reasoning to undocumented pairs | **Not a meaningful contribution as it stands** | 3 of 19 rules fire (S-1); outperformed 0.818 vs 0.386 recall by DrugBank lookup (E-3). |
| 8 | P1 property prediction at ChEMBL scale (CYP3A4 AUROC 0.849) | **New application of existing techniques** | CYP inhibition QSAR is a mature field (CypRules 2015, CYPlebrity 2021). The rigorous admission gate is the distinctive part, not the model. |
| 9 | The P1 admission gate (5 pre-specified criteria, multi-seed) | **Meaningful methodological extension** | Genuinely good practice; publishable as part of a methods paper, not alone. |
| 10 | PD route closed: 96% of cross-flag PD pairs already documented | **Genuinely novel (narrow), and under-exploited** | Direct evidence that documentation follows mechanistic obviousness. Supports the E-4 reframing. |
| 11 | ddiplus RAG / BioMistral / DrugBank supplement | **Engineering contribution** | Out of declared scope (S-5); the BioMistral result is a negative integration finding. |

**Be skeptical of the combination argument.** The project does not make it, to its credit. But if a draft ever argues that retrieval + rules + property prediction + pairwise ML + tiering together constitute novelty, that argument will fail. Items 2, 3, 4 and 10 are the contribution. Everything else is scaffolding, however well built.

---

## 6. Scientific validity — the gaps that decide the paper

Full matrix in `EXPERIMENTAL_GAP_ANALYSIS.md`. The four that matter:

**Finding E-1 (P0) — no published model was reimplemented. This is the decisive gap.**
The claim is about *reported* performance. The evidence is about *this team's* XGBoost-on-ECFP4. A reviewer will say: *"SOTA DDI models are GNNs over molecular graphs with knowledge-graph context. You showed a weak feature-based model loses to a degree baseline. That is a statement about your model."* The project cannot answer this today. Until at least one published architecture is run inside this harness, the replication claim is unsupported and the paper is rejectable on that ground alone. DDI-Ben's public code (`LARS-research/DDI-Bench`) makes this tractable.

**Finding E-4 (P0) — documentation confound not separated from pharmacology.** §4.6. The project asserts "hubs do interact more" without evidence, while its own PD finding (96% of mechanistically obvious pairs already documented) argues the other way.

**Finding E-5 (P1) — no external validation set.** Everything is DDInter 2.0. DDInter's own interactions were NLP-extracted from PubMed (per the NAR 2024 paper), so the label set carries the literature's attention bias — the exact confound at issue. A held-out evaluation on an independently curated source (an FDA label-derived set, a temporal holdout of newly added DDInter 2.0 records, or DrugBank) is required before any generalisation claim. `models/direct-ddi-followup/external.json` and `external_pairs.csv` exist and may be a start; I did not verify their provenance.

**Finding E-6 (P1) — the committed models are not reproducible from source.** `.gitignore` states retraining *"has not been shown to reproduce them bit for bit"*, which is why the boosters are committed. Conservative and honest, but it means the P2 result cannot be regenerated from code and data — only re-read from pickles. For a paper whose contribution is evaluation rigour, that is a conspicuous hole. Pin versions, fix seeds through XGBoost, and demonstrate a byte-identical or metric-identical retrain.

**Also missing:** no temporal split (the realistic deployment setting, and DDI-Ben explicitly notes existing datasets lack approval dates); no error analysis of which pairs P2 gets right that B1 gets wrong (the obvious next question, and the one that would show whether there is *any* chemistry signal orthogonal to degree); no sensitivity analysis on the Butina cutoff (0.5 chosen, 0.4–0.8 profiled in the manifest but not propagated to results); no inter-rater or pharmacologist validation of a single rule firing.

---

## 7. What is genuinely good

Ranked by how much it would impress a hostile expert.

1. **The pre-registration, with its amendment discipline.** Primary setting, stratum, label, seeds, metric and comparators fixed before results; the honest null declared live; Amendment 2 **self-labelled exploratory** because abstention rates (named in the document as headline numbers) had been seen. Technically impressive: no. Scientifically meaningful: **very**. Differentiating: **yes** — I have audited published work with worse. Improves publication potential: materially; it is the project's credibility anchor.

2. **The clustered/paired bootstrap in `metrics.py`.** Correct dyadic resampling with multiplicity weights, effective sample size reported on every row, and a self-check that fails the build if the mapping breaks. Technically impressive: yes. Scientifically meaningful: yes — most DDI papers report pair-resampled intervals that are several times too narrow.

3. **Exhaustive, natural-prevalence evaluation with recorded-pair exclusion regardless of label.** Independently validated as the right call by the Wable & Chimbalkar finding that ~21% of conventional negatives are actually recorded interactions. Morgan-DDI avoided that error *by construction, in advance*. Differentiating: yes.

4. **The P1 admission gate excluding the team's own CYP2D6 model, 4 of 5 seeds, reported with the seed that would have passed.** Scientifically meaningful and, frankly, rare.

5. **Reporting negative results in the same detail as positives — four of them, each with the control that killed it.** P1-on-FDA killed by molecular size; ATC transfer killed by class popularity; P2 killed by degree; the PD route killed by documentation coverage. Each with a named control. This is what the literature needs and mostly does not produce.

6. **The frozen-artifact discipline.** Splits refuse to regenerate; eval pairs fingerprinted so silent regeneration is detectable; `make splits` fails if outputs exist; a defective run retained and labelled.

7. **Documentation faithful to artifacts.** I spot-checked B1, P2 paired deltas, abstention and the chosen config; all matched exactly. `RESULTS.md`'s rule — *"Every number carries a tag naming the file it was read from… A number that is in no such file is not in this document"* — is enforced in practice, not just stated.

8. **The four permitted negative phrasings, grep-enforced in CI.** A real safety control.

9. **The ChEMBL-scale P1 result (AUROC 0.849, descriptor control beaten, surviving scaffold split).** A correctly diagnosed data-sparsity problem, a correct remedy, a measured gain.

10. **`CLAUDE.md`'s four-path table.** The best piece of conceptual writing in the project.

I am deliberately not using "innovative", "groundbreaking" or "state-of-the-art" about any of this. Items 1–6 are *disciplined*, which is a different and, here, more valuable property.

---

## 8. Weaknesses, and what to do with each

| Component | Verdict | Reasoning |
|---|---|---|
| `ddi/contracts/records.py` | **KEEP** | Exemplary. The four invariants are the project's spine. |
| `ddi/evalh/metrics.py` | **KEEP** (+ T-1, T-3 fixes) | Best code in the project. Add `n_boot_used` to the marginal path; add quantile-binned ECE beside equal-width. |
| `ddi/evalh/splits.py`, `negatives.py` | **KEEP** | Frozen, audited, fingerprinted. Do not touch. |
| `results/preregistration.md` | **KEEP** | Credibility anchor. |
| P1 admission gate (`property_ml/`) | **KEEP** | Model practice. Promote it in the paper. |
| `ddi/models/pairwise.py` (P2) | **VALIDATE EXPERIMENTALLY** | Not broken, but insufficient as the sole instrument for a claim about published performance. Must be joined by a reimplemented published model (E-1). |
| `ddi/models/domain.py` | **IMPROVE** | Inert on the primary setting (T-4). Either make the primary setting one where it can fire, or demote it from a selling point to a cold-start note. |
| `rules/pk_rules.v1.yaml` + `reasoning/engine.py` | **SIMPLIFY and RESCOPE** | 3 of 19 rules fire (S-1); beaten by DrugBank lookup 0.818 vs 0.386 (E-3). Stop presenting this as a mechanistic reasoning engine. Present it as *three validated CYP/transporter rules with page citations and full provenance*, and report the DrugBank comparison as the finding that it is. Do not invest further in the 15 draft rules until a data source exists for their premises. |
| R-013–R-018, R-020–R-023 (PD rules) | **REMOVE from the plan** | Already measured and closed: 96% of their reach is pre-documented, the flag source is dirty (FDA EPC "Anti-coagulant" contains citric acid, EDTA and protein C), and 0 undocumented cross-flag pairs run through an actual SSRI. The team reached this conclusion; honour it and stop. |
| ChEMBL P1 label definition | **REWRITE** | T-6. A 10 µM IC50 cutoff over pooled microsome/cell/tissue/non-human assays with 43% censored (`>`) observations is not the `cyp_inhibitor` predicate the rules consume. Either restrict to a defensible assay subset with a defensible cutoff, model the censoring, or introduce a distinct field name so the predicate mismatch is visible in the contract. |
| `patent_source` result | **PROMOTE TO HEADLINE** | E-2. AUROC 0.6507 with AP-gain interval [−0.110, +0.091] is the most important number in the P1 work and it is only in a CSV. |
| `ddiplus/` (RAG, BioMistral, supplement, digest) | **FREEZE** | S-5. Out of declared scope, built with capacity the project says it does not have, while in-scope gaps (E-1, E-2) are open. It works and is measured; do not delete it, do not extend it, and do not put it in the paper's contribution list. Put `ddiplus` and the DrugBank supplement comparison in a short applications/limitations section. |
| `ddiplus` version control | **FIX IMMEDIATELY (P0)** | B-2. ~1,900 LOC with no history. `git init`, commit, push. |
| `v1.0-measured` tag | **FIX IMMEDIATELY (P1)** | B-1. The results document's verification instruction is broken. |
| `threshold_from_validation` (F1) | **REPLACE** | T-5. Recall at fixed precision is the right objective for a safety screen. |
| 14 model directories, 4 `drug-groups-xgb*` variants | **SIMPLIFY** | Consolidate. Several differ only by depth/control. One table in `results/` with a provenance column beats ten directories. |
| `.cache/` (13,798 JSON files) | **KEEP, ignore** | Correctly gitignored. |
| `docs/REPORT.md` / `README_PLUS.md` framing | **REWRITE** | Both present the ddiplus additions as the project's achievement. The project's achievement is the evaluation harness and four negative results. |

**I am recommending removing or freezing a substantial portion of the project** — the PD rule programme, the 15 draft rules, and further ddiplus work. That is roughly a third of the stated architecture. The project is better for it: what remains is the part that is defensible.

---

## 9. Ceiling and potential

### Scenario A — finish and polish the current direction

**Do:** fix B-1/B-2, promote the `patent_source` result, write up the four negative results and the two methods findings, cite Wable & Chimbalkar as concurrent work.

- Technical ceiling: already essentially reached. The harness is done.
- Scientific ceiling: a solid, honest, *confirmatory* methods paper.
- Publication: realistic at a specialist bioinformatics journal or a reproducibility/negative-results track. **Not** at a flagship ML venue, and the preprint makes the headline non-novel.
- Effort: 8–12 person-days.
- Risk: **a reviewer runs E-1 as an objection and the paper is rejected for having no published comparator.** This is the likely outcome, and it is high-probability.
- Expected outcome: borderline-to-weak-accept at a modest venue; a real possibility of reject on E-1 alone.

### Scenario B — substantial engineering and methodological improvement

**Do:** Scenario A, plus reimplement 2–3 published models inside the harness (DDI-Ben's code makes this feasible), add a temporal split, add external validation, make P2 reproducible from source, run the documentation-confound experiment (G-4).

- Technical ceiling: a genuinely reusable benchmark others could adopt.
- Scientific ceiling: **a defensible claim about published performance**, which is what the project set out to make and currently cannot.
- Publication: credible at a good specialist venue (*Bioinformatics*, *Journal of Cheminformatics*, *Briefings in Bioinformatics*, *JAMIA*), or a benchmark/datasets track.
- Effort: 25–35 person-days. **This exceeds the stated remaining capacity**, so it requires either dropping ddiplus entirely and reallocating, or extending the timeline.
- Risk: moderate. The main risk is that reimplemented models *also* lose to B1, which would be a stronger paper, or *beat* it, which would be a more interesting and still publishable paper. Either outcome is fine. That is the mark of a well-posed experiment.
- Expected outcome: accept at a specialist venue.

### Scenario C — research-driven redevelopment around a defensible contribution

**Do:** reframe the whole project around the claim the evidence actually supports: **DDI benchmarks built from curated databases measure documentation propensity, not interaction propensity, and the standard evaluation protocol cannot tell the difference.**

Supporting evidence the project *already has*: B1 at 0.795 beating a structure model; B1 structurally 0.500 on drug-disjoint splits making "beats degree" vacuous; degree matching arithmetically unsatisfiable above the 80th percentile; 96% of mechanistically obvious PD pairs already documented; `patent_source` collapse in P1; DDInter's labels NLP-extracted from PubMed.

Add: a documentation-propensity model (predict *recordedness* from drug age, label count, prescription volume, publication count) and show how much of every reported AUROC it explains; a temporal holdout; a group-popularity control as standard.

- Technical ceiling: moderate — this is a measurement and analysis paper, not a systems paper.
- Scientific ceiling: **the highest of the three.** This is a claim about the field's evaluation practice, supported by an unusually rigorous harness, and it subsumes the scooped finding rather than competing with it.
- Publication: realistic at a strong specialist venue, and plausibly interesting to an ML-for-health audience as a position/benchmark paper.
- Differentiation: **high**, and robust to the preprint — Wable & Chimbalkar's degree-matched benchmark becomes a data point inside a larger argument.
- Effort: 30–40 person-days, overlapping heavily with Scenario B.
- Risk: the thesis could fail — documentation propensity might explain little. That would itself be worth knowing and would vindicate "hubs really do interact more". Low risk of a dead end.

**Is the project near its ceiling?** The *engineering* is. The *science* is not: the harness is substantially better than the questions currently being asked through it. That asymmetry is the opportunity. Scenario C uses the asset.

---

## 10. Simulated peer review

Submitted as-is, today, to a specialist bioinformatics venue.

### Reviewer 1 — Technical

**Summary.** The authors present a DDI analysis system combining retrieval, a rule engine over pharmacological properties, and structure-based ML, evaluated under pair-held-out, one-drug-held-out and drug-disjoint splits with degree-matched training negatives. They report that a per-drug degree baseline outranks their XGBoost structure model.

**Strengths.** The evaluation infrastructure is of a standard I rarely see. Negatives are exhaustive at natural prevalence rather than balanced, and *every* recorded pair is excluded regardless of severity grade — a correctness point most papers in this area get wrong. Confidence intervals come from a drug-level cluster bootstrap with multiplicity weighting, which is the right estimator for dyadic data, and effective sample size is reported on every row. Comparisons use paired bootstrapped differences on identical test pairs. A pre-registration fixes the decision rule in advance and its amendments are dated, with one explicitly self-declared exploratory. Splits are frozen artifacts with leakage audits and fingerprints. The negative results are reported in the same detail as positives.

**Major weaknesses.**
1. No published method is reimplemented. The central claim concerns reported structure-based performance, but the only structure model evaluated is the authors' own feature-based XGBoost. Nothing here constrains what a graph neural network or KG-augmented method would do in this harness.
2. The applicability-domain check cannot fire on the primary setting (abstention 0.0000, pairwise Tanimoto identically 1.0). The authors disclose this clearly, but it means a headline component of the architecture is unexercised where it matters.
3. The committed models are not reproducible from source; the repository states retraining has not been shown to reproduce the results. For a paper about evaluation rigour this is a significant omission.
4. The rule engine, presented as a core contribution, has 3 of 19 rules active. The remaining 16 lack data sources or cannot be expressed in the authors' own contract.
5. ECE is computed on equal-width bins at prevalence ~0.13, so most bins are near-empty.

**Minor.** Bootstrap draws that degenerate are discarded without being counted in the marginal path. F1-maximising thresholds are inappropriate for a safety screen and the authors say so. The results document instructs the reader to check out a git tag that does not exist. The `patent_source` P1 result appears only in a supplementary CSV.

**Questions.** (a) What does DeepDDI or an EmerGNN-class model score inside your harness against B1? (b) Can you demonstrate a reproducible retrain of P2? (c) Why is the primary setting one where your domain check is provably inert? (d) On how many pairs does a pharmacologist agree with a fired rule?

**Required changes.** Reimplement ≥1 published model in-harness. Demonstrate reproducibility of P2. Report the `patent_source` collapse in the main text. Add quantile-binned ECE. Fix the tag.

**Recommendation: Weak Reject** — strong infrastructure, central claim not yet supported by the experiments performed.

### Reviewer 2 — Research

**Summary.** The paper argues that structure-based DDI prediction performance does not survive degree-controlled negatives and drug-disjoint evaluation, and proposes a tiered evidence system that reasons mechanistically where pairs are undocumented.

**Strengths.** The research question is well chosen and the honest-null framing is commendable. Two methods observations are genuinely new and useful: that a per-drug degree baseline is *structurally* 0.500 under drug-disjoint splits, making "beats the degree baseline" a vacuous claim in exactly the setting the field now favours; and that degree-matched negative sampling becomes arithmetically unsatisfiable above roughly the 80th degree percentile in dense interaction graphs, with a clean per-decile diagnostic for where it breaks. The pharmacodynamic finding — 96% of flag-derived PD pairs are already documented — is a nice piece of evidence that documentation tracks mechanistic obviousness.

**Major weaknesses.**
1. **Priority.** The headline finding was independently preprinted in October 2026 (Wable & Chimbalkar, rs-11400981), with the same instrument class and a compatible conclusion. The submission does not cite it. The authors' evaluation is stronger — exhaustive natural-prevalence negatives versus balanced benchmarks — but the finding itself is no longer new, and the paper must be repositioned as concurrent confirmation.
2. **Positioning against prior art.** S1/S2 cold-start taxonomy and cluster-based drug-disjoint splits are established (DDI-Ben, *Bioinformatics* 2025), as is the conclusion that structure-based methods degrade under distribution change. The paper reads as though these were open questions.
3. **The confound is not resolved, only named.** Negatives are unrecorded pairs in a graph where ~18% of pairs are documented. The degree baseline's strength is at least as consistent with "degree predicts documentation" as with "hubs interact more". The authors assert the latter without evidence, while their own PD result argues for the former. This is the most interesting question the data can answer and it is not asked.
4. **The mechanistic contribution does not survive the authors' own measurement.** Their supplement evaluation shows DrugBank route lookup achieves 0.818 enzyme recall against the rule engine's 0.386 at equal precision. If retrieval beats derivation five to one, the derivation route needs a different justification than coverage.
5. No external or temporal validation; all evidence is DDInter 2.0, whose interactions were themselves NLP-extracted from the literature.

**Minor.** The ChEMBL property label (IC50 < 10 µM, pooled assay formats, 43% censored) is not the clinical `cyp_inhibitor` predicate the rules consume. The four-path framing is clarifying but is organisational, not scientific.

**Questions.** (a) How do you distinguish documentation propensity from interaction propensity? (b) Given DrugBank lookup outperforms the rule engine, what is the rule engine for? (c) How does your result relate to Wable & Chimbalkar?

**Required changes.** Cite and position against the concurrent preprint and DDI-Ben. Reframe the headline as confirmation-with-stronger-design. Add the documentation-confound analysis. Either defend or demote the mechanistic route.

**Recommendation: Weak Reject**, with a clear and achievable path to acceptance. The methods observations are worth publishing; the framing is not yet right.

### Reviewer 3 — Highly skeptical senior reviewer

**Summary.** The authors ran gradient boosting on Morgan fingerprints, found it loses to counting how many interactions each drug already has, and wrapped the result in a large amount of software.

**On novelty.** The headline was preprinted six weeks before submission by another group, using the same fingerprints, the same kind of no-chemistry control, and reaching the same conclusion. The submission does not cite it. That the authors' protocol is better does not make the finding theirs. Meanwhile the claim that structure-based methods degrade under realistic splits is already peer-reviewed (DDI-Ben, 2025) across ten methods — including the GNNs this paper does not run.

**On methodology.** The paper's central claim is about published performance. The paper evaluates one model: the authors' own. XGBoost over concatenated ECFP4 is not a credible proxy for the literature it indicts; it is a proxy for 2015. I am asked to accept that a field's results collapse on the evidence of a model from that field's prehistory. No.

**On the baseline that wins.** The authors' negatives are unrecorded pairs in a graph where nearly one pair in five is recorded. Their winning baseline counts recorded partners. They have therefore established that a count of recorded interactions predicts whether an interaction is recorded. They assert this reflects real pharmacology — hubs interact more — and offer nothing to support it, while their own pharmacodynamic analysis shows 96% of the mechanistically obvious interactions are already written down, which is precisely the alternative explanation. The paper's most important number may be measuring its own label.

**On the system.** A "mechanistic reasoning engine" with 3 of 19 rules active, 15 of which have no data source and 5 of which the authors' own data contract cannot express. Their own evaluation shows looking the answer up in DrugBank beats deriving it by better than two to one on recall. An applicability-domain check that provably cannot fire in the primary setting. A tier system no pharmacologist has validated on a single firing. And ~1,900 lines of RAG and LLM code that the authors' own design document lists under "out of scope", built on a project whose constraints document says there is no slack.

**On claims and evidence.** I will say this for the authors: they are honest. Every criticism above, except priority and the documentation confound, I found in their own documentation. The disclosure is exemplary and the self-criticism is real. But a paper is not graded on the quality of its limitations section. The experiments do not support the headline, and the headline is not new.

**Questions.** Why should I believe anything about published methods from a paper that ran none of them? What distinguishes your degree result from a tautology about your label? Why is there an unversioned LLM layer in a project with no slack?

**Required changes.** Run published models. Separate documentation from pharmacology. Reposition against the preprint. Or: drop the claim about the field entirely and publish the two methods findings — S2 degeneracy and the degree-matching supply limit — as a short, sharp methods note. That paper I would accept.

**Recommendation: Reject** (as submitted). I note the final suggestion is a real path and that the underlying work is better than this framing of it.

### Consensus

| Reviewer | Recommendation |
|---|---|
| R1 Technical | Weak Reject |
| R2 Research | Weak Reject |
| R3 Skeptical | Reject |

**Consensus: Reject as framed; the components of an acceptable paper are present.** All three reviewers independently converge on E-1 (no published comparator) as decisive, and two on E-4 (documentation confound). R3's closing suggestion — publish the methods findings as a focused note — is the highest-expected-value route available today.

---

## 11. Publication feasibility

**Current readiness: not ready.** Three blocking issues: no published comparator (E-1), uncited concurrent preprint (§5.1), unresolved documentation confound (E-4).

**Potential readiness after Scenario B or C: good.**

I verified the existence and nature of the venues below where the search results supported it; I have **not** invented acceptance rates or deadlines, and where I am uncertain about current scope I say so.

| Venue | Type | Fit | Gap to close | Realistic? |
|---|---|---|---|---|
| **A negative-results / reproducibility track** (e.g. an ML4H / MLHC findings-style track, or a journal's replication section) | workshop/track | **Best current fit.** Explicitly values confirmatory and negative findings; the preprint-priority problem is least damaging here. | Cite the preprint; promote `patent_source`; fix B-1/B-2. | **Yes — the only realistic target for the work as it stands today.** |
| **A short methods note** on S2 degeneracy + degree-matching supply failure | letter / brief communication in a bioinformatics journal | Strong. These are the two genuinely novel items, they are self-contained, and they need no new experiments. | Mostly writing. | **Yes — highest expected value per day of effort.** |
| ***Journal of Cheminformatics*** | journal | Good for the P1/ChEMBL property work plus the admission gate. | Fix the label-semantics problem (T-6); report `patent_source`. | Yes, after Scenario B. |
| ***Bioinformatics*** / ***Briefings in Bioinformatics*** | journal | Natural home for a benchmarking contribution; DDI-Ben was published in *Bioinformatics*, so the topic is in scope. | Requires E-1 (published models in-harness) and E-5 (external validation). | Yes, after Scenario B/C. |
| ***JAMIA*** / ***JAMIA Open*** | journal | Fit for the tiering, provenance and clinical-safety framing. | Needs pharmacologist validation of rule firings; needs a clinical-utility argument. | Possible, weaker fit. |
| ***BMC Bioinformatics*** | journal | Broad scope, tolerant of system+evaluation papers. | Scenario A + preprint citation might suffice. | Yes. |
| Flagship ML venues (NeurIPS / ICML / ICLR) | conference | **Poor fit.** No methodological ML novelty; the contribution is evaluation discipline in an applied domain. | Not reachable from here. | **No.** |
| Student / undergraduate research conferences | conference | Strong fit; the work would stand out substantially. | None. | Yes, and worth doing regardless. |

I am not recommending any venue I could not corroborate, and I am not naming predatory outlets. **Note on the preprint route:** posting to a preprint server to establish a date is now less useful than it was on 22 October; the useful move is to cite Wable & Chimbalkar and claim the stronger protocol, not to race.

---

## 12. Prioritised roadmap

Engineering fixes and scientific experiments are separated. Verification criteria are stated so Phase 2 can check them.

### P0 — Critical (correctness, validity, credibility)

| # | Task | Why | Files/components | Benefit | Complexity | Depends on | Verification |
|---|---|---|---|---|---|---|---|
| P0-1 | `git init` + commit + push `Morgan-DDI-plus`; or move `ddiplus/` into the main repo | B-2: ~1,900 LOC with zero history, actively edited | whole working dir | Eliminates total-loss risk | 0.5 d | — | `git log` shows the tree; remote has it |
| P0-2 | Cite Wable & Chimbalkar (rs-11400981) and DDI-Ben (btaf569) in every draft; reposition headline as concurrent confirmation with a stronger protocol | §5.1/5.2: priority and prior art | `docs/REPORT.md`, `reports/RESULTS.md`, any draft | Removes the most damaging reviewer surprise | 1 d | — | Both cited; framing changed in writing |
| P0-3 | **Reimplement ≥1 published model in-harness** (start from `LARS-research/DDI-Bench`); score against B1/B2 under the existing splits and pre-registered rule | E-1: the claim is about reported performance; no reported model has been run | new `ddi/models/`, `evalh/final.py` | **Turns an unsupported claim into a supported one.** Single highest-value action in the project | 8–12 d | P0-1 | A results CSV with ≥1 published architecture and its paired delta vs B1, 3 seeds |
| P0-4 | **Documentation-confound analysis**: fit a recordedness model (drug age, approval date, label/publication count, prescription volume) and quantify how much of B1's and P2's AUROC it explains | E-4: the winning baseline may be measuring the label | new `scripts/`, `evalh/` | Either rescues "hubs interact more" or reframes the whole paper around a bigger finding | 5–7 d | — | A table of AUROC before/after conditioning on predicted recordedness |
| P0-5 | Promote the `patent_source` P1 collapse (AUROC 0.6507, AP gain [−0.110, +0.091]) to the main results | E-2: currently only in a CSV; omitting it is selective reporting | `reports/RESULTS.md`, `docs/REPORT.md` | Protects integrity | 0.5 d | — | Number appears in the main results table |
| P0-6 | Fix the ChEMBL `cyp_inhibitor` label semantics: restrict assay formats, justify the cutoff, handle `>` censoring, or rename the field | T-6: in-vitro IC50<10 µM is not the clinical predicate the rules consume | `property_ml/curate.py`, `curation.json`, contracts | Prevents clinically meaningless premises entering tiered output | 3–4 d | — | A documented label definition + a re-run with the restricted set |

### P1 — Essential (technical and scientific robustness)

| # | Task | Why | Files | Benefit | Complexity | Depends on | Verification |
|---|---|---|---|---|---|---|---|
| P1-1 | Create and push tag `v1.0-measured` at `394f508` | B-1: results doc's verification instruction is broken | git | Reproducibility | 0.1 d | — | `git tag -l` shows it; remote has it |
| P1-2 | Make P2 reproducible from source: pin versions, thread seeds through XGBoost, demonstrate metric-identical retrain | E-6: `.gitignore` admits retraining doesn't reproduce | `models/pairwise.py`, `evalh/runner.py` | Removes a glaring hole in an evaluation-rigour paper | 3–5 d | — | A retrain whose results CSV matches the committed one to stated tolerance |
| P1-3 | External validation on an independently curated source (FDA-label-derived, or DrugBank, or temporal holdout of DDInter 2.0 additions) | E-5: everything is DDInter, itself NLP-extracted from PubMed | `evalh/`, new source module | First evidence of generalisation beyond one database | 5–8 d | — | A results table on a second label source |
| P1-4 | **Temporal split** by approval/record date | The realistic deployment setting; DDI-Ben notes datasets lack approval dates — supplying one is itself a contribution | `evalh/splits.py` (new frozen split v2) | Closest thing to real prospective use | 4–6 d | — | Frozen `splits/v2-temporal/` with leakage audit |
| P1-5 | Rescope the rule engine in all documentation: three active CYP/transporter rules, with the DrugBank comparison reported as a finding | S-1, E-3 | `rules/`, `RESULTS.md`, `REPORT.md` | Honest framing; removes a reviewer target | 1 d | — | No document describes a 19-rule mechanistic engine |
| P1-6 | Replace F1-max threshold with recall-at-fixed-precision | T-5: wrong loss for a safety screen | `evalh/metrics.py` | Correct operating point | 1 d | — | Declared objective, applied from validation only |
| P1-7 | Error analysis: which pairs does P2 rank correctly that B1 does not? | Would reveal whether *any* chemistry signal is orthogonal to degree — the obvious unanswered question | new `scripts/` | Could salvage a positive finding from a negative result | 2–3 d | — | A characterisation of the residual |

### P2 — High-value (strengthens the contribution)

| # | Task | Why | Complexity |
|---|---|---|---|
| P2-1 | Write the standalone methods note (S2 degeneracy + degree-matching supply limit) | Highest value per day; genuinely novel; needs no new experiments | 4–6 d |
| P2-2 | Pharmacologist review of a sample of rule firings and `needs_review` claims | The tier system's clinical validity is wholly unvalidated | 2 d + external time |
| P2-3 | Quantile-binned ECE beside equal-width; report `n_boot_used` on the marginal bootstrap path | T-3, T-1 | 1 d |
| P2-4 | Sensitivity analysis: propagate Butina cutoffs 0.4–0.8 (already profiled in the manifest) through to results | Shows conclusions are not an artifact of 0.5 | 2–3 d |
| P2-5 | Group-level popularity control (CLSDEG) as a standard reported comparator everywhere, not just S2 | Follows directly from the project's own S2 finding | 2 d |
| P2-6 | Consolidate 14 model dirs into one provenance-tagged results table | Maintainability | 1–2 d |

### P3 — Optional

Calibration plots in the paper; `.cache` pruning; CLI ergonomics; UI polish; a cross-encoder reranker for the RAG (noted as untested because a ~90 MB download was not approved).

### Work that should NOT be pursued

| Don't | Why |
|---|---|
| **Any further `ddiplus` / RAG / LLM work** | S-5: out of declared scope; capacity is the binding constraint; nothing in it addresses E-1 or E-4 |
| **The 15 draft rules** | No ingested source populates their premises. Building them is building a reasoner with no inputs |
| **R-013–R-018, R-020–R-023 (PD rules)** | Already measured and correctly closed: 96% pre-documented, dirty flag source, zero undocumented pairs through a real SSRI |
| **More P2 hyperparameter search** | The pre-registration swept what mattered and explained why bit length was excluded. The gap to B1 is ~0.05 AUROC and not a tuning problem |
| **A GNN of your own before reimplementing a published one** | E-1 needs a *published* comparator. A new in-house architecture adds a second unpublished model and answers nothing |
| **Severity prediction, patient-specific risk, 3+-drug risk scores** | Correctly out of scope already. Leave them there |
| **Racing a preprint for priority** | The date is gone. Compete on protocol quality instead |

---

## 13. Phase 2 handoff

See **`PHASE_2_AUDIT_CHECKLIST.md`**. It records the baseline snapshot, enumerates the outstanding and unverified work (including the unconfirmed 25-hour training), specifies exactly what evidence must be produced for the next audit to evaluate it, and fixes the comparison rules.

---

## 14. Final baseline verdict

**1. Is this a good project?** Yes — as an engineering and research-practice artifact it is unusually good. As a research contribution it is currently thin and partly pre-empted.

**2. Is it technically impressive?** Yes, in specific places: the dyadic cluster bootstrap, the two-regime negative construction, the frozen fingerprinted splits, the pre-specified admission gate. 40k LOC with ~800 tests at this discipline level, with no inherited code, by three part-time people, is a real accomplishment.

**3. Is the methodology sound?** The *evaluation* methodology is better than most of the published literature it is positioned against. The *inferential* methodology is not sound for the claim being made: you cannot conclude anything about published models' performance without running one.

**4. Is it scientifically meaningful?** Partly. Four negative results each with the control that killed them, and two novel methods findings, are meaningful. The system-level mechanistic claims are not yet.

**5. Does it contain genuine research novelty?** Yes, but narrowly: the S2 degree-baseline degeneracy argument, the degree-matching supply-failure result, and the exhaustive-prevalence demonstration that degree *beats* structure. The headline claim is no longer novel.

**6. Does it currently establish a defensible research contribution?** **No** — not as framed. The two methods findings *are* defensible and could be published almost immediately as a focused note. The broad claim about structure-based DDI performance is not defensible without P0-3.

**7. Is writing a paper worthwhile?** Yes. Write the *right* paper: either the short methods note now, or the repositioned benchmarking paper after P0-3 and P0-4.

**8. Is publication realistically achievable?** Yes. A methods note or a negative-results track is achievable in weeks. A specialist journal is achievable after Scenario B.

**9. What level of publication is realistic?** Specialist bioinformatics journal, or a reproducibility/negative-results track at a health-ML venue. Not a flagship ML conference.

**10. Biggest strength.** The pre-registration, honoured — including an amendment self-declared exploratory, and an admission gate that excluded the team's own model on 4 of 5 seeds and said so. The documentation is faithful to the artifacts; I tried to catch it overstating and could not.

**11. Biggest weakness.** The project built an instrument good enough to indict the literature and then indicted the literature using only its own weak model. No published architecture was ever run through the harness (E-1). Every simulated reviewer independently identified this as decisive.

**12. What to work on next.** P0-3 (reimplement a published model in-harness) and P0-4 (documentation-confound analysis). In parallel, P0-1 and P1-1 today — they are hours of work and one of them prevents total loss of ~1,900 unversioned lines.

**13. What to stop doing.** All `ddiplus`/RAG/LLM work; the 15 draft rules; the PD rule programme; further P2 tuning. That capacity is the only funding available for P0-3.

**14. Would I personally continue investing research time?** **Yes** — on the condition that the claim is re-scoped. I would not invest another day in the current framing, because a reviewer will stop it with one question. I would readily invest in Scenario C: the asset here is a harness with better evaluation discipline than the field it studies, and the most interesting question it can answer is the one about documentation propensity, not the one about fingerprints. That question is still open, the project already has most of the evidence, and it subsumes the preprint that scooped the current headline.

### Baseline scorecard

A 5 is average. 8–9 requires substantial evidence. 10 should be very rare.

| Dimension | Score /10 | Evidence and justification |
|---|---:|---|
| Problem significance | **8** | Undocumented combinations are a real clinical blind spot; "no record ≠ safe" is a genuine harm pattern. Well chosen, well motivated. Not an existential problem for the field, hence not 9–10. |
| Technical implementation | **8** | 40k LOC, ~800 tests, 415/415 passing in the scientific core, clean layering with an import-linter, pure standardiser shared by D1/D4. Deductions: `ddiplus` unversioned (B-2), 14 redundant model dirs, P2 not reproducible from source (E-6). |
| Architecture | **8** | Harness-before-models; contracts importing nothing; only X1 assigns tiers; frozen fingerprinted artifacts. Deduction: the contract that makes tiering honest makes 5 of 19 rules inexpressible (S-1) — a real unresolved tension. |
| Methodological correctness | **7** | Evaluation design is excellent and verified (exhaustive negatives, correct dyadic bootstrap, paired deltas, pre-registration honoured). Held back by: inference from a single non-published model (E-1), documentation confound unaddressed (E-4), ChEMBL label-semantics mismatch (T-6), F1 threshold for a safety screen (T-5). |
| Engineering quality | **8** | Determinism checks, defective runs retained and labelled, phrase guard in CI, `sources_searched` recorded, two deliberately non-interchangeable degree functions. Deduction: B-1, B-2. |
| Experimental rigor | **9** | The strongest dimension. Pre-registration with dated amendments and self-declared exploratory status; 3 seeds; drug-level clustered CIs; paired differences; four negative results each with its killing control; a gate that failed the team's own model on 4/5 seeds and reported the seed where it passed. Not 10 only because external validation, temporal splits and repeated-run coverage outside the gate are absent. |
| Research novelty | **3** | Headline independently preprinted 23 Oct 2026 (Wable & Chimbalkar); S1/S2 taxonomy and "structure degrades under realistic splits" are prior peer-reviewed art (DDI-Ben, *Bioinformatics* 2025). Two genuinely novel narrow findings (S2 degeneracy; degree-matching supply limit) keep this off 2. |
| Scientific contribution | **4** | Four well-controlled negative results and two methods findings are real contributions. But the broad claim is unsupported (E-1), the mechanistic route is beaten by lookup 0.818 vs 0.386 (E-3), and 3 of 19 rules fire (S-1). |
| Reproducibility | **6** | Frozen splits with fingerprints, recorded seeds, input SHA-256s, verified determinism on 20 gate runs, and tests that reproduce the manifest from the live store. Heavily penalised by: `v1.0-measured` tag absent (B-1), `ddiplus` unversioned (B-2), P2 unreproducible from source by the project's own admission (E-6). |
| Practical usefulness | **5** | A working CLI, a research viewer, a provenance-complete report, correct licence hygiene, and a real safety control on phrasing. But 3 active rules, no clinical validation of any firing, an inert domain check on the primary setting, and a structure model that loses to counting. Honest about all of it — which is what makes it usable as a research prototype and not more. |
| Publication readiness | **3** | Three blocking issues: no published comparator, uncited concurrent preprint, unresolved confound. Not lower because a focused methods note is close to submittable and the write-up discipline is already in place. |
| Long-term potential | **7** | The harness is a genuine asset — better evaluation discipline than the field it studies — and Scenario C's documentation-propensity thesis is a strong, differentiated, still-open question the project is unusually well equipped to answer. Capped by capacity (~45–50 person-days, no slack) and by having already spent some of it out of scope. |

**Unweighted mean: 6.3/10.** The spread is the story: experimental rigor 9, research novelty 3. This is a project that does science well and has not yet chosen a sufficiently good question.

---

### VERDICT A — PROJECT AS IT EXISTS TODAY

**Do not submit a research paper based on the existing implementation and evidence.**

Three independent blocking reasons, any one of which is sufficient for rejection:

1. **No published model was ever run through the harness (E-1).** The claim is about reported structure-based performance; the evidence is one in-house XGBoost. All three simulated reviewers identified this independently as decisive.
2. **The headline was independently preprinted six weeks ago** (Wable & Chimbalkar, 23 October 2026), and the drafts do not cite it. A reviewer who finds this before the authors acknowledge it will read it as either unawareness of the literature or worse.
3. **The winning baseline may be measuring the label (E-4).** B1 counts recorded partners; the label is whether a pair is recorded. The project asserts the pharmacological reading without evidence, and its own PD finding (96% of mechanistically obvious pairs already documented) supports the alternative.

**One narrower submission is viable now:** a short methods note on the two genuinely novel findings — that the per-drug degree baseline is structurally 0.500 under drug-disjoint evaluation, making "beats the degree baseline" vacuous there and requiring a group-level popularity control in its place; and that degree-matched negative sampling is arithmetically unsatisfiable above roughly the 80th degree percentile in dense interaction graphs, with a per-decile diagnostic that detects it. Both are self-contained, both are checkable, both are supported by committed artifacts I verified, and neither requires a new experiment. This is the highest expected value per day of effort available to the project, and R3 — the reviewer least sympathetic to everything else — said they would accept it.

### VERDICT B — PROJECT WORTH INVESTING IN

**Yes.** With one condition: re-scope the claim first.

The reason is specific, not encouraging. The project has built an evaluation harness whose discipline exceeds that of the literature it set out to examine — exhaustive natural-prevalence negatives, correct dyadic uncertainty, frozen auditable splits, a pre-registration actually honoured, and a culture that reports the result that kills its own model. That asset is rare, it is already paid for, and it does not depend on any of the findings being right.

What the project has not yet done is point that asset at a question worth its quality. The current question has been answered by someone else. The better question is sitting in the project's own results: **if negatives are unrecorded pairs in a database assembled from the literature, and a baseline that counts recorded partners beats a structure model, how much of every published DDI number is documentation propensity rather than pharmacology?** The project has the harness, the degree baselines, the group-popularity control, the per-decile matching diagnostic, and the pharmacodynamic evidence that documentation follows obviousness. It needs a recordedness model, a temporal split, and one published architecture to compare against — roughly 15–20 person-days of the capacity currently going into an out-of-scope LLM layer.

That is a reallocation, not an expansion. It converts a project that will be rejected for having scooped itself into one with a differentiated claim that subsumes the work that scooped it. On that basis the further investment is justified.

**Invest. Change the question. Run P0-1 and P1-1 today — they take hours, and one of them is the only thing standing between the project and the loss of ~1,900 unversioned lines of code.**

---

*Audit conducted read-only. No source file, configuration, dataset, checkpoint or git ref was modified. No running process was interrupted. The only files created are the four documents in `audit/`. Verified facts are labelled as verified and name the file or command they came from; interpretations and recommendations are labelled as such; the unconfirmed training process is recorded as unverified and given no credit.*
