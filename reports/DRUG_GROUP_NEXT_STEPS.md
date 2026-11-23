# Drug-group prototype — what is validated, what is not, and what to do next

Written for the capstone team, deciding where the next block of effort goes.
Companion to [DRUG_GROUP_CLASSIFIER_RESEARCH.md](DRUG_GROUP_CLASSIFIER_RESEARCH.md) (full
method and figures) and [DRUG_GROUP_DEMO_GUIDE.md](DRUG_GROUP_DEMO_GUIDE.md) (how to run it).
Research prototype, not for clinical use.

## Validated

**The pipeline runs end to end and is reproducible.** Name → identity → SMILES → Morgan
fingerprint → calibrated per-class score → applicability-domain gate → deterministic rule
match → provenance-tagged output. Repeated runs are byte-identical, the frozen integrity
manifest verifies 369 protected files, and 13 drug-group tests plus the 1,028-test project
suite pass.

**Morgan fingerprints carry real group signal on held-out chemistry.** Against a shared
frozen split that holds out whole chemical groups (exact connectivity, Tanimoto ≥.85
neighbours, shared Murcko scaffold), the validation-selected ensemble reaches .803 macro
AUPRC versus .619 for descriptor-only logistic regression, with four of six classes clearing
the research gate.

**Two classes are genuinely usable.** hERG is the strongest and most trustworthy: AUROC .908
on a 17.9%-positive panel, in-domain selective precision .885 at 90.9% abstention. MAO-B is
the only class that beats the structural-similarity baseline with an interval clear of zero
(+.045 AP [+.009,+.086]).

**Abstention works and is not cosmetic.** Four of six groups refuse to score fluoxetine at
all on applicability-domain grounds; caffeine is withheld entirely as a development identity;
MAO-A and COX-1 emit nothing because no validation threshold qualified.

## Not validated

**Pair-level outcomes — nothing at all.** Zero verified exact positive and zero verified exact
negative pair outcomes across the reviewed candidates. Pair precision, recall and any
interval on them are unestimated, not merely uncertain. The 331 prediction-dependent
candidates are hypotheses.

**The SERT classifier is not a specific predictor, and it carries 281 of the 331 candidates.**
Its .978 AP is an artefact of a 90.2%-positive test panel with 17.4% specificity — close to
what always-positive would score. Its emitted premise list falsifies it directly: 5-HT₁
receptor agonists that are not uptake inhibitors (sumatriptan .996), ACE inhibitors (enalapril
.647), benzodiazepines (lorazepam .906), a peripherally restricted decarboxylase inhibitor
whose design excludes CNS entry (carbidopa .634), and oncology agents (tamoxifen .968). Of 108
distinct emitted SERT premise drugs only the tricyclics and close relatives have independently
documented transporter activity. **Treat every DG-001 and DG-004 candidate as unreliable until
this class is rebuilt.**

**Most of the supervised advantage over a parameter-free similarity lookup is not
demonstrated.** A Tanimoto nearest-neighbour vote reaches .791 macro AUPRC against .803, and
the released model wins with a clear interval on only two of six classes. The increment
concentrates on distant chemistry (+.038 AP at nearest-training Tanimoto [.30,.40) versus
+.001 at [.70,.85)), which is the right place for it but a narrow claim.

**Transfer beyond the ChEMBL-derived source mix.** No strict external assay test was
promotable; the FDA CiPA comparator overlapped the development set and the integrated hERG
alternative had mixed-source records.

**Exposure.** The classifier speaks about a molecule, never about a dose at a site. Nothing in
the pipeline knows that benzalkonium is an excipient or that ioflupane is a diagnostic
microdose.

## The shortest path to stronger pair-level evaluation

Ordered by value per unit effort. The first two are the ones worth doing.

### 1. Add an exposure gate before the rule layer — about 2 days, no training

The cheapest correctness win available. The triage flags now live in
`config/drug_group_triage.v1.json` and are applied *after* generation; move that check *before*
rule matching and the prototype stops emitting candidates it cannot defend. A curated route
and modality annotation (excipient, diagnostic microdose, topical-only, inhaled) over the
~1,500 drugs in the fixed universe removes 31 of 331 candidates outright and would have
prevented the single largest dependence in the whole audit: benzalkonium alone supplies a
premise to 23 candidates. This needs no model work and no new data licence.

### 2. Rebuild or retire the SERT class — about 3–4 days

Two options, and the second is better.

*Rebuild:* re-curate SERT with a balanced negative set. The present panel is 90.2% positive
because ChEMBL's SERT assays are dominated by compounds screened *because* someone expected
activity. Degree-matched or assay-matched negatives would make the metric mean something. This
is the same correction the parent project applies to pair negatives, applied one level down.

*Retire:* drop SERT premises from candidate generation and keep hERG. This loses 281 of 331
candidates and keeps 23 of the 23 that survived triage — i.e. it loses almost nothing that
survived scrutiny, and it is a one-line config change. **Recommended as the immediate step**,
with the rebuild as a separate experiment rather than a blocker.

### 3. Validate the 23 retained hERG hypotheses in a real assay — the only route to pair-level truth

These reduce to **5 distinct premise claims** (meclizine, cyclizine, chlorcyclizine,
phenyltoloxamine, nefazodone), of which only nefazodone is independently corroborated. A
commercial hERG patch-clamp panel on the four uncorroborated antihistamines would, for a few
hundred dollars and no project code, convert 20 of the 23 hypotheses from unverified to either
supported or refuted. **This is the single highest-information experiment available to the
project.** If the four antihistamines come back weak, DG-002 collapses alongside DG-004 and the
honest conclusion is that the group route adds coverage but not knowledge — a publishable
negative result under this project's own framing.

Pair-level *outcome* data (not premise data) would need a QT-interval cohort with matched
exposure; that is outside a 16-week capstone and should be named as future work rather than
attempted.

### 4. Put the neighbour baseline in the selection pool and gate — about half a day

It is already implemented and costs nothing to compute. The current gate requires beating
descriptor-only regression, a bar structural similarity clears unaided; requiring the selected
family to beat the neighbour comparator would have changed the COX-2 choice and would make the
gate mean what it claims.

### 5. Fix a latent test-suite defect — one line, found while securing this work

Not drug-group work, but it will cost someone an afternoon. **The suite is not idempotent in a
worktree that lacks the real 166 MB store.** `ddi/data/store.py:525` falls back to
`DEFAULT_URL = "sqlite:///data/ddi.sqlite"` when `DDI_DB` is unset and creates the file with an
empty schema; `tests/test_smoke.py:41` gates `needs_store` on `DB.exists()` alone. So:

1. First `pytest tests/` run in such a worktree: 1,030 pass, 20 skip — and the run silently
   leaves behind a 102 KB, 11-table, **zero-row** `data/ddi.sqlite`.
2. Second run: the file now exists, `needs_store` stops skipping, 13 store-dependent tests run
   against the empty schema and **5 fail** — `test_smoke` R-007, two in `test_intended`,
   `test_features` macromolecule exclusion, and the `test_demo` byte-identical check.

Nothing is wrong with the code under test; the failures are an artefact of the empty file. The
fix is to gate on content rather than existence, e.g. require a non-empty `drugs` table, or
have the default `Store` refuse to create a database it was not asked to build. Until then,
delete `data/ddi.sqlite` in the worktree before running the suite, or point `DDI_DB` at the real
store. This was diagnosed and the stray file removed, but the next full-suite run will recreate
it. It is deliberately left unfixed here because `tests/` and `ddi/data/store.py` are validated
components outside this experiment's scope.

### What not to do next

Do not promote the CYP3A substrate model, retune thresholds against clinical outcomes, widen
the applicability domain to raise coverage, or wire the group classifier into the validated
UI or the production pipeline. Do not count candidate pairs as a result: 331 became 23 under
scrutiny, and the count was never the finding.

## One-line status

A working, reproducible, honestly-evaluated molecular group classifier whose hERG class is
worth building on, whose SERT class should be retired today, and whose 331 candidate
interactions reduce to 5 premise claims that one bench assay could settle.
