# Pharmacodynamic flag review (for a person with pharmacology)

Why: no bleeding, QT, serotonin, CNS-depression, hyperkalaemia or nephrotoxicity mechanism ever fires, because
`data/curated/pd_flags.csv` is empty. That file is HUMAN-SUPPLIED by project rule and code never writes it.

`pd_flags_review_sheet.csv` lists flags an AI assistant PROPOSED for common drugs in the test pools (88 rows, 56 drugs).
They are a starting point only. For every row:

1. `CONFIRM`: `y` if the drug really has this pharmacodynamic property in clinical use, `n` if not.
2. `strength`: strong | moderate | weak | unknown (use unknown if unsure).
3. `citation`: required for every `y` row, in one of the accepted forms: `Stockley2010:<page or table>`, `FDA:label:<setid>`, `PMID:<n>`.
   A row without a checkable citation is refused by the loader. Do not copy book text: page references only.
4. Add rows for flags the assistant missed.

Then run `python eval/pd_flags_review/check_sheet.py` from the project folder. It validates the sheet and PRINTS the confirmed
rows in `pd_flags.csv` format. A person copies them into `data/curated/pd_flags.csv`, then runs `make pd-flags` / the D3 build.

Also needed before bleeding can fire: the anticoagulant + antiplatelet rule. Table 1.7 of chapter 1 does not list bleeding, and rule
R-013 only binds a flag that BOTH drugs share. A person must cite the anticoagulants chapter for a new rule (see the note at the end
of `rules/pk_rules.v1.yaml`). The PD rules R-013 to R-018 are drafts; activating them is a team decision.
