# Job 3: torch as an optional extra (2026-12-07)

Research prototype, not for clinical use.

* `pyproject.toml`: added `ml = ["torch>=2.5"]` under optional dependencies (same requirement as the existing `graph` extra). Base `dependencies` unchanged.
* Without torch (import hidden): full suite 1156 passed, 122 skipped, 0 failed. Two graph tests needed `pytest.importorskip("torch")` (test file edit, nothing else).
* Not done / found: a clean venv with only the declared base dependencies plus `test` cannot run the suite, because numpy, scikit-learn, xgboost and joblib are imported by about 30 modules but are not declared. Not changed here (the instruction was not to change the base dependencies).
* Nothing pushed, tagged or opened as a PR.
