"""Importable fixture for the doc-test runner's own self-test.

``tests/selftest.doctest.md`` puts this directory on ``PYTHONPATH`` via a
``<!-- pythonpath: tests/fixtures -->`` annotation and imports this module. The
runnable block runs in the scratch sandbox (NOT in this directory), so the
import succeeds *only* because that annotation was honoured — which is exactly
what proves the runner's member-context PYTHONPATH wiring is load-bearing.

Deliberately dependency-free and side-effect-free.
"""

MESSAGE = "doctest-selftest-import-ok"
