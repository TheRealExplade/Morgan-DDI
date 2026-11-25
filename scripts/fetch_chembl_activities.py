"""Reconstruct a ChEMBL web-interface-shaped activity export from the REST API.

This is NOT the web interface. The frozen CYP3A4 export
(models/p1-chembl-cyp3a4-v1/curation.json) came from the ChEMBL web UI; this
script rebuilds the same 49 columns over the public REST API so a fetch is
scriptable and dated. Three columns the activity endpoint does not carry are
joined from elsewhere, and the provenance file records how completely each
join resolved:

    Assay Organism  <- /assay      (per distinct assay)
    Target Type     <- /target     (constant for a single-target fetch)
    Source Name     <- /source     (src_id -> src_description)

Assay Organism matters most: it drives `nonhuman_matrix` and
`assay_species_unverified` in ddi.property_ml.curate, the largest exclusion
bucket. ChEMBL leaves it unset for many assays, which is a genuine absence
rather than a join failure, so the provenance file reports the joined-assay
count and the blank-organism share separately.

    python -m scripts.fetch_chembl_activities --target-id CHEMBL340 \
        --out data/raw/chembl/cyp3a4_api_activities_raw.csv \
        --provenance reports/p1-chembl-v37-api/cyp3a4_fetch.json

The CSV lands in gitignored data/raw/; the provenance JSON is the committed
artifact. Curation and training are deliberately not run here.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = "https://www.ebi.ac.uk/chembl/api/data"
# A generic client name: never the operator's identity or contact details.
USER_AGENT = "Morgan-DDI-research/1.0"
PAGE = 1000
ASSAY_CHUNK = 50

# The frozen CYP3A4 web export is SEMICOLON-delimited, so match it. With a
# comma delimiter, curate()'s csv.Sniffer inferred doublequote=False on this
# file and mis-parsed 48 rows into shifted fields (wrong_target). QUOTE_ALL
# leaves the sniffer nothing to guess.
WRITE_DIALECT = {"delimiter": ";", "quoting": csv.QUOTE_ALL}

# The frozen export's 49 columns, in its order. ddi.property_ml.curate.FIELDS
# is the subset curation actually reads; the rest are carried for shape.
COLUMNS = [
    "Molecule ChEMBL ID", "Molecule Name", "Molecule Max Phase", "Molecular Weight",
    "#RO5 Violations", "AlogP", "Compound Key", "Smiles", "Standard Type",
    "Standard Relation", "Standard Value", "Standard Units", "pChEMBL Value",
    "Data Validity Comment", "Comment", "Uo Units", "Ligand Efficiency BEI",
    "Ligand Efficiency LE", "Ligand Efficiency LLE", "Ligand Efficiency SEI",
    "Potential Duplicate", "Assay ChEMBL ID", "Assay Description", "Assay Type",
    "BAO Format ID", "BAO Label", "Assay Organism", "Assay Tissue ChEMBL ID",
    "Assay Tissue Name", "Assay Cell Type", "Assay Subcellular Fraction",
    "Assay Parameters", "Assay Variant Accession", "Assay Variant Mutation",
    "Target ChEMBL ID", "Target Name", "Target Organism", "Target Type",
    "Document ChEMBL ID", "Source ID", "Source Name", "Document Journal",
    "Document Year", "Cell ChEMBL ID", "Properties", "Action Type",
    "Standard Text Value", "Value", "Modality",
]
# Columns the web UI populates that this path leaves blank. None is read by
# curate(); filling them would need one /molecule call per compound.
NOT_FETCHED = ["Molecule Max Phase", "Molecular Weight", "#RO5 Violations",
               "AlogP", "Compound Key"]


def get(path: str, *, retries: int = 5, **params) -> dict:
    url = f"{BASE}/{path}?" + urllib.parse.urlencode(params)
    for attempt in range(retries):
        try:
            request = urllib.request.Request(
                url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
            with urllib.request.urlopen(request, timeout=120) as response:
                return json.loads(response.read())
        except Exception as exc:                      # noqa: BLE001 - retry any transport error
            if attempt == retries - 1:
                raise
            print(f"  retry {attempt + 1}/{retries - 1}: {exc}", file=sys.stderr, flush=True)
            time.sleep(2 * (attempt + 1))
    raise AssertionError("unreachable")


def paged(path: str, key: str, **params):
    """Yield every record of a paginated collection."""
    seen, offset = 0, 0
    while True:
        page = get(path, limit=PAGE, offset=offset, **params)
        records = page[key]
        yield from records
        seen += len(records)
        total = page["page_meta"]["total_count"]
        print(f"  {seen}/{total}", flush=True)
        if seen >= total or not records:
            return
        offset += PAGE
        time.sleep(0.25)


def text(value) -> str:
    """Empty string for an absent value: curate.present() treats the literal
    strings 'none'/'null'/'na' as absent too, so never write them.

    Also substitutes embedded double quotes with single quotes and flattens
    newlines/tabs, because curate() SNIFFS the dialect and the sniffer infers
    doublequote=False on these files: an escaped "" inside a quoted field is
    then mis-read and shifts every later field in the row. The frozen web
    export contains ZERO double-quote characters in any field (its 172,318 ""
    are empty quoted fields) and renders them as single quotes instead --
    verified against the live API for assay CHEMBL3889087, whose raw
    description holds "400x" where the frozen export holds '400x'. Matching
    that convention rather than deleting the character takes Assay Description
    to exact agreement. None of curate's regexes (isoform names, \\bhuman\\b,
    inhibition, TDI) depend on either quote character.
    """
    if value is None:
        return ""
    out = str(value).replace('"', "'")
    for ws in ("\r\n", "\r", "\n", "\t"):
        out = out.replace(ws, " ")
    return out


def nested(value, key: str) -> str:
    """Flatten a nested API object to the scalar the export column carries.

    /activity returns `action_type` as an OBJECT
    ({'action_type': 'INHIBITOR', 'description': ..., 'parent_type': ...}), not
    the bare string the web export's column holds. str()-ing it writes a dict
    repr, which curate.assay_exclusion compares against "INHIBITOR" and
    discards as `other_action` -- 975 CYP3A4 and 421 CYP2D6 rows that are all
    genuinely INHIBITOR. Lists (activity_properties) flatten the same way.
    """
    if isinstance(value, dict):
        return text(value.get(key))
    if isinstance(value, (list, tuple)):
        return "|".join(nested(v, key) for v in value)
    return text(value)


def activity_row(activity: dict, assay: dict, target: dict, sources: dict) -> dict:
    efficiency = activity.get("ligand_efficiency") or {}
    row = {
        "Molecule ChEMBL ID": text(activity.get("molecule_chembl_id")),
        "Molecule Name": text(activity.get("molecule_pref_name")),
        "Smiles": text(activity.get("canonical_smiles")),
        "Standard Type": text(activity.get("standard_type")),
        "Standard Relation": text(activity.get("standard_relation")),
        "Standard Value": text(activity.get("standard_value")),
        "Standard Units": text(activity.get("standard_units")),
        "pChEMBL Value": text(activity.get("pchembl_value")),
        "Data Validity Comment": text(activity.get("data_validity_comment")),
        "Comment": text(activity.get("activity_comment")),
        "Uo Units": text(activity.get("uo_units")),
        "Ligand Efficiency BEI": text(efficiency.get("bei")),
        "Ligand Efficiency LE": text(efficiency.get("le")),
        "Ligand Efficiency LLE": text(efficiency.get("lle")),
        "Ligand Efficiency SEI": text(efficiency.get("sei")),
        "Potential Duplicate": text(activity.get("potential_duplicate")),
        "Assay ChEMBL ID": text(activity.get("assay_chembl_id")),
        "Assay Description": text(activity.get("assay_description")),
        "Assay Type": text(activity.get("assay_type")),
        "BAO Format ID": text(activity.get("bao_format")),
        "BAO Label": text(activity.get("bao_label")),
        "Assay Organism": text(assay.get("assay_organism")),
        "Assay Tissue ChEMBL ID": text(assay.get("assay_tissue_chembl_id")),
        "Assay Tissue Name": text(assay.get("assay_tissue_name")),
        "Assay Cell Type": text(assay.get("assay_cell_type")),
        "Assay Subcellular Fraction": text(assay.get("assay_subcellular_fraction")),
        "Assay Parameters": text(assay.get("assay_parameters") or ""),
        "Assay Variant Accession": text(activity.get("assay_variant_accession")),
        "Assay Variant Mutation": text(activity.get("assay_variant_mutation")),
        "Target ChEMBL ID": text(activity.get("target_chembl_id")),
        "Target Name": text(target.get("pref_name")),
        "Target Organism": text(activity.get("target_organism")),
        "Target Type": text(target.get("target_type")),
        "Document ChEMBL ID": text(activity.get("document_chembl_id")),
        "Source ID": text(activity.get("src_id")),
        "Source Name": text(sources.get(activity.get("src_id"))),
        "Document Journal": text(activity.get("document_journal")),
        "Document Year": text(activity.get("document_year")),
        "Cell ChEMBL ID": text(assay.get("cell_chembl_id")),
        "Properties": nested(activity.get("activity_properties") or "", "type"),
        "Action Type": nested(activity.get("action_type"), "action_type"),
        "Standard Text Value": text(activity.get("standard_text_value")),
        "Value": text(activity.get("value")),
        "Modality": text(activity.get("modality")),
    }
    for column in COLUMNS:
        row.setdefault(column, "")
    return row


def read_with(path: Path, dialect) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle, dialect=dialect))


def acceptance_check(path: Path, expected_rows: int) -> dict:
    """Parsing via curate()'s own Sniffer path must equal the explicit dialect.

    ddi.property_ml.curate.curate() sniffs the dialect from the first line
    rather than being told it. This asserts the sniffed parse is identical to
    the dialect we wrote with, that every row carries the Target Type we set,
    and that no row spills into csv's restkey (the signature of shifted
    fields).
    """
    with path.open(encoding="utf-8-sig", newline="") as handle:
        sniffed = csv.Sniffer().sniff(handle.readline(), delimiters=",;\t")
    explicit = read_with(path, csv.excel if WRITE_DIALECT["delimiter"] == ","
                         else type("d", (csv.excel,), WRITE_DIALECT))
    via_sniffer = read_with(path, sniffed)
    bad_target = sum(1 for r in via_sniffer if r.get("Target Type") != "SINGLE PROTEIN")
    extra_fields = sum(1 for r in via_sniffer if None in r)
    return {
        "sniffed_delimiter": sniffed.delimiter,
        "sniffed_doublequote": sniffed.doublequote,
        "rows_explicit": len(explicit),
        "rows_via_sniffer": len(via_sniffer),
        "rows_match_expected": len(via_sniffer) == expected_rows,
        "parses_identical": explicit == via_sniffer,
        "bad_target_type_rows": bad_target,
        "rows_with_extra_fields": extra_fields,
        "ok": (explicit == via_sniffer and len(via_sniffer) == expected_rows
               and bad_target == 0 and extra_fields == 0),
    }


def pinned_versions() -> list[str]:
    """pip freeze of the interpreter running this fetch."""
    try:
        out = subprocess.run([sys.executable, "-m", "pip", "freeze"],
                             capture_output=True, text=True, timeout=180, check=True)
        return [line for line in out.stdout.splitlines() if line.strip()]
    except Exception as exc:                          # noqa: BLE001
        return [f"pip freeze unavailable: {exc}"]


def fetch(target_id: str, standard_type: str, out: Path, provenance: Path, *,
          standard_flag: bool = True) -> dict:
    started = datetime.now(timezone.utc)
    status = get("status.json")
    release = status.get("chembl_db_version")
    print(f"{release}, released {status.get('chembl_release_date')}", flush=True)

    # standard_flag=1 restricts to ChEMBL's standardised activity rows. The
    # frozen CYP3A4 web export holds 12,359 rows; unfiltered /activity returns
    # 13,887 and standard_flag=1 returns 12,326, so the web UI evidently
    # exports standardised rows only. Without it ~520 rows arrive with no
    # value, relation or units and land in curate's `invalid_measurement`.
    query = {"target_chembl_id": target_id, "standard_type": standard_type}
    if standard_flag:
        query["standard_flag"] = 1
    print(f"activities: {target_id} / {standard_type} "
          f"(standard_flag={'1' if standard_flag else 'any'})", flush=True)
    activities = list(paged("activity.json", "activities", **query))

    target = get(f"target/{target_id}.json")
    print(f"target_type={target.get('target_type')!r}", flush=True)

    print("sources", flush=True)
    sources = {s["src_id"]: s.get("src_description")
               for s in paged("source.json", "sources")}

    assay_ids = sorted({a["assay_chembl_id"] for a in activities if a.get("assay_chembl_id")})
    print(f"assays to join: {len(assay_ids)}", flush=True)
    assays: dict[str, dict] = {}
    for start in range(0, len(assay_ids), ASSAY_CHUNK):
        chunk = assay_ids[start:start + ASSAY_CHUNK]
        page = get("assay.json", assay_chembl_id__in=",".join(chunk), limit=ASSAY_CHUNK)
        for assay in page["assays"]:
            assays[assay["assay_chembl_id"]] = assay
        time.sleep(0.2)
    print(f"assays joined: {len(assays)}/{len(assay_ids)}", flush=True)

    rows = [activity_row(a, assays.get(a.get("assay_chembl_id"), {}), target, sources)
            for a in activities]

    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, **WRITE_DIALECT)
        writer.writeheader()
        writer.writerows(rows)

    acceptance = acceptance_check(out, len(rows))
    print("acceptance: " + json.dumps(acceptance), flush=True)
    if not acceptance["ok"]:
        raise SystemExit(f"acceptance check failed for {out}: {acceptance}")

    blank_organism = sum(1 for r in rows if not r["Assay Organism"])
    report = {
        "script": "scripts/fetch_chembl_activities.py",
        "acquisition": "ChEMBL REST API reconstruction, NOT the web-interface export",
        "chembl_release": release,
        "chembl_release_date": status.get("chembl_release_date"),
        "fetched_at_utc": started.isoformat(timespec="seconds"),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "target_id": target_id,
        "target_pref_name": target.get("pref_name"),
        "standard_type": standard_type,
        "standard_flag_filter": 1 if standard_flag else None,
        "write_dialect": {"delimiter": WRITE_DIALECT["delimiter"], "quoting": "QUOTE_ALL",
                          "text_normalisation": "embedded double quotes -> single quotes; "
                                                "CR/LF/tab flattened to space"},
        "acceptance_check": acceptance,
        "csv": str(out),
        "csv_sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
        "csv_bytes": out.stat().st_size,
        "rows": len(rows),
        "columns": len(COLUMNS),
        "distinct_compounds": len({r["Molecule ChEMBL ID"] for r in rows if r["Molecule ChEMBL ID"]}),
        "distinct_assays": len(assay_ids),
        "join_coverage": {
            "assay_organism": {
                "source": "/assay",
                "assays_requested": len(assay_ids),
                "assays_resolved": len(assays),
                "rows_with_value": len(rows) - blank_organism,
                "rows_blank": blank_organism,
                "blank_share": round(blank_organism / len(rows), 6) if rows else None,
                "note": "A resolved assay may still carry no organism; ChEMBL leaves it "
                        "unset. Blank rows reach curate() as assay_species_unverified "
                        "unless the description says 'human'.",
            },
            "target_type": {
                "source": "/target",
                "value": target.get("target_type"),
                "rows_with_value": sum(1 for r in rows if r["Target Type"]),
                "rows_blank": sum(1 for r in rows if not r["Target Type"]),
            },
            "source_name": {
                "source": "/source",
                "sources_known": len(sources),
                "rows_with_value": sum(1 for r in rows if r["Source Name"]),
                "rows_blank": sum(1 for r in rows if not r["Source Name"]),
            },
        },
        "columns_not_fetched": NOT_FETCHED,
        "python": sys.version.split()[0],
        "pip_freeze": pinned_versions(),
    }
    provenance.parent.mkdir(parents=True, exist_ok=True)
    provenance.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    summary = {k: v for k, v in report.items() if k != "pip_freeze"}
    print(json.dumps(summary, indent=2, sort_keys=True), flush=True)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--target-id", required=True, help="e.g. CHEMBL340 (CYP3A4)")
    parser.add_argument("--out", type=Path, required=True, help="CSV path (keep under data/raw/)")
    parser.add_argument("--provenance", type=Path, required=True,
                        help="committed JSON path (keep OUT of data/raw/)")
    parser.add_argument("--standard-type", default="IC50")
    flag = parser.add_mutually_exclusive_group()
    flag.add_argument("--standard-flag", dest="standard_flag", action="store_true",
                      default=True, help="restrict to standardised rows (default)")
    flag.add_argument("--no-standard-flag", dest="standard_flag", action="store_false",
                      help="fetch every row, including unstandardised ones")
    parser.add_argument("--overwrite", action="store_true",
                        help="replace an existing CSV; refuses by default")
    args = parser.parse_args()
    if args.out.exists() and not args.overwrite:
        parser.error(f"{args.out} exists; pass --overwrite to replace it")
    fetch(args.target_id, args.standard_type, args.out, args.provenance,
          standard_flag=args.standard_flag)


if __name__ == "__main__":
    main()
