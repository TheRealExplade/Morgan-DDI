"""Select verifiable examples after scoring the frozen P2 benchmark."""

import argparse
import json
import os
from pathlib import Path

import numpy as np

from ddi.data.cache import NetworkDisabled
from ddi.data.interactions import lookup
from ddi.models import domain

from .__main__ import services_for
from .runtime import Scorer


def discover(scorer):
    data = scorer.data
    model, cutoff = scorer.model("S1")
    pairs, labels, _ = data.eval_pairs("S1", "test")
    nearest = domain.pair_domain(model.drug_max, pairs)
    inside = domain.in_domain(nearest)
    probabilities = np.full(len(pairs), np.nan)
    probabilities[inside] = model.probabilities(pairs[inside], data.fps, data.desc)
    candidates = {
        "held_out_signal": np.argsort(-probabilities, kind="stable"),
        "held_out_miss": np.argsort(probabilities, kind="stable"),
        "held_out_domain_abstention": np.argsort(nearest, kind="stable"),
    }
    selected = {}
    for kind, ordered in candidates.items():
        for i in ordered:
            if not labels[i]:
                continue
            if kind == "held_out_signal" and (not inside[i] or probabilities[i] < cutoff):
                continue
            if kind == "held_out_miss" and (not inside[i] or probabilities[i] >= cutoff):
                continue
            if kind == "held_out_domain_abstention" and inside[i]:
                continue
            keys = [data.keys[k] for k in pairs[i]]
            names = [scorer.services.store.get_drug(k).canonical_name for k in keys]
            try:
                resolved = scorer.check(names)
            except NetworkDisabled:
                continue
            if resolved.get("frozen_fold") != "test" or sorted(keys) != resolved["pair_key"]:
                continue
            if inside[i]:
                np.testing.assert_allclose(resolved["score"], probabilities[i], atol=1e-6, rtol=0)
            else:
                assert resolved["score"] is None and resolved["status"] == "outside_domain"
            record = lookup(keys, store=scorer.services.store)
            if record.status != "documented":
                continue
            selected[kind] = {"input": names, "prediction": resolved,
                              "lookup": record.model_dump(mode="json")}
            break
    assert selected.keys() == candidates.keys()
    return selected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("models/direct-ddi-followup/examples.json"))
    args = parser.parse_args()
    os.environ.setdefault("DDI_OFFLINE", "1")
    examples = discover(Scorer(services_for(args.db)))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(examples, indent=2) + "\n", encoding="utf-8")
    for kind, example in examples.items():
        print(kind, example["input"], example["prediction"]["score"])


if __name__ == "__main__":
    main()
