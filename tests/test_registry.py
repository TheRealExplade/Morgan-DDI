"""D1 tests. Offline by default against tests/data/http_cache.

DDI_RECORD=1          hit the live APIs and fill the fixture cache.
DDI_REGEN_FIXTURES=1  rewrite tests/fixtures/drug.*.json from the registry.
"""

import csv
import inspect
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

import pytest

from ddi.contracts.records import Drug
from ddi.data import registry as reg
from ddi.data.cache import DiskCache, Fetcher, NetworkDisabled, httpx_transport
from ddi.data.registry import Registry, unresolved_key
from ddi.data.sources import rxnorm

DATA = Path(__file__).parent / "data"
FIXTURES = DATA / "http_cache"
DRUG_FIXTURES = Path(__file__).parent / "fixtures"
RECORD = os.environ.get("DDI_RECORD") == "1"
REGEN = os.environ.get("DDI_REGEN_FIXTURES") == "1"


def _load_gold():
    with open(DATA / "gold_200.csv", newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        r["category"] = r["notes"].split(";")[0].removeprefix("category=").strip()
    return rows


GOLD = _load_gold()
# Known limitations are pinned exactly as D1 behaves today and kept OUT of the
# accuracy headline: their expected value is D1's answer, not the clinically
# intended drug, so counting them as correct would inflate the score.
CORE = [r for r in GOLD if r["category"] != "limitation"]
LIMITATIONS = [r for r in GOLD if r["category"] == "limitation"]


@pytest.fixture(scope="session")
def registry():
    return Registry(Fetcher(DiskCache(FIXTURES), httpx_transport() if RECORD else None))


_resolved: dict[str, Drug] = {}


def _resolve(registry, name, **kw) -> Drug:
    key = json.dumps([name, kw], sort_keys=True)
    if key not in _resolved:
        _resolved[key] = registry.resolve(name, **kw)
    return _resolved[key]


def judge(registry, row, d):
    """(correct, identity_wrong, detail). identity_wrong means a wrong
    ingredient or wrong structure was returned — the unforgivable case."""
    exp = row["expected_status"]
    if d.identity_status != exp:
        # A non-verified answer is a visible miss; a verified answer where the
        # label says ambiguous/unresolved is a guess, i.e. a wrong answer.
        wrong = d.identity_status == "verified"
        return False, wrong, f"identity_status={d.identity_status} expected={exp}"
    if exp != "verified":
        return True, False, ""

    ings = row["expected_ingredient"].split(";")
    keys = row["expected_inchikey"].split(";")
    if len(ings) > 1:
        if d.modality != "mixture":
            return False, True, f"modality={d.modality} expected=mixture ({d.canonical_name})"
        parts = [registry.lookup(k) for k in d.ingredients]
        got = sorted((p.canonical_name, p.inchikey or "") for p in parts)
        want = sorted(zip(ings, keys))
        if [g[0] for g in got] != [w[0] for w in want]:
            return False, True, f"ingredients={got} expected={want}"
        bad = [(g, w) for g, w in zip(got, want) if g[1] != w[1]]
        if bad:
            wrong = any(g[1] for g, _ in bad)  # a returned-but-different key
            return False, wrong, f"ingredient keys {bad}"
        return True, False, ""

    if d.canonical_name.casefold() != ings[0].casefold():
        return False, True, f"ingredient={d.canonical_name} expected={ings[0]}"
    if row["category"] == "biologic":
        if d.modality != "biologic" or d.structure_status != "not_applicable":
            return False, False, f"modality={d.modality} structure={d.structure_status}"
        return True, False, ""
    if (d.inchikey or "") != keys[0]:
        # Missing structure is visible (structure_status=unavailable); a
        # different structure is not.
        return False, d.inchikey is not None, (
            f"inchikey={d.inchikey} expected={keys[0]} structure={d.structure_status}")
    return True, False, ""


# --------------------------------------------------------------- gold list

@pytest.mark.parametrize("row", GOLD, ids=[f"{r['category']}:{r['input_name']}" for r in GOLD])
def test_gold_row_never_wrong_and_verified(registry, row):
    d = _resolve(registry, row["input_name"])
    correct, identity_wrong, detail = judge(registry, row, d)
    assert not identity_wrong, f"WRONG ANSWER MARKED VERIFIED: {detail}"


def test_gold_accuracy(registry, request):
    by_cat: dict[str, Counter] = defaultdict(Counter)
    failures = []
    for row in CORE:
        d = _resolve(registry, row["input_name"])
        correct, wrong, detail = judge(registry, row, d)
        by_cat[row["category"]]["n"] += 1
        by_cat[row["category"]]["ok"] += correct
        if not correct:
            failures.append(f"  [{row['category']}] {row['input_name']!r}: {detail}"
                            f"{'  <-- WRONG+VERIFIED' if wrong else ''}")
    n = sum(c["n"] for c in by_cat.values())
    ok = sum(c["ok"] for c in by_cat.values())
    confirmed = sum(r["stereo_confirmed"] == "yes" for r in CORE)
    with_structure = sum(r["stereo_confirmed"] != "n/a" for r in CORE)
    lines = [f"D1 gold-list accuracy: {ok}/{n} = {ok / n:.1%}, with stereochemistry "
             f"independently confirmed for {confirmed} of {n} "
             f"({with_structure} rows expect a structure)"]
    lines += [f"  {cat:10s} {c['ok']:3d}/{c['n']:3d}  {c['ok'] / c['n']:.1%}"
              for cat, c in sorted(by_cat.items())]
    lines += ["failures:"] + (failures or ["  none"])
    lines += [f"known limitations pinned (not in the accuracy figure): {len(LIMITATIONS)}"]
    lines += [f"  {r['input_name']!r} -> {r['expected_ingredient']} "
              f"({r['notes'].split(';')[1].strip()})" for r in LIMITATIONS]
    request.config._ddi_gold_report = "\n".join(lines)
    assert n == 200
    assert ok / n >= 0.95, "\n".join(lines)


@pytest.mark.parametrize("row", LIMITATIONS, ids=[r["input_name"] for r in LIMITATIONS])
def test_known_limitation_is_pinned(registry, row):
    """A known source-coverage gap behaves exactly as labelled. If this starts
    failing, D1's behaviour changed: relabel deliberately, don't patch the row."""
    d = _resolve(registry, row["input_name"])
    correct, _, detail = judge(registry, row, d)
    assert correct, detail


def test_every_failure_is_visible(registry):
    wrong = []
    for r in GOLD:
        _, identity_wrong, detail = judge(registry, r, _resolve(registry, r["input_name"]))
        if identity_wrong:
            wrong.append((r["input_name"], detail))
    assert wrong == []


# ------------------------------------------------------- behavioural cases

def test_brand_name_resolves_to_ingredient(registry):
    d = _resolve(registry, "Lipitor")
    assert d.identity_status == "verified"
    assert d.canonical_name == "atorvastatin"
    assert d.modality == "small_molecule"
    assert d.drug_key == f"dk_{d.inchikey}"


def test_combination_product_is_mixture_with_every_ingredient(registry):
    d = _resolve(registry, "Percocet")
    assert d.identity_status == "verified"
    assert d.modality == "mixture"
    parts = [registry.lookup(k) for k in d.ingredients]
    assert {p.canonical_name for p in parts} == {"acetaminophen", "oxycodone"}
    for p in parts:  # each ingredient is a full Drug in its own right
        assert p.identity_status == "verified" and p.modality == "small_molecule"
        assert p.drug_key == f"dk_{p.inchikey}"


def test_biologic_is_not_applicable_and_does_not_raise(registry):
    for name in ("Humira", "infliximab", "insulin glargine"):  # glargine HAS a PubChem structure
        d = _resolve(registry, name)
        assert d.identity_status == "verified"
        assert d.modality == "biologic"
        assert d.structure_status == "not_applicable"
        assert d.inchikey is None and d.drug_key == f"dk_rx_{d.rxcui}"


def test_ambiguous_name_returns_ambiguous_and_picks_nothing(registry):
    d = _resolve(registry, "levo")
    assert d.identity_status == "ambiguous"
    assert d.rxcui is None and d.inchikey is None and d.pubchem_cid is None
    assert d.drug_key == "dk_unresolved_levo"
    # ...but says what it refused to choose between: the rxcuis RxNav itself
    # ranked equal first (levothyroxine via "Levo-T", levo-methamphetamine,
    # L-ornithine). Note levofloxacin/levetiracetam are absent: candidates
    # are RxNav's rivals, not every plausible drug.
    names = {registry.lookup(k).canonical_name for k in d.candidates}
    assert "levothyroxine" in names and len(names) >= 2
    assert all(registry.lookup(k).identity_status == "verified" for k in d.candidates)


def test_ambiguous_without_resolvable_candidates_is_unresolved(registry):
    # "metho": RxNav's only candidates are obsolete concepts with no
    # ingredients. Nothing to offer -> unresolved, with the reason recorded.
    d = _resolve(registry, "metho")
    assert d.identity_status == "unresolved" and d.candidates == []
    assert any("is itself unresolved" in p.source for p in d.provenance)


def test_stereoisomers_get_different_keys_same_skeleton(registry):
    a = _resolve(registry, "omeprazole")
    b = _resolve(registry, "esomeprazole")
    assert a.drug_key != b.drug_key
    assert a.inchikey != b.inchikey
    assert a.inchikey_skeleton == b.inchikey_skeleton == a.inchikey[:14]


@pytest.mark.parametrize("racemate,enantiomer", [
    ("omeprazole", "esomeprazole"), ("citalopram", "escitalopram"),
    ("cetirizine", "levocetirizine"), ("albuterol", "levalbuterol"),
    ("ofloxacin", "levofloxacin"),
])
def test_pubchem_smiles_field_carries_stereochemistry(registry, racemate, enantiomer):
    """PubChem renamed IsomericSMILES -> SMILES. Prove it is a rename and not a
    silent switch to the flat form: D4 standardises with isomericSmiles=True
    and would otherwise lose the distinction D1 keeps in the InChIKey."""
    rac, ena = _resolve(registry, racemate), _resolve(registry, enantiomer)
    for field in ("smiles_raw", "smiles_std"):   # PubChem's, and ours after standardize()
        assert "@" in getattr(ena, field)         # stereocentre present
        assert "@" not in getattr(rac, field)     # racemate: no defined stereo
    assert rac.smiles_std != ena.smiles_std
    # and the flat field PubChem now calls ConnectivitySMILES is identical
    f = registry.f
    from ddi.data.sources import pubchem
    (r,), _ = pubchem.by_name(f, racemate)
    (e,), _ = pubchem.by_name(f, enantiomer)
    assert "@" not in e.connectivity_smiles
    assert r.connectivity_smiles == e.connectivity_smiles


def test_drug_key_comes_from_standardised_structure(registry):
    # RxNorm's IN is "valproate"; PubChem returns the anion. The key is the
    # neutral parent's, and both SMILES are kept so the step is visible.
    d = _resolve(registry, "valproic acid")
    assert d.identity_status == "verified" and d.structure_status == "available"
    assert "[O-]" in d.smiles_raw and "[O-]" not in d.smiles_std
    assert d.inchikey == "NIJJYAXOARWZEE-UHFFFAOYSA-N"
    assert d.drug_key == f"dk_{d.inchikey}"
    assert any(p.source.startswith("D1:standardize:") for p in d.provenance)


# Regressions found by the full DDInter ingest (DECISIONS.md, 2026-11-20): each
# of these was a WRONG answer marked verified before std-v2 / the PIN check.

def test_metal_salts_are_distinct_drugs(registry):
    keys = {n: _resolve(registry, n).drug_key
            for n in ("lithium carbonate", "calcium carbonate", "sodium bicarbonate")}
    assert len(set(keys.values())) == 3, keys
    assert all(_resolve(registry, n).identity_status == "verified" for n in keys)


def test_salt_form_is_not_merged_into_its_counterion_parent(registry):
    assert _resolve(registry, "dimenhydrinate").drug_key != \
        _resolve(registry, "diphenhydramine").drug_key


def test_pin_that_is_a_different_molecule_is_not_its_in(registry):
    # RxNorm models both as PINs of the plain drug.
    tracer = _resolve(registry, "fluoroestradiol F-18")
    assert tracer.drug_key != _resolve(registry, "estradiol").drug_key
    adc = _resolve(registry, "trastuzumab emtansine")
    assert adc.drug_key != _resolve(registry, "trastuzumab").drug_key
    assert not (adc.identity_status == "verified" and adc.canonical_name == "trastuzumab")


def test_biosimilar_pin_still_maps_to_its_in(registry):
    d = _resolve(registry, "adalimumab-bwwd")
    assert d.identity_status == "verified" and d.canonical_name == "adalimumab"


def test_obsolete_brand_is_tagged_historical(registry):
    d = _resolve(registry, "Vicodin")
    assert d.identity_status == "verified" and d.modality == "mixture"
    hist = [p for p in d.provenance if p.source.startswith("RxNav:historystatus")]
    assert hist and "status=Obsolete" in hist[0].source
    live = _resolve(registry, "Norco")
    assert not any(p.source.startswith("RxNav:historystatus") for p in live.provenance)


def test_approximate_rows_collapse_by_rxcui(registry):
    # "atorvastatn": RxNav returns 7 rows, all rxcui 83367, one per vocabulary.
    cands, resp = rxnorm.approximate(registry.f, "atorvastatn", 20)
    rows = resp.json()["approximateGroup"]["candidate"]
    assert len(rows) > len(cands) == len({c.rxcui for c in cands})
    d = _resolve(registry, "atorvastatn")
    assert d.identity_status == "verified" and d.canonical_name == "atorvastatin"


def test_brand_hint_contradiction_is_ambiguous(registry):
    assert _resolve(registry, "omeprazole", brand_hint="Prilosec").identity_status == "verified"
    d = _resolve(registry, "omeprazole", brand_hint="Nexium")
    assert d.identity_status == "ambiguous"
    assert {registry.lookup(k).canonical_name for k in d.candidates} == {
        "omeprazole", "esomeprazole"}


def test_unresolved_key_is_stable_across_case_and_spacing():
    assert unresolved_key("  Not A  Drug ") == unresolved_key("not a drug") \
        == "dk_unresolved_not-a-drug"
    assert len(unresolved_key("x" * 100)) == len("dk_unresolved_") + 40


def test_identity_without_structure_is_verified_not_error(tmp_path):
    """'Resolved but nothing else known' is the normal case, not a failure."""
    base = "https://rxnav.nlm.nih.gov/REST"
    canned = {
        f"{base}/rxcui.json?name=obscurine&search=2": {"idGroup": {"rxnormId": ["999"]}},
        f"{base}/rxcui/999/properties.json": {"properties": {
            "rxcui": "999", "name": "obscurine", "tty": "IN"}},
        f"{base}/rxclass/class/byRxcui.json?rxcui=999": {},
    }

    def transport(url):
        if url in canned:
            return 200, json.dumps(canned[url])
        if "pubchem" in url:
            return 404, json.dumps({"Fault": {"Code": "PUGREST.NotFound"}})
        raise AssertionError(url)

    d = Registry(Fetcher(DiskCache(tmp_path), transport)).resolve("Obscurine")
    assert d.identity_status == "verified"
    assert d.structure_status == "unavailable"
    assert d.modality == "unknown"
    assert d.drug_key == "dk_rx_999"


def test_public_signature():
    sig = inspect.signature(reg.resolve)
    assert list(sig.parameters) == ["name", "brand_hint"]
    assert sig.parameters["brand_hint"].kind is inspect.Parameter.KEYWORD_ONLY


# ------------------------------------------- Drug fixtures for other teams

# Shape-named, per WORKFLOW.md; tests/fixtures/README.md says what each shows
# and how X2 must render it. drug.ref.*.json are the Drugs that the
# ingredients / candidates of these point at.
FIXTURES_BY_SHAPE = {
    "verified": "atorvastatin",
    "verified-standardized": "valproic acid",          # smiles_raw charged, smiles_std neutral
    "verified-no-structure": "levo-methamphetamine",   # identity known, nothing else
    "stereo-racemate": "omeprazole",
    "stereo-enantiomer": "esomeprazole",
    "mixture": "Percocet",
    "mixture-historical": "Vicodin",                   # obsolete brand: RxNav:historystatus
    "biologic": "adalimumab",
    "ambiguous": "levo",
    "unresolved": "metho",                             # a fragment: X2 asks for more
    "unresolved-no-match": "notadrugxyz",
}
FIXTURE_INPUTS = list(FIXTURES_BY_SHAPE.values())


def _fixture_set(registry) -> dict[str, Drug]:
    """Each shape, plus every Drug its ingredients/candidates point at."""
    out: dict[str, Drug] = {}
    seen: set[str] = set()
    for shape, name in FIXTURES_BY_SHAPE.items():
        d = registry.resolve(name)
        out[f"drug.{shape}.json"] = d
        seen.add(d.drug_key)
    todo = [k for d in list(out.values()) for k in d.ingredients + d.candidates]
    while todo:
        k = todo.pop(0)
        if k in seen:
            continue
        seen.add(k)
        d = registry.lookup(k)
        slug = unresolved_key(d.canonical_name).removeprefix("dk_unresolved_")
        out[f"drug.ref.{slug}.json"] = d
        todo += d.ingredients + d.candidates
    return out


def test_drug_fixtures_are_current():
    # A fresh Registry: the session one keeps whichever Drug an earlier test built first (_index.setdefault),
    # which made these fixtures depend on test order.
    fresh = Registry(Fetcher(DiskCache(FIXTURES), httpx_transport() if RECORD else None))
    want = {name: d.model_dump_json(indent=2) + "\n" for name, d in _fixture_set(fresh).items()}
    if REGEN:
        DRUG_FIXTURES.mkdir(exist_ok=True)
        for old in DRUG_FIXTURES.glob("drug.*.json"):
            old.unlink()
        for name, text in want.items():
            (DRUG_FIXTURES / name).write_text(text, encoding="utf-8")
    have = {p.name: p.read_text(encoding="utf-8") for p in DRUG_FIXTURES.glob("drug.*.json")}
    assert have == want, "Drug fixtures are stale: rerun with DDI_REGEN_FIXTURES=1"


def test_drug_fixtures_are_self_contained():
    """Every ingredient/candidate key a fixture points at has its own fixture,
    and the set covers each shape other workstreams must handle."""
    drugs = [Drug.model_validate_json(p.read_text(encoding="utf-8"))
             for p in DRUG_FIXTURES.glob("drug.*.json")]
    keys = {d.drug_key for d in drugs}
    for d in drugs:
        assert set(d.ingredients + d.candidates) <= keys, d.drug_key
    shapes = {(d.modality, d.identity_status) for d in drugs}
    assert {("mixture", "verified"), ("unknown", "ambiguous"), ("unknown", "unresolved"),
            ("biologic", "verified"), ("small_molecule", "verified")} <= shapes
    assert any(d.candidates for d in drugs) and any(d.ingredients for d in drugs)


# ------------------------------------------------------- rate limit, cache

class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += max(s, 0.0)


def test_pubchem_rate_limit_never_exceeds_5_per_second(tmp_path):
    clock = FakeClock()
    stamps = []

    def transport(url):
        stamps.append(clock.t)
        return 200, "{}"

    f = Fetcher(DiskCache(tmp_path), transport, clock=clock, sleep=clock.sleep)
    for i in range(40):
        f.get(f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/x{i}/JSON")
    assert len(stamps) == 40
    # In any window of 1s there are at most 5 calls: call i and call i+5
    # are always at least 1s apart.
    assert all(stamps[i + 5] - stamps[i] >= 1.0 for i in range(len(stamps) - 5))


def test_backs_off_on_503_and_does_not_cache_it(tmp_path):
    clock = FakeClock()
    replies = [(503, ""), (503, ""), (200, '{"ok": 1}')]

    def transport(url):
        return replies.pop(0)

    f = Fetcher(DiskCache(tmp_path), transport, clock=clock, sleep=clock.sleep)
    r = f.get("https://pubchem.ncbi.nlm.nih.gov/rest/pug/x")
    assert r.status == 200 and r.json() == {"ok": 1}
    assert clock.t >= 1.0 + 2.0  # exponential backoff slept
    assert len(list(tmp_path.glob("*.json"))) == 1


def test_offline_cache_serves_everything(tmp_path):
    # transport=None: any cache miss raises NetworkDisabled instead of fetching.
    offline = Registry(Fetcher(DiskCache(FIXTURES), None))
    for row in GOLD:
        offline.resolve(row["input_name"])
    for name in FIXTURE_INPUTS:
        offline.resolve(name)
    offline.resolve("omeprazole", brand_hint="Prilosec")
    offline.resolve("omeprazole", brand_hint="Nexium")

    with pytest.raises(NetworkDisabled):
        Fetcher(DiskCache(tmp_path), None).get("https://rxnav.nlm.nih.gov/REST/never")
