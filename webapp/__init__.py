"""Unified DDI research dashboard: a presentation layer over existing subsystems.

Research prototype, not for clinical use. This package adds no model and changes none. It calls
existing entry points, keeps each subsystem's output separate and labelled, and never derives a
combined interaction probability.
"""

__all__ = ["analysis", "app", "config", "presets", "schema"]
