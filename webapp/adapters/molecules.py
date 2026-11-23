"""Molecular processing read back from the project's own feature code.

The fingerprint shown in the UI is the actual generated vector from
`ddi.data.chem.features`, read from the store's cached representation where one exists and
computed by the same function otherwise. The bit indices are real; nothing here is decorative.
"""

from __future__ import annotations

from ddi.data.chem.features import (REPRESENTATION_VERSION, feature_smiles, featurizable,
                                    representation_from_smiles)

NAME = "molecular-features"
ROLE = "RDKit standardisation, ECFP4 Morgan fingerprints and physicochemical descriptors"


def representation(drug, store):
    """The cached representation if the store has one, else computed by the same code path."""
    cached = None
    if getattr(drug, "inchikey", None):
        try:
            cached = store.get_representation(drug.inchikey, REPRESENTATION_VERSION)
        except Exception:                                      # noqa: BLE001
            cached = None
    if cached is not None:
        return cached, "store_cache"
    return representation_from_smiles(drug.drug_key, feature_smiles(drug)), "computed"


def fingerprint_view(drug, store, preview_bits: int = 256) -> dict | None:
    """Real ECFP4 bits plus a compact preview the page can draw.

    `preview` is a downsampled OR-fold of the full vector purely for display; `on_bits` and
    `density` describe the full 1,024-bit vector, and `set_bit_indices` lists the actual
    positions that are on.
    """
    if not featurizable(drug):
        return None
    try:
        rep, origin = representation(drug, store)
    except Exception as exc:                                   # noqa: BLE001
        return {"error": "%s: %s" % (type(exc).__name__, exc)}
    bits = list(rep.ecfp4_bits)
    indices = [i for i, b in enumerate(bits) if b]
    fold = max(1, len(bits) // preview_bits)
    preview = [1 if any(bits[i:i + fold]) else 0 for i in range(0, len(bits), fold)]
    counts = list(getattr(rep, "ecfp4_counts", []) or [])
    return {
        "representation_version": rep.standardizer_version if hasattr(
            rep, "standardizer_version") else REPRESENTATION_VERSION,
        "feature_version": REPRESENTATION_VERSION,
        "origin": origin,
        "type": "Morgan / ECFP4, chirality-aware",
        "radius": 2,
        "n_bits": len(bits),
        "on_bits": len(indices),
        "density": round(len(indices) / len(bits), 4) if bits else None,
        "set_bit_indices": indices,
        "preview": preview,
        "preview_fold": fold,
        "max_count": max(counts) if counts else None,
        "fcfp4_on_bits": sum(getattr(rep, "fcfp4_bits", []) or []) or None,
        "descriptors": dict(rep.descriptors),
    }
