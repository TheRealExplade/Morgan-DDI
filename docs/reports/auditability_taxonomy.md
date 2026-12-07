# Auditability rates and failure taxonomy, 813 Stockley's pairs (Job C)

Research prototype, not for clinical use. Design: `docs/protocols/auditability_taxonomy.md` (SHA-256 `5bbfb65b4ee42bb42ac5cb32cbbd4290e0b18dd08eda7fe9087f6fa8731ba1e7`), committed before any rate was measured. Every table is generated from `results/auditability_*`. The flag-on numbers were produced by the code of branch `research/p1-expansion-wired` at commit `a34d44b` (a git worktree, no code changed there); the flag-off numbers by `research/p1-expansion` at commit `81880cc`. **Not done:** the three X3 report sets (Kalyan's, being redone), any person rating, and any check that a cited page says what the rule says (the book is not in the repository).

## Rates (units: reported claims)

| Rate | Flag off | Flag on |
|---|---|---|
| Provenance, all claims | 721 / 726 (99.3%) | 725 / 730 (99.3%) |
| Provenance, documented claims | 621 / 621 (100.0%) | 621 / 621 (100.0%) |
| Provenance, rule claims | 100 / 105 (95.2%) | 104 / 109 (95.4%) |
| Citation, rule claims | 105 / 105 (100.0%) | 109 / 109 (100.0%) |
| Tier consistency, claims | 726 / 726 (100.0%) | 730 / 730 (100.0%) |
| Tier consistency, pair sections with a rule claim | 95 / 95 (100.0%) | 99 / 99 (100.0%) |
| Rule claims by premise source | {"FDA": 99, "Stockley": 64} | {"FDA": 103, "Stockley": 64, "predicted": 4} |

Outcomes of the 813 resolved pairs (A documented only, B rules only, C no evidence, D both): off {"C": 183, "A": 535, "D": 86, "B": 9}; on {"C": 179, "A": 535, "D": 86, "B": 13}.

### Definition changed after results were seen (both versions kept)

The first measurement matched a Stockley premise to the curated table by comparing drug-name spellings. It reported provenance for all claims of 711 / 726 (97.9%) (flag off) and 715 / 730 (97.9%) (flag on); the file is `results/auditability_summary_v1_name_match.json`. That version failed 15 rule claims. The definition was then changed to resolve each curated entry to a drug key the way the ingest did (`store.drug_for_name` on the entry's resolve name). Ten of the 15 then passed. The remaining 5 still fail because their curated entry names (Ciclosporin for the three cyclosporine pairs, Tiabendazole for caffeine with thiabendazole, Moclobemide for omeprazole with moclobemide) are not in the store's name map, and the registry lookup that the ingest used needs the network, which this job does not use. They are counted as failures; they are not shown to be wrong, only not verifiable offline.

### Claims that fail a rate

| Mode | Pair | Provenance | Citation | Tier |
|---|---|---|---|---|
| off | Cyclosporine + Modafinil | False | True | True |
| off | Cyclosporine + Nefazodone | False | True | True |
| off | Cyclosporine + St. John's Wort | False | True | True |
| off | Caffeine + Thiabendazole | False | True | True |
| off | Omeprazole + Moclobemide | False | True | True |
| on | Cyclosporine + Modafinil | False | True | True |
| on | Cyclosporine + Nefazodone | False | True | True |
| on | Cyclosporine + St. John's Wort | False | True | True |
| on | Caffeine + Thiabendazole | False | True | True |
| on | Omeprazole + Moclobemide | False | True | True |

## Failure taxonomy

Every pair that ends in no evidence (outcome C) or in a mismatch gets exactly one category (first rule that applies, in the protocol's order). 'Unresolved name' rows are outside the 813.

| Category | Flag off | Flag on |
|---|---|---|
| unresolved_name | 69 | 69 |
| tag_cannot_express | 162 | 158 |
| no_premise | 2 | 2 |
| gate_held_back | 0 | 3 |
| premise_not_characterised | 19 | 16 |
| wrong_enzyme | 5 | 5 |
| wrong_mechanism | 0 | 0 |
| wrong_enzyme_and_mechanism | 0 | 0 |
| total no-evidence pairs in the 813 (outcome C) | 183 | 179 |

Rule claims that the tags cannot judge ('not checkable'): off 28, on 32 (information only, not failures). 'Gate held back' is zero with the flag off by construction.

## What this shows

* Citations and tiers are consistent for every reported claim in both modes. That is what the code path should guarantee; the rates check it. They do not show that a page says what the rule says.
* The only provenance failures are the five rule claims above, all with one cause: a curated Stockley entry whose spelling the store cannot resolve offline. That is a checker limitation, not a finding that a premise is wrong.
* Most no-evidence pairs are ones whose Stockley tags the rule base cannot express at all ('tag cannot express'); missing premises explain few, and the gate explains three (flag on). With the flag on, four pairs leave 'tag cannot express' because a rule now fires on them (none of the four has a tag the rules can judge, see 'not checkable'), and three pairs are re-labelled from 'premise not characterised' to 'gate held back'.
* Predicted premises add 4 rule claims in flag-on mode, all tier 3 with the label 'passes the gate with screen help'.

## Not done

* The three X3 report sets (Kalyan's, being redone).
* Any person rating, and any check of cited page content against the book.
* The accuracy of the Stockley tags themselves (used as given).
* Everything is for these 813 pairs; flag-on results are screen-driven for the expansion isoforms and carry the label 'passes the gate with screen help'.
