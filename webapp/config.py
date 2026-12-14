"""Explicitly configured paths. Nothing here depends on the current working directory.

Every path is resolved from this file's own location or from an environment variable, so the
app behaves identically however it is launched. The store is opened read-only and the app
refuses to start a run against a store that does not already exist: `ui.readonly.ReadOnlyStore`
raises rather than creating one, which is the behaviour this project needs (an auto-created
empty `data/ddi.sqlite` has already caused a false test failure once).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

# webapp/config.py -> the integration worktree root.
WORKTREE = Path(__file__).resolve().parent.parent
# The worktree lives at <repo>/.cache/<name>, so the main repo is two levels up.
# A plain checkout (this repo's own folder) is its own main repo.
REPO = WORKTREE.parent.parent if WORKTREE.parent.name == ".cache" else WORKTREE


def _path(env: str, default: Path) -> Path:
    return Path(os.environ[env]).expanduser().resolve() if os.environ.get(env) else default


@dataclass(frozen=True)
class Config:
    """Resolved locations and limits for one process."""

    worktree: Path = field(default_factory=lambda: WORKTREE)
    store: Path = field(default_factory=lambda: _path("DDI_UNIFIED_DB", REPO / "data" / "ddi.sqlite"))
    http_cache: Path = field(default_factory=lambda: _path(
        "DDI_UNIFIED_CACHE", REPO / ".cache" / "http"))
    p1_model: Path = field(default_factory=lambda: _path(
        "DDI_UNIFIED_P1", WORKTREE / "models" / "p1-chembl-cyp3a4-v1" / "model.joblib"))
    group_model: Path = field(default_factory=lambda: _path(
        "DDI_UNIFIED_GROUPS", WORKTREE / "models" / "drug-groups-v1" / "model.joblib"))
    research_root: Path = field(default_factory=lambda: _path(
        "DDI_UNIFIED_RESEARCH", WORKTREE.parent / "direct-ddi-generalization"))
    host: str = os.environ.get("DDI_UNIFIED_HOST", "127.0.0.1")
    port: int = int(os.environ.get("DDI_UNIFIED_PORT", "5058"))
    max_drugs: int = int(os.environ.get("DDI_UNIFIED_MAX_DRUGS", "6"))
    subsystem_timeout_s: float = float(os.environ.get("DDI_UNIFIED_TIMEOUT", "180"))
    offline: bool = os.environ.get("DDI_UNIFIED_OFFLINE", "1") == "1"
    public_demo: bool = False

    @property
    def reports(self) -> Path:
        return self.worktree / "reports"

    @property
    def group_reports(self) -> Path:
        return self.reports / "drug_group_v1"

    @property
    def group_reports_v11(self) -> Path:
        return self.reports / "drug_group_v1_1"

    def store_url(self) -> str:
        return "sqlite:///" + self.store.as_posix()

    def missing(self) -> list[str]:
        """Which configured artifacts are absent. Checked before a run, never auto-created."""
        required = (self.store, self.p1_model) if self.public_demo else (self.store,)
        return [str(p) for p in required if not p.is_file()]

    def apply_environment(self) -> None:
        """Export the variables the underlying packages read, without inventing defaults.

        `ddi.data.store` reads DDI_DB, `ddi.property_ml.runtime.from_env` reads
        DDI_PROPERTY_MODEL, and the registry cache reads DDI_CACHE_DIR. Setting them here
        keeps every subsystem on the same explicitly configured artifacts.
        """
        os.environ["DDI_DB"] = self.store_url()
        os.environ["DDI_PROPERTY_MODEL"] = str(self.p1_model)
        os.environ["DDI_CACHE_DIR"] = str(self.http_cache)
        if self.offline:
            os.environ["DDI_OFFLINE"] = "1"
        else:
            os.environ.pop("DDI_OFFLINE", None)


CONFIG = Config()
