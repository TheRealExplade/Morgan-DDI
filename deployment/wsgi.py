"""Public WSGI entry point. Resolve all inference paths inside the release."""

import warnings
from dataclasses import replace

from sklearn.exceptions import InconsistentVersionWarning

from deployment.public_store import check_snapshot
from webapp.app import create_app
from webapp.config import Config, WORKTREE

warnings.filterwarnings("error", category=InconsistentVersionWarning)

config = replace(
    Config(),
    store=WORKTREE / "deployment" / "public.sqlite",
    http_cache=WORKTREE / "deployment" / "offline-cache",
    p1_model=WORKTREE / "models" / "p1-chembl-cyp3a4-v1" / "model.joblib",
    group_model=WORKTREE / "models" / "drug-groups-v1" / "model.joblib",
    max_drugs=6,
    offline=True,
    public_demo=True,
)
if config.missing():
    raise RuntimeError("Required public inference artifacts are missing: " + ", ".join(config.missing()))
check_snapshot(config.store)
app = create_app(config)
# The required model must be loadable before Gunicorn marks the worker ready.
# Group inference is optional and reports its own status on analysis.
app.config["ENGINE"].baseline.services()
