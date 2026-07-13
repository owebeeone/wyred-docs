# wyred-docs

Product documentation for **wyred** — the declarative electronics design
system. This member holds the tutorials, workflow, and concept material, and
aggregates each code member's own `docs/` into one published site at build
time. It is never normative: the contract lives in `wyred-contract` and the
per-member convention docs; pages here explain and link.

See `CLAUDE.md` for the boundary rules and `../dev-docs/WyredPlanDocs.md` for
the phased plan.

## Layout

- `site-src/` — the mkdocs `docs_dir`: this site's own pages (Home, Getting
  started, Tutorials, Workflow, Concepts) plus `site-src/members/`, where the
  collected member docs land at build time.
- `tools/collect.py` — dependency-free (pure standard library) collector:
  copies each member's `docs/*.md` into `site-src/members/<member>/`, injecting
  a provenance header (`source: <member>/docs/<file> — edit THERE`). READ-ONLY
  with respect to member repositories.
- `mkdocs.yml` — site configuration (material theme, matching the gwz-cli
  site's conventions).
- `requirements.txt` — the docs toolchain, installed ONLY into the local
  `.venv/` (git-ignored).

## Toolchain bootstrap (one-time)

The docs toolchain is confined to a git-ignored virtualenv here. Do **not**
install mkdocs globally or into the user site — nothing in this repo may add a
runtime dependency to a code member.

```bash
cd wyred-docs
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
```

## Build

Collect the member docs first, then build the static site:

```bash
cd wyred-docs
python3 tools/collect.py      # aggregate member docs/ -> site-src/members/
.venv/bin/mkdocs build        # render into site/ (git-ignored)
```

Live preview while writing:

```bash
python3 tools/collect.py
.venv/bin/mkdocs serve
```

## Doc-tests

Runnable command blocks in the site sources are oracle-checked by
`tests/run_doc_tests.py` — a fail-closed, pure-standard-library runner (no
third-party imports, no runtime dependency on any member; member code is
touched only through the subprocesses it spawns).

```bash
cd wyred-docs
python3 tests/run_doc_tests.py            # runnable blocks (site-src/ + tests/) + coverage
python3 tests/run_doc_tests.py --collect  # aggregate member docs/ first, then run
python3 tests/run_doc_tests.py --list     # classify runnable blocks without running
python3 tests/run_doc_tests.py --coverage-only   # just the 3.1 coverage checks
python3 tests/run_doc_tests.py --no-coverage     # runnable blocks only
```

Convention: a `console`-fenced block whose first non-blank line starts `$ ` is
executed (a `console` block that does not, and any `bash`/`shell` block, is a
display-only transcript). Inside a block, `# expect: <substring>` lines assert
that `<substring>` appears in the output. HTML-comment annotations on the
line(s) immediately above the fence tune the run:

- `<!-- not-runnable: <reason> -->` — exempt the block (the reason is
  mandatory; an unexplained exemption is an error).
- `<!-- cwd: <path> -->` — run in `<path>` (resolved against the workspace
  root, then this repo) instead of the scratch sandbox.
- `<!-- pythonpath: <p1>[:,<p2>...] -->` — the block's member context,
  prepended to `PYTHONPATH`.
- `<!-- expect-fail[: <reason>] -->` — assert the block *fails*.

Fail-closed: a block that looks runnable but cannot be executed as written (an
unresolvable `cwd`/`pythonpath`, an unexplained exemption, no available shell)
is an error, never a silent skip. `tests/selftest.doctest.md` is the committed
self-test — one passing, one asserted-to-fail, one exempted block — that the
runner re-proves on every run.

### Coverage checks (WyredPlanDocs 3.1)

The runnable blocks keep the docs' *commands* honest; three mechanical coverage
checks, run by the same `run_doc_tests.py`, keep their *shape* honest. A gap in
any of them is a red run:

- **cli-entry-points** — every `python3 -m <member>.*` invocation named in a
  collected member's README has a reference page in that member's `docs/`.
- **vocab-index** — every public code vocabulary (`KEXPORT`, `PLACEMENT`,
  `XCIR`, bench verdicts, audit findings) is linked from the concepts page's
  code-vocabulary index.
- **artifact-kinds** — every `<kind>.schema.json` in `wyred-contract/schemas/`
  has a row in the artifact-kind index.

The checks read the sources directly (member READMEs/docs, the schemas dir, the
concepts index), so a coverage verdict does not depend on whether `collect.py`
has run. `tests/coverage_selftest.py` (re-proven every run via
`tests/coverage.doctest.md`) fabricates a missing-item world for each check and
asserts it goes red — so the checks can never silently degrade into passing
everything.

## Publishing — Gianni-gated, never run by an agent

The build-and-deploy pipeline is prepared as `tools/publish.py` (plan step 3.2).
Publishing the site is a **Gianni-gated account action**: no agent, script, or CI
job publishes. The script has two subcommands:

```bash
cd wyred-docs
python3 tools/publish.py build                     # collect + mkdocs build -> site/ (local, ungated)
python3 tools/publish.py deploy --target gh-pages  # DRY RUN: prints the plan, publishes nothing
```

`build` is the ordinary local build (writes only the git-ignored `site/`).
`deploy` is the gated action; run **without** `--confirm` it is a safe dry run
that prints exactly what it would do. The publish target is parameterized
(`--target gh-pages` — implemented via `mkdocs gh-deploy` — or `--target
wyred.dev`, a stub Gianni wires to the real host).

**The gate is real, not prose.** `deploy --confirm` refuses unless a human clears
it at an interactive terminal: it requires both stdin and stdout to be TTYs (which
already defeats a pipe, a subprocess, CI, or an agent) **and** the human to type
the exact confirmation phrase. There is no `--yes` flag and no environment
override, and the gate is checked before any build/git/network step, so a refused
attempt has no side effects. Only Gianni, interactively, runs:

```bash
# Gianni runs this by hand, at a real terminal, and types the phrase when asked:
python3 tools/publish.py deploy --target gh-pages --confirm
```
