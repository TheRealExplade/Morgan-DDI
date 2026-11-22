"""Rebuild tests/data/gold_200.csv from the hand labels in gold_labels.txt.

NOT a build step and NOT part of the test suite. Run by hand when a label
changes:   python tests/data/build_gold.py

Deliberately independent of ddi.*: its own HTTP code and its own logic. The hand
label (category, input, expected ingredient names, expected status) is the
ground truth. The lookups only attach InChIKeys to the LABELLED ingredient names
and raise review flags where sources disagree with the label or each other:

  PubChem  name(label) -> InChIKey           (primary)
  ChEMBL   pref_name(label) -> InChIKey      (independent cross-check)
  RxNav    label -> tty must be IN            (naming check)
  RxNav    input -> related IN == label set   (consistency check)

Responses are cached in tests/data/http_cache (same file format as
ddi.data.cache), so a rebuild runs offline once fetched.

Label syntax: category|input|ingredients|status|note, where ingredients are
';'-separated RxNorm IN names. "ingredient=lookup" means the expected structure
is PubChem's for "lookup" (e.g. "valproate=valproic acid": RxNorm's IN is the
anion's name; the reference structure is the neutral parent).
"""

import csv
import hashlib
import json
import os
import ssl
import sys
import time
from datetime import date
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).parent
CACHE = HERE / "http_cache"
LEGACY = Path(os.environ["GOLD_LEGACY_CACHE"]) if os.environ.get("GOLD_LEGACY_CACHE") else None
_client = None
_last: dict[str, float] = {}


def _http():
    global _client
    if _client is None:
        import httpx
        try:
            import truststore
            verify = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        except ImportError:
            verify = True
        _client = httpx.Client(timeout=120, verify=verify)
    return _client


def get(url, *, attempts=4, fetch=True):
    name = hashlib.sha256(url.encode()).hexdigest() + ".json"
    p = CACHE / name
    if p.exists():
        d = json.loads(p.read_text(encoding="utf-8"))
        return d["status"], d["body"]
    if LEGACY and (LEGACY / name).exists():  # one-off migration of an older cache
        d = json.loads((LEGACY / name).read_text(encoding="utf-8"))
        _store(p, url, d["status"], d["body"])
        return d["status"], d["body"]
    if not fetch:
        return None, None
    host = url.split("/")[2]
    for attempt in range(attempts):
        gap = time.monotonic() - _last.get(host, 0)
        if gap < 0.25:                      # <= 4 req/s per host
            time.sleep(0.25 - gap)
        _last[host] = time.monotonic()
        try:
            r = _http().get(url)
        except Exception as e:
            print("  retry", url, e, file=sys.stderr)
            time.sleep(2 ** attempt)
            continue
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(2 ** attempt)
            continue
        if r.status_code in (200, 404):
            _store(p, url, r.status_code, r.text)
        return r.status_code, r.text
    return None, None


def _store(p, url, status, body):
    CACHE.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"url": url, "status": status, "body": body,
                             "fetched_on": date.today().isoformat()},
                            ensure_ascii=False, indent=1), encoding="utf-8")


def js(url):
    s, b = get(url)
    return json.loads(b) if s == 200 and b else None


def pubchem_keys(name):
    d = js(f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/{quote(name, safe='')}"
           f"/property/InChIKey/JSON")
    if not d:
        return []
    return sorted({p["InChIKey"] for p in d["PropertyTable"]["Properties"] if p.get("InChIKey")})


def _chembl_url(name):
    return (f"https://www.ebi.ac.uk/chembl/api/data/molecule.json?pref_name__iexact="
            f"{quote(name.upper(), safe='')}&format=json")


def _chembl_parent_url(chembl_id):
    return f"https://www.ebi.ac.uk/chembl/api/data/molecule/{chembl_id}.json"


def _parents_needed(name):
    s, b = get(_chembl_url(name), fetch=False)
    if s != 200 or not b:
        return []
    return [m["molecule_hierarchy"]["parent_chembl_id"]
            for m in json.loads(b).get("molecules") or []
            if (m.get("molecule_hierarchy") or {}).get("parent_chembl_id")
            not in (None, m["molecule_chembl_id"])]


def prefetch_chembl(names):
    """ChEMBL answers in 15-70 s and often times out. It is only a cross-check,
    so it is fetched up front, concurrently, with backoff; the main pass then
    reads the cache only and never waits on ChEMBL."""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(lambda n: get(_chembl_url(n), attempts=4), sorted(names)))
        parents = sorted({p for n in names for p in _parents_needed(n)})
        list(ex.map(lambda p: get(_chembl_parent_url(p), attempts=4), parents))


def chembl_key(name):
    """ChEMBL's InChIKey for the PARENT of the molecule named ``name``.

    ChEMBL's pref_name can be a hydrate or salt record (LISINOPRIL is
    CHEMBL419213, the dihydrate); its own molecule_hierarchy names the parent.
    """
    s, b = get(_chembl_url(name), fetch=False)
    d = json.loads(b) if s == 200 and b else None
    if not d:
        return None, "chembl-unavailable"
    keys = set()
    for m in d.get("molecules") or []:
        parent = (m.get("molecule_hierarchy") or {}).get("parent_chembl_id")
        if parent and parent != m["molecule_chembl_id"]:
            ps, pb = get(_chembl_parent_url(parent), fetch=False)
            if ps != 200 or not pb:
                return None, "chembl-parent-unavailable"
            m = json.loads(pb)
        keys.add((m.get("molecule_structures") or {}).get("standard_inchi_key"))
    keys.discard(None)
    if not keys:
        return None, "chembl-no-record"
    if len(keys) > 1:
        return None, "chembl-multi"
    return keys.pop(), None


def rx_ids(name):
    d = js(f"https://rxnav.nlm.nih.gov/REST/rxcui.json?name={quote(name, safe='')}&search=2")
    return ((d or {}).get("idGroup") or {}).get("rxnormId") or []


def rx_tty(cui):
    d = js(f"https://rxnav.nlm.nih.gov/REST/rxcui/{cui}/properties.json")
    return ((d or {}).get("properties") or {}).get("tty")


def rx_in_names(cui):
    d = js(f"https://rxnav.nlm.nih.gov/REST/rxcui/{cui}/related.json?tty=IN")
    return {c["name"] for g in ((d or {}).get("relatedGroup") or {}).get("conceptGroup") or []
            for c in g.get("conceptProperties") or []}


def read_labels(path):
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            cat, inp, ings, status, note = line.split("|")
            parsed = [tuple(i.split("=", 1)) if "=" in i else (i, i)
                      for i in ings.split(";") if i]
            yield cat, inp, parsed, status, note


def main(labels=HERE / "gold_labels.txt", out_csv=HERE / "gold_200.csv",
         review_txt=HERE / "gold_review.txt"):
    if os.environ.get("GOLD_SKIP_CHEMBL_FETCH") != "1":
        prefetch_chembl({lookup for cat, _, ings, _, _ in read_labels(labels)
                         if cat != "biologic" for _, lookup in ings})
    rows, flags = [], []
    for cat, inp, ings, status, note in read_labels(labels):
        fl, keys, confirmed = [], [], []
        for ing, lookup in ings:
            if "IN" not in {rx_tty(i) for i in rx_ids(ing)}:
                fl.append(f"label '{ing}' is not a current RxNorm IN")
            if cat == "biologic":
                keys.append("")
                continue
            pk = pubchem_keys(lookup)
            ck, cerr = chembl_key(lookup)
            if len(pk) != 1:
                fl.append(f"PubChem gives {len(pk)} keys for '{lookup}': {pk}")
            keys.append(pk[0] if pk else "")
            if cerr:
                fl.append(f"{cerr} for '{lookup}' (no cross-check)")
                confirmed.append(False)
            elif pk and ck != pk[0]:
                fl.append(f"PubChem/ChEMBL disagree for '{lookup}': {pk[0]} vs {ck}"
                          + (" (same skeleton: stereochemistry)" if ck[:14] == pk[0][:14] else ""))
                confirmed.append(False)
            else:
                confirmed.append(bool(pk))
        # yes: an independent source (ChEMBL parent) gives the identical full
        # key, stereo layer included, for every ingredient.  n/a: no structure
        # is expected (biologic, ambiguous, unresolved).
        if status != "verified" or cat == "biologic":
            stereo = "n/a"
        else:
            stereo = "yes" if confirmed and all(confirmed) else "unconfirmed"
        if cat != "generic" and status == "verified":
            ids = rx_ids(inp)
            if not ids:
                fl.append(f"RxNav has no current concept for input '{inp}'")
            else:
                got = set().union(*(rx_in_names(i) if rx_tty(i) != "IN" else {inp.lower()}
                                    for i in ids))
                if got != {i for i, _ in ings}:
                    fl.append(f"RxNav input->IN gives {sorted(got)} != label")
        rows.append({"input_name": inp,
                     "expected_ingredient": ";".join(i for i, _ in ings),
                     "expected_inchikey": ";".join(keys), "expected_status": status,
                     "stereo_confirmed": stereo,
                     "notes": f"category={cat}" + (f"; {note}" if note else "")})
        if fl:
            flags.append((cat, inp, fl))

    by_ing = {r["expected_ingredient"]: r["expected_inchikey"] for r in rows}
    for r in rows:
        if "pair_with=" in r["notes"]:
            partner = r["notes"].split("pair_with=")[1].strip()
            a, b = r["expected_inchikey"], by_ing.get(partner, "")
            if not a or not b or a == b or a[:14] != b[:14]:
                flags.append(("stereo", r["input_name"],
                              [f"pair check failed: {a} vs {partner} {b}"]))

    with open(out_csv, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["input_name", "expected_ingredient",
                                           "expected_inchikey", "expected_status",
                                           "stereo_confirmed", "notes"])
        w.writeheader()
        w.writerows(rows)
    with open(review_txt, "w", encoding="utf-8") as fh:
        fh.write("# Review flags from build_gold.py. A human must clear each one.\n")
        for cat, inp, fl in flags:
            fh.write(f"[{cat}] {inp}\n" + "".join(f"    - {f}\n" for f in fl))
    n_yes = sum(r["stereo_confirmed"] == "yes" for r in rows)
    n_struct = sum(r["stereo_confirmed"] != "n/a" for r in rows)
    print(f"{len(rows)} rows, {len(flags)} flagged -> {review_txt}; "
          f"stereo_confirmed=yes for {n_yes} of {len(rows)} ({n_struct} rows expect a structure)")


if __name__ == "__main__":
    main()
