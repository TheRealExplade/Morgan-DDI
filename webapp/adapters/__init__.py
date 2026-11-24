"""Isolated adapters onto the existing inference pipelines.

Each adapter calls an existing entry point and returns its output unchanged. No adapter
reimplements model logic, substitutes a model version, changes a threshold, or rewrites a
score. If an adapter fails it reports the failure and the orchestrator keeps the results of
every subsystem that succeeded.
"""
