"""D1 — drug registry: a user-typed name to a canonical ``Drug``, or a refusal.

Resolution order is RxNorm first, then PubChem. RxNorm solves brand ->
ingredient and combination products; PubChem then supplies structure.

The registry never accepts the first hit blindly. Anything it cannot pin to a
single ingredient set comes back ``ambiguous`` (with the rivals it refused to
choose between in ``candidates``) or ``unresolved``. "Verified identity, nothing
else known" is a normal result, not an error.

Rules recorded in DECISIONS.md:
* one product with several ingredients -> mixture;
  one name covering several products -> ambiguous.
* ingredients are counted from tty=IN only (PIN = salt of the same base).
* biologics are detected from RxClass structural classes, not term types.
"""

from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass, field, replace
from difflib import SequenceMatcher
from typing import Literal

from ddi.contracts.records import UNRESOLVED_PREFIX, Drug, Provenance
from ddi.data.cache import DiskCache, Fetcher, Response, httpx_transport
from ddi.data.chem.standardize import (
    STANDARDIZER_VERSION,
    StandardizationError,
    inchikey,
    salt_parent,
    standardize,
)
from ddi.data.sources import pubchem, rxnorm
from ddi.data.sources.rxnorm import Concept

Status = Literal["verified", "ambiguous", "unresolved"]


@dataclass(frozen=True)
class RegistryConfig:
    # Approximate matching. Scores are OUR 0-100 string similarity between the
    # normalised input and the candidate's RxNorm names; RxNav's own scores are
    # unnormalised and not comparable across queries.
    approx_min_score: float = 80.0
    approx_tie_delta: float = 5.0
    # RxNav lists one row per (rxcui, source vocabulary); maxEntries=5 often
    # returns a single rxcui five times, hiding the runner-up. Ask for more;
    # rows are collapsed by rxcui before any rival detection.
    approx_max_entries: int = 20
    approx_max_candidates: int = 5
    # Substrings of STRUCTURAL class names (FDA SPL has_chemical_structure,
    # SNOMED CT isa_structure) that are positive evidence of a biologic.
    # No match -> not called a biologic.
    biologic_class_markers: tuple[str, ...] = (
        "antibod", "immunoglobulin", "insulin", "protein", "vaccin",
        "interferon", "interleukin", "toxin", "colony-stimulating",
        "erythropoietin", "coagulation factor", "factor viii", "factor ix",
    )


def normalise(name: str) -> str:
    """Strip, collapse whitespace, casefold."""
    return " ".join(unicodedata.normalize("NFKC", name).split()).casefold()


def unresolved_key(name: str) -> str:
    """One key per failed name, whatever its case or spacing. Used for both
    ambiguous and unresolved; identity_status carries the distinction."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")[:40]
    return f"{UNRESOLVED_PREFIX}{slug}"


def similarity(a: str, b: str) -> float:
    return 100.0 * SequenceMatcher(None, a, b).ratio()


def _p(kind: Literal["retrieved", "inferred"], source: str,
       resp: Response | None = None) -> Provenance:
    return Provenance(kind=kind, source=source,
                      as_of=resp.fetched_on if resp else None)


def _decision(reason: str) -> Provenance:
    return Provenance(kind="inferred", source=f"D1:decision:{reason}")


@dataclass
class _Identity:
    status: Status
    ingredients: tuple[Concept, ...] = ()
    mixture: Concept | None = None          # the MIN concept for a combination
    # rxcuis, each of which resolves to one of the options we refused to choose
    # between. Meaningful when status == "ambiguous".
    candidates: tuple[str, ...] = ()
    provenance: list[Provenance] = field(default_factory=list)

    @property
    def key(self) -> frozenset[str]:
        return frozenset(c.rxcui for c in self.ingredients)

    @property
    def option(self) -> str:
        """The rxcui that stands for this identity as a candidate."""
        return self.mixture.rxcui if self.mixture else self.ingredients[0].rxcui


class Registry:
    def __init__(self, fetcher: Fetcher, config: RegistryConfig | None = None) -> None:
        self.f = fetcher
        self.cfg = config or RegistryConfig()
        self._index: dict[str, Drug] = {}

    # ------------------------------------------------------------------ public

    def resolve(self, name: str, *, brand_hint: str | None = None) -> Drug:
        query = normalise(name)
        if not query:
            ident = _Identity("unresolved", provenance=[_decision("empty input")])
        else:
            ident = self._identify(query)
        if brand_hint is not None and normalise(brand_hint):
            ident = self._apply_brand_hint(ident, normalise(brand_hint))
        if ident.status == "verified":
            return self._build(ident)
        return self._refusal(name, ident)

    def lookup(self, drug_key: str) -> Drug | None:
        """Any Drug this registry has built, including the ingredients of a
        mixture and the candidates of an ambiguous result."""
        return self._index.get(drug_key)

    # -------------------------------------------------------------- identity

    def _identify(self, query: str) -> _Identity:
        ids, r = rxnorm.exact(self.f, query)
        if ids:
            prov = [_p("retrieved", f"RxNorm:rxcui:exact:name={query};rxcui={','.join(ids)}", r)]
            if len(ids) > 1:
                # The input IS an ingredient's name ("heparin" -> IN heparin, not
                # also the PIN "heparin, porcine"): the user named that ingredient.
                named = [i for i in ids
                         if (c := rxnorm.properties(self.f, i)[0]) is not None
                         and c.tty == "IN" and normalise(c.name) == query]
                if len(named) == 1:
                    prov.append(_p("inferred", f"D1:exact-in-name:{query}->rxcui={named[0]}"))
                    ids = named
            return self._agree(ids, prov, f"exact match '{query}'")
        return self._approximate(query)

    def _agree(self, rxcuis: list[str] | tuple[str, ...], prov: list[Provenance],
               what: str) -> _Identity:
        """Resolve each rxcui; verified only if every verified one agrees."""
        results = [self._ingredients_of(cui) for cui in rxcuis]
        for res in results:
            prov = prov + res.provenance
        verified = [res for res in results if res.status == "verified"]
        keys = {res.key for res in verified}
        if len(keys) == 1 and not any(res.status == "ambiguous" for res in results):
            return replace(verified[0], provenance=prov)
        if not verified and all(res.status == "unresolved" for res in results):
            return _Identity("unresolved", provenance=prov + [
                _decision(f"{what}: no ingredient found")])
        cands = tuple(c for res in results for c in
                      ((res.option,) if res.status == "verified" else res.candidates))
        return _Identity("ambiguous", candidates=cands, provenance=prov + [
            _decision(f"{what}: {len(keys)} distinct ingredient sets")])

    def _approximate(self, query: str) -> _Identity:
        # rxnorm.approximate has already collapsed rows sharing an rxcui, so a
        # drug listed in seven vocabularies is one candidate, not seven rivals.
        cands, r = rxnorm.approximate(self.f, query, self.cfg.approx_max_entries)
        if not cands:
            return _Identity("unresolved", provenance=[
                _p("retrieved", f"RxNorm:approximateTerm:term={query};candidates=0", r),
                _decision("no exact or approximate match")])

        scored: list[tuple[float, rxnorm.ApproxCandidate]] = []
        prov: list[Provenance] = []
        for c in cands[: self.cfg.approx_max_candidates]:
            concept, _ = rxnorm.properties(self.f, c.rxcui)
            names = c.names + ((concept.name,) if concept else ())
            if not names:
                continue
            sim = max(similarity(query, normalise(n)) for n in names)
            scored.append((sim, c))
            prov.append(_p("retrieved",
                           f"RxNorm:approximateTerm:term={query};rxcui={c.rxcui};"
                           f"rank={c.rank};raw_score={c.raw_score:.3f};similarity={sim:.1f}", r))
        scored.sort(key=lambda t: (-t[0], t[1].rank))
        considered = tuple(c.rxcui for _, c in scored)
        if not scored:
            return _Identity("unresolved", provenance=prov + [
                _decision("approximate candidates carry no names to score")])

        top_sim, top = scored[0]
        if top_sim < self.cfg.approx_min_score:
            return _Identity("ambiguous", candidates=considered, provenance=prov + [
                _decision(f"best approximate similarity {top_sim:.1f} < "
                          f"{self.cfg.approx_min_score:.0f}")])

        best = self._ingredients_of(top.rxcui)
        prov += best.provenance
        if best.status != "verified":
            return replace(best, candidates=best.candidates or considered, provenance=prov)
        rivals: list[str] = []
        reasons: list[Provenance] = []
        for sim, other in scored[1:]:
            # A rival is close on our similarity, OR tied in RxNav's own
            # ranking. "levo" scores 80 against "Levo-T" by string, but RxNav
            # ranks several levo- drugs equally first: RxNav itself is telling
            # us it cannot separate them.
            close = top_sim - sim < self.cfg.approx_tie_delta
            tied = other.rank <= top.rank
            if not (close or tied):
                continue
            alt = self._ingredients_of(other.rxcui)
            prov += alt.provenance
            if alt.status != "verified" or alt.key != best.key:
                rivals.append(other.rxcui)
                why = "tied in RxNav rank" if tied else (
                    f"within {self.cfg.approx_tie_delta:.0f} similarity")
                reasons.append(_decision(
                    f"approximate candidates rxcui={top.rxcui} ({top_sim:.1f}) and "
                    f"rxcui={other.rxcui} ({sim:.1f}) are {why} and differ"))
        if rivals:
            # Candidates are the top match and its real rivals only, not every
            # weak row RxNav returned.
            return _Identity("ambiguous", candidates=(top.rxcui, *rivals),
                             provenance=prov + reasons)
        prov.append(_p("inferred", f"D1:approximate-accept:rxcui={top.rxcui};"
                                   f"similarity={top_sim:.1f}"))
        return replace(best, provenance=prov)

    def _ingredients_of(self, rxcui: str, _depth: int = 0) -> _Identity:
        concept, r = rxnorm.properties(self.f, rxcui)
        if concept is None:
            return self._from_history(rxcui, [
                _p("retrieved", f"RxNorm:properties:rxcui={rxcui};none", r)], _depth)
        prov = [_p("retrieved", f"RxNorm:properties:rxcui={rxcui};tty={concept.tty};"
                                f"name={concept.name}", r)]
        if concept.tty == "IN":
            return _Identity("verified", ingredients=(concept,), provenance=prov)

        rel, rr = rxnorm.related(self.f, rxcui, ("IN",))
        ins = tuple(sorted(rel["IN"], key=lambda c: c.name))
        prov.append(_p("retrieved", f"RxNorm:related:rxcui={rxcui};IN="
                                    f"{','.join(c.rxcui for c in ins) or 'none'}", rr))
        if not ins:
            return _Identity("unresolved",
                             provenance=prov + [_decision(f"rxcui={rxcui} has no ingredient")])
        if len(ins) == 1:
            return self._single_ingredient(concept, ins[0], prov)
        if concept.tty == "MIN":
            return _Identity("verified", ingredients=ins, mixture=concept, provenance=prov)
        if concept.tty == "PIN":  # a salt with several bases: not expected, don't guess
            return _Identity("ambiguous", candidates=tuple(c.rxcui for c in ins),
                             provenance=prov + [_decision(
                                 f"PIN rxcui={rxcui} relates to {len(ins)} ingredients")])

        # Several ingredients behind a brand or product. One product with
        # several ingredients has exactly one MIN with exactly those
        # ingredients -> mixture. One name covering several products does
        # not -> ambiguous.
        relm, rm = rxnorm.related(self.f, rxcui, ("MIN",))
        mins = relm["MIN"]
        prov.append(_p("retrieved", f"RxNorm:related:rxcui={rxcui};MIN="
                                    f"{','.join(c.rxcui for c in mins) or 'none'}", rm))
        if len(mins) == 1:
            ok, more = self._min_matches(mins[0], ins)
            prov += more
            if ok:
                return _Identity("verified", ingredients=ins, mixture=mins[0], provenance=prov)
        # Candidates: each combination, plus each ingredient on its own. This
        # over-includes single ingredients the brand may never sell alone.
        return _Identity("ambiguous",
                         candidates=tuple(c.rxcui for c in mins) + tuple(c.rxcui for c in ins),
                         provenance=prov + [_decision(
                             f"rxcui={rxcui} ({concept.tty}) spans {len(ins)} ingredients "
                             f"across {len(mins)} combinations; one name, several products")])

    # ------------------------------------------------- PIN: same drug or not?

    def _single_ingredient(self, concept: Concept, base: Concept,
                           prov: list[Provenance]) -> _Identity:
        """One IN behind ``concept``. RxNorm's PIN ("precise ingredient") is
        not only a salt or hydrate: fluoroestradiol F-18 is a PIN of estradiol
        and ado-trastuzumab emtansine a PIN of trastuzumab. A PIN maps to its
        IN only on evidence that it is the same drug; otherwise the PIN is the
        drug. A brand or product is checked through its PINs the same way."""
        if concept.tty == "PIN":
            pins = [concept]
        else:
            rel, rr = rxnorm.related(self.f, concept.rxcui, ("PIN",))
            pins = rel["PIN"]
            prov.append(_p("retrieved", f"RxNorm:related:rxcui={concept.rxcui};PIN="
                                        f"{','.join(p.rxcui for p in pins) or 'none'}", rr))
        verdict = {p.rxcui: self._same_drug(p, base, prov) for p in pins}
        distinct = [p for p in pins if verdict[p.rxcui] is False]
        unknown = [p for p in pins if verdict[p.rxcui] is None]
        if not distinct and not unknown:
            return _Identity("verified", ingredients=(base,), provenance=prov)
        if not unknown and len(distinct) == 1 and (concept.tty == "PIN" or len(pins) == 1):
            prov.append(_decision(f"PIN rxcui={distinct[0].rxcui} '{distinct[0].name}' is not "
                                  f"a salt/hydrate/biosimilar of IN '{base.name}'; it is the drug"))
            return _Identity("verified", ingredients=(distinct[0],), provenance=prov)
        rivals = distinct + unknown
        return _Identity("ambiguous", candidates=(base.rxcui, *(p.rxcui for p in rivals)),
                         provenance=prov + [_decision(
                             f"rxcui={concept.rxcui} relates to IN '{base.name}' and PIN(s) "
                             f"{', '.join(repr(p.name) for p in rivals)} that are distinct drugs "
                             f"or cannot be compared structurally")])

    _BIOSIMILAR = re.compile(r"-[a-z]{4}")    # RxNorm/FDA suffix: adalimumab-bwwd

    def _same_drug(self, pin: Concept, base: Concept, prov: list[Provenance]) -> bool | None:
        """True: same drug (salt/hydrate/solvate, or biosimilar). False: a
        different molecule (ester, isotope label, conjugate). None: cannot
        tell (no single structure for one side): refuse, don't guess."""
        if pin.name.startswith(base.name + "-") and \
                self._BIOSIMILAR.fullmatch(pin.name[len(base.name):]):
            prov.append(_p("inferred", f"D1:pin-is-biosimilar:{pin.name}->{base.name}"))
            return True
        if pin.name.startswith(base.name + " (as ") and pin.name.endswith(")"):
            # RxNorm's own statement that the drug is the base, expressed as
            # a salt: "pantoprazole (as pantoprazole sodium sesquihydrate)".
            prov.append(_p("inferred", f"D1:pin-declares-base:{pin.name}->{base.name}"))
            return True
        pk, bk = self._parent_key(pin.name, prov), self._parent_key(base.name, prov)
        same = None if pk is None or bk is None else pk == bk
        prov.append(_p("inferred", f"D1:pin-vs-in:{pin.name}={pk or 'no-structure'};"
                                   f"{base.name}={bk or 'no-structure'};same={same}"))
        return same

    def _parent_key(self, name: str, prov: list[Provenance]) -> str | None:
        """InChIKey of the salt-stripped, neutralised structure PubChem has for
        ``name``: equal for a salt and its base, different for an ester, an
        isotope label or a conjugate. None if there is no single structure."""
        comps, r = pubchem.by_name(self.f, name)
        keys = set()
        for c in comps:
            try:
                keys.add(inchikey(salt_parent(c.smiles)))
            except StandardizationError:
                return None
        return keys.pop() if len(keys) == 1 else None

    def _min_matches(self, m: Concept, ins: tuple[Concept, ...]) -> tuple[bool, list[Provenance]]:
        rel, r = rxnorm.related(self.f, m.rxcui, ("IN",))
        prov = [_p("retrieved", f"RxNorm:related:rxcui={m.rxcui};IN="
                                f"{','.join(c.rxcui for c in rel['IN'])}", r)]
        return {c.rxcui for c in rel["IN"]} == {c.rxcui for c in ins}, prov

    def _from_history(self, rxcui: str, prov: list[Provenance], depth: int) -> _Identity:
        """An rxcui with no current properties: obsolete or remapped.

        Discontinued brands (Vicodin, Zofran) are still what people type, and
        RxNav's history still records what they contained. That ingredient list
        is HISTORICAL — if a product was reformulated before retirement it
        describes a formulation nobody dispenses — so it is tagged
        ``RxNav:historystatus`` and never looks like a live lookup.
        """
        def fail(reason: str) -> _Identity:
            return _Identity("unresolved", provenance=prov + [_decision(reason)])

        h, r = rxnorm.history(self.f, rxcui)
        if h is None:
            return fail(f"rxcui={rxcui} unknown to RxNorm")
        prov = prov + [_p("retrieved", f"RxNav:historystatus:rxcui={rxcui};status={h.status};"
                                       f"name={h.name};IN={','.join(c for c, _ in h.ingredients)};"
                                       f"remapped={','.join(h.remapped_to)}", r)]
        if h.remapped_to and depth < 2:
            res = [self._ingredients_of(c, depth + 1) for c in h.remapped_to]
            keys = {x.key for x in res if x.status == "verified"}
            if len(keys) == 1 and all(x.status == "verified" for x in res):
                return replace(res[0], provenance=prov + res[0].provenance)
            return _Identity("ambiguous", candidates=h.remapped_to,
                             provenance=prov + [_decision(f"rxcui={rxcui} remapped to "
                                                          f"{len(keys)} ingredient sets")])
        if not h.ingredients:
            return fail(f"rxcui={rxcui} is {h.status} with no recorded ingredients")

        # The historical ingredients must still be current INs.
        ins: list[Concept] = []
        for cui, _ in h.ingredients:
            c, rc = rxnorm.properties(self.f, cui)
            prov.append(_p("retrieved", f"RxNorm:properties:rxcui={cui};"
                                        f"tty={c.tty if c else 'none'}", rc))
            if c is None or c.tty != "IN":
                return fail(f"historical ingredient rxcui={cui} is no longer a current IN")
            ins.append(c)
        ins_t = tuple(sorted(ins, key=lambda c: c.name))
        if len(ins_t) == 1:
            return _Identity("verified", ingredients=ins_t, provenance=prov)

        # A combination: RxNorm names MINs as the sorted IN names joined by " / ".
        ids, rm = rxnorm.exact(self.f, " / ".join(c.name for c in ins_t))
        prov.append(_p("retrieved", f"RxNorm:rxcui:exact:MIN-name;rxcui={','.join(ids)}", rm))
        for cui in ids:
            m, _ = rxnorm.properties(self.f, cui)
            if m is not None and m.tty == "MIN":
                ok, more = self._min_matches(m, ins_t)
                prov += more
                if ok:
                    return _Identity("verified", ingredients=ins_t, mixture=m, provenance=prov)
        return _Identity("ambiguous", candidates=tuple(c.rxcui for c in ins_t),
                         provenance=prov + [_decision(
                             f"obsolete rxcui={rxcui} had {len(ins_t)} ingredients but no "
                             f"current MIN matches")])

    def _apply_brand_hint(self, ident: _Identity, hint: str) -> _Identity:
        """A brand hint can confirm, disambiguate, or contradict. Never overrides."""
        ids, r = rxnorm.exact(self.f, hint)
        if not ids:
            return replace(ident, provenance=ident.provenance + [
                _decision(f"brand_hint '{hint}' did not resolve; ignored")])
        h = self._agree(ids, [_p("retrieved", f"RxNorm:rxcui:exact:brand_hint={hint};"
                                              f"rxcui={','.join(ids)}", r)], "brand_hint")
        if h.status != "verified":
            return replace(ident, provenance=ident.provenance + h.provenance + [
                _decision(f"brand_hint '{hint}' is itself {h.status}; ignored")])
        if ident.status == "verified":
            if ident.key == h.key:
                return replace(ident, provenance=ident.provenance + [
                    _p("inferred", f"D1:brand_hint-consistent:{hint}")])
            return _Identity("ambiguous", candidates=(ident.option, h.option), provenance=(
                ident.provenance + h.provenance +
                [_decision(f"name and brand_hint '{hint}' resolve to different ingredients")]))
        if ident.status == "ambiguous":
            matches = [res for res in (self._ingredients_of(c) for c in ident.candidates)
                       if res.status == "verified" and res.key == h.key]
            if len({m.key for m in matches}) == 1:
                return replace(matches[0], provenance=ident.provenance + matches[0].provenance + [
                    _p("inferred", f"D1:brand_hint-disambiguated:{hint}")])
        return ident

    # ---------------------------------------------------------------- build

    def _keep(self, d: Drug) -> Drug:
        self._index.setdefault(d.drug_key, d)
        return d

    def _build(self, ident: _Identity) -> Drug:
        if ident.mixture is not None:
            return self._mixture(ident)
        return self._single(ident.ingredients[0], ident.provenance)

    def _single(self, ing: Concept, prov: list[Provenance]) -> Drug:
        def drug(**kw: object) -> Drug:
            base: dict[str, object] = dict(
                canonical_name=ing.name, rxcui=ing.rxcui, pubchem_cid=None, chembl_id=None,
                smiles_raw=None, smiles_std=None, inchikey=None, inchikey_skeleton=None,
                identity_status="verified", drug_key=f"dk_rx_{ing.rxcui}",
                structure_status="unavailable", provenance=prov)
            base.update(kw)
            return self._keep(Drug.model_validate(base))

        classes, rc = rxnorm.structure_classes(self.f, ing.rxcui)
        prov = prov + [_p("retrieved", f"RxClass:structure:rxcui={ing.rxcui};"
                                       f"classes={'|'.join(classes) or 'none'}", rc)]
        markers = self.cfg.biologic_class_markers
        if any(m in c.casefold() for c in classes for m in markers):
            return drug(modality="biologic", structure_status="not_applicable", provenance=prov)

        comps, rp = pubchem.by_name(self.f, ing.name)
        prov.append(_p("retrieved", f"PubChem:compound/name:name={ing.name};"
                                    f"cid={','.join(str(c.cid) for c in comps) or 'none'};"
                                    f"inchikey={','.join(c.inchikey for c in comps) or 'none'}",
                       rp))
        # drug_key comes from the STANDARDISED structure (salts stripped,
        # charges neutralised, stereo kept), so "valproate" the anion and
        # "valproic acid" land on one key. CIDs that standardise to the same
        # parent are one structure, not a conflict.
        std: dict[str, tuple[pubchem.Compound, str]] = {}
        for c in comps:
            try:
                s = standardize(c.smiles)
                std.setdefault(inchikey(s), (c, s))
            except StandardizationError as exc:
                prov.append(_decision(f"PubChem CID {c.cid} could not be standardised: {exc}"))
        if len(std) == 1:
            key, (c, s) = next(iter(std.items()))
            prov.append(_p("inferred", f"D1:standardize:{STANDARDIZER_VERSION};cid={c.cid};"
                                       f"raw_inchikey={c.inchikey};std_inchikey={key}"))
            if key[-1] != "N":
                # Protonation flag still set after the Uncharger: a charge it
                # cannot neutralise. The key would depend on ionisation state.
                prov.append(_decision(f"standardised structure {key} is still charged/"
                                      f"(de)protonated; not used for identity"))
                return drug(modality="small_molecule", provenance=prov)
            return drug(drug_key=f"dk_{key}", pubchem_cid=c.cid, smiles_raw=c.smiles,
                        smiles_std=s, inchikey=key, inchikey_skeleton=key[:14],
                        modality="small_molecule", structure_status="available",
                        provenance=prov)
        if len(std) > 1:
            prov.append(_decision(f"PubChem maps '{ing.name}' to {len(std)} distinct "
                                  f"standardised structures; not choosing one"))
        # Identity verified, structure unknown: the normal case for poorly
        # documented drugs. Not an error. Modality stays "unknown" because we
        # have no positive evidence either way.
        return drug(modality="unknown", provenance=prov)

    def _mixture(self, ident: _Identity) -> Drug:
        m = ident.mixture
        assert m is not None
        parts = [self._single(ing, [_p("retrieved", f"RxNorm:ingredient-of:rxcui={m.rxcui};"
                                                   f"IN={ing.rxcui};name={ing.name}")])
                 for ing in ident.ingredients]
        return self._keep(Drug(
            drug_key=f"dk_rx_{m.rxcui}", canonical_name=m.name, rxcui=m.rxcui,
            pubchem_cid=None, chembl_id=None, smiles_raw=None, smiles_std=None, inchikey=None,
            inchikey_skeleton=None, modality="mixture", identity_status="verified",
            structure_status="not_applicable", ingredients=[d.drug_key for d in parts],
            provenance=ident.provenance))

    def _refusal(self, name: str, ident: _Identity) -> Drug:
        status, prov, cands = ident.status, list(ident.provenance), []
        if status == "ambiguous":
            for cui in dict.fromkeys(ident.candidates):   # dedupe, keep order
                opt = self._ingredients_of(cui)
                if opt.status != "verified":
                    reason = next((p.source.removeprefix("D1:decision:") for p in
                                   reversed(opt.provenance)
                                   if p.source.startswith("D1:decision:")), "no reason recorded")
                    prov.append(_decision(f"candidate rxcui={cui} is itself {opt.status}: "
                                          f"{reason}"))
                    continue
                key = self._build(opt).drug_key
                if key not in cands:
                    cands.append(key)
            if not cands:
                # Nothing to offer the caller: that is a failure to resolve,
                # not a choice we declined to make.
                status = "unresolved"
                prov.append(_decision("ambiguous, but no candidate could be resolved"))
        return Drug(drug_key=unresolved_key(name), canonical_name=name.strip(),
                    rxcui=None, pubchem_cid=None, chembl_id=None, smiles_raw=None, smiles_std=None,
                    inchikey=None, inchikey_skeleton=None, modality="unknown",
                    identity_status=status, structure_status="unavailable",
                    candidates=cands, provenance=prov)


_default: Registry | None = None


def default_registry() -> Registry:
    global _default
    if _default is None:
        offline = os.environ.get("DDI_OFFLINE") == "1"
        cache = DiskCache(os.environ.get("DDI_CACHE_DIR", ".cache/http"))
        _default = Registry(Fetcher(cache, None if offline else httpx_transport()))
    return _default


def resolve(name: str, *, brand_hint: str | None = None) -> Drug:
    """Turn a user-typed drug name into a canonical ``Drug``, or refuse to guess."""
    return default_registry().resolve(name, brand_hint=brand_hint)
