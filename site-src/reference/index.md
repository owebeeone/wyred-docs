# Reference

Per-member reference material — CLI flags, code vocabularies, package APIs —
lives in **each member's own `docs/`** (the placement rule: a doc lives where
its change-cause lives). At build time `tools/collect.py` aggregates those
`docs/` trees READ-ONLY into this site under `members/<member>/`, stamping each
collected page with a provenance header so you edit the source, not the copy.

Each member below has a collected reference hub; follow it for that member's
flags, codes, and worked examples. Every runnable example on these pages is
oracle-checked by the doc-test runner.

| member | reference hub covers |
|---|---|
| [`wyred`](../members/wyred/index.md) | the engine CLIs — [`emit`](../members/wyred/emit.md), [`crosscheck`](../members/wyred/crosscheck.md), [`rebuild`](../members/wyred/rebuild.md), and the [emitted artifacts](../members/wyred/artifacts.md) rule |
| [`wyred-harness`](../members/wyred-harness/index.md) | the [`gate`](../members/wyred-harness/gate.md) and its counter-probe battery, and the [selftests](../members/wyred-harness/selftests.md) |
| [`wyred-audit`](../members/wyred-audit/index.md) | the [audit CLI](../members/wyred-audit/cli.md), the [finding codes](../members/wyred-audit/finding-codes.md), and the consumer forms |
| [`wyred-kicad`](../members/wyred-kicad/index.md) | [export](../members/wyred-kicad/export.md) / [round-trip](../members/wyred-kicad/roundtrip.md) / [fab](../members/wyred-kicad/fab.md) / [3D](../members/wyred-kicad/threed.md) and the [KEXPORT codes](../members/wyred-kicad/kexport-codes.md) (plus a pointer to `EXPORT.md`) |
| [`wyred-bench`](../members/wyred-bench/index.md) | the [card](../members/wyred-bench/card.md), [compare](../members/wyred-bench/compare.md), [verdict codes](../members/wyred-bench/verdict-codes.md), and [measurement-record](../members/wyred-bench/measurement-records.md) how-to |
| [`wyred-contract`](../members/wyred-contract/index.md) | [how to read the schemas](../members/wyred-contract/reading-the-schemas.md), the [artifact-kind index](../members/wyred-contract/artifact-kinds.md), and [`validate.py`](../members/wyred-contract/validate.md) |

## See also

- **[Concepts & glossary](../concepts/index.md)** — the mental model these pages
  sit under, with the **code-vocabulary index** (every code family above,
  arranged by where it fires) and the **artifact-kind table** (every kind,
  arranged by its place in the two-layer model).

The contract itself — `wyred-contract/EMIT_CONTRACT.md`, the schemas under
`wyred-contract/schemas/`, and `wyred-kicad/EXPORT.md` — stays where it is and
remains the source of truth. These pages link to it; they never restate it.
