PYTHON ?= python

.PHONY: test data card splits negatives eval train-p1 reach coadmin-scan atc-ceiling bootstrap-widths demo pd-survey pd-flags stockley demo-brief

test:
	$(PYTHON) -m pytest -q

# Ingest the free sources into data/ddi.sqlite (idempotent; HTTP cached in .cache/http)
data:
	$(PYTHON) -m ddi.data.build all

# Dataset card from the store -> reports/dataset_card.md (every number regenerated)
card:
	$(PYTHON) -m ddi.data.card

# E1: generate splits/v1 ONCE. Refuses to overwrite: splits are a committed artifact.
splits:
	$(PYTHON) -m ddi.evalh.splits

# E2: freeze the exhaustive evaluation set -> splits/v1/eval_pairs/ (refuses to overwrite)
negatives:
	$(PYTHON) -m ddi.evalh.negatives

# E3 (and, from Part 6, P2): every model x split x grouping x label -> results/*.csv
eval:
	$(PYTHON) -m ddi.evalh.baselines

# P1: property prediction, CYP3A on the characterised universe -> reports/p1_cyp3a.*
# Reads splits/v1, writes neither splits nor results/.
train-p1:
	$(PYTHON) -m ddi.models.properties

# R2 reach: rule firings over Path A (documented) and Path B (undocumented)
# pairs of characterised drugs, risk and intended-effect findings counted
# separately -> reports/r2_reach.{md,json}, reports/r2_ddinter_concordance.md.
reach:
	$(PYTHON) -m ddi.reasoning.reach

# Flag rule firings plausibly in the deliberate-inhibitor class (boosting and
# relatives) for review -> reports/coadministration_scan.{md,json}. Flags only.
coadmin-scan:
	$(PYTHON) -m ddi.reasoning.coadmin_scan

# Ceiling measurement: do TRUE ATC class-pairs predict the DDInter label under
# the harness's splits and negatives? No classifier. -> reports/atc_ceiling.*
atc-ceiling:
	$(PYTHON) scripts/atc_ceiling.py

# Naive pair bootstrap vs clustered drug bootstrap on run 1's cells (P2 from the
# saved boosters, never retrained; B1/B2 on the same pairs) -> reports/bootstrap_widths.*
bootstrap-widths:
	$(PYTHON) scripts/bootstrap_widths.py

# Eight fixed pairs through `ddi check`, each outcome verified before it is shown;
# fails on drift or on any forbidden phrasing -> stdout and reports/demo_output.txt
demo:
	$(PYTHON) scripts/demo.py

# PD flags from RxClass EPC/MoA, measured before any ingest: coverage per rule and
# reach on the `make reach` population -> reports/pd_flag_survey.*
pd-survey:
	$(PYTHON) scripts/pd_flag_survey.py

# INGEST RxClass-derived pd_flag claims into the store as their own property
# source (`RxClass`, retrieved, one claim per class). Never writes
# data/curated/pd_flags.csv. Run after `make data`. Metabolic populations are
# unaffected by construction (ddi.data.properties.EVIDENCE_FAMILIES).
pd-flags:
	$(PYTHON) -m ddi.data.pd_classes

# D3: Stockley's ch.1 Tables 1.2-1.4 CYP claims (data/curated/stockleys_ch1_cyp_properties.csv)
# into the store beside the FDA claims; derived triples with page citations only.
# Run after `make data`.
stockley:
	$(PYTHON) -m ddi.data.stockley

# The same run as `make demo`, rendered in about one screen (reports/demo_brief.txt).
demo-brief:
	$(PYTHON) scripts/demo.py --brief

.PHONY: ui
ui:
	$(PYTHON) -B -m ui.server
