# Mechanism Exploration — an optional research route for documented pairs

## The limitation this addresses

DDInter records that two drugs interact. It does not always record *why*. For
atorvastatin + montelukast the snapshot gives severity `Unknown` and mechanism text
`DDInter actions: unknown`.

The validated pipeline gives a retrieved record priority over prediction. In
`ddi/property_ml/runtime.py` that priority is one line inside `Predictor.rule_inputs`:

```python
if doc_status not in {"not_documented", "unavailable"}:
    return properties, []
```

When a record exists, P1 never runs for that pair and no predicted premise can reach R2. For
reporting this is right: a source record outranks a model, and a model should not be used to
decorate evidence that already exists.

For research it is limiting, because the suppression is unconditional. It fires just as hard
on a record that says nothing about mechanism as on one that states it. The consequence is
that the pairs we understand least are the ones the system says least about.

The distinction this feature exists to keep visible:

> **"An interaction record exists, but its mechanism is unknown" is not
> "the interaction is confirmed to be mechanistically explained."**

## What exploration does

It re-runs the mechanistic route with that one suppression lifted, and nothing else changed.
Concretely it calls the **same, unmodified** `rule_inputs`, passing `"not_documented"` in
place of the real status, then fires R2 and reconciles through X1 exactly as
`ddi/report/sections.py::rules_section` does.

Everything that makes a premise admissible still applies, because it all lives inside the
function being called:

| Check | Still enforced |
| --- | --- |
| A retrieved inhibitor claim outranks the model (`retrieved_inhibitor`) | yes |
| P1 may only supply a perpetrator premise when the **partner** has an independently retrieved FDA substrate claim (`independent_substrate`) | yes |
| Applicability domain, frozen threshold, release gate (`assess`) | yes, unchanged |
| TAU_RULE on predicted premises, applied by X1 | yes |
| A half-matched rule is discarded, never reported as weak evidence | yes |
| Predicted SERT premises excluded from group-rule candidates | yes, not re-enabled |
| P2 thresholds and applicability domain | untouched; exploration does not call P2 |

No model weights, features, thresholds, domains, gates or tiers were changed. The exploration
route is additive and on request: `POST /api/explore`, reached from an **Explore possible
mechanisms** button in the pair view. It never runs during `/api/analyse`.

## What it found for atorvastatin + montelukast

Exploration ran P1 on both drugs and **still abstained**. That is the honest answer, and the
reasons are specific:

| Drug | P1 outcome | Why |
| --- | --- | --- |
| montelukast | `outside_domain` | nearest training Tanimoto **0.2571** against a floor of **0.30**. No score is produced and none is used. |
| atorvastatin | `missing_independent_substrate` | montelukast's retrieved substrate claim is CYP2C8, not the CYP3A endpoint P1 predicts, so the partner cannot supply the other side. |

The rule audit shows how close the route came, and what it lacked:

| Rule | Direction | Present | Missing |
| --- | --- | --- | --- |
| R-007 cyp_inhibition | montelukast → atorvastatin | atorvastatin `cyp_substrate = CYP3A` (retrieved) | montelukast `cyp_inhibitor` |
| R-007 cyp_inhibition | atorvastatin → montelukast | montelukast `cyp_substrate = CYP2C8` (retrieved) | atorvastatin `cyp_inhibitor` |
| R-004 transporter_inhibition | montelukast → atorvastatin | atorvastatin `transporter_substrate = OATP1B1, OATP1B3` (retrieved) | montelukast `transporter_inhibitor` |
| R-008 cyp_induction | both | the same substrate claims | a `cyp_inducer` premise |

So the pair is **one premise short of a mechanism in three different rules**, and the model
that could have supplied that premise declined because the molecule is outside its
applicability domain. That is a far more useful research answer than silence, and it points
at exactly what new evidence would change it: a retrieved OATP1B1 or CYP3A inhibitor claim for
montelukast would let R-004 or R-007 fire on retrieved premises alone.

P2 remains outside its domain for this pair (nearest similarity 0.1951 against the same 0.30
floor) and exploration does not touch it.

## Does it ever actually fire? How often?

Measured, not assumed. Over the 2,106 verified drugs in the snapshot:

| Quantity | Count |
| --- | ---: |
| Drugs with an independently retrieved FDA CYP3A substrate claim (eligible victims) | 60 |
| Drugs already carrying a retrieved CYP3A inhibitor claim (P1 not needed) | 48 |
| Drugs P1 accepts as a predicted inhibitor premise — in domain and above threshold | **19** |
| **Documented pairs where P1 could supply the missing premise** | **379** |

So the route is not vacuous, but it is narrow, and the narrowness is the honest finding:
exploration can only help when the perpetrator happens to fall in P1's applicability domain
*and* the partner happens to carry an independent FDA CYP3A substrate claim. Both conditions
hold for 379 of ~259,000 documented pairs.

A separate ten-pair spot check over common statin/CYP3A combinations added **zero** new
findings — six reproduced the baseline's retrieved-premise mechanism, four found nothing. The
limiting factor across the system is retrieved premise coverage, not the suppression.

### A case where it does fire: bortezomib + alprazolam

| | |
| --- | --- |
| Record | documented, severity `Unknown`, mechanism `DDInter actions: unknown` |
| Baseline | 0 findings — P1 was suppressed by the record |
| P1 on bortezomib, suppression lifted | `accepted`, p = 0.7799, nearest training Tanimoto 0.478 (floor 0.30) |
| P1 on alprazolam | `missing_independent_substrate` — correctly not used |
| Premises | bortezomib `cyp_inhibitor = CYP3A` (**predicted**), alprazolam `cyp_substrate = CYP3A` (**retrieved**, moderate) |
| Result | R-007 fires on a complete premise set; X1 tiers it **3**, never 2, because the weakest premise is predicted |
| Verdict | `candidate_for_unknown_mechanism` |

The same pattern holds for bortezomib + budesonide, eplerenone, felodipine and loperamide,
all of which DDInter records with an unknown mechanism.

**This is a lead, not a finding.** It says the pair is consistent with CYP3A inhibition given
one predicted premise; it does not say that is why the source recorded the interaction.

> **Caution on alogliptin.** Ten of the 379 pairs route through alogliptin, which this
> project's own P1 validation audit already flagged: 50 extra rule candidates traced to it in
> the sensitivity analysis (`reports/P1_ALOGLIPTIN_CANDIDATES.csv`). Exploration will happily
> generate alogliptin hypotheses. They should be read with that audit open, which is exactly
> why these outputs are labelled hypotheses and tiered 3.

## Results across the pair categories

| Pair | Record | Baseline | Exploration | Verdict |
| --- | --- | --- | --- | --- |
| atorvastatin + montelukast | documented, mechanism unknown | P1 suppressed, 0 findings | P1 ran, both abstained, 0 findings | `no_mechanism`, with the missing premise named |
| bortezomib + alprazolam | documented, mechanism unknown | P1 suppressed, 0 findings | P1 accepted bortezomib, R-007 fires | `candidate_for_unknown_mechanism`, tier 3 |
| alogliptin + quetiapine | documented, mechanism `antagonism` | P1 suppressed, 0 findings | R-007 fires on a predicted premise | `additional_hypothesis` — read with the alogliptin audit |
| itraconazole + midazolam | documented, mechanism stated | P1 suppressed, 1 finding (tier 2) | same 1 finding, 0 new | `agrees_with_baseline` |
| econazole + triazolam | not documented | P1 ran, 1 finding (tier 3) | identical | `agrees_with_baseline` |
| caffeine + apixaban | not documented | 0 findings | 0 findings | `no_mechanism` |

The undocumented rows are the control: where the baseline already runs P1, exploration must
agree exactly, and it does. If it ever disagreed there, it would mean exploration was doing
something beyond lifting the suppression.

## Reading the output honestly

A hypothesis from this route is **not** evidence, and specifically:

- It does not confirm, explain or corroborate the retrieved record. A mechanism consistent
  with two drugs' properties is not the mechanism of a documented interaction; other
  explanations, including ones outside this rule base, remain equally possible.
- It never changes the record, its verbatim severity text, its provenance or its tier. The UI
  shows the retrieved evidence and the research output side by side, in separate panels, with
  the research panel marked *not evidence*.
- No severity, effect magnitude, direction of clinical effect or probability of harm is
  inferred anywhere. Severity is only ever quoted from the source that recorded it.
- A finding resting on a predicted premise is tier 3, never tier 2. Tier is assigned by X1
  alone, as everywhere else in the system.
- Abstention is a result. "No mechanistic route was found" is a statement about the premises
  available here, not evidence that the drugs do not interact.

## Verification

- `tests/test_mechanism_exploration.py` — **30 test cases** covering the pair categories
  (including the firing case and the abstention), the unknown-mechanism reading, premise
  sufficiency, tiering, determinism, provenance, the group route, the forbidden-claim guard,
  the input guards, unresolvable names, and a direct proof that the route writes nothing
  (store and P1 artifact SHA-256 unchanged, no `-wal`/`-journal` left behind).
- **Baseline parity**: the same seven analysis requests were run on
  `research/unified-ddi-local-final` and on this branch and the normalised JSON hashed —
  **7/7 identical**. A separate test asserts that running exploration between two analyses
  changes nothing in the second, which is what would catch a shared-cache leak.
- **Browser acceptance**: `scripts/browser_exploration.py`, **31/31** checks on real Chromium,
  across the abstention case, a documented pair with a stated mechanism, and the firing case,
  including that the page never claims the mechanism was established.
  `scripts/browser_acceptance.py` re-run unchanged on this branch: 30/30.
- Protected artifacts hashed before and after: unchanged.

## Limitations and what would improve it

1. The route can only find mechanisms this rule base can express. R-004, R-007 and R-008 are
   the fireable templates; most of R-001…R-023 are blocked on property fields no ingested
   source populates. Exploration inherits that ceiling exactly.
2. P1 predicts one endpoint, CYP3A4 inhibition. A pair whose mechanism is, say, OATP1B1
   inhibition cannot be reached by prediction at all today — only by retrieving the claim.
   Montelukast is precisely that case.
3. The applicability domain is doing real work here, and it is the binding constraint for the
   motivating pair. Widening it is not the fix; a model that scored montelukast confidently
   would be extrapolating.
4. **The highest-value next step** is retrieval, not modelling: an independently sourced
   OATP1B1/CYP3A inhibitor claim for montelukast would let R-004 or R-007 fire on retrieved
   premises alone, at tier 2, with no model in the path.
5. No exploration output has been checked against an independent account of these pairs'
   pharmacology. Until that happens the hypotheses are leads for a reviewer, nothing more.
