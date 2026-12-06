"""Supplementary evidence from DrugBank annotations (adapted from ddi/'s channel-overlap route).

Two things, both optional and both clearly separated from the paper's validated, X1-tiered path:

  * supplementary routes: drug P is annotated an inhibitor/inducer of an enzyme or transporter that drug V
    is annotated a substrate of. DrugBank grades no potency, so a route is "admitted by the annotations",
    never a quantified effect.
  * supplementary documented record: DrugBank states an interaction for the pair.

Measured on the 813 Stockley's pairs (results/supplement_eval.json): documented reach 76.4% -> 89.9%, and on the
132 pairs whose monograph names a CYP enzyme, the route names a supported enzyme for 83% (Morgan rules: 39%) at
equal precision. Not X1-tiered and never merged into a tier: it is shown under its own "Supplementary" label.

LICENCE: DrugBank is not redistributable. data/drugbank_supplement.sqlite is local-only.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "drugbank_supplement.sqlite"
SOURCE = "DrugBank 5.1 annotation (academic export); potency not graded"


@dataclass
class Route:
    perpetrator: str                 # drug_key
    victim: str
    gene: str
    kind: str                        # enzyme | transporter
    mechanism: str                   # cyp_inhibition | cyp_induction | transporter_inhibition | transporter_induction
    action: str                      # inhibitor | inducer
    flags: list[str] = field(default_factory=list)
    source: str = SOURCE


class Supplement:
    def __init__(self, path: Path = DB):
        if not Path(path).is_file():
            raise FileNotFoundError(f"{path} not found; run scripts/build_drugbank_supplement.py")
        self._con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False)
        self.pk: dict[str, dict[tuple[str, str], set[str]]] = {}
        for key, kind, gene, actions in self._con.execute("select drug_key, kind, gene, actions from pk"):
            self.pk.setdefault(key, {}).setdefault((kind, gene), set()).update(json.loads(actions))

    def documented(self, ka: str, kb: str) -> str | None:
        a, b = sorted((ka, kb))
        row = self._con.execute("select description from pairs where a_key=? and b_key=?", (a, b)).fetchone()
        return row[0] if row else None

    def routes(self, ka: str, kb: str) -> list[Route]:
        out: list[Route] = []
        for p, v in ((ka, kb), (kb, ka)):
            P, V = self.pk.get(p, {}), self.pk.get(v, {})
            for (kind, gene), acts in P.items():
                if "substrate" not in V.get((kind, gene), ()): continue
                for act in ("inhibitor", "inducer"):
                    if act not in acts: continue
                    mech = ("cyp_" if kind == "enzyme" else "transporter_") + ("inhibition" if act == "inhibitor" else "induction")
                    flags = []
                    if "substrate" in acts: flags.append("perpetrator is also annotated a substrate of this protein")
                    if {"inhibitor", "inducer"} <= acts: flags.append("annotated as both inhibitor and inducer")
                    out.append(Route(p, v, gene, kind, mech, act, flags))
        out.sort(key=lambda r: (r.kind != "enzyme", r.gene, r.perpetrator))
        return out

    def has_annotations(self, key: str) -> bool:
        return key in self.pk


@lru_cache(maxsize=1)
def get_supplement() -> Supplement | None:
    try:
        return Supplement()
    except FileNotFoundError:
        return None
