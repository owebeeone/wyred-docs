<!--
NOT a published page. This file lives under tests/, outside the mkdocs
docs_dir (site-src/), so the site build never renders it and the collector
never touches it. It is the committed fixture WyredPlanDocs step 1.2 calls
for: one passing runnable block, one block asserted to fail, and one exempted
block, proving tests/run_doc_tests.py behaves exactly as specified. The runner
walks this file on every default run, so it re-proves itself each time it runs.
-->
# Doc-test runner self-test

This document is executed by `tests/run_doc_tests.py` itself. Its three blocks
exercise the three outcomes the runner must get right.

## 1. A passing runnable block

Exercises the whole runnable path at once: the `pythonpath` member-context
annotation, the `# expect:` substring oracle, and a zero exit. The command runs
in the scratch sandbox — **not** in `tests/fixtures` — so the import resolves
only because the annotation put that directory on `PYTHONPATH`. That makes the
PYTHONPATH wiring load-bearing: drop the annotation and this block fails.

<!-- pythonpath: tests/fixtures -->
```console
$ python3 -c "import wyred_doctest_selftest_fixture as f; print(f.MESSAGE)"
doctest-selftest-import-ok
# expect: doctest-selftest-import-ok
```

## 2. A block asserted to fail

The `expect-fail` annotation inverts the assertion: this command is *supposed*
to exit non-zero, and the run is green only because the runner correctly detects
that failure. If the command ever started succeeding, the runner would report a
`FAIL` here — which is how we know the failure path is live and not silently
ignored.

<!-- expect-fail: proves the runner catches a non-zero exit -->
```console
$ python3 -c "import sys; sys.stderr.write('deliberate self-test failure\n'); sys.exit(1)"
```

## 3. An exempted block

Marked `not-runnable` with a reason, so the runner records it as `EXEMPT` and
never executes it. This is the *only* sanctioned way for a `$`-led `console`
block to go unrun — fail-closed means every other runnable block must execute or
be reported. (The command below would mutate the workspace, which is exactly the
kind of thing an exemption is for.)

<!-- not-runnable: illustrative transcript; running it would mutate the workspace -->
```console
$ gwz repo create wyred-docs
Created member 'wyred-docs'.
```
