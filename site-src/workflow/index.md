# The workflow guide

You author **intent**; the toolchain turns it into a board and the evidence
that proves the board *is* what you asked for. This guide walks the whole path —
from a Python intent to a bench verdict on a soldered board — and, at each
stage, says the one thing that matters to you as a user: **what that stage
proves, so you can trust its output.**

One property holds end to end and is worth reading first, because every stage
below is an instance of it:

> Each stage ends at **artifacts on disk**, and the next stage re-reads those
> files as an **independent process** — it never imports the tool that wrote
> them. Nothing downstream is trusted on the engine's word; it is re-derived
> and compared. Composition is at the process level, so a bug in one stage
> cannot quietly launder itself into the next.

The single command that runs the automated half of this pipeline over the
reference designs is **`wyred-examples/run_gate.py`**. It composes emit, gate,
audit, the probes, placement, and the KiCad round-trip as subprocesses, failing
on the first stage that fails and **loud-skipping** any stage whose tools or
ground-truth are absent (see [Loud skip, never silent green](#loud-skip-never-silent-green)).
This page is narrated directly from what `run_gate.py` prints — the stage lines
you see quoted below are its real output.

## The shape of the pipeline

```text
  AUTHOR            TOOLCHAIN — run_gate.py composes these            BENCH
 ┌────────┐  emit   ┌──────┐  ┌───────┐  ┌──────────────┐         ┌──────────┐
 │ intent │────────►│ emit │─►│ gate  │─►│    audit     │─ ··· ─► │ comparator│
 └────────┘ (wyred) └──────┘  └───────┘  └──────────────┘         └──────────┘
      ▲               │  every arrow is "artifacts on disk"           ▲
      │ Authoring     ▼                                               │
      │ I & II   l1 · l2 · alloc · bom · pinmap · records (+ conditionals)
      │               │
      │      ┌────────┼─────────────────────────────────────────────┐
      │      ▼        ▼                    ▼               ▼         │
      │   export → round-trip     placement          testplan       │
      │   (KiCad netlist,         verification        → bench card   │
      │    KiCad rebuilds it,     (near/edge/         → measurements │
      │    exact-partition        keepout/thermal/    → comparator   │
      │    differential)          separation)         (THE oracle)   │
      │      │                                                       │
      │      ▼                                                       │
      └── layout → DRC → gerbers/drill/pos   (you + KiCad; wyred_kicad.fab)
```

Two kinds of stage live on that path:

- **Toolchain-automated** stages run in `run_gate.py` on every change: emit,
  gate, audit, the board-agreement and SPICE probes, placement-agreement, and
  the KiCad round-trip. These are the ones this guide quotes.
- **Human-and-EDA-delegated** stages happen where a person and KiCad do their
  work: **layout**, **DRC**, and **fab outputs** (gerbers/drill/pos), and the
  **bench measurements** themselves. wyred never lays out a board, runs DRC, or
  invents a reading — those stay delegated forever. Its job is to *prove the
  board KiCad built and the readings you took still mean what the intent said.*

## What each stage proves

| stage | what it proves (why you can trust the output) | owner | `run_gate.py` stage |
|---|---|---|---|
| **intent** | the design, said once, at author altitude — the only thing you write | you | *input* |
| **emit** | intent resolves to a full set of artifacts on disk, deterministically; no verdict is claimed | [`wyred`](../members/wyred/emit.md) | `[1/4 emit (wyred)]` |
| **gate** | the emitted tree, re-read from disk, describes **one** consistent design — and the differential that checks it can still catch a doctored artifact | [`wyred-harness`](../members/wyred-harness/gate.md) | `[2/4 gate (wyred-harness)]` |
| **audit** | a consumer who never runs the engine can re-derive every trust-bearing verdict from the files alone | [`wyred-audit`](../members/wyred-audit/index.md) | `[3/4 audit (wyred-audit)]` |
| **testplan → card** | the test plan is *derived* from the same intent, and the bench tool reads it without drift | [`wyred-bench`](../members/wyred-bench/card.md) | `[3b testplan + bench seam]` |
| **export → round-trip** | the emitted netlist survives a round-trip through KiCad's **own** engine with exact-partition agreement | [`wyred-kicad`](../members/wyred-kicad/roundtrip.md) | `[5 kicad round-trip]` |
| **board agreement** | the emitted netlist agrees with a **real, human-laid-out** shipped board | [`wyred-kicad`](../members/wyred-kicad/index.md) | `[4/4 board agreement]` |
| **placement** | the laid-out board honors the declared near/edge/keepout/thermal/separation geometry | [`wyred-harness`](../members/wyred-kicad/index.md) | `[placement-agreement]` |
| **SPICE** | each declared power rail matches the simulated DC operating point | [`wyred-harness`](../members/wyred-harness/gate.md#loud-skip-vs-failure-spice) | `[spice op-oracle probe]` |
| **measurements → comparator** | the soldered board's readings meet the testplan — mechanically, gate-red on any disagreement | [`wyred-bench`](../members/wyred-bench/compare.md) | `[3b bench seam]` |

The rows are the trust story; the sections below ground each one in the tool's
real output. None of these pages is normative — each links to the member
reference (and through it to `wyred-contract`), and never restates a contract.

## Run it — one command over the reference designs

`run_gate.py` runs the whole automated pipeline and prints a per-stage banner,
a timing table, and a final verdict. On a fully-equipped machine every stage
runs; here it writes its artifacts to a throwaway directory:

<!-- cwd: wyred-examples -->
```console
$ python3 run_gate.py --out "$WYRED_DOCS_SANDBOX/out"
------------------------------------------------------------------------
  1/4 emit (wyred)                             0.25s
  2/4 gate (wyred-harness)                     2.28s
  3/4 audit (wyred-audit)                      0.56s
  3b testplan + bench seam (run_testplan_probes.py)   0.42s
  4/4 board agreement (watchy_agreement.py)    0.51s
  4/4 board agreement (mppt_agreement.py)      0.15s
  4/4 board agreement (watchy_placement_agreement.py)   0.43s
  spice op-oracle probe (run_spice_probe.py)   0.16s
  5 kicad round-trip (kicad_roundtrip.py)     15.48s
  total                                       20.55s
RUN_GATE: PASS (testplan + bench-seam probes RAN and passed; board-agreement probes RAN and passed; spice op-oracle power-tree probe RAN and passed; placement-agreement stage vacuous (no placement artifacts); kicad round-trip oracle RAN)
# expect: 2/4 gate (wyred-harness)
# expect: 3/4 audit (wyred-audit)
# expect: RUN_GATE: PASS
```

The final line is the whole pipeline's honest self-report: which stages **RAN**,
which were **vacuous**, and — on a barer machine — which loud-**SKIPPED**. Exit
is `0` only if every stage that ran passed. What follows reads that run stage by
stage.

## Stage by stage

### Intent — the one thing you write

Everything downstream is derived from a **module marked as an intent**: rails, a
ground, buses, and the roles that live on them — no part numbers, no wired pins.
That surface is the subject of the two authoring tutorials
([Authoring I](../tutorials/declarative-surface.md) for the declarative
vocabulary, [Authoring II](../tutorials/allocation-lifecycle.md) for allocation
and lifecycle). The reference corpus in `wyred-examples/corpus/` is twenty such
documents, from a ten-line sensor node to the Watchy smartwatch and the Libre
Solar MPPT charger; the pipeline below is those twenty going through the gate.

### emit — artifacts on disk, no verdict

`emit` discovers the corpus, elaborates each intent, resolves every
declared-clean layer 1 into a bound layer-2 netlist, and **writes the
artifacts**. It renders *no* design verdict — it ends at files on disk, which is
exactly what makes every later stage an independent check:

```text
[1/4 emit (wyred)] ... -m wyred.emit --corpus-dir .../corpus --out .../out
elaborated 20 document(s); artifacts land in .../out
PASS law-2 sweep: all 67 registered modules instantiate with zero args
...
RESULT: PASS (20 artifact(s), 0 failure(s))
[1/4 emit (wyred)] exit=0  (0.25s)
```

**What it proves:** intent turned into a complete artifact set without an
engine-level defect — the `law-2 sweep` confirms every registered module
instantiates with zero args, and `RESULT: PASS` means the resolver never refused
a layer 1 the author declared clean and produced byte-stable output. That is an
*honesty* check on the engine, **not** a claim that the design is sound; the
verdict is the gate's job. The flags and the six emitted kinds are the
[`emit` reference](../members/wyred/emit.md) and the
[emitted-artifacts](../members/wyred/artifacts.md) page; the intents that fail
at layer 1 *by design* (`intent_03_addr_collision`, `intent_07_voltage_mismatch`)
declare their own codes and are checked against them next.

### gate — one consistent design, re-read from disk

The **gate** re-reads the tree and renders the verdict. It never imports the
engine: it reaches `wyred` only by running `python3 -m wyred.emit` and
`python3 -m wyred.crosscheck` as subprocesses. Its per-artifact line reports the
layer-1 oracle's codes against the intent's **own** declaration, and the
layer-2 result:

```text
== gate: determinism (corpus emitted twice via subprocess, byte-compared) ==
PASS determinism: two emits byte-identical (122 files)
...
PASS intent_01_sensor_node        codes=[] (expected [])  L2=PASS
PASS intent_03_addr_collision     codes=['ADDR_COLLISION'] (expected ['ADDR_COLLISION'])  L2=(none: fails at L1 by design)
PASS intent_05b_nonequivalent     codes=[] (expected [])  L2=ESCALATE
...
PASS cross-path + spice counter-probe battery: 30/30 probes fired (17 codes negatively probed: ...)
RESULT: PASS (20 artifact(s), 0 failure(s))
```

**What it proves:** the netlist, BOM, pin-map, records, and the emitted layer 1
all describe **one** model (the cross-path differential), the design is
byte-for-byte reproducible (`determinism: two emits byte-identical`), and each
oracle code matches what the intent said to expect — a clean board reads
`codes=[] ... L2=PASS`, a deliberately-broken one reads its declared code and
`fails at L1 by design`. The `counter-probe battery: 30/30 probes fired` line is
the part that makes the rest trustworthy: the gate doctors a copy of a clean
artifact for every differential code and confirms the differential still
**fires** — so "the differential found nothing" is a measured fact, not an
assumption. A battery that could not fully fire turns the run red (the *lobotomy
verdict*). The six stages, the battery, and the exit codes are the
[gate reference](../members/wyred-harness/gate.md); the counter-probe machinery
is [its own section](../members/wyred-harness/gate.md#the-counter-probe-battery-and-the-lobotomy-verdict).

### audit — consumer trust, without the engine

The **audit** answers a different question than the gate: *can someone who
holds only the artifacts — a firmware team, a fab house, a reviewer — trust
them without re-running the engine?* Its one invariant is that **it never
imports `wyred`.** It runs five stages and prints a `[n/5]` banner for each:

```text
[1/5] schema validation (wyred-contract draft-2020-12 schemas)
PASS schema: 120/120 artifact(s) valid against the contract schemas ...
[2/5] rebuild honesty (re-emit the corpus, byte-compare)
PASS rebuild: every *.json artifact is byte-identical to a fresh subprocess emit ...
[3/5] external-baseline verification (harness re-derivation + tamper gates)
PASS baselines: 4 retained baseline(s) byte-identical to the harness re-derivation; lock gates clean
...
[4/5] from-primaries rebuild (python3 -m wyred.rebuild --all)
[5/5] engine crosscheck (python3 -m wyred.crosscheck --all)
AUDIT: PASS (0 finding(s))
```

**What it proves:** every recognized artifact matches its contract schema
(`120/120 ... valid`); every locked decision, fork, connector-lock and ECO
record agrees with an **independent** re-derivation from disk (stage `[3/5]`,
the heart of a tree-only audit); and the secondary paths rebuild byte-for-byte
from the primaries. A consumer who keeps only the tree still verifies the whole
lifecycle heart; the stages that need an engine checkout are *added*, never
required, and a consumer who lacks one is told exactly what was skipped. The
forms matrix and the finding codes are the
[audit reference](../members/wyred-audit/index.md); the tree-only-vs-full story
is worked in [Authoring II](../tutorials/allocation-lifecycle.md#the-pinmapdiff-story-two-diffs-independently-re-derived).

### testplan and the bench card — the test derives from the same intent

A board that declares a bench (the corpus's `watchy_v1_bench`) emits **one**
`*.testplan.json`, and only that board does — the *only-when-declared* rule.
`run_gate.py`'s testplan-and-bench-seam stage re-emits the corpus and drives the
downstream bench tool over the **freshly emitted** testplan, closing the seam
between the engine's output shape and the bench reader:

```text
[golden guard] exactly one *.testplan.json emitted (only-when-declared invariant holds): watchy_v1_bench.testplan.json
[worked example] rail +3V3 -> nominal 3.3, [3.135, 3.465], TP4+TP5; I2C0 -> addrs [24], TP6/TP7 (section 5 reproduced)
[bench seam] wyred_bench.card + .compare read the emitted watchy_v1_bench.testplan.json (FLAT signal expect); all-pass fixture -> exit 0, one-failing fixture -> exit 1 naming RAIL_OUT_OF_RANGE
[negatives] 6/6 fail-closed codes fired: TESTPLAN_STAMP_MISMATCH, TESTPLAN_UNPROBEABLE, ...
RUN_TESTPLAN_PROBES: PASS
```

**What it proves:** the test plan is not a separate document you maintain by
hand — it is **derived** from the same resolved design, with each check's
expected value, range, and *resolved probe points* embedded (`rail +3V3 ->
nominal 3.3, [3.135, 3.465], TP4+TP5`). The `[bench seam]` line proves the
`card` and `compare` tools read that emitted testplan without a shape mismatch,
and the `[negatives]` line proves the fail-closed codes — including
`TESTPLAN_UNPROBEABLE`, the coverage gap that matters for fleets below — really
fire. From the testplan alone, `wyred_bench.card` renders the ordered, resolved
[check card](../members/wyred-bench/card.md) a technician works from; no engine
or pin-map is needed at the probe station.

### export and round-trip — the netlist survives a real EDA tool

Turning an L2 artifact into a KiCad board is where a subtle mistranslation could
hide. Two independent oracles rule it out. First, the **round-trip**:
`wyred-kicad` exports each L2 to a KiCad netlist, has **KiCad's own engine**
realize it back into a board, re-extracts that board, and differences the
re-extraction against the source L2 with an *exact-partition* bar:

```text
wyred_kicad.export: exported 18 L2 artifact(s) to ...
  SKIPPED 2 stem(s) with no .l2.json (loud, never silent):
    - intent_03_addr_collision: no .l2.json (L1-only / L1-error case: elaboration failed at L1, so no L2 to export)
...
wyred_kicad.differential: intent_01_sensor_node -> roundtrip AGREES (31 exported nodes, exact partition; overlap 1.000)
...
kicad_roundtrip: PASS -- all 18 L2 round-trip AGREE with their KiCad-realized boards (exact partition)
```

**What it proves:** every board that *has* an L2 (the two L1-error intents have
none, and are skipped **loudly**, naming why) exports to a netlist that KiCad
rebuilds into the **same connectivity** — not a similarity score, an exact node
partition. The exporter is pure standard library and touches no toolchain; the
round-trip and its differential need KiCad and **degrade loudly** when it is
absent (`KEXPORT_TOOLCHAIN_UNAVAILABLE`, exit 0) rather than reporting agreement
they did not measure. The pipeline, the tightened acceptance, and the codes are
the [round-trip reference](../members/wyred-kicad/roundtrip.md#the-differential-verdict)
and the [KEXPORT codes](../members/wyred-kicad/kexport-codes.md) index.

### board agreement — the emitted netlist vs a real shipped board

The second, stronger oracle: for the designs that encode a **real** product,
`run_gate.py` compares the emitted netlist against the actual shipped KiCad
board a human laid out — the Watchy smartwatch and the Libre Solar MPPT charger.
Before it measures, it pins exactly which revision of the ground truth it read:

```text
[ground-truth] wyred-t9y @ 6f3910a2...; cm4io zip sha256=5ea867e1...
== board (pcb_extract, Watchy.kicad_pcb pads->nets) ==
  component_overlap        = 0.9535
  net_partition_similarity = 1.000000
  verdict                  = engines_agree
...
AGREEMENT GATE: PASS (component_overlap 0.9535 >= 0.9535, net_partition_similarity 1.000000 == 1.000000, disagreeing pairs 0 <= 0)
```

**What it proves:** two independent engines — wyred's emit and the real board's
extracted connectivity — **agree** on how the design is wired
(`net_partition_similarity = 1.000000`, `disagreeing pairs 0`). The MPPT board
adds a second independent denotation, its shipped BOM CSVs
(`BOM coverage = 140/141`), and the Watchy adds a schematic netlist leg
(`component_overlap = 1.0000`). The floors these must clear live *in the probes*,
next to what they measure, so a regression cannot quietly lower the bar. This is
the closest the pipeline gets to "the emit describes a board you can actually
buy," and it is measured against a hash-pinned ground truth, never asserted.

### placement verification — the board honors declared geometry

Placement intent — "the USB connector on the east edge," "the crystals near the
MCU," "keep this copper area clear" — is checked against the realized board's
**geometry**. For the golden corpus this stage is *vacuous* (no board declares
placement, so nothing is emitted to check), and it says so:

```text
[placement-agreement] no *.placement.json in the emitted tree; stage vacuous (corpus declares no placement constraints)
```

The Watchy placement demonstration exercises the real machinery as a
board-agreement probe against the actual Watchy board:

```text
  [ok] usb_edge           (edge) declared={'side': 'east', 'tol_mm': 1.0}  distance_mm=0.0; side=east
  -> 4/4 declared constraints hold
  7/7 placement codes fired: PLACEMENT_EDGE_VIOLATION, PLACEMENT_GEOMETRY_MISSING, ...
WATCHY PLACEMENT AGREEMENT: PASS (4/4 constraints hold on the real board; 7/7 placement codes fired)
```

**What it proves:** the declared near/edge/keepout/thermal/separation
constraints actually **hold on the real board's geometry** (`4/4 ... hold`), and
— the counter-probe half — every `PLACEMENT_*` violation code **fires** when a
constraint is doctored (`7/7 placement codes fired`), so a silent geometry
regression cannot pass. A vacuous pass and a loud skip are different outcomes,
both distinct from a green check (see [Loud skip](#loud-skip-never-silent-green)).

### the SPICE physics oracle — declared rails vs simulation

Power rails are claims about *physics*, so they are graded against a simulator.
Any artifact carrying a `.cir` deck is checked inside the gate; the standalone
probe additionally models a power tree and grades its rails end to end:

```text
PASS positive rails on-target
PASS negative fires SPICE_RAIL_OFF
RESULT: PASS
```

**What it proves:** ngspice computes the DC operating point and every declared
rail sits within tolerance of the simulated node voltage (`±2%` default), and —
the negative — a deliberately wrong divider **fires** `SPICE_RAIL_OFF` every
run, so a rail-checking oracle that stopped working would fail the run rather
than pass silently. ngspice is reached only as a subprocess; when it is absent
the stage loud-skips (below). The rail semantics are the
[gate reference](../members/wyred-harness/gate.md#loud-skip-vs-failure-spice).

### measurements and the comparator — the board meets its testplan

The last stage happens at the bench, on a soldered board. A technician (or an
on-board firmware self-test) fills a `.measurements.json` with what the board
actually did, and **`wyred_bench.compare`** — *the* oracle — scores it against
the testplan. `run_gate.py`'s bench-seam stage drives exactly this consumer over
fixtures: `all-pass fixture -> exit 0, one-failing fixture -> exit 1 naming
RAIL_OUT_OF_RANGE`.

**What it proves:** the measured board is compared to the derived testplan
**mechanically**, and any disagreement is gate-red — a rail outside its closed
interval fails with a named code and a non-zero exit, an **unmeasured** check is
a failure (`CHECK_UNMEASURED`, never a silent omission), and a record whose
stamp does not match the testplan's `(series, locks)` is **refused, not scored**
(`STALE_STAMP`, a distinct exit `2`). The comparator reads two files on disk and
never calls the engine — the same posture as every stage above. The record
shape, the FLAT `expect` shapes, and the full verdict vocabulary are the
[comparator](../members/wyred-bench/compare.md),
[measurement-records](../members/wyred-bench/measurement-records.md), and
[verdict-codes](../members/wyred-bench/verdict-codes.md) references.

## Loud skip, never silent green

The pipeline runs on machines that do not all have ngspice, a KiCad toolchain,
or the multi-gigabyte third-party board checkouts. The rule for a stage whose
inputs are missing is absolute: **it announces exactly what it did not verify,
and never reports a pass it did not measure.** Point the ground-truth,
KiCad-checkout, and ngspice locations at an empty directory and every optional
stage loud-skips — yet the run still exits `0`, because a skip contributes no
failure:

<!-- cwd: wyred-examples -->
```console
$ WYRED_THIRD_PARTY="$WYRED_DOCS_SANDBOX" WYRED_KICAD_SRC="$WYRED_DOCS_SANDBOX" WYRED_NGSPICE=/nonexistent-ngspice python3 run_gate.py --out "$WYRED_DOCS_SANDBOX/out"
!!! SKIPPED: board-agreement probes (stage 4)
!!! NOT VERIFIED against exogenous ground truth:
!!!   - watchy_agreement.py: watchy_v1_reva.l2.json vs the real Watchy board ...
...
!!! SKIPPED: SPICE DC operating-point power-tree probe (WyredPlanSpice 2.3)
!!! SKIPPED: KiCad round-trip oracle (kicad round-trip stage)
RUN_GATE: PASS (testplan + bench-seam probes RAN and passed; board-agreement probes SKIPPED (third-party ground truth absent); spice op-oracle power-tree probe SKIPPED (ngspice absent); placement-agreement stage vacuous (no placement artifacts); kicad round-trip oracle SKIPPED (wyred-kicad checkout absent))
# expect: SKIPPED: board-agreement probes
# expect: SKIPPED: KiCad round-trip oracle
# expect: NOT VERIFIED
# expect: RUN_GATE: PASS
```

Each skip banner names the artifacts and the ground truth that went unchecked
(a `NOT VERIFIED` roster), and the final `RUN_GATE:` line records the outcome
per stage. Four outcomes are kept deliberately distinct, because conflating them
is how an unrun oracle gets mistaken for a passing one:

| outcome | meaning | example |
|---|---|---|
| **RAN and passed** | the stage ran and its check held | emit / gate / audit, always |
| **loud SKIP** | tools or ground-truth absent; the banner names what was **not** verified; contributes no failure | ngspice, KiCad, or third-party boards missing |
| **vacuous** | the stage is not applicable (nothing to check) and says so in one line | placement, when no board declares it |
| **failure** | the stage ran and its check did **not** hold — the run is red | a doctored artifact, a stale stamp, a DRC violation |

The one deliberate exception is `wyred_kicad.threed`, which **hard-fails**
(exit 2) when `kicad-cli` is absent, because it has no netlist-level artifact to
fall back on — a documented choice, not a silent green. The SPICE stage's loud
skip is spelled out in the [gate reference](../members/wyred-harness/gate.md#loud-skip-vs-failure-spice);
the KiCad tools' degradation is the [adapter reference](../members/wyred-kicad/index.md).

## Fleets and the test harness

A finished *product* is rarely one board. Complex products are **board fleets**:
the primary board(s) plus a **pogo-pin test-harness board** that mates with the
DUT's testpoints and verifies its operating parameters at bring-up. The workflow
above is the workflow for *each* board in the fleet — but the fleet adds one
idea that is worth seeing at overview level, because it is where the derived,
say-only-the-delta model pays off across boards.

The harness board is itself a wyred design, and its key geometry is **derived
from the board it tests**: the DUT's layout fixes its testpoint coordinates;
those coordinates become placement constraints on the harness's pogo pins; those
in turn drive the fixture mechanicals. The seam that joins them is **coverage** —
every testplan check joined to the DUT testpoint it probes and the harness pogo
that reaches it. Three kinds of gap are then first-class, not afterthoughts:

- a check with **no probeable point** — the `TESTPLAN_UNPROBEABLE` code you saw
  the testplan stage fire in its `[negatives]` roster;
- a **testpoint no harness pin reaches** (the DUT exposes it, the fixture
  misses it);
- a **pogo with no purpose** (the fixture probes a point no check needs).

Because the harness geometry is derived, moving a DUT testpoint in layout makes
the harness's placement constraints **stale** — and that is caught the same way
every other disagreement in this guide is caught: the emit changes, the gate
re-reads it, and the mismatch surfaces against the derived constraint rather
than sitting silently in a fixture drawing. The pieces this rests on exist and
run in the pipeline today: testpoints are real emitted geometry (the Watchy's
`TP4`/`TP5`, the MPPT's `TP1..TP9` in the board-agreement output), the
[placement machinery](#placement-verification-the-board-honors-declared-geometry)
grades pogo-style near/edge constraints against a real board, and
`TESTPLAN_UNPROBEABLE` is a live fail-closed code.

!!! note "Overview, not yet a shipped surface"
    The multi-board **coverage panel** — DUT and harness side by side, every
    gap rendered, the two boards cross-linked — is a *designed-toward* surface,
    not a shipped one. It depends on a **coverage artifact** (a `wyred-contract`
    proposal, so that coverage is *emitted* by the toolchain and merely rendered
    by the UI — render-what-was-emitted, the same posture as every artifact
    here) and on the collaborative UI (`gryth-ui`), both future work. This
    section is the shape of the fleet workflow, sourced from
    `dev-docs/WyredUiUserJourneys.md` (journey J3); it is not a description of an
    existing screen.

## Where to next

- **[Getting started](../getting-started/index.md)** — the same pipeline on one
  ten-line board, run end to end.
- **[Authoring I](../tutorials/declarative-surface.md)** and
  **[Authoring II](../tutorials/allocation-lifecycle.md)** — how to write the
  intent this pipeline consumes, and how locks, forks, and ECOs move a design
  through it over time.
- **[Concepts & glossary](../concepts/index.md)** — the two-layer model,
  provenance, and the artifact-kind index the stages read and write.
- **[Reference](../reference/index.md)** — the per-member CLI and vocabulary
  pages every stage above links into; the `run_gate.py` composition itself is
  documented in `dev-docs/RunnerSplit.md`.
