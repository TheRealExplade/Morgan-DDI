# The demo — eight pairs, and what each one shows

**Research prototype — not for clinical use.**

```
make demo         # full, auditable output  -> reports/demo_output.txt
make demo-brief   # about one screen         -> reports/demo_brief.txt
```

Both commands run eight fixed drug pairs through `ddi check` once and write
both renderings from that single run, so the two can never disagree. Before
printing a pair, the demo checks through `ddi check --json` that the system
still produces the outcome the pair is there to show. If an outcome has drifted
(a rule stops firing, a record appears), the run fails instead of narrating
something that is no longer true. Each rendering is byte-identical across
consecutive runs, and a test asserts that every pair in the full output also
appears in the brief one.

**The full output** is the auditable artifact: every input with its drug key,
every source behind every premise, every exception, and the three-state block
for each silent pair. **The brief rendering** is for showing people:
- the prototype warning and one sources line, given once;
- about five lines per pair: the pair and its tiers, what it demonstrates, the
  record line, the finding (perpetrator → victim, both premises with grades),
  and its conclusion and citation;
- exceptions collapsed to a count;
- for a silent pair, the data-gap sentence and the single state that applies;
- a closing one-line tally of what the eight pairs showed.

## How to read a pair

- **Summary**: which routes produced evidence. ★ marks a mechanism *derived*
  for a pair with no documented record.
- **tier 1**: a documented record, retrieved verbatim from DDInter 2.0 and
  cited by record id.
- **tier 2**: a mechanism a rule derived from *retrieved* drug properties (the
  FDA drug-interaction tables). Each rule line reads: perpetrator → victim; each
  premise as *drug: property = value (grade)*, with every source behind it and
  its as-of date; the rule's conclusion; and the rule's citation (Stockley's 9th
  ed., chapter 1, with page).
- **exception (R-…)**: the rule's own caveats, from the same citation.
- Tiers are per route and are never combined. A record and a rule agreeing does
  not raise either tier.

Negatives appear only in the system's four permitted phrasings. The guard runs
on `ddi check`'s output and again on everything the demo adds, and a forbidden
phrase fails the run. During the build it caught the demo's own legend twice.

## The eight pairs

| # | pair | what it demonstrates | what to notice |
|---|---|---|---|
| 1 | warfarin + fluconazole | A documented pair where the mechanism is derived as well: the DDInter record (tier 1) and R-007, CYP2C9 inhibition (tier 2). | The two routes sit side by side, each with its own evidence. The rule names its premises and the FDA source of each, and the Stockley page. The tier stays 2 even though the record agrees. |
| 2 | darunavir + posaconazole | **The case the system exists for.** DDInter has no record of the pair; R-007 derives CYP3A inhibition from the two drugs' retrieved properties. | The ★ Summary. The record line uses the permitted phrasing and names the source searched. The finding still lists every premise and citation, so a reader can check it without trusting the system. |
| 3 | posaconazole + sildenafil | The same route on a pair flagged during the R2 reach review as a likely gap in the interaction source. | A derived mechanism is a candidate for review, not a verdict. The system says what it derived and from what; it does not say DDInter is wrong. |
| 4 | clozapine + mexiletine | R-007 on **CYP1A2**. | The route is not a CYP3A detector. The enzyme is whatever the retrieved properties bind. |
| 5 | tacrolimus + zanubrutinib | R-008, **induction**: exposure to tacrolimus *falls*. | The direction reverses, and so do the caveats (slow onset; the danger is at withdrawal). A weak inducer and a sensitive substrate keep separate grades, never merged into one number. |
| 6 | cobicistat + darunavir | **Intended effect.** The same CYP3A inhibition, but here it is the therapy (pharmacokinetic boosting). | The rule still fires and the premises are still shown, so the mechanism is not hidden. The risk conclusion is replaced by the curated rationale. Its two citations (an RxNorm fixed-dose concept and the FDA pharmacologic class) appear in the sources, and the rule's risk exceptions are withheld with a line saying so. |
| 7 | apixaban + fluconazole | **A limit: a data gap.** Documented, but apixaban has no property claims in the FDA tables, so R-007 matches only fluconazole's half and is discarded. | The "Data gap" line. Apixaban is *uncharacterised*, not shown to lack the property. The "why no mechanism" block marks state 2 and names R-007. |
| 8 | warfarin + aspirin | **A limit: rules matched in part and discarded as incomplete.** Warfarin's CYP2C9 substrate claim half-matches R-007 and R-008; aspirin has no property claims. | DDInter's action for this pair is *synergy*, which is pharmacodynamic. Every active rule is pharmacokinetic. The rules for additive pharmacodynamic effects are drafted but have no data yet (`pd_flags.csv` is awaiting curation), and chapter 1 gives no citation for additive bleeding at all. A real, documented interaction is outside what the rule base can express, and the output says why rather than going quiet. |

**Pairs 7 and 8 are there to show the system's limits, not its strengths.**
They are documented interactions that the mechanistic route cannot reach. Pair 7
is blocked by property coverage, pair 8 by both coverage and the rule base's
pharmacokinetic scope. The honest output is the record (tier 1) plus a stated
reason the derivation route stayed silent.

## The strongest contrast: pairs 2 and 6

Pairs 2 and 6 are the same mechanism with opposite framings: the same rule
(R-007), the same enzyme (CYP3A), the same victim (darunavir). In pair 2 it is
a risk; in pair 6 it is the therapy, because cobicistat + darunavir is curated
as a deliberate combination with two citations. The engine derives the
mechanism both times, and only the cited framing differs. That is the clearest
evidence in the demo that the rule engine is not naive pattern-matching. Both
renderings say so, and the demo checks the shared rule, enzyme and victim
against the data on every run rather than asserting it.

## The three silent states

When no mechanism is derived, the output marks which of three states applies,
because they say different things:

1. **No rule matched any part of the drugs' properties.** The rule base has
   nothing to say about these properties.
2. **Matched in part, then discarded as incomplete.** A route was attempted and
   the properties ran out. It is never reported as weak evidence.
3. **Matched fully, but the weakest *predicted* premise is below TAU_RULE.**
   The mechanistic structure is there and only confidence is missing.

The demo shows state 2 (pairs 7 and 8). **States 1 and 3 do not occur among the
eight pairs:**

- every pair here has at least one characterised drug whose properties touch a
  rule;
- state 3 cannot occur anywhere in the current system, because every premise
  is a retrieved property. TAU_RULE applies only to *predicted* premises, and
  the property predictor (P1) is parked as a negative result.

The output says this on every silent pair ("cannot apply here: every property
claim on this pair is retrieved"), rather than leaving the box blank. The marking
of all three states is covered by unit tests (`tests/test_sections_states.py`).

## Not shown here

A model score (tier 4): the pairwise model is a measured negative result
(reports/RESULTS.md §2.3) and is not part of `ddi check`. Patient-specific
risk, severity prediction and combined multi-drug scores are out of scope by
design.
