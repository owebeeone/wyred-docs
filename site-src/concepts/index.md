# Concepts & glossary

This page is the **map**: the mental model the rest of the site assumes, an
index of the code vocabularies the toolchain speaks, a table of the artifact
kinds it emits, and a glossary of the terms. It defines nothing normatively —
each idea links to the tutorial that teaches it, and each vocabulary or kind
links to the member reference (and through it to the contract) that **owns** it.
A definition here that disagrees with a contract file is a defect in this page.

If you have not yet, read [Getting started](../getting-started/index.md) first:
it runs every idea below on one ten-line board.

## The two-layer model

You author one thing — **layer 1**, the *intent* — and the engine derives
everything else.

- **Layer 1 — what you asked for.** Rails, grounds, buses, and the roles that
  live on them, each with its **demands** (what it needs) and **capabilities**
  (what it provides). No part numbers, no nets, no wired pins. This is the
  design's *vocabulary*, and it is the only surface you write. It serializes to
  the `l1` artifact.
- **Layer 2 — the bound netlist.** The resolved design: named nets and the
  concrete components bound to them. The engine produces it from layer 1; you
  never write it. It serializes to the `l2` artifact.
- **Allocation — the bridge.** The record of *which* pool unit and *which* part
  the engine chose to satisfy each demand. It is where a symbolic layer-1
  request ("a UART") becomes a layer-2 fact ("pool unit 0, part MCU-3UART").

The load-bearing consequence, worked in
[Authoring II](../tutorials/allocation-lifecycle.md#refinements-pin-and-bind-without-touching-layer-1):
**an allocation decision is not a design change.** You can pin a unit, bind a
part, re-solve, or fork a revision and the layer-1 `roles` and `rails` stay
byte-for-byte identical — which is why one intent can carry a draft, a shipped
rev, and a fork that all share one layer 1. A declared-clean board emits **six**
core files (`l1`, `l2`, `alloc`, `bom`, `pinmap`, `records`); you read them in
[Getting started](../getting-started/index.md#read-the-artifacts).

## Say only the delta

You state only what **differs** from a role's defaults; the engine generates the
rest. `use(Ldo)` takes the regulator's defaults (5 V in, 3.3 V out) and you
override only what changes (`volts=5.0`, `addr=0x48`). A lever like
`i2c_speed="fast"` is an attribute, not a wire — the engine turns it into the
right pull-ups downstream.

This is visible in the BOM: on the getting-started board you author **4**
components and the engine generates **6** more — decoupling caps, the LDO's
input/output caps, and the two I2C pull-ups derived from your one `fast` lever
([the BOM, read in full](../getting-started/index.md#read-the-artifacts)). You
said the delta; the engine paid out the consequences.

## Provenance — nothing appears without a reason

Everything the engine generates carries a **citation of why it exists**:

- each generated BOM line records a `derived` note (the pull-ups name the
  `i2c_speed=fast` lever that produced them);
- each allocation entry records `chosen_by` (`solver` or `author`) and a `state`
  (`sticky` for a solver pick that survives a re-solve, `pinned` for an author
  assertion) — see
  [Authoring II](../tutorials/allocation-lifecycle.md#pools-and-symbolic-allocation);
- `records` shows how each demand resolved (`sensor.i2c` → `bus:I2C0`);
- a forked revision records `forked_from` with the series it left and the reason.

Provenance is what makes the design *auditable*: for anything on disk, the engine
can name the cause. It is also the seam the checkers read — a generated part with
no derivation, or a locked decision that changed with no fork to justify it, is a
detectable defect.

## Asserted vs realized

This is the axis the whole trust story turns on. The **author asserts**; the
**toolchain and the physical world realize**; and every realized thing is graded
against its assertion by an *independent* process. One property, stated once in
the [workflow guide](../workflow/index.md#stage-by-stage) and true at every
stage, is why that grading is trustworthy:

> Each stage ends at **artifacts on disk**, and the next stage re-reads those
> files as an **independent process** — it never imports the tool that wrote
> them. Nothing downstream is trusted on the engine's word; it is re-derived and
> compared.

And the grade has a negative half: a **counter-probe** doctors a clean artifact
and confirms the check still *fires*
([the lobotomy verdict](../members/wyred-harness/gate.md#the-counter-probe-battery-and-the-lobotomy-verdict)),
so "the check found nothing" is a measured fact, not an assumption. Read the
table left to right — assertion, then the realization graded against it:

| the author **asserts**… | …the toolchain **realizes** it, and an independent check grades the realization | if the realization disagrees |
|---|---|---|
| the intent (layer 1) | `emit` resolves it to a full layer-2 artifact set on disk | *(no verdict yet — emit only writes)* |
| layer 1 **and** layer 2 are one design | the [cross-path differential](../members/wyred/crosscheck.md) proves `l2`/`bom`/`pinmap`/`records`/`l1` describe one model, re-read from disk by the [gate](../members/wyred-harness/gate.md#what-each-stage-checks) | `XPATH_*` |
| a `.cir` deck denotes the same circuit as `l2` | the SPICE structural differential re-derives it | `XCIR_*` |
| `expected_l1` codes (a clean intent, or a declared failure) | the layer-1 oracle's codes must equal the intent's own declaration | *(gate stage 2 mismatch)* |
| an ECO moves only what the edit forced (`incumbents`) | the audit re-derives the `pinmapdiff` from disk | `PINMAPDIFF_DISAGREE` / `MINIMAL_DISTURBANCE_NOT_OK` |
| a frozen lock group / a forked series | the retained `baseline` / `connlock` / `lifecycle` are re-derived off-tree | `LOCK_VIOLATION` / `SERIES_UNJUSTIFIED` / `CONNECTOR_LOCK_VIOLATION` |
| a declared power rail's voltage | ngspice computes the DC operating point | `SPICE_RAIL_OFF` |
| placement constraints (near/edge/keepout/thermal/separation) | the placement-agreement probe grades them against the real board geometry | `PLACEMENT_*` |
| the emitted netlist describes a buildable board | KiCad realizes it and the round-trip differences it back | `KEXPORT_ROUNDTRIP_DISAGREE` |
| a testplan's expected ranges | the comparator scores real bench measurements against them | `RAIL_OUT_OF_RANGE` and the [bench verdicts](../members/wyred-bench/verdict-codes.md) |

The right-hand column *is* the code-vocabulary index below, arranged by
assertion; the middle column is the [workflow guide](../workflow/index.md), told
stage by stage.

## The code-vocabulary index

The codes the toolchain speaks. Each family is **owned by** a member reference
page (never defined here); every code is greppable in that member's code and
provoked by a runnable fixture on its reference page. The order follows the
pipeline — engine differentials first, then the physical-realization oracles.

| vocabulary | example codes | a code fires when | reference (owner) |
|---|---|---|---|
| cross-path differential (data path) | `XPATH_BOM_FIELDS`, `XPATH_*` | the `l2` / `bom` / `pinmap` / `records` / `l1` paths stop describing one model | [`crosscheck`](../members/wyred/crosscheck.md) (proven by the gate's [XPATH battery](../members/wyred-harness/gate.md#the-counter-probe-battery-and-the-lobotomy-verdict)) |
| SPICE structural differential | `XCIR_*` | a `.cir` deck stops denoting the same circuit as its `l2` | [`crosscheck`](../members/wyred/crosscheck.md) (proven by the gate's XCIR battery) |
| SPICE physics oracle | `SPICE_RAIL_OFF`, `SPICE_RAIL_UNRESOLVED` | a declared rail leaves tolerance of the simulated operating point | [gate — SPICE](../members/wyred-harness/gate.md#loud-skip-vs-failure-spice) |
| audit findings | `SCHEMA_INVALID`, `REBUILD_*`, `*_DISAGREE`, `LOCK_VIOLATION`, `SERIES_UNJUSTIFIED`, `CONNECTOR_LOCK_VIOLATION`, `CROSSCHECK_FAILED` | a from-disk consumer's independent re-derivation disagrees with what the engine wrote | [audit finding codes](../members/wyred-audit/finding-codes.md) |
| KiCad export / round-trip / fab | `KEXPORT_ROUNDTRIP_DISAGREE`, `KEXPORT_UNKNOWN_ROLE`, `KEXPORT_FOOTPRINT_STUBBED`, `KEXPORT_TOOLCHAIN_UNAVAILABLE` | an export defect (tier A, gate-red) or a confessed stub / absent toolchain (tier B) | [KEXPORT codes](../members/wyred-kicad/kexport-codes.md) |
| placement agreement | `PLACEMENT_EDGE_VIOLATION`, `PLACEMENT_GEOMETRY_MISSING`, `PLACEMENT_*` | a declared placement constraint is violated on the realized board's geometry | *(dedicated catalog pending — see note)* → [workflow: placement](../workflow/index.md#placement-verification-the-board-honors-declared-geometry) |
| bench verdicts | `RAIL_OUT_OF_RANGE`, `CURRENT_EXCEEDED`, `I2C_SCAN_*`, `CHECK_UNMEASURED`, `STALE_STAMP` | a measured board disagrees with its derived testplan (`STALE_STAMP` **refuses** a mismatched-stamp record outright) | [bench verdict codes](../members/wyred-bench/verdict-codes.md) |

Two notes keep this index honest:

- **Layer-1 oracle codes** (e.g. `ADDR_COLLISION`, `VOLTAGE_MISMATCH`) are not a
  downstream vocabulary — they are declared *per intent* in `expected_l1` and
  checked by the [gate's layer-1 stage](../members/wyred-harness/gate.md#what-each-stage-checks);
  [`emit --exemplify`](../members/wyred/emit.md#exemplify) shows one on a real
  intent.
- **`PLACEMENT_*`** is the one family without its own reference page yet. The
  codes are real and fire in the placement-agreement probe (they are visible in
  the [workflow guide](../workflow/index.md#placement-verification-the-board-honors-declared-geometry)),
  but a dedicated catalog is a per-member reference page still to be written
  (WyredPlanDocs step 1.3), and its absence is a coverage gap step 3.1 is meant
  to flag rather than something this page can paper over.

## The artifact-kind table

`emit` writes a family of JSON artifacts per board. Here they are arranged by
their **place in the two-layer model** — the conceptual cut. This is *not* the
canonical enumeration: the [artifact-kind index](../members/wyred-contract/artifact-kinds.md)
is, mapping every kind to its schema, its `EMIT_CONTRACT.md` Part, and an example
golden; [how to read the schemas](../members/wyred-contract/reading-the-schemas.md)
shows the reading path; and the [emitted-artifacts reference](../members/wyred/artifacts.md)
owns the *emitted-when* column. Each kind is normatively defined by its schema
under `wyred-contract/schemas/` — this table names that schema, it never restates
its fields.

| kind | role in the two-layer model | emitted when | schema |
|---|---|---|---|
| `l1` | **layer 1** — the authored intent as the oracle reads it (with the allocation record embedded) | **always**, for every intent and refinement | `l1.schema.json` |
| `l2` | **layer 2** — the resolved netlist | the layer 1 is **declared clean** | `l2.schema.json` |
| `alloc` | the **bridge** — the standalone allocation wrapper (which unit, which part, chosen by whom) | declared clean | `alloc.schema.json` |
| `bom` | *say-only-the-delta* made visible — authored vs generated components, each with its `derived` reason | declared clean | `bom.schema.json` |
| `pinmap` | the layer-2 wiring — every terminal and the net it lands on | declared clean | `pinmap.schema.json` |
| `records` | the resolution trail — how each demand resolved to a rail/bus | declared clean | `records.schema.json` |
| `baseline` | **lock evidence** — the off-tree snapshot a reviewer re-derives a freeze against | a `freeze` locks a group | `baseline.schema.json` |
| `connlock` | **connector-lock evidence** — the locked connector-pinout rows | a freeze covers `connector_pinout` | `connlock.schema.json` |
| `pinmapdiff` | the **ECO** record — what moved, and whether anything sticky was disturbed | the refinement declares `incumbents` | `pinmapdiff.schema.json` |
| `lifecycle` | the **fork** verdict — is this a legal series fork, and do the tamper probes fire | the refinement declares a `fork` | `lifecycle.schema.json` |
| `cir` | the **SPICE** confession sidecar for the raw `.cir` deck (the deck itself carries no schema, by design) | the intent is SPICE-modelled | `cir.schema.json` |

Those eleven are exactly the schemas on disk — the table is grounded against the
live contract, the same enumeration the
[artifact-kind index](../members/wyred-contract/artifact-kinds.md) runs:

<!-- cwd: wyred-contract -->
```console
$ ls schemas/*.schema.json | sed 's#.*/##; s#\.schema\.json##'
alloc
baseline
bom
cir
connlock
l1
l2
lifecycle
pinmap
pinmapdiff
records
# expect: pinmapdiff
```

!!! info "Embedded record ≠ standalone `alloc` wrapper"
    The allocation **record** embedded inside the `l1` doc is not the standalone
    `alloc` **wrapper** artifact — the wrapper is a wider object *around* that
    record. The distinction is the
    [artifact-kind index](../members/wyred-contract/artifact-kinds.md#core-three-vs-standalone).

Two further data paths — `placement` and `testplan` — are also only-when-declared
but are **not yet in the JSON schema set** (their producers are the
contract-of-record for now); see the
[emitted-artifacts reference](../members/wyred/artifacts.md#conditional-artifacts).
Because every conditional kind is emitted **iff** its feature was declared, its
on-disk **absence is load-bearing** — the recorded fact that the intent declared
no such thing, and what the from-disk checkers key on
([why absence matters](../members/wyred/artifacts.md#why-absence-is-load-bearing)).

## Glossary

Each term links to where it is *taught* (a tutorial or the workflow guide) or
*owned* (a member reference). One-line definitions only — the linked page is the
real one.

| term | in one line |
|---|---|
| **allocation** | The engine's record of *which* pool unit and *which* part it chose for each demand — the layer-1 → layer-2 bridge. [Authoring II](../tutorials/allocation-lifecycle.md#pools-and-symbolic-allocation). |
| **asserted vs realized** | The trust axis: the author asserts, the toolchain/physics realizes, an independent process grades the realization against the assertion. [Above](#asserted-vs-realized). |
| **baseline** | The off-tree snapshot retained when a lock freezes, so a reviewer can re-derive the lock. Kind `baseline`. [Authoring II](../tutorials/allocation-lifecycle.md#locks-freeze-and-baselines). |
| **bind** | An author's layer-2-only choice of a concrete part for a role, without touching layer 1. [Authoring II](../tutorials/allocation-lifecycle.md#refinements-pin-and-bind-without-touching-layer-1). |
| **bond / bus / rail / ground** | The layer-1 connectivity primitives you declare (a bus like `I2C0` becomes `I2C0_SCL`/`I2C0_SDA` nets at layer 2). [Authoring I](../tutorials/declarative-surface.md). |
| **BOM** | The bill of materials artifact — authored plus engine-generated components, each generated one carrying its `derived` reason. Kind `bom`. |
| **companion** | A part the engine attaches to a role by declaration (e.g. an I2C pull-up pair), recorded with its provenance. [Authoring I](../tutorials/declarative-surface.md). |
| **comparator** | `wyred_bench.compare` — *the* bench oracle; scores a measurement record against the testplan. [compare](../members/wyred-bench/compare.md). |
| **connlock** | The connector-lock evidence retained when a freeze covers `connector_pinout`. Kind `connlock`. [finding codes](../members/wyred-audit/finding-codes.md). |
| **corpus** | A directory of intent/refinement documents `emit` discovers; the reference corpus lives in `wyred-examples/corpus/`. [emit](../members/wyred/emit.md). |
| **counter-probe battery / lobotomy verdict** | The gate's proof that each differential can still *catch* a doctored artifact; a battery that cannot fully fire turns the run red. [gate](../members/wyred-harness/gate.md#the-counter-probe-battery-and-the-lobotomy-verdict). |
| **cross-path differential** | The from-disk check that `l2`/`bom`/`pinmap`/`records`/`l1` describe one model (`XPATH_*`). [crosscheck](../members/wyred/crosscheck.md). |
| **delta (say only the delta)** | You state only what differs from defaults; the engine generates the rest. [Above](#say-only-the-delta). |
| **demand / capability** | What a role *needs* vs what it *provides* — the layer-1 verbs the resolver satisfies. [Authoring I](../tutorials/declarative-surface.md). |
| **ECO** | An engineering change order: an allocation edit on an *unlocked* design, emitting a `pinmapdiff`. [Authoring II](../tutorials/allocation-lifecycle.md#evolving-a-design-eco-vs-fork). |
| **emit** | The engine CLI that resolves intent to artifacts on disk; renders no verdict. [emit](../members/wyred/emit.md). |
| **fork** | The legal way to change a *locked* decision: bump the series, record the origin, emit a `lifecycle`. [Authoring II](../tutorials/allocation-lifecycle.md#evolving-a-design-eco-vs-fork). |
| **freeze / lock group** | A declared decision class; freezing it at a sync point locks it, snapshots the covered decisions, and stamps the artifacts. [Authoring II](../tutorials/allocation-lifecycle.md#locks-freeze-and-baselines). |
| **gate** | The verdict half of the pipeline; re-reads the tree and runs six stages plus the counter-probe battery. [gate](../members/wyred-harness/gate.md). |
| **incumbents** | The previous allocation, seeded into an ECO re-solve so only what the edit forced moves (minimal disturbance). [Authoring II](../tutorials/allocation-lifecycle.md#evolving-a-design-eco-vs-fork). |
| **intent** | A module marked as a board; the layer-1 design you author and the only thing you write. [Getting started](../getting-started/index.md#author-your-first-board). |
| **`late()`** | Deferred binding of a parameter's value (e.g. a pool sized `late("uart_count")`). [Authoring I](../tutorials/declarative-surface.md). |
| **layer 1 / layer 2** | What you asked for vs the bound netlist the engine resolves it to. [Above](#the-two-layer-model). |
| **loud skip** | A stage announcing exactly what it did *not* verify (tools/ground-truth absent) rather than reporting an unmeasured pass. [workflow](../workflow/index.md#loud-skip-never-silent-green). |
| **minimal disturbance** | The rule that an ECO re-solve moves only what the edit forced; violated → `MINIMAL_DISTURBANCE_NOT_OK`. [Authoring II](../tutorials/allocation-lifecycle.md#evolving-a-design-eco-vs-fork). |
| **module** | The unit of declarative composition; an intent is a module, roles are modules `use()`d into it. [Authoring I](../tutorials/declarative-surface.md). |
| **only-when-declared** | A conditional artifact is emitted **iff** its feature was declared, so its absence is a recorded fact. [emitted artifacts](../members/wyred/artifacts.md). |
| **pin** | An author's assertion of an exact pool unit for a demand (state `pinned`, `chosen_by: author`). [Authoring II](../tutorials/allocation-lifecycle.md#refinements-pin-and-bind-without-touching-layer-1). |
| **pinmapdiff** | The ECO diff-and-verdict artifact: allocation/terminal moves plus the disturbance check. [Authoring II](../tutorials/allocation-lifecycle.md#the-pinmapdiff-story-two-diffs-independently-re-derived). |
| **placement** | Declared board geometry (near/edge/keepout/thermal/separation), graded against the realized board. [workflow](../workflow/index.md#placement-verification-the-board-honors-declared-geometry). |
| **pool** | A set of declared-equivalent units (e.g. three UARTs) the solver allocates from symbolically. [Authoring II](../tutorials/allocation-lifecycle.md#pools-and-symbolic-allocation). |
| **provenance** | The cited cause behind everything the engine emits (`derived`, `chosen_by`, `forked_from`). [Above](#provenance-nothing-appears-without-a-reason). |
| **refinement** | A second-layer document that pins/binds/freezes a base intent, emitting a new artifact name with the *same* layer 1. [Authoring II](../tutorials/allocation-lifecycle.md#refinements-pin-and-bind-without-touching-layer-1). |
| **series** | The lifecycle generation stamp (`A`, `B`, …); a fork bumps it and refires the locks. [Authoring II](../tutorials/allocation-lifecycle.md#evolving-a-design-eco-vs-fork). |
| **sticky** | A solver-chosen allocation that a later re-solve preserves if it still can — the ground on which minimal disturbance rests. [Authoring II](../tutorials/allocation-lifecycle.md#pools-and-symbolic-allocation). |
| **testplan** | The bench test *derived* from the same intent, with resolved probe points; read by the bench card and comparator. [workflow](../workflow/index.md#testplan-and-the-bench-card-the-test-derives-from-the-same-intent). |
| **verdict** | A stage's graded outcome (PASS / the named codes above), always computed from artifacts on disk. [workflow](../workflow/index.md#what-each-stage-proves). |

## Where to next

- **[Getting started](../getting-started/index.md)** — every idea above, run on
  one board, end to end.
- **[Authoring I](../tutorials/declarative-surface.md)** and
  **[Authoring II](../tutorials/allocation-lifecycle.md)** — the declarative
  surface, and allocation, locks, forks, and ECOs over time.
- **[The workflow guide](../workflow/index.md)** — the pipeline stage by stage,
  and what each stage proves (the middle column of the asserted-vs-realized
  table).
- **[Reference](../reference/index.md)** — the per-member CLI and vocabulary
  pages every link above lands in, aggregated from each member's own `docs/`.
