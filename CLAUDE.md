# wyred-docs — boundary rules

**Product documentation only. Depends on wyred-contract for links/schemas;
aggregates member `docs/` READ-ONLY at build time; never normative; never
imports or runs member code except via the doc-test runner's subprocesses.**

Operational rules (from `wyred-wz/dev-docs/WyredPlanDocs.md`):

- **Docs are NEVER normative.** `wyred-contract/EMIT_CONTRACT.md`, the JSON
  Schemas under `wyred-contract/schemas/`, and the per-repo convention docs
  (e.g. `wyred-kicad/EXPORT.md`) are the sources of truth. Pages here explain
  and LINK; they never re-specify a contract. A page that contradicts a
  contract file is a defect in the page.
- **The placement rule.** Member-surface reference (CLI flags, code
  vocabularies, package APIs) lives in that member's own `docs/`; product
  material (tutorials, workflow, concepts) lives here. Nothing is duplicated
  across repos — `tools/collect.py` aggregates each member's `docs/` into
  `site-src/members/<member>/` at build time, READ-ONLY, with a provenance
  header telling readers to edit the source.
- **Toolchain isolation.** mkdocs (+ the material theme) lives ONLY in the
  git-ignored `.venv/` here (bootstrap in `README.md`). No global or user pip
  installs; no runtime dependency is added to any code member. The doc-test
  runner is pure standard library.
- **Every runnable command block is oracle-checked.** A fenced `console` block
  whose first line starts `$ ` is executed by the doc-test runner; exempt one
  with `<!-- not-runnable: reason -->` on the line immediately above the fence.
  A failing example is a red run.
- **No commits** (working-tree, house review flow). **Publishing** the site
  (Pages / wyred.dev) is a Gianni-gated account action — prepared here, never
  executed by an agent.
