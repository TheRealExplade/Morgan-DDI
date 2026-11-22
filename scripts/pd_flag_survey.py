"""PD flags from RxClass EPC/MoA: coverage and reach, MEASURED BEFORE BUILDING.

Reads RxClass through ddi.data.sources.rxclass (FDA SPL has_epc / has_moa,
MED-RT has_moa; the cached endpoint the ATC measurement uses) and assigns flags
with the ingest's own map (ddi.data.pd_classes.load_map ->
config/pd_flag_map.v1.yaml), so the survey and the ingest can never disagree.
Writes nothing to the store.

Two drug sets, because they answer different questions:
  * FEATURISABLE — the 1,528 drugs with a stored Representation (flag
    populations, as asked);
  * IDENTIFIED — every verified, non-mixture drug in the store, biologics
    included. Pharmacodynamic rules need no structure and no CYP/transporter
    data, so this is their natural population; thrombolytics, for one, are
    all proteins.

Sections
  1. Shared-flag rules R-013..R-018 (rules/pk_rules.v1.yaml), on the metabolic
     population `make reach` quotes and on every flagged identified drug.
  2. Cross-flag rules R-020..R-023 (supplied from Stockley ch.12/19, held
     under `blocked:`), on every pair of identified drugs carrying the flags,
     documented and undocumented. Flags outside the contract vocabulary
     (thrombolytic, nsaid, ssri) come from the map's measurement_only section.

Writes reports/pd_flag_survey.{md,json}.

    make pd-survey
"""

from __future__ import annotations

import json
import sys
from itertools import combinations
from pathlib import Path

from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ddi.data import store as S  # noqa: E402
from ddi.data.pd_classes import load_map  # noqa: E402
from ddi.data.registry import default_registry  # noqa: E402
from ddi.data.sources.rxclass import classes_for  # noqa: E402
from ddi.reasoning.reach import universe  # noqa: E402

OUT = ROOT / "reports"
SHARED = {"R-014": "qt_prolonging", "R-015": "serotonergic", "R-016": "cns_depressant",
          "R-017": "nephrotoxic", "R-018": "hyperkalaemic"}
AP_OR_TL = {"antiplatelet", "thrombolytic"}          # the supplied antiplatelet_or_thrombolytic
CROSS = {   # rule -> (flags one drug needs, flags the other needs, citation)
    "R-020": ({"anticoagulant"}, {"antiplatelet"}, "ch.12 p.407"),
    "R-021": (AP_OR_TL, AP_OR_TL, "ch.19 p.813"),
    "R-022": (AP_OR_TL, {"nsaid"}, "ch.19 p.813"),
    "R-023": (AP_OR_TL, {"ssri"}, "ch.19 p.813"),
}
# SENSITIVITY: the supplied antiplatelet_or_thrombolytic with MED-RT's thrombolytic
# MoA classes added (not clean: they also hold plasminogen and defibrotide).
AP_OR_TL_BROAD = AP_OR_TL | {"thrombolytic_medrt_moa"}
CROSS_BROAD = {"R-021": (AP_OR_TL_BROAD, AP_OR_TL_BROAD), "R-022": (AP_OR_TL_BROAD, {"nsaid"}),
               "R-023": (AP_OR_TL_BROAD, {"ssri"})}
# Members of FDA's EPC Serotonin Reuptake Inhibitor that are not SSRIs (see the
# map's caveat). Used only to ATTRIBUTE R-023 pairs, never to filter a flag.
NON_SELECTIVE_SRI = ("nefazodone", "trazodone")
POP_FLAGS = ("anticoagulant", "antiplatelet", "thrombolytic", "thrombolytic_medrt_moa",
             "nsaid", "ssri")


def measure() -> dict:
    fmap = load_map()
    st = S.default_store()
    f = default_registry().f
    with st.engine.connect() as c:
        rows = {r.drug_key: r for r in c.execute(select(
            S.drugs.c.drug_key, S.drugs.c.rxcui, S.drugs.c.modality,
            S.drugs.c.identity_status, S.drugs.c.canonical_name)).all()}
        feat = sorted(set(c.execute(select(S.fingerprints.c.drug_key)).scalars()))
    ident = sorted(k for k, r in rows.items()
                   if r.identity_status == "verified" and r.modality != "mixture" and r.rxcui)
    facts = {k: classes_for(f, rows[k].rxcui) for k in sorted(set(ident) | set(feat))}
    F = {k: set(fmap.assign(v, include_measurement_only=True)) for k, v in facts.items()}
    F_epc = {k: set(fmap.assign({x for x in v if x.class_type == "EPC"},
                                include_measurement_only=True)) for k, v in facts.items()}
    u = universe(st, "metabolic")
    docs, graph, names = u["docs"], u["graph"], u["names"]
    meta = u["characterised"]
    fe = [k for k in feat if k in F]

    def split(pairs):
        und = [p for p in pairs if p not in docs]
        return {"pairs": len(pairs), "documented": len(pairs) - len(und),
                "undocumented": len(und),
                "undocumented_ddinter_covers_both":
                    sum(1 for p in und if p[0] in graph and p[1] in graph),
                "undocumented_ddinter_does_not_cover_both":
                    sum(1 for p in und if not (p[0] in graph and p[1] in graph)),
                "undocumented_pairs": sorted(" + ".join(sorted((names[a], names[b])))
                                             for a, b in und)}

    def matches(a, b, x, y):
        return bool((F[a] & x and F[b] & y) or (F[b] & x and F[a] & y))

    cross = {}
    for rid, (x, y, cite) in CROSS.items():
        carriers = sorted(k for k in ident if F[k] & (x | y))
        pairs = [p for p in combinations(carriers, 2) if matches(*p, x, y)]
        cross[rid] = {"citation": cite, "needs": [sorted(x), sorted(y)],
                      "identified_drugs_carrying": len(carriers),
                      "identified": split(pairs),
                      "featurisable_only": split([p for p in pairs
                                                  if p[0] in fe and p[1] in fe]),
                      "metabolic_population_only": split([p for p in pairs
                                                          if p[0] in meta and p[1] in meta])}
    for rid, (x, y) in CROSS_BROAD.items():
        carriers = sorted(k for k in ident if F[k] & (x | y))
        cross[rid]["identified_broad_thrombolytic"] = split(
            [p for p in combinations(carriers, 2) if matches(*p, x, y)])
    ns = {k for k in ident if names.get(k) in NON_SELECTIVE_SRI}

    def via_non_selective(p):         # every ssri-side drug of the pair is non-selective
        sides = [k for k in p if "ssri" in F[k]]
        return bool(sides) and all(k in ns for k in sides)
    x23, y23, _ = CROSS["R-023"]
    r023 = [p for p in combinations(sorted(k for k in ident if F[k] & (x23 | y23)), 2)
            if matches(*p, x23, y23)]
    cross["R-023"]["attribution"] = {
        "pairs_only_via_trazodone_or_nefazodone": split([p for p in r023 if via_non_selective(p)]),
        "pairs_via_an_ssri": split([p for p in r023 if not via_non_selective(p)])}
    any_cross = sorted({p for rid, (x, y, _) in CROSS.items()
                        for p in combinations(sorted(k for k in ident if F[k] & (x | y)), 2)
                        if matches(*p, x, y)})
    shared = {}
    for rid, flag in SHARED.items():
        carriers = sorted(k for k in ident if flag in F[k])
        pairs = list(combinations(carriers, 2))
        shared[rid] = {"flag": flag, "featurisable_drugs": sum(1 for k in fe if flag in F[k]),
                       "identified_drugs": len(carriers), "identified": split(pairs),
                       "metabolic_population": split([p for p in pairs
                                                      if p[0] in meta and p[1] in meta])}
    pops = {fl: {"featurisable_epc": sum(1 for k in fe if fl in F_epc[k]),
                 "featurisable_epc_or_moa": sum(1 for k in fe if fl in F[k]),
                 "identified_epc_or_moa": sum(1 for k in ident if fl in F[k])}
            for fl in POP_FLAGS}
    return {"map_version": fmap.version, "featurisable_drugs": len(fe),
            "identified_drugs": len(ident), "metabolic_population_drugs": len(meta),
            "with_epc": sum(1 for k in fe if any(x.class_type == "EPC" for x in facts[k])),
            "with_moa": sum(1 for k in fe if any(x.class_type == "MOA" for x in facts[k])),
            "flag_populations": pops, "shared_flag_rules": shared, "cross_flag_rules": cross,
            "cross_flag_any": split(any_cross),
            "measurement_only_flags": sorted(fmap.measurement_only)}


def _row(rid, x, extra):
    i = x["identified"]
    return (f"| {rid} | {extra} | {i['pairs']:,} | {i['documented']:,} | {i['undocumented']:,} | "
            f"{i['undocumented_ddinter_covers_both']:,} | "
            f"{i['undocumented_ddinter_does_not_cover_both']:,} |")


def render(r: dict) -> str:
    L = ["# PD flags from RxClass EPC/MoA — coverage and reach, measured before building", "",
         f"Map config/pd_flag_map.v1.yaml ({r['map_version']}), applied by the ingest's own "
         "loader. **Nothing is written to the store.** Flags "
         f"{', '.join(r['measurement_only_flags'])} are outside the contract's pd_flag "
         "vocabulary: measured here, never ingested.", "",
         f"Of {r['featurisable_drugs']:,} featurisable drugs, {r['with_epc']:,} have at least "
         f"one EPC and {r['with_moa']:,} at least one MoA. Pharmacodynamic rules need no "
         "structure and no CYP/transporter data, so reach is measured over every identified "
         f"drug ({r['identified_drugs']:,}: verified, not a mixture, biologics included).", "",
         "## Flag populations", "",
         "| flag | featurisable, from EPC | featurisable, EPC or MoA | identified, EPC or MoA |",
         "|---|---:|---:|---:|"]
    for fl, x in r["flag_populations"].items():
        L.append(f"| {fl} | {x['featurisable_epc']} | {x['featurisable_epc_or_moa']} | "
                 f"{x['identified_epc_or_moa']} |")
    head = ("| rule | needs | pairs | documented | undocumented | undocumented, DDInter "
            "covers both | undocumented, DDInter does not |\n|---|---|---:|---:|---:|---:|---:|")
    L += ["", "## Cross-flag rules R-020..R-023 (blocked; supplied from Stockley ch.12/19)", "",
          "Every pair of identified drugs whose flags satisfy the rule in some assignment.", "",
          head]
    for rid, x in r["cross_flag_rules"].items():
        L.append(_row(rid, x, " × ".join("/".join(s) for s in x["needs"]) + f" ({x['citation']})"))
    a = r["cross_flag_any"]
    L += [f"| any of R-020..R-023 | — | {a['pairs']:,} | {a['documented']:,} | "
          f"{a['undocumented']:,} | {a['undocumented_ddinter_covers_both']:,} | "
          f"{a['undocumented_ddinter_does_not_cover_both']:,} |", "",
          "Pairs in more than one rule count once on the 'any' row. The same counts restricted "
          "to featurisable drugs, and to the metabolic population:", "",
          "| rule | featurisable: pairs / undocumented | metabolic population: pairs / "
          "undocumented |", "|---|---:|---:|"]
    for rid, x in r["cross_flag_rules"].items():
        fz, mp = x["featurisable_only"], x["metabolic_population_only"]
        L.append(f"| {rid} | {fz['pairs']} / {fz['undocumented']} | {mp['pairs']} / "
                 f"{mp['undocumented']} |")
    L += ["", "**Sensitivity — thrombolytics from MED-RT MoA** (adds alteplase, reteplase, "
          "tenecteplase, anistreplase, streptokinase, but also plasminogen and defibrotide; not "
          "clean): pairs / undocumented: " + "; ".join(
              f"{rid} {x['identified_broad_thrombolytic']['pairs']} / "
              f"{x['identified_broad_thrombolytic']['undocumented']}"
              for rid, x in r["cross_flag_rules"].items() if "identified_broad_thrombolytic" in x)
          + ".", ""]
    at = r["cross_flag_rules"]["R-023"]["attribution"]
    L += ["**R-023 attribution.** FDA's EPC Serotonin Reuptake Inhibitor also holds trazodone "
          "and nefazodone, which are not selective. Pairs whose SRI side is only one of those "
          f"two: {at['pairs_only_via_trazodone_or_nefazodone']['pairs']} "
          f"({at['pairs_only_via_trazodone_or_nefazodone']['undocumented']} undocumented); "
          f"pairs through an SSRI: {at['pairs_via_an_ssri']['pairs']} "
          f"({at['pairs_via_an_ssri']['undocumented']} undocumented).", ""]
    L += ["", "Undocumented cross-flag pairs:", ""]
    for rid, x in r["cross_flag_rules"].items():
        und = x["identified"]["undocumented_pairs"]
        L.append(f"- {rid} ({len(und)}): " + (", ".join(und) if und else "none"))
    L += ["", "## Shared-flag rules R-013..R-018 (draft)", "", head]
    for rid, x in r["shared_flag_rules"].items():
        L.append(_row(rid, x, x["flag"]))
    L += ["", "On the metabolic population (`make reach`, "
          f"{r['metabolic_population_drugs']} drugs), undocumented pairs with both drugs "
          "flagged: " + ", ".join(f"{rid} {x['metabolic_population']['undocumented']}"
                                  for rid, x in r["shared_flag_rules"].items()) + "."]
    return "\n".join(L) + "\n"


def main() -> None:
    r = measure()
    OUT.mkdir(exist_ok=True)
    (OUT / "pd_flag_survey.json").write_text(json.dumps(r, indent=2), encoding="utf-8")
    (OUT / "pd_flag_survey.md").write_text(render(r), encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(render(r))


if __name__ == "__main__":
    main()
