"""`make data`: ingest the free sources into the store (data/ddi.sqlite).

    python -m ddi.data.build ddinter      # D2
    python -m ddi.data.build properties   # D3
    python -m ddi.data.build features     # D4: featurise + store-wide audit
    python -m ddi.data.build all

Each step is idempotent and writes its report to reports/ingest_<step>.json.
Network responses are cached in .cache/http, so a re-run is offline.
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from pathlib import Path

from ddi.data.cache import DEFAULT_LIMITS, DiskCache, Fetcher, httpx_transport
from ddi.data.sources import ddinter

RAW = Path("data/raw")
REPORTS = Path("reports")


def fetcher() -> Fetcher:
    return Fetcher(DiskCache(".cache/http"), httpx_transport(timeout=180),
                   limits={**DEFAULT_LIMITS, **ddinter.HOST_RATE})


def _jsonable(x: object) -> object:
    if isinstance(x, dict):
        return {(k if isinstance(k, str) else "|".join(map(str, k)) if isinstance(k, tuple)
                 else str(k)): _jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, set)):
        return [_jsonable(v) for v in x]
    return x


def _write(step: str, report: object) -> None:
    REPORTS.mkdir(exist_ok=True)
    # Not dataclasses.asdict: it rebuilds a Counter by COUNTING its (k, v)
    # pairs, which garbles every count.
    if hasattr(report, "__dataclass_fields__"):
        report = {f: (dict(v) if isinstance(v, dict) else v)
                  for f, v in vars(report).items()}
    data = _jsonable(report)
    (REPORTS / f"ingest_{step}.json").write_text(
        json.dumps(data, indent=2, default=str, sort_keys=True), encoding="utf-8")
    print(f"{step}: report -> {REPORTS / f'ingest_{step}.json'}")


def step_ddinter() -> None:
    from ddi.data.interactions import ingest_ddinter
    d = RAW / "ddinter"
    d.mkdir(parents=True, exist_ok=True)
    f = fetcher()
    for code in ddinter.ATC_FILES:      # bulk CSVs: the cross-check
        p = d / f"ddinter_downloads_code_{code}.csv"
        if not p.exists():
            r = f.get(ddinter.csv_url(code))
            p.write_text(r.text, encoding="utf-8")
    _write("ddinter", ingest_ddinter(d, fetcher=f))


def step_properties() -> None:
    """D3: the FDA tables. ChEMBL and the curated files join this step when
    they exist; its report is the per-label coverage number."""
    from ddi.data.properties import ingest_properties, scaffold_pd_flags
    scaffold_pd_flags()
    _write("properties", ingest_properties(fetcher=fetcher()))


def step_features() -> None:
    """D4 over every drug in the store, with the store-wide Gate 1 audit."""
    from ddi.data.chem.audit import run
    _write("features", run())


STEPS = {"ddinter": step_ddinter, "properties": step_properties, "features": step_features}


ALL = ["ddinter", "properties", "features"]


def main(argv: list[str]) -> None:
    steps = ALL if argv in ([], ["all"]) else argv
    for s in steps:
        STEPS[s]()


if __name__ == "__main__":
    main(sys.argv[1:])
