"""Read and replay the optional research worktree through its own entry points."""

from __future__ import annotations

import json
import os
import runpy
import subprocess
import sys
from functools import cached_property, lru_cache

from ..config import Config


class ResearchAdapter:
    def __init__(self, config: Config):
        self.config = config
        self.root = config.research_root

    def report(self, name: str) -> dict | None:
        if self.config.public_demo:
            return None
        try:
            return json.loads((self.root / "reports" / name).read_bytes())
        except (OSError, ValueError):
            return None

    @cached_property
    def reference(self):
        if self.config.public_demo:
            return None, "Local research reference is disabled."
        try:
            definition = runpy.run_path(str(self.root / "ddi/direct_ddi/clinical_web.py"))
            return definition["Reference"](
                self.root / "reports/poorly_documented_ddi", self.config.store,
                self.config.p1_model), None
        except Exception as exc:
            return None, f"{type(exc).__name__}: {exc}"

    def clinical_pair(self, pair_key: list[str]) -> dict:
        reference, error = self.reference
        if reference is None:
            return {"scope": "unavailable", "error": error, "studies": []}
        row = {"pair_key": pair_key}
        reference.annotate(row)
        return row["clinical_pk"]

    @lru_cache(maxsize=64)
    def substrate_replay(self, names: tuple[str, str]) -> dict:
        """Use the existing exact-identity demo, with its own CWD and a hard time limit."""
        if self.config.public_demo or not (self.root / "ddi/substrate_ml/coverage.py").is_file():
            return {"status": "unavailable", "error": "Curated substrate replay code is unavailable."}
        command = [
            sys.executable, "-B", "-m", "ddi.substrate_ml.coverage",
            "--db", str(self.config.store), "--p1", str(self.config.p1_model),
            "demo", "--", *names,
        ]
        try:
            result = subprocess.run(
                command, cwd=self.root, check=True, capture_output=True, encoding="utf-8",
                timeout=35, env={**os.environ, "DDI_OFFLINE": "1", "PYTHONIOENCODING": "utf-8"},
            )
            return {"status": "available", "result": json.loads(result.stdout)}
        except subprocess.CalledProcessError as exc:
            message = (exc.stderr or "").strip().splitlines()
            return {"status": "unavailable", "error": message[-1] if message else "Replay failed."}
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            return {"status": "unavailable", "error": f"{type(exc).__name__}: {exc}"}
