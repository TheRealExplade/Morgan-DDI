"""The literature corpus, opened read-only.

The archived explainer index (Chroma, 55,593 chunks: Stockley's 9th ed. monographs, openFDA
label sections, DrugBank narrative text) is read straight from its SQLite files so retrieval can
combine three signals the stock pipeline kept apart:

  * dense similarity (the vectors, through chromadb, using the same MiniLM model that built them),
  * an exact name join (the FTS5 trigram table Chroma keeps beside the vectors),
  * the chunk metadata (monograph id/title/page, source file).

LICENCE: the Stockley's chunks are verbatim text of an all-rights-reserved book. The index is
local-only (data/literature is gitignored) and every passage shown is excerpt-capped.
"""
from __future__ import annotations

import os
import re
import sqlite3
import threading
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DIR = Path(os.environ.get("DDIPLUS_LITERATURE", ROOT / "data" / "literature" / "chroma_db"))
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
# Only real label text is "openFDA". The index also holds 8 short hand-written seed snippets (source "corpus", no file, no section, e.g. a
# "# --- ANTICOAGULANT INTERACTIONS ---" paragraph); they are not label text and are never retrieved or cited.
SOURCE_KIND = {"stockleys": "Stockley9thEd", "corpus_dir": "openFDA"}


class CorpusUnavailable(RuntimeError):
    pass


class Corpus:
    def __init__(self, directory: Path = DEFAULT_DIR):
        self.dir = Path(directory)
        db = self.dir / "chroma.sqlite3"
        if not db.is_file():
            raise CorpusUnavailable(f"literature index not found at {db}")
        # The web server answers each request on its own thread. A connection made without check_same_thread=False raises
        # sqlite3.ProgrammingError there, and the old `except sqlite3.Error` swallowed it, so the exact-name search silently returned
        # nothing in the live app (and only there: scripts run on the main thread). Read-only, guarded by a lock.
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, check_same_thread=False)
        self._lock = threading.Lock()
        self._con = con
        rows = con.execute("select id, embedding_id from embeddings").fetchall()
        self.rowids = [r[0] for r in rows]
        self.emb_ids = [r[1] for r in rows]
        self._row2idx = {rid: i for i, rid in enumerate(self.rowids)}
        self._emb2idx = {e: i for i, e in enumerate(self.emb_ids)}
        n = len(rows)
        self.text = [""] * n
        self.meta: list[dict] = [dict() for _ in range(n)]
        for rid, key, sval, ival in con.execute(
                "select id, key, string_value, int_value from embedding_metadata"):
            i = self._row2idx.get(rid)
            if i is None: continue
            if key == "chroma:document": self.text[i] = sval or ""
            else: self.meta[i][key] = sval if sval is not None else ival
        self.mono: dict[str, list[int]] = defaultdict(list)
        for i, m in enumerate(self.meta):
            if m.get("monograph_id"): self.mono[m["monograph_id"]].append(i)
        self.n = n

    # ---- lexical ------------------------------------------------------------------
    @staticmethod
    def _phrase(s: str) -> str:
        return '"' + " ".join(s.split()).replace('"', '""') + '"'

    def fts_both(self, aliases_a: set[str], aliases_b: set[str], limit: int = 400) -> list[int]:
        """Indices of chunks whose text contains an alias of A AND an alias of B (substring,
        case-insensitive; Chroma's trigram FTS). Order = FTS rank."""
        a = [x for x in aliases_a if len(x) >= 3]
        b = [x for x in aliases_b if len(x) >= 3]
        if not a or not b: return []
        q = "(" + " OR ".join(self._phrase(x) for x in a) + ") AND (" + " OR ".join(self._phrase(x) for x in b) + ")"
        try:
            with self._lock:
                rows = self._con.execute(
                    "select rowid from embedding_fulltext_search where embedding_fulltext_search match ? "
                    "order by rank limit ?", (q, limit)).fetchall()
        except sqlite3.OperationalError:       # a query the FTS parser rejects. Anything else (a threading or connection error) must surface, not look like "no match"
            return []
        return [self._row2idx[r[0]] for r in rows if r[0] in self._row2idx]

    # ---- dense --------------------------------------------------------------------
    @property
    def collection(self):
        if not hasattr(self, "_coll"):
            import chromadb
            client = chromadb.PersistentClient(path=str(self.dir))
            self._coll = client.get_collection(client.list_collections()[0].name)
        return self._coll

    @property
    def encoder(self):
        if not hasattr(self, "_enc"):
            os.environ.setdefault("HF_HUB_OFFLINE", "1")
            os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
            from sentence_transformers import SentenceTransformer
            self._enc = SentenceTransformer(EMBEDDING_MODEL)
        return self._enc

    def dense(self, queries: list[str], k: int = 40) -> list[list[tuple[int, float]]]:
        """For each query: [(chunk index, L2 distance)] best first."""
        emb = self.encoder.encode(queries, convert_to_numpy=True, show_progress_bar=False).astype(np.float32)
        res = self.collection.query(query_embeddings=emb.tolist(), n_results=k, include=["distances"])
        out = []
        for ids, dists in zip(res["ids"], res["distances"]):
            out.append([(self._emb2idx[i], float(d)) for i, d in zip(ids, dists) if i in self._emb2idx])
        return out


@lru_cache(maxsize=1)
def get_corpus() -> Corpus:
    return Corpus()


_YEAR_VOL = re.compile(r"\(\d{4}\)\s*\d+")
_NUM_REF = re.compile(r"\b\d{1,3}\.\s+[A-Z][\w'é-]+\s+[A-Z]{1,3}[,.]")


def looks_like_references(text: str) -> bool:
    """A bibliography chunk names both drugs only because it cites papers about them."""
    signals = len(_YEAR_VOL.findall(text)) + len(_NUM_REF.findall(text))
    opens = bool(re.match(r"\s*[.;]?\s*\d{1,3}\.\s+[A-Z][\w'é-]+\s+[A-Z]{1,3}[,.]", text))
    return signals >= 2 or opens
