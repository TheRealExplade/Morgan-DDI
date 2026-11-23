"""The one place the UI asks the system anything: it runs `ddi check --json`.

Not a re-implementation and not a call into the CLI's internals: the real
Typer command is invoked in-process (exactly as scripts/demo.py does), with
the UI's read-only ``Services`` swapped in through ``cli.services_factory``,
the same seam the CLI's own tests use. Whatever `ddi check A B --json` prints
is what the page is rendered from, byte for byte, including the CLI's own
forbidden-phrase guard, which raises before anything is printed.

``--`` ends option parsing, so a typed name that begins with "-" is a drug
name, never a flag.

The swap of ``cli.services_factory`` and Click's capture of stdout are both
process-global, so every invocation holds one lock and restores the factory.
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass

from typer.testing import CliRunner

from ddi import cli

_LOCK = threading.RLock()


@dataclass(frozen=True)
class CheckResult:
    output: dict          # the parsed `ddi check --json` document, unmodified
    exit_code: int        # 0, or the CLI's refusal code (EXIT_AMBIGUOUS, ...)
    argv: tuple[str, ...]  # the command as run, shown on the page


def run_check(services: cli.Services, names: list[str]) -> CheckResult:
    argv = ("check", "--json", "--", *names)
    with _LOCK:
        old = cli.services_factory
        cli.services_factory = lambda: services
        try:
            res = CliRunner().invoke(cli.app, list(argv))
        finally:
            cli.services_factory = old
    if res.exception is not None and not isinstance(res.exception, SystemExit):
        raise res.exception
    return CheckResult(output=json.loads(res.stdout), exit_code=res.exit_code,
                       argv=("ddi", *argv))


def lock() -> threading.RLock:
    """For other reads that must not interleave with an invocation."""
    return _LOCK
