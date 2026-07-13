<!--
NOT a published page. Like tests/selftest.doctest.md, this file lives under
tests/ (outside the mkdocs docs_dir), so the site build never renders it and the
collector never touches it. It is the committed self-test WyredPlanDocs step 3.1
calls for: it runs tests/coverage_selftest.py, which drives each of the four
coverage checks in tests/run_doc_tests.py against synthetic fixtures and proves
the check goes RED on a missing item. The runner walks this file on every
default run, so the coverage checks re-prove their failure path each time.
-->
# Coverage-check self-test

`tests/run_doc_tests.py` wires in four mechanical coverage checks
(WyredPlanDocs 3.1) that keep the *shape* of the site honest, the same way the
runnable blocks keep its *commands* honest:

1. every member CLI entry point named in a README has a reference page;
2. every public code vocabulary is linked from the concepts code-vocabulary index;
3. every schema artifact kind has a row in the artifact-kind index;
4. no link in a collected member's `docs/` escapes that member's `docs/` tree
   (out-of-site files — the contract, schemas, `dev-docs/`, sources — are named
   in inline code, never linked, so every collected page's links survive
   aggregation and `mkdocs build --strict` stays clean).

A gap in any of them is a red run. The block below re-proves those checks are
**fail-closed**: `coverage_selftest.py` fabricates, for each check, a world with
a missing item and asserts the check reports it (and a complete world it passes).
A check that had quietly degraded into passing everything would turn this red.

<!-- cwd: wyred-docs -->
```console
$ python3 tests/coverage_selftest.py
coverage-selftest: OK
# expect: coverage-selftest: OK
```

The live coverage verdict over the real workspace is printed by the runner
itself on every run (and can be seen alone with `--coverage-only`); this page
only guarantees the checks can still fail.
