"""Name index: canonical names, synonyms, the Stockley's book names and class memberships.

One place answers four questions the retrieval layer needs:
  * what does this drug call itself in the literature (aliases)?
  * which classes does it belong to (so class-level monographs can be matched)?
  * is a typed name known, and if not, what did the user probably mean (spell correction)?
  * what should autocomplete offer for a prefix?

Everything is read from the frozen artefacts that ship with Morgan-DDI: the SQLite store
(`drugs`, `drug_synonyms`) and `crosswalk/v2` (book names and class members). Nothing is
fetched, nothing is written.
"""
from __future__ import annotations

import csv
import difflib
import json
import re
import sqlite3
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_SALT = re.compile(r"\b(hydrochloride|sodium|sulfate|sulphate|mesylate|maleate|tartrate|succinate|citrate|"
                   r"phosphate|acetate|besylate|calcium|potassium|bromide|chloride)\b", re.I)


# Book-vs-store naming differences the crosswalk does not cover (generic names only; no brand guessing).
_EXTRA = {
    "ethanol": {"alcohol"},
    "lithium cation": {"lithium"}, "lithium carbonate": {"lithium"},
    "valproic acid": {"valproate", "sodium valproate", "valproate semisodium"},
    "acetaminophen": {"paracetamol"}, "paracetamol": {"acetaminophen"},
    "cyclosporine": {"ciclosporin"}, "ciclosporin": {"cyclosporine"},
    "epinephrine": {"adrenaline"}, "adrenaline": {"epinephrine"},
    "norepinephrine": {"noradrenaline"}, "furosemide": {"frusemide"},
    "salbutamol": {"albuterol"}, "albuterol": {"salbutamol"},
    "rifampin": {"rifampicin"}, "rifampicin": {"rifampin"},
    "st. john's wort": {"st john s wort", "hypericum perforatum", "hypericum"},
    "aminophylline": {"theophylline"},
}
_ION = re.compile(r"\s+(cation|anion|ion)$")


def variants(a: str) -> set[str]:
    """Spelling variants the literature uses for the same substance (generic names only)."""
    out = set()
    if _ION.search(a): out.add(_ION.sub("", a))
    if a.endswith("ic acid"): out.add(a[:-7] + "ate")
    if a.endswith("ate") and len(a) > 6: out.add(a[:-3] + "ic acid")
    out |= {x for x in _EXTRA.get(a, ())}
    return {norm(x) for x in out if len(x) >= 3}


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9+\- ]+", " ", s.lower())).strip()


class NameIndex:
    def __init__(self, store: Path | None = None, crosswalk: Path | None = None):
        store = store or ROOT / "data" / "ddi.sqlite"
        crosswalk = crosswalk or ROOT / "crosswalk" / "v2"
        con = sqlite3.connect(f"file:{store}?mode=ro", uri=True)
        self.key_name: dict[str, str] = {}
        self.name_key: dict[str, str] = {}
        for key, name in con.execute("select drug_key, canonical_name from drugs where identity_status = 'verified' and drug_key not like 'dk_unresolved_%'"):
            self.key_name[key] = name
            self.name_key[norm(name)] = key
        self.aliases_of: dict[str, set[str]] = defaultdict(set)
        for key, name in self.key_name.items():
            self.aliases_of[key].add(norm(name))
            stripped = norm(_SALT.sub(" ", name))
            if len(stripped) >= 4: self.aliases_of[key].add(stripped)
        for name_norm, key in con.execute("select name_norm, drug_key from drug_synonyms"):
            if key not in self.key_name: continue
            self.aliases_of[key].add(norm(name_norm)); self.name_key.setdefault(norm(name_norm), key)
        con.close()
        # book names -> store keys (drugs) and class tokens
        self.class_tokens: set[str] = set()
        with open(crosswalk / "name_to_key.csv", newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                tok = norm(r["token"])
                if r["kind"] == "drug":
                    for key in filter(None, re.split(r"[|;, ]+", r["store_keys"] or "")):
                        if key in self.key_name:
                            self.aliases_of[key].add(tok); self.name_key.setdefault(tok, key)
                elif r["kind"] == "class":
                    self.class_tokens.add(tok)
        cm = json.load(open(crosswalk / "class_members.json", encoding="utf-8"))
        self.class_members: dict[str, set[str]] = {}
        self.classes_of: dict[str, set[str]] = defaultdict(set)
        for cname, info in cm.items():
            if cname.startswith("_") or not isinstance(info, dict): continue
            keys = {m["key"] for m in info.get("members", []) if m.get("key") in self.key_name}
            self.class_members[norm(cname)] = keys
            self.class_tokens.add(norm(cname))
            for k in keys: self.classes_of[k].add(norm(cname))
        for key, al in list(self.aliases_of.items()):
            extra = set()
            for a in al: extra |= variants(a)
            al |= extra
        for key, al in self.aliases_of.items():
            for a in al: self.name_key.setdefault(a, key)
        generic_names = sorted(self.name_key)           # spell-correction stays on generic names: fuzzy-matching 45k brand names makes every lookup crawl
        brands = ROOT / "data" / "curated" / "india_brands.csv"       # Indian brand -> single-ingredient drug; built by scripts/build_india_brands.py
        if brands.is_file():
            with open(brands, newline="", encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    if r["drug_key"] in self.key_name: self.name_key.setdefault(r["brand"], r["drug_key"])
        self.vocab = sorted(self.name_key)             # what autocomplete may offer (resolvable names)
        self._vocab_set = set(self.vocab)
        self._known: set[str] = set(self.vocab)         # names that must never be "corrected"
        self.corr_vocab: list[str] = generic_names

    # -- lookups ---------------------------------------------------------------------
    def key(self, name: str) -> str | None:
        return self.name_key.get(norm(name))

    def aliases(self, key_or_name: str) -> set[str]:
        key = key_or_name if key_or_name in self.key_name else self.key(key_or_name)
        if key: return {a for a in self.aliases_of[key] if len(a) >= 3}
        n = norm(key_or_name)
        return ({n} | variants(n)) if len(n) >= 3 else set()

    def classes(self, key_or_name: str) -> set[str]:
        key = key_or_name if key_or_name in self.key_name else self.key(key_or_name)
        return set(self.classes_of.get(key, ())) if key else set()

    def extend_vocab(self, names) -> None:
        """Names the literature knows (titles, labels). They are valid (never "corrected") and
        are valid correction targets, but are not offered by autocomplete: they cannot be analysed."""
        new = {norm(n) for n in names if n and len(norm(n)) >= 4}
        self._known |= new
        self.corr_vocab = sorted(set(self.corr_vocab) | new)

    # -- spell correction & autocomplete ---------------------------------------------
    def correct(self, name: str, cutoff: float = 0.75) -> tuple[str, bool]:
        """(corrected name, changed?). A name unknown everywhere (store AND literature) that is
        close to exactly one known name is corrected; a valid-but-unlisted name is left alone."""
        n = norm(name)
        if n in self._known or not n: return name, False
        close = difflib.get_close_matches(n, self.corr_vocab, n=2, cutoff=cutoff)
        if len(close) == 1 or (len(close) > 1 and difflib.SequenceMatcher(None, n, close[0]).ratio()
                               - difflib.SequenceMatcher(None, n, close[1]).ratio() > 0.05):
            return close[0], True
        return name, False

    def suggest(self, prefix: str, n: int = 8) -> list[dict]:
        """Autocomplete over names the pipeline can resolve. Word-start matches only; a name that is just
        the canonical name plus a class tag or salt ("diazepam benzodiazepines") is not offered."""
        p = norm(prefix)
        if len(p) < 2: return []
        def junk(v: str, key: str) -> bool:
            canon = norm(self.key_name[key])
            return v != canon and v.startswith(canon + " ")
        starts = [v for v in self.vocab if v.startswith(p)]
        words = [v for v in self.vocab if not v.startswith(p) and any(w.startswith(p) for w in v.split())]
        out, seen = [], set()
        for v in starts + words:
            key = self.name_key[v]
            if key in seen or junk(v, key): continue
            seen.add(key)
            canon = self.key_name[key]
            out.append({"input": v, "canonical": canon, "key": key, "note": "" if norm(canon) == v else f"→ {canon}"})
            if len(out) >= n: break
        if not out:
            for v in difflib.get_close_matches(p, self.vocab, n=n, cutoff=0.7):
                key = self.name_key[v]
                out.append({"input": v, "canonical": self.key_name[key], "key": key, "note": "did you mean"})
        return out


@lru_cache(maxsize=1)
def get_index() -> NameIndex:
    return NameIndex()


def phrase_in(text_lower: str, aliases: set[str]) -> bool:
    """Whole-word containment of any alias in already-lowercased text."""
    for a in aliases:
        i = text_lower.find(a)
        while i != -1:
            before = text_lower[i - 1] if i else " "
            after = text_lower[i + len(a)] if i + len(a) < len(text_lower) else " "
            if not before.isalnum() and not after.isalnum(): return True
            i = text_lower.find(a, i + 1)
    return False
