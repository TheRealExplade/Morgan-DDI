# DDI prediction system

**Research prototype — not for clinical use.** Nothing this system prints is
medical advice, and the absence of a finding is never evidence that a
combination is free of risk.

Given a list of drugs, `ddi check` enumerates every unordered pair and reports,
for each, what the ingested sources document and (in later batches) what can be
derived or predicted — every line with its evidence. See `CLAUDE.md` for the
design and `DECISIONS.md` for what has been settled.

```bash
pip install -e .            # installs the `ddi` command (run from the repo root)
make data                   # ingest free sources into data/ddi.sqlite
ddi resolve "warfarin"
ddi check warfarin aspirin fluconazole
ddi card                    # dataset statistics
make test
```

## Local research viewer

From the repo root, with an existing `data/ddi.sqlite` (or after `make data`):

```bash
python -m pip install -r ui/requirements.txt
make ui
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). On Windows without Make,
run `python -B -m ui.server`. Flask serves a single HTML page with a Pair view,
eight demo presets and a List view for three to eight names. The page renders
the same `ddi check --json` pipeline and shows the property and rule trace.

The viewer opens SQLite read-only. It uses the same `DDI_DB`, `DDI_CACHE_DIR`
and `DDI_OFFLINE=1` options as the CLI. New identity lookup responses stay in
memory. The collapsed P2 panel loads saved research models on first use,
which can take several seconds. It shows their scores independently of the
interaction and mechanistic evidence. The requirements pin the RDKit and
scikit-learn versions used by the saved feature and calibration artifacts.

## Limitations

- **Identity resolution covers US clinical nomenclature.** Names are resolved
  through RxNorm, which is US-only. A non-US brand name may resolve to a
  *same-named ingredient*: "Crocin", a common paracetamol brand in India,
  resolves to crocin, a saffron carotenoid, and is marked verified because the
  name match is exact. The CLI flags any identity with no clinical records
  ("check this is the drug you meant"), but it cannot tell you what you meant.
  Use generic (INN/USAN) names where possible.
- Interactions are documented only as far as the ingested sources document them
  (currently DDInter 2.0). "No interaction record found in the sources
  searched" is a statement about those sources.
- **The applicability-domain check is inert in the primary setting.** S0 holds
  out *pairs*, not drugs, so both endpoints of every S0 test pair are also
  training drugs and their nearest-training-drug Tanimoto is exactly 1.0 —
  `min_pair_tanimoto` and `median_pair_tanimoto` are both 1.0 on every S0
  split. The 0.0000 abstention rate there is a property of how the split is
  built, not a measurement of chemical coverage, and no part of the headline
  S0 result is guarded by a domain check. The same mechanism discards 34% of
  S1 and 57% of S2 test pairs, and discarded a large fraction of the test set
  in the P1 property work — so its silence on S0 should not be read as the
  model being comfortably inside its domain.
- Out of scope by design: patient-specific risk, combined risk scores for three
  or more drugs, severity prediction, management advice beyond verbatim source
  text, food/herb/disease interactions, and the structure-based path for
  biologics.

## Data licences

- **DDInter 2.0** — CC BY-NC-SA 4.0: **non-commercial use only**, share-alike.
  Raw files are kept out of the repository (`data/raw/`, gitignored).
- RxNorm, PubChem, FDA tables: public / free. Stockley's: derived triples and
  page citations only; no text.
