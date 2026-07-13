# wyred documentation

**wyred** is a declarative electronics design system: you describe intent, and
the engine emits the board, its verification artifacts, and the trail that
proves them. *You don't wire the board; the board is wyred.*

This site is the product documentation. It is **not** normative — the emit
contract (`wyred-contract/EMIT_CONTRACT.md`), the JSON Schemas
(`wyred-contract/schemas/`), and the per-member convention docs (for example
`wyred-kicad/EXPORT.md`) are the sources of truth. Pages here explain and link.

> **Status: skeleton.** The information architecture is in place (plan step
> 1.1); prose lands in the later steps of `dev-docs/WyredPlanDocs.md`.

## Where to go

- **[Getting started](getting-started/index.md)** — materialize the workspace
  and take one intent from author to a gate-green board.
- **Tutorials** — the declarative surface
  ([Authoring I](tutorials/declarative-surface.md)) and allocation & lifecycle
  ([Authoring II](tutorials/allocation-lifecycle.md)).
- **[Workflow guide](workflow/index.md)** — intent → emit → gate → audit →
  KiCad → bench, and what each stage proves.
- **[Concepts & glossary](concepts/index.md)** — the two-layer model,
  provenance, and the artifact-kind index.
- **[Reference](reference/index.md)** — per-member CLI and vocabulary docs,
  aggregated from each member's own `docs/`.

## The workspace

wyred ships as a GWZ multi-repo workspace. To materialize it, see the root
`README.md` and `AGENTS_GWZ.md`; gwz itself is documented at
<https://owebeeone.github.io/gwz-cli/>.
