# CLAUDE.md — DDI Prediction System

Shared context for every person and every session on this project. Read this
first. If something here conflicts with a master prompt you were given, the
master prompt wins for that task only — tell the user about the conflict.

---

## What we are building

A system that takes a list of drugs, enumerates every unordered pair, and for
each pair either **retrieves** a documented interaction or **derives** a
candidate mechanism from the two drugs' pharmacological properties — predicting
those properties from molecular structure when no source documents them.

Every claim the system emits carries a **tier** stating how good its evidence is.

**Research claim:** how much of reported structure-based DDI performance
survives degree-matched negatives and drug-disjoint evaluation — and does
predicting *mechanistic* properties extend rule-based reasoning to drugs no
database documents?

Publishable either way. If the mechanistic route helps, that is a measured gain
under controls prior work omits. If structure-based prediction collapses under
honest splits, that is a replication finding and the more interesting one.

## Hard constraints

| Constraint | Value |
|---|---|
| People | 3, part-time |
| Duration | 16 weeks |
| Capacity | ~45–50 person-days total. **There is no slack.** |
| Inherited code | None |
| Hardware | Laptop, RTX 4050 (6 GB), 16 GB RAM |
| GPU | **Not required anywhere.** Optional for one XGBoost sweep |
| Primary data | DDInter 2.0, FDA CYP tables, RxNorm, PubChem, Stockley's 9th ed. |

Scope discipline matters more than completeness. Do not build beyond the task
you were given.

---

## The four paths — the core mental model

Two **independent** questions decide a pair's route. Collapsing them is the most
common conceptual error in this project.

| | Pair documented? | Drug properties retrievable? | Route | Tier |
|---|---|---|---|---|
| **A** | Yes | — | D2 returns the record. Models still run, for benchmarking only | 1 |
| **B** | No | Yes | R2 reasons over **retrieved** premises. P1 never fires | 2 |
| **C** | No | No | P1 predicts the missing properties, R2 reasons over them | 3 |
| **D** | No | No structure either | No fingerprint, no P1, no P2. Rules may still fire | 3 or abstain |

**Path B is the common case and the one people forget.** Both drugs can be
perfectly characterised and still no one has studied them together. That needs
no prediction at all. P1 exists only for Path C, where the *drug itself* is
undocumented.

---

## Modules

| Module | Input → Output | Depends on | Owner |
|---|---|---|---|
| **L0** Contracts | — → typed records | nothing | A |
| **D1** Registry | name string → `Drug` | L0 | A |
| **D2** Interactions | `pair_key` → `DocumentedInteraction` | D1 | A |
| **D3** Properties | `drug_key` → `DrugProperties` | D1 | B |
| **D4** Chemistry | SMILES → `Representation` | D1 | A |
| **E1** Splits | pair list → `splits/v1/` | D2 (or TDC) | B |
| **E2** Negatives | positives + degrees → matched negatives | E1, D2 | B |
| **E3** Baselines | split → B0–B3 scores | E1, E2, D4 | B |
| **E4** Metrics | (y, scores, drugs) → metrics + CI | nothing | A |
| **P1** Property model | `Representation` → `PropertyClaim[]` | D3, D4, E1 | B |
| **P2** Pairwise model | pair → `PairPrediction` | D2, D4, E1, E2 | C |
| **R1** Rule base | — → ~15 YAML templates | nothing | C |
| **R2** Rule engine | claims + templates → `RuleFinding[]` | R1, D3, P1 | C |
| **X1** Reconciler | all signals → `ReconciledPair` | L0 | C |
| **X2** Report | `ReconciledPair[]` → report | X1 | C |

X3 (RAG + LLM explanation, the `ddiplus/` layer) is **outside the core plan and
optional**. The system must be complete and demonstrable with no LLM in the path;
X1 assigns every tier and X3 only rephrases what X1 and the retrieval layer give it.
A local 7B model (BioMistral, behind a lexical `grounded()` filter) rewrites two
things: the opening summary sentences, and plain-words narrations of retrieved
literature passages. Evaluated in three frozen runs (v1, v2, v3):

- Tiers, forbidden wording and absence phrasings held in every run.
- Summary rewrites were judged supported in all runs (408/408 sentences).
- Passage narrations did **not** replicate: run 2 passed on only 14 sentences, runs 1
  and 3 failed (80.8% and 82.6% support). Failures were a swapped drug name and a
  flattened label table, which are faithfulness errors a lexical filter cannot catch.
  A narration that fails the filter falls back to the verbatim quote, which is the
  reliable option.
- Support figures are judge-model estimates until the human-rated v3 sheet is merged.

Details: `eval/x3/LLM_DETAILS.md`, `PAPER_CHANGES_X3_v3.md`, `results/x3_eval_v3.md`.

### Critical path

`L0 → D1 → D3 → P1 → R2 → X1 → X2` — about 25 sequential days, crossing all
three workstreams. **D1 is the bottleneck**: it blocks D2, D3 and D4.

---

## Data contracts

These are the only thing every module shares. `Provenance` is embedded in each
individual claim, never attached to a module's whole output — that is what makes
tiering honest rather than decorative.

```python
from typing import Literal
from pydantic import BaseModel
from datetime import date

MechanismCode = Literal[
    "cyp_inhibition", "cyp_induction", "transporter_inhibition",
    "absorption", "protein_binding", "renal_excretion",
    "pd_additive", "pd_antagonism", "other_unknown",
]

class Provenance(BaseModel):
    kind: Literal["retrieved", "predicted", "inferred"]
    source: str            # "FDA:cyp_table" | "DDInter" | "Stockley2010:T1.3"
                           # | "model:p1-v1" | "rule:R-001"
    confidence: float | None = None    # set iff kind == "predicted"
    as_of: date | None = None
    model_version: str | None = None

class Drug(BaseModel):
    drug_key: str          # "dk_<full inchikey of smiles_std>" or "dk_rx_<rxcui>"
                           # if no structure, or "dk_unresolved_<slug>" if
                           # ambiguous/unresolved
    canonical_name: str
    rxcui: str | None; pubchem_cid: int | None; chembl_id: str | None
    smiles_raw: str | None             # as the source returned it (PubChem)
    smiles_std: str | None             # standardize(smiles_raw); drug_key and
    inchikey: str | None               # inchikey are derived from THIS
    inchikey_skeleton: str | None      # first 14 chars — connectivity only.
                                       # Used ONLY for split grouping, so that
                                       # stereoisomers cannot straddle a split.
                                       # NEVER as identity: esomeprazole and
                                       # omeprazole share a skeleton and differ
                                       # pharmacologically.
    modality: Literal["small_molecule", "biologic", "mixture", "unknown"]
    identity_status: Literal["verified", "ambiguous", "unresolved"]
    structure_status: Literal["available", "unavailable", "not_applicable"]
    ingredients: list[str] = []        # drug_keys of constituents.
                                       # Non-empty iff modality == "mixture".
                                       # Each ingredient is its own Drug.
    candidates: list[str] = []         # when identity_status == "ambiguous":
                                       # the rivals we refused to choose between.
    provenance: list[Provenance]
    # validator: ingredients iff mixture; ambiguous => candidates non-empty;
    #            a dk_unresolved_ key is never "verified"

class Representation(BaseModel):
    drug_key: str
    ecfp4_bits: list[int]              # 1024, chirality-aware (DECISIONS.md)
    ecfp4_counts: list[int]            # 1024, hashed counts (same folding)
    fcfp4_bits: list[int]              # 1024, pharmacophoric
    descriptors: dict[str, float]
    standardizer_version: str

class PropertyClaim(BaseModel):
    field: Literal[
        "cyp_substrate", "cyp_inhibitor", "cyp_inducer",
        "transporter_substrate", "transporter_inhibitor",
        "pd_flag",   # anticoagulant | antiplatelet | qt_prolonging | serotonergic
                     # | cns_depressant | hyperkalaemic | nephrotoxic
        "target", "moa",
    ]
    value: str
    strength: Literal["strong", "moderate", "weak", "unknown"] = "unknown"
    provenance: Provenance
    needs_review: bool = False         # curated row awaiting expert sign-off;
                                       # never changes a tier, always rendered
    parent_class: str | None = None    # source's class heading (e.g. "Azoles");
                                       # NEVER extends a claim to unlisted members
    probe_substrate: bool = False      # source's preferred in vivo probe;
                                       # cyp_substrate claims only (validator)

class DrugProperties(BaseModel):
    drug_key: str
    claims: list[PropertyClaim]
    coverage: dict[str, Literal["complete", "partial", "none"]]
    masked_fields: list[str] = []      # set during cold-start eval runs only

class DocumentedInteraction(BaseModel):
    pair_key: tuple[str, str]
    status: Literal["documented", "not_documented", "partial",
                    "unavailable", "identity_unresolved"]
    description: str | None
    mechanism_text: str | None
    severity_text: str | None          # verbatim from source; NEVER modelled
    management_text: str | None        # verbatim from source
    sources_searched: list[str]        # makes not_documented meaningful
    provenance: list[Provenance]

class Premise(BaseModel):
    statement: str
    claim: PropertyClaim               # carries its own provenance

class RuleFinding(BaseModel):
    rule_id: str
    mechanism: MechanismCode
    perpetrator: str                   # findings are DIRECTIONAL
    victim: str
    direction: str | None
    premises: list[Premise]
    citation: str                      # real page refs, never placeholders
    exceptions: list[str]
    weakest_premise_kind: Literal["retrieved", "predicted"]
    min_premise_confidence: float | None

class PairPrediction(BaseModel):
    pair_key: tuple[str, str]          # sorted; the model is SYMMETRIC
    label: Literal["potential_interaction", "no_positive_signal", "abstained"]
    calibrated_probability: float | None
    in_applicability_domain: bool
    max_train_tanimoto: float
    model_version: str

class IntendedCoadministration(BaseModel):   # CURATED, data/curated/, never inferred
    pair_key: tuple[str, str]          # sorted; the deliberate combination
    enhancer: str                      # drug_key whose action IS the therapy
    mechanism: MechanismCode           # the intended mechanism
    target: str | None = None          # e.g. "CYP3A"; None = any binding
    rationale: str
    provenance: list[Provenance]       # retrieved only: the citation
    # Annotates matching rule findings as the intended effect. Never
    # suppresses a finding, never changes a tier, scoped to enhancer+mechanism.

class Claim(BaseModel):
    text: str
    mechanism: MechanismCode | None
    tier: Literal[1, 2, 3, 4]
    confidence_band: Literal["high", "moderate", "low", "insufficient"]
    provenance: list[Provenance]
    framing: Literal["risk", "intended_effect"] | None = None   # X1, rule claims only

class ReconciledPair(BaseModel):
    pair_key: tuple[str, str]
    claims: list[Claim]
    disagreements: list[str]
    notes: list[str] = []              # why a route stayed silent; only the
                                       # four permitted phrasings (ddi.phrases)
    overall_status: Literal[
        "documented", "predicted", "requires_review",
        "inconclusive", "insufficient_information",
    ]
    abstained: bool
```

### Four invariants, enforced in code — never by convention

1. **`pair_key` is always sorted.** One record per unordered pair. Enforce at
   construction. Directed duplicates between the lookup store and the training
   set are a leakage path.
2. **`coverage: "none"` never means absence.** It means no record found. Code
   that reads a missing CYP annotation as "does not involve CYP" is the bug most
   likely to produce a confidently wrong report.
3. **Only X1 assigns `tier`.** No retrieval or prediction module may set one.
4. **`confidence` is set if and only if `kind == "predicted"`.** A database
   CHECK constraint and a model validator, not a comment.

---

## What each module must not do

- **D1** must not accept the first search hit. Low match score, a tie between
  candidates, or one name covering several products → `ambiguous`, stop, ask
  the user. One product with several ingredients is a `mixture`, not
  ambiguous (see DECISIONS.md).
- **No module** may put a `dk_unresolved_` key into a `pair_key` that gets
  analysed. The pipeline stops and asks. Enforced in `records.py`:
  `PairPrediction` and `ReconciledPair` reject such a key, and
  `DocumentedInteraction` accepts one only with `status: "identity_unresolved"`.
- **D2** must not report `not_documented` without recording which sources were
  searched. The status is a statement about coverage, not pharmacology.
- **D3** must not infer absence from a missing record. Tag every
  Stockley-derived claim `Stockley2010` so its age stays visible.
- **D4** must not produce different bits for the same input across runs.
- **E1** must not be regenerated once written. `make splits` refuses to
  overwrite.
- **E2** must not resample test or validation negatives. Training side only.
- **P1** must not emit a claim outside its applicability domain
  (`max_train_tanimoto < 0.3` → abstain).
- **P2** must not return `no_interaction`. The negative class is
  `no_positive_signal`.
- **R2** must not fire on an incomplete premise set. Half-matched rules are
  discarded silently, never reported as weak evidence.
- **X1** must not average signals into one score, and must not raise a tier
  because two sources agree. Correlated predictions are not independent
  confirmation.
- **X2** must not render a sentence with no provenance.

### The four permitted negative phrasings

Nothing else, anywhere, in any template or prompt:

- *No interaction record found in the sources searched (list them).*
- *No mechanistic route identified from the available properties.*
- *Below the model's reporting threshold.*
- *Outside the model's applicability domain — not assessed.*

Never "no interaction", "safe", or "no interaction expected". A test greps
rendered output for the forbidden phrasings and fails the build.

---

## Repo layout

```
ddi/
  contracts/records.py          # imports NOTHING from ddi.*
  data/{registry,interactions,properties}.py
  data/chem/standardize.py      # PURE, rdkit only, no ddi imports. D1 + D4 share it
  data/chem/features.py         # D4: fingerprints + descriptors
  data/sources/{rxnorm,pubchem,chembl,ddinter,dailymed,fda_table}.py
  evalh/{splits,negatives,baselines,metrics,runner}.py   # ships before models
  models/{properties,pairwise,calibration,domain}.py
  reasoning/{engine}.py
  report/{reconcile,tiering,render}.py
  cli.py
config/property_rules.v1.yaml
data/curated/pd_flags.csv       # HUMAN-SUPPLIED, never written by code
data/curated/intended_coadministration.csv  # CURATED + cited, never inferred
rules/pk_rules.v1.yaml
splits/v1/                      # COMMITTED, never regenerated at runtime
results/                        # COMMITTED CSVs, one per ablation run
tests/
Makefile
```

**Dependency rule:** `contracts` imports nothing. Everything imports
`contracts`. Only `models` may import `evalh`. `data/chem/standardize.py`
imports nothing from `ddi`; D1 imports only that module from `data/chem`. Enforced by an import-linter
test in CI, not by agreement.

### Make targets

```
make data       # ingest free sources into postgres
make card       # dataset card: counts, degree plot, label support
make splits     # generate splits/v1/* once; FAILS if they exist
make eval       # every model x split x baseline -> results/
make train-p1   # property predictor, per label
make train-p2   # pairwise model
make report     # end-to-end report for a drug list
make test       # contracts, split disjointness, tiering, phrase guard
```

---

## Data sources and licensing

| Source | Use | Terms |
|---|---|---|
| **RxNorm** (RxNav API) | name → ingredient, brands, combos | Free, no key |
| **PubChem** (PUG REST) | SMILES, InChIKey, CID | Free, no key, ~5 req/s |
| **DDInter 2.0** | documented interactions + mechanism text | CC BY-NC-SA 4.0 — note non-commercial in README |
| **FDA CYP tables** | CYP/transporter labels, strength-graded | Public domain |
| **Stockley's 9th ed.** | rule templates, exceptions, T1.2–1.4 | **All rights reserved.** Derived triples + page citations only. No PDF in repo, no verbatim text in any index |
| **ChEMBL** | bioactivity, supplementary | Free, CC BY-SA |
| **TDC** (`PyTDC`) | early harness data only | Cite dataset; use our own splits |
| **DrugBank** | optional bonus | Academic downloads currently paused |

---

## Conventions

- Python 3.11+. `pydantic` v2. Type hints everywhere.
- Every external call cached on disk, keyed by the query. Respect rate limits.
- Every module gets tests before it gets features.
- No notebooks in the critical path. Notebooks for exploration only.
- Commit `splits/v1/` and `results/*.csv`. They are artifacts, not build output.
- Every reported number comes from `make card` or `make eval`, regenerated —
  never typed from memory into a paper.

## Out of scope — state in README and the paper's limitations

Patient-specific risk. Three-or-more-drug interactions as anything but
enumerated pairs — **no combined risk score, by design**. Severity prediction
(pass retrieved severity verbatim with its citation). Management advice beyond
retrieved verbatim text. Food, herb and disease interactions. Biologics, which
skip the structure-dependent path by contract. Live database sync. The regimen
layer and the RAG/LLM explanation layer, both deferred.

Label it a research prototype, not for clinical use — in the UI, not only the
README.
