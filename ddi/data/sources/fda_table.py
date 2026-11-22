"""FDA CYP / transporter tables. US federal work: public domain.

Two pages, two roles (DECISIONS.md, 2026-11-20):

* ``EXAMPLES`` — "Healthcare Professionals: FDA's Examples of Drugs that
  Interact with CYP Enzymes and Transporter Systems". One table, one row per
  drug, ten graded columns. **Primary training labels.** The CYP columns carry
  FDA's strong/moderate/weak grade (substrates: sensitive/moderately
  sensitive); transporter columns are ungraded.
* ``DD_INDEX`` — "Drug Development and Drug Interactions: Table of Substrates,
  Inhibitors and Inducers". Only its CLINICAL INDEX tables (2-1, 2-2, 2-3) are
  used: drugs chosen for prospective DDI studies because their behaviour is
  the best established. **Gold validation set.** Its in vitro tables (1-x,
  3-x) list assay tools (furafylline, ko143, alpha-naphthoflavone) and marker
  reactions, a different evidence class, and are not turned into claims.

Both pages say of themselves that they are "not intended to be an exhaustive
list". A drug's absence from either is never evidence that it does not
interact (invariant 2), and nothing from them is ever coverage "complete".

Parsing is STRICT: every cell must decompose fully into known enzyme /
transporter tokens, a grade word that agrees with its column, and filler. A
cell that does not raises, so a page redesign fails loudly instead of silently
dropping labels.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime

from bs4 import BeautifulSoup, Tag

SOURCE_EXAMPLES = "FDA:examples"
SOURCE_DD_INDEX = "FDA:dd_index"       # + ":T2-1" etc. per claim
LICENSE = "Public domain (US federal government work)"

EXAMPLES_URL = ("https://www.fda.gov/drugs/drug-interactions-labeling/"
                "healthcare-professionals-fdas-examples-drugs-interact-cyp-enzymes-and-"
                "transporter-systems")
DD_URL = ("https://www.fda.gov/drugs/drug-interactions-labeling/"
          "drug-development-and-drug-interactions-table-substrates-inhibitors-and-inducers")

# Longest first: "2C19" before "2C1", "OATP1B1" before "OATP1B".
CYP_TOKENS = ("2C19", "1A2", "2B6", "2C8", "2C9", "2D6", "3A")
TRANSPORTER_TOKENS = ("OATP1B1", "OATP1B3", "OATP1B", "MATE2-K", "MATE1", "OAT1", "OAT3",
                      "OCT2", "P-gp", "BCRP")
_CYP_RE = re.compile(r"(?<![A-Za-z0-9])(?:CYP\s?)?(" + "|".join(CYP_TOKENS) + r")(?![0-9A-Za-z])")
_TR_RE = re.compile(r"(?<![A-Za-z0-9-])(" + "|".join(re.escape(t) for t in TRANSPORTER_TOKENS)
                    + r")(?![0-9A-Za-z-])")
# Words a cell may contain besides tokens and its grade/kind words.
_FILLER = {"and", "transporter", "transporters"}

# Examples-table column header -> (field, strength). Substrate sensitivity is
# mapped onto the contract's strength scale: sensitive -> strong, moderately
# sensitive -> moderate (config/property_rules.v1.yaml, `strength`).
EXAMPLES_COLUMNS: dict[str, tuple[str, str]] = {
    "CYP Strg INH": ("cyp_inhibitor", "strong"),
    "CYP Mod INH": ("cyp_inhibitor", "moderate"),
    "CYP WK INH": ("cyp_inhibitor", "weak"),
    "CYP Strg IND": ("cyp_inducer", "strong"),
    "CYP Mod IND": ("cyp_inducer", "moderate"),
    "CYP WK IND": ("cyp_inducer", "weak"),
    "CYP SENS SUB": ("cyp_substrate", "strong"),
    "CYP Mod SENS SUB": ("cyp_substrate", "moderate"),
    "TRNSP INH": ("transporter_inhibitor", "unknown"),
    "TRNSP SUB": ("transporter_substrate", "unknown"),
}
_KIND_WORD = {"cyp_inhibitor": "inhibitor", "cyp_inducer": "inducer",
              "cyp_substrate": "substrate", "transporter_inhibitor": "inhibitor",
              "transporter_substrate": "substrate"}
# The grade words a cell in a column may (and, for CYP, must) contain.
_GRADE_WORDS = {
    ("cyp_inhibitor", "strong"): {"strong"}, ("cyp_inhibitor", "moderate"): {"moderate"},
    ("cyp_inhibitor", "weak"): {"weak"}, ("cyp_inducer", "strong"): {"strong"},
    ("cyp_inducer", "moderate"): {"moderate"}, ("cyp_inducer", "weak"): {"weak"},
    ("cyp_substrate", "strong"): {"sensitive"},
    ("cyp_substrate", "moderate"): {"moderate", "moderately", "sensitive"},
}


@dataclass(frozen=True)
class FdaRow:
    """One (substance, field, value, strength) statement as the page makes it."""
    name: str               # substance name, footnote markers removed
    field: str              # PropertyClaim.field
    value: str              # canonical: "CYP3A", "P-gp", ...
    strength: str           # PropertyClaim.strength
    table: str              # "examples" | "T2-1" | "T2-2" | "T2-3"
    cell: str               # verbatim cell text, for the audit trail
    footnotes: tuple[str, ...] = field(default=())   # markers on the name / cell


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("\xa0", " ")).strip()


def _split_sup(cell: Tag) -> tuple[str, tuple[str, ...]]:
    """Cell text with <sup> footnote markers removed, and those markers."""
    marks = []
    for sup in cell.find_all("sup"):
        marks += [m for m in re.split(r"[,\s()]+", sup.get_text()) if m]
        sup.extract()
    return _clean(cell.get_text(" ")), tuple(marks)


def canonical_cyp(token: str) -> str:
    return "CYP" + token


def parse_cell(text: str, fld: str, strength: str) -> list[str]:
    """The canonical enzyme/transporter values a cell names.

    Raises ValueError if anything in the cell is left unexplained, or if the
    cell's own grade word disagrees with its column."""
    is_cyp = fld.startswith("cyp_")
    pat = _CYP_RE if is_cyp else _TR_RE
    values = [canonical_cyp(m) if is_cyp else m for m in pat.findall(text)]
    rest = pat.sub(" ", text)
    words = [w for w in re.split(r"[\s;,]+", rest.lower()) if w]
    kind = _KIND_WORD[fld]
    grade = _GRADE_WORDS.get((fld, strength), set())
    if kind not in words:
        raise ValueError(f"FDA cell {text!r} lacks {kind!r} for column {fld}/{strength}")
    required = grade - {"sensitive"} if fld == "cyp_substrate" and strength == "moderate" else grade
    if is_cyp and not (required & set(words)):
        raise ValueError(f"FDA cell {text!r} disagrees with its column grade {strength!r}")
    # A lone trailing footnote letter the page did not put in <sup>
    # ("CYP3A moderate inducer b").
    if len(words) > 1 and re.fullmatch(r"[a-z]", words[-1]) and words[-2] == kind:
        words = words[:-1]
    leftover = [w for w in words if w not in _FILLER | grade | {kind}]
    if leftover or not values:
        raise ValueError(f"FDA cell {text!r}: unparsed {leftover!r} (values {values!r})")
    return list(dict.fromkeys(values))


def content_as_of(html: str) -> date | None:
    """The page's own "Content current as of" date."""
    m = re.search(r"Content current as of:.*?<time datetime=\"(\d{4}-\d{2}-\d{2})", html, re.S)
    return datetime.strptime(m.group(1), "%Y-%m-%d").date() if m else None


def _find_table(soup: BeautifulSoup, caption_prefix: str) -> Tag:
    for t in soup.find_all("table"):
        prev = t.find_previous(["h2", "h3", "h4", "p", "strong"])
        if prev is not None and _clean(prev.get_text(" ")).startswith(caption_prefix):
            return t
    raise ValueError(f"FDA page: no table captioned {caption_prefix!r} (page redesigned?)")


def parse_examples(html: str) -> list[FdaRow]:
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find_all("table")[0]
    rows = table.find_all("tr")
    header = [_clean(c.get_text(" ")) for c in rows[0].find_all(["td", "th"])]
    if header[0] != "Drug or Other Substance" or set(header[1:]) != set(EXAMPLES_COLUMNS):
        raise ValueError(f"FDA examples table: unexpected header {header!r}")
    out: list[FdaRow] = []
    for r in rows[1:]:
        cells = r.find_all(["td", "th"])
        name, name_marks = _split_sup(cells[0])
        for h, cell in zip(header[1:], cells[1:]):
            text, marks = _split_sup(cell)
            if not text:
                continue
            fld, strength = EXAMPLES_COLUMNS[h]
            for v in parse_cell(text, fld, strength):
                out.append(FdaRow(name, fld, v, strength, "examples", text, name_marks + marks))
    return out


# Clinical index tables. In T2-1 every substrate is SENSITIVE "unless otherwise
# noted"; footnote (c) is the note that makes it moderately sensitive.
_DD_TABLES = {
    "T2-1": ("Table 2-1", "cyp_substrate"),
    "T2-2": ("Table 2-2", "cyp_inhibitor"),
    "T2-3": ("Table 2-3", "cyp_inducer"),
}
_T21_MODERATE_MARK = "c"


def _split_entries(cell: Tag) -> list[tuple[str, tuple[str, ...]]]:
    """"clarithromycin<sup>(g)</sup>, itraconazole<sup>(g)</sup>" -> names + marks."""
    out = []
    current, marks = [], []
    for node in cell.descendants:
        if isinstance(node, Tag) and node.name == "sup":
            marks += [m for m in re.split(r"[,\s()]+", node.get_text()) if m]
        elif isinstance(node, str) and node.parent.name != "sup":
            for i, part in enumerate(node.split(",")):
                if i > 0:
                    out.append((_clean("".join(current)), tuple(marks)))
                    current, marks = [], []
                current.append(part)
    out.append((_clean("".join(current)), tuple(marks)))
    return [(n, m) for n, m in out if n and n != "-"]


def parse_dd_index(html: str) -> list[FdaRow]:
    soup = BeautifulSoup(html, "html.parser")
    if "c Moderately sensitive substrates" not in _clean(soup.get_text(" ")):
        raise ValueError("FDA T2-1: footnote (c) no longer means 'moderately sensitive'")
    out: list[FdaRow] = []
    for tid, (caption, fld) in _DD_TABLES.items():
        rows = _find_table(soup, caption).find_all("tr")
        header = [_clean(c.get_text(" ")) for c in rows[0].find_all(["td", "th"])]
        for r in rows[1:]:
            cells = r.find_all(["td", "th"])
            enzyme_text, _ = _split_sup(cells[0])
            m = _CYP_RE.fullmatch(enzyme_text)
            if m is None:
                raise ValueError(f"FDA {tid}: unexpected enzyme cell {enzyme_text!r}")
            value = canonical_cyp(m.group(1))
            for h, cell in zip(header[1:], cells[1:]):
                cell_text = _clean(cell.get_text(" "))
                if tid == "T2-1":
                    grade = None
                elif h.lower().startswith("strong"):
                    grade = "strong"
                elif h.lower().startswith("moderate"):
                    grade = "moderate"
                else:
                    raise ValueError(f"FDA {tid}: unexpected column {h!r}")
                for name, marks in _split_entries(cell):
                    strength = grade or ("moderate" if _T21_MODERATE_MARK in marks else "strong")
                    out.append(FdaRow(name, fld, value, strength, tid, cell_text, marks))
    return out
