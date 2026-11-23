"""Structure-to-pair inference with the saved P2 model and frozen domain."""

from functools import cached_property, lru_cache
from unittest.mock import patch

import numpy as np

from ddi import phrases
from ddi.data import store as stores
from ddi.data.chem.features import REPRESENTATION_VERSION, feature_smiles, featurizable, representation_from_smiles
from ddi.evalh import metrics
from ddi.evalh.final import _load_model
from ddi.evalh.runner import Data, DESCRIPTOR_ORDER
from ddi.models import domain
from ui.bridge import lock

from .evidence import STUDIES

LABEL = "label_major"
GROUPING = "butina"
VERSION = "p2-v1"
STATEMENT = ("Experimental direct DDI signal. The score represents recorded Moderate/Major "
             "DDInter label discrimination on the frozen benchmark. Unrecorded pairs are unlabelled.")
BENCHMARK_NOTE = ("P2 did not establish a gain over degree in S0 or S1. "
                  "In S2 training degree is constant, and superiority over chemical analogy "
                  "was unestablished on the controlled stratum.")


def frozen_data(store, grouping=GROUPING):
    with lock(), patch.object(stores, "default_store", return_value=store):
        return Data(grouping, radius=2, label=LABEL)


def model_for(data, setting):
    return _load_model(data.grouping, "S0" if setting == "S0" else "S1", 0, 2, LABEL)


def threshold_for(data, model, setting):
    pairs, labels, _ = data.eval_pairs(setting, "val")
    inside = domain.in_domain(domain.pair_domain(model.drug_max, pairs))
    probabilities = model.probabilities(pairs[inside], data.fps, data.desc)
    return metrics.threshold_from_validation(labels[inside], probabilities)


class Scorer:
    """Reuse the seed-0 XGBoost model and its original scoring contract."""

    def __init__(self, services):
        self.services = services

    @cached_property
    def data(self):
        return frozen_data(self.services.store)

    @cached_property
    def training_drugs(self):
        return set(self.data.split.drugs_in("train"))

    @cached_property
    def reference(self):
        ids = [self.data.idx[k] for k in sorted(self.training_drugs) if self.data.scorable[self.data.idx[k]]]
        return self.data.fps[ids]

    @cached_property
    def scale(self):
        """Reconstruct the original label-independent descriptor scaling."""
        rows = []
        for key in self.data.keys:
            drug = self.services.store.get_drug(key)
            rep = (self.services.store.get_representation(drug.inchikey, REPRESENTATION_VERSION)
                   if drug and drug.inchikey else None)
            rows.append([rep.descriptors.get(name, 0.0) if rep else 0.0 for name in DESCRIPTOR_ORDER])
        raw = np.array(rows, dtype=np.float32)
        mean, sd = raw.mean(0), raw.std(0)
        sd = np.where(sd > 0, sd, 1.0)
        np.testing.assert_allclose((raw - mean) / sd, self.data.desc, rtol=0, atol=1e-6)
        return mean, sd

    @lru_cache(maxsize=2)
    def model(self, setting):
        model = model_for(self.data, setting)
        return model, threshold_for(self.data, model, setting)

    def check(self, names):
        drugs = sorted((self.services.resolve(name) for name in names), key=lambda drug: drug.drug_key)
        keys = [drug.drug_key for drug in drugs]
        ids = [{"name": drug.canonical_name, "drug_key": drug.drug_key,
                "structure_status": drug.structure_status, "identity_status": drug.identity_status,
                "inchikey": drug.inchikey} for drug in drugs]
        result = {"drugs": ids, "pair_key": keys, "score": None, "domain": None,
                  "benchmark": STATEMENT, "benchmark_result": BENCHMARK_NOTE, "model_version": VERSION,
                  "independent_study": STUDIES.get(tuple(keys))}
        if any(drug.identity_status != "verified" for drug in drugs) or len(set(keys)) != 2:
            return result | {"status": "unresolved_pair", "description": "Two distinct verified drug identities are required."}
        if any(not featurizable(drug) for drug in drugs):
            return result | {"status": "no_structure", "description": phrases.OUTSIDE_DOMAIN}
        try:
            reps = [representation_from_smiles(drug.drug_key, feature_smiles(drug)) for drug in drugs]
        except (ValueError, RuntimeError):
            return result | {"status": "no_structure", "description": phrases.OUTSIDE_DOMAIN}
        bits = np.array([rep.ecfp4_bits for rep in reps], dtype=np.uint8)
        nearest = domain.tanimoto_matrix(bits, self.reference).max(axis=1)
        pair_nearest = float(nearest.min())
        setting = f"S{sum(key not in self.training_drugs for key in keys)}"
        fold = (self.data.split.pair_fold(setting, *keys) if all(k in self.data.idx for k in keys) else None)
        result |= {"setting": setting, "frozen_fold": fold, "grouping": self.data.grouping,
                   "domain": {"floor": domain.MIN_TANIMOTO, "min_similarity": pair_nearest,
                              "endpoint_similarity": nearest.tolist(), "inside": pair_nearest >= domain.MIN_TANIMOTO}}
        if pair_nearest < domain.MIN_TANIMOTO:
            return result | {"status": "outside_domain", "description": phrases.OUTSIDE_DOMAIN}
        mean, sd = self.scale
        desc = (np.array([[rep.descriptors[name] for name in DESCRIPTOR_ORDER] for rep in reps],
                         dtype=np.float32) - mean) / sd
        model, cutoff = self.model("S0" if setting == "S0" else "S1")
        score = float(model.probabilities(np.array([[0, 1]], dtype=np.int32), bits, desc)[0])
        return result | {"score": score, "threshold": cutoff,
                         "status": "experimental_signal" if score >= cutoff else "below_threshold",
                         "description": ("Above the benchmark reporting threshold." if score >= cutoff
                                         else phrases.BELOW_THRESHOLD)}
