# Authoring II — allocation & lifecycle

[Authoring I](declarative-surface.md) taught the vocabulary you use to *describe*
a board — modules, demands, provides, rails and buses. This tutorial is about
what happens to that description **over time**: how the engine turns a symbolic
demand into a concrete **allocation**, how you refine that allocation without
touching a single layer-1 line, and how **locks, baselines, and forks** govern a
design once other people (firmware, fab) start depending on it.

Two running examples carry the whole story, both from the reference corpus:

- **`intent_05a_uart_allocation`** — the smallest possible allocation: one
  peripheral demanding *a* UART from a pool of three. It shows pooling,
  refinement, and a first lock end to end in a handful of records.
- **The Watchy revision pair** — the ESP32-S3 smartwatch encoded at intent
  altitude, rehearsing a **real** revision change (a button moving to a
  different GPIO between board v1.5 and v2.0) as both an unlocked edit and a
  locked one. This is where ECO-vs-fork becomes concrete.

Everything below runs from the workspace root, exactly as in
[Getting started](../getting-started/index.md): the engine is on
`wyred/src`, and the corpus lives in `wyred-examples/corpus/`. Each block emits
into a throwaway directory (`$(mktemp -d)`) and reads the artifacts back — the
engine never writes outside `--out`.

!!! note "The two layers, and where this tutorial lives"
    Layer 1 is *what you asked for* (roles, demands, pools); layer 2 is the
    *bound netlist* the engine resolves it to. Allocation is the bridge — the
    record of **which** pool unit and **which** part the engine chose. This
    tutorial is about authoring and governing that bridge. The artifact
    *shapes* are fixed by the JSON Schemas under `wyred-contract/schemas/` and
    indexed by the
    [artifact-kind table](../members/wyred-contract/artifact-kinds.md); pages
    here explain the model and link — they never restate a schema.

## Pools and symbolic allocation

You never write "put the peripheral on UART1." You declare that the MCU
*provides a pool* of equivalent UARTs and that the peripheral *demands a UART* —
and let the engine assign one. In the corpus that MCU role is:

```python
class UartMcu(Mcu):
    """An MCU providing a POOL of declared-equivalent UARTs."""
    uart_count = param(3)
    uarts = pool("uart", units=late("uart_count"))   # pool "mcu.uarts", 3 units
```

and the peripheral demands one *symbolically* — never a unit name:

```python
class UartPeripheral(Module):
    kind = "uart_device"
    uart = demand("uart")        # "a uart", not "UART1"
```

(`pool`, `demand`, and `late()` are the Authoring I surface —
[the declarative surface](declarative-surface.md) covers how they are written.)
The intent `intent_05a_uart_allocation` composes one of each with a supply, and
declares a lock group up front (more on that below). Emit it and read the
**allocation record** the engine produced:

<!-- cwd: wyred-examples -->
<!-- pythonpath: wyred/src -->
```console
$ OUT=$(mktemp -d)
$ python3 -m wyred.emit --corpus-dir corpus --out "$OUT" >/dev/null
$ cd "$OUT"
$ python3 -c 'import json; d=json.load(open("intent_05a_uart_allocation.alloc.json")); print(json.dumps(d["allocation"]["entries"], indent=2))'
[
  {
    "chosen_by": "solver",
    "demand": "periph.uart",
    "locked_by": null,
    "pool": "mcu.uarts",
    "state": "sticky",
    "unit": 0
  }
]
$ python3 -c 'import json; d=json.load(open("intent_05a_uart_allocation.l1.json")); print("mcu.uarts free spare units:", d["attrs"]["pool_spares"]["mcu.uarts"])'
mcu.uarts free spare units: [1, 2]
$ python3 -c 'import json; g=json.load(open("intent_05a_uart_allocation.alloc.json"))["allocation"]["lock_groups"][0]; print(g["name"], "version", g["version"], "covers", g["covers"])'
firmware-facing version 0 covers ['pool_allocation', 'pin_map']
# expect: "chosen_by": "solver"
# expect: "state": "sticky"
# expect: free spare units: [1, 2]
# expect: firmware-facing version 0
```

Three facts to read off that record:

- **The engine chose, and said so.** `chosen_by: solver` and `unit: 0` — the
  solver assigned the canonically-first free unit, deterministically. You did
  not write `0`; it is the engine's decision, recorded with its provenance.
- **`state: sticky`** means *the solver picked it and will keep picking it* — a
  solver choice that a later re-solve should preserve if it still can (the
  minimal-disturbance property we lean on for ECOs, below). It is **not** the
  same as locked: `locked_by` is still `null`.
- **Spares stay visible.** Units 1 and 2 remain free, on the record, as
  spare capacity — not silently consumed.

The allocation record is normatively the `alloc` artifact
([`alloc.schema.json`](../members/wyred-contract/artifact-kinds.md)); its
field-by-field meaning is the
[artifact reference](../members/wyred/artifacts.md), not this page.

## Refinements — pin and bind, without touching layer 1

Symbolic allocation is the default, but sometimes the author *does* need to say
"this exact unit" — firmware already assumes it, or the board is laid out. You
express that as a **refinement**: a small second-layer document that **pins**
pool units and **binds** parts, changing **zero** layer-1 lines. The corpus's
`PinUart2` is the whole thing:

```python
class PinUart2(Refinement, of="intent_05a_uart_allocation",
               emits="intent_05a_pinned"):
    ops = (
        pin("periph.uart", unit=2),          # the peripheral's uart -> pool unit 2
        bind("mcu", part="MCU-3UART"),       # author-chosen parts (layer 2 only)
        bind("periph", part="uart-peripheral"),
    )
    freeze = ("firmware-facing",)            # (covered in the next section)
```

A refinement `emits` a **new artifact name** (`intent_05a_pinned`) whose layer-1
*declarations are identical to the base* — same roles, same rails, same pool.
Only the allocation record differs: the pinned unit, and its provenance flips
from solver to author. `emit --list` previews every refinement in a corpus and
what it freezes, before you commit to a full build:

<!-- cwd: wyred-examples -->
<!-- pythonpath: wyred/src -->
```console
$ python3 -m wyred.emit --corpus-dir corpus --list | sed -n '/^refinements/,/^registered/p' | grep -v '^registered'
refinements (6):
  intent_05a_pinned                PinUart2 of=intent_05a_uart_allocation ops=3 freeze=['firmware-facing']
  mppt_2420_hc_reva                MpptRevA of=mppt_2420_hc ops=16 freeze=['external-interface', 'firmware-facing']
  watchy_v1_draft                  WatchyDraft of=watchy_v1 ops=17 freeze=-
  watchy_v1_draft_btn3             WatchyDraftBtn3 of=watchy_v1 ops=17 freeze=-
  watchy_v1_reva                   WatchyRevA of=watchy_v1 ops=19 freeze=['external-interface', 'firmware-facing']
  watchy_v1_revb                   WatchyRevB of=watchy_v1 ops=19 freeze=['external-interface', 'firmware-facing']
# expect: freeze=['firmware-facing']
# expect: freeze=-
```

Now emit and compare the pinned allocation against the base — and confirm the
layer-1 surface really did not move:

<!-- cwd: wyred-examples -->
<!-- pythonpath: wyred/src -->
```console
$ OUT=$(mktemp -d)
$ python3 -m wyred.emit --corpus-dir corpus --out "$OUT" >/dev/null
$ cd "$OUT"
$ python3 -c 'import json; d=json.load(open("intent_05a_pinned.alloc.json")); print(json.dumps(d["allocation"]["entries"], indent=2))'
[
  {
    "chosen_by": "author",
    "demand": "periph.uart",
    "locked_by": "firmware-facing@1",
    "pool": "mcu.uarts",
    "state": "pinned",
    "unit": 2
  }
]
$ python3 -c 'import json; b=json.load(open("intent_05a_uart_allocation.l1.json")); p=json.load(open("intent_05a_pinned.l1.json")); print("roles identical:", b["roles"]==p["roles"]); print("rails identical:", b["rails"]==p["rails"])'
roles identical: True
rails identical: True
# expect: "chosen_by": "author"
# expect: "state": "pinned"
# expect: "unit": 2
# expect: roles identical: True
```

`chosen_by` is now `author` and `state` is `pinned` — the author asserted unit
2, and the solver honored it. The `roles`/`rails` equality is the whole point of
two-layer authoring: **an allocation decision is not a design change.** You can
re-pin, re-bind, and re-solve without disturbing what the board *is* — which is
also why the same base intent can carry many refinements (a draft, a shipped
rev, a fork) that all share one layer 1.

## Locks, freeze, and baselines

`locked_by: "firmware-facing@1"` appeared the moment we pinned — because
`PinUart2` also declared `freeze = ("firmware-facing",)`. This is the lifecycle
machinery. A **lock group** is declared up front on the intent, naming a
decision class it will eventually govern:

```python
fw = lock_group("firmware-facing", covers=("pool_allocation", "pin_map"),
                owner="fw-team", sync_point="firmware-freeze")
```

At declaration it is **version 0 — never locked** (that is what the base emit
showed: `version 0`, `snapshot null`). A group locks only when some refinement
**freezes** it, at a chosen sync point. Freezing bumps the version to 1, snapshots
the covered decisions, stamps every artifact of that emit with
`(series, group@version)`, and retains an **external baseline** — the off-tree
record a reviewer re-derives the lock against. Emit both and watch the frozen
emit grow a `baseline`:

<!-- cwd: wyred-examples -->
<!-- pythonpath: wyred/src -->
```console
$ OUT=$(mktemp -d)
$ python3 -m wyred.emit --corpus-dir corpus --out "$OUT" >/dev/null
$ cd "$OUT"
$ echo "base (unlocked):"; ls intent_05a_uart_allocation.* | sed 's#.*/##'
base (unlocked):
intent_05a_uart_allocation.alloc.json
intent_05a_uart_allocation.bom.json
intent_05a_uart_allocation.l1.json
intent_05a_uart_allocation.l2.json
intent_05a_uart_allocation.pinmap.json
intent_05a_uart_allocation.records.json
$ echo "pinned (frozen):"; ls intent_05a_pinned.* | sed 's#.*/##'
pinned (frozen):
intent_05a_pinned.alloc.json
intent_05a_pinned.baseline.json
intent_05a_pinned.bom.json
intent_05a_pinned.l1.json
intent_05a_pinned.l2.json
intent_05a_pinned.pinmap.json
intent_05a_pinned.records.json
$ python3 -c 'import json; print(json.load(open("intent_05a_pinned.alloc.json"))["stamp"])'
{'locks': {'firmware-facing': 1}, 'series': 'A'}
$ python3 -m json.tool intent_05a_pinned.baseline.json
{
    "connector_pinout": [],
    "groups": {
        "firmware-facing": {
            "covers": [ "pin_map", "pool_allocation" ],
            "entries": [
                {
                    "chosen_by": "author",
                    "demand": "periph.uart",
                    "locked_by": "firmware-facing@1",
                    "pool": "mcu.uarts",
                    "state": "pinned",
                    "unit": 2
                }
            ],
            "version": 1
        }
    },
    "series": "A",
    "solver_version": "ga019-trivial-1"
}
# expect: intent_05a_pinned.baseline.json
# expect: 'firmware-facing': 1
# expect: "version": 1
```

The **baseline is only present because a lock fired** — one instance of the
*only-when-declared* rule that governs every conditional artifact (baseline,
connlock, pinmapdiff, lifecycle, cir). A file's presence *is* the recorded fact
that its feature was declared, and that is what the from-disk checkers key on;
the full rule and the table of which feature emits which kind are in the
[emitted-artifacts reference](../members/wyred/artifacts.md).

!!! info "Two kinds of freeze — and why `05a_pinned` has no `connlock`"
    `firmware-facing` covers `pool_allocation` and `pin_map`, so freezing it
    retains a `baseline` and nothing more. A group that covers
    **`connector_pinout`** additionally retains a `connlock` record — the
    connector-lock gate. `intent_05a_pinned` freezes only firmware-facing, so it
    has a baseline but **no** `connlock`; the Watchy revisions below freeze a
    connector group too, so they carry both. This nesting is exactly the
    [only-when-declared table](../members/wyred/artifacts.md).

The *shapes* of these records are `baseline.schema.json` and
`connlock.schema.json`; the **verdicts** a lock can produce
(`LOCK_VIOLATION`, `SERIES_UNJUSTIFIED` and the connector analogs) are defined
by `wyred-harness`, not here — see the audit's
[finding-code catalog](../members/wyred-audit/finding-codes.md) for what each
one means and when it fires.

## Evolving a design — ECO vs fork

Here is the real question the lifecycle machinery answers: **a decision needs to
change — is that allowed, and what does it cost?** The answer depends entirely
on whether the decision was *locked*. The Watchy encoding rehearses the same
physical change both ways.

The change is real. Between the Watchy board's v1.5 and v2.0 revisions the third
button moved to a different MCU pin (`BTN_3` from `U1.12` to `U1.11` on the real
board; the encoding expresses the same class of move as GPIO0 → GPIO37). The
Watchy MCU declares one 37-unit GPIO pool and every button, display line, and
interrupt demands a `gpio` from it — so "move btn3" is purely an allocation
edit. The corpus expresses it twice.

### (a) On an unlocked design: an ECO with incumbents

`watchy_v1_draft` is the working state — nothing frozen, and the two
accelerometer interrupts left **solver-sticky** on purpose.
`watchy_v1_draft_btn3` re-pins btn3 and declares the draft as its
**incumbents**, seeding the re-solve:

```python
class WatchyDraftBtn3(Refinement, of="watchy_v1", emits="watchy_v1_draft_btn3"):
    ops = _BINDS + _pins(overrides=(("btns.btn3", G["GPIO37"]),),
                         skip=("accel.int1", "accel.int2"))
    incumbents = "watchy_v1_draft"      # prefer the incumbent allocation
```

Because nothing is locked, this is an ordinary edit — an **ECO** (engineering
change order). The engine emits a `pinmapdiff`: what moved, and whether anything
that *didn't* have to move was disturbed.

<!-- cwd: wyred-examples -->
<!-- pythonpath: wyred/src -->
```console
$ OUT=$(mktemp -d); LOG=$(mktemp)
$ python3 -m wyred.emit --corpus-dir corpus --out "$OUT" > "$LOG" 2>&1
$ grep 'eco vs' "$LOG"
       eco vs watchy_v1_draft: 1 allocation row(s) changed, sticky survived (watchy_v1_draft_btn3.pinmapdiff.json)
$ python3 -m json.tool "$OUT/watchy_v1_draft_btn3.pinmapdiff.json"
{
    "allocation": {
        "added": [],
        "changed": [ "btns.btn3" ],
        "removed": []
    },
    "components_only_in_a": [],
    "components_only_in_b": [],
    "incumbents": "watchy_v1_draft",
    "minimal_disturbance_violations": [],
    "stamp_a": { "locks": { "external-interface": 0, "firmware-facing": 0 }, "series": "A" },
    "stamp_b": { "locks": { "external-interface": 0, "firmware-facing": 0 }, "series": "A" },
    "terminals": [
        { "a": null,                "b": "btns.btn3.0.io", "refdes": "U4", "terminal": "42" },
        { "a": "btns.btn3.0.io",    "b": null,             "refdes": "U4", "terminal": "5" }
    ]
}
# expect: eco vs watchy_v1_draft
# expect: "changed"
# expect: "btns.btn3"
# expect: "minimal_disturbance_violations": []
```

Read the diff: the **allocation** changed in exactly one place (`btns.btn3`),
nothing added or removed; at the **terminal** level, `U4` pin 5 was freed and
pin 42 taken — the concrete GPIO move. And `minimal_disturbance_violations` is
**empty**: the sticky accelerometer interrupts survived untouched. The stamps
confirm nothing is locked (`series A`, all lock versions `0`).

That empty violation list is the payoff of `incumbents`. Without the incumbent
seed, the canonical solver would have been free to migrate an interrupt into the
freed unit and report a "better" packing — a spurious churn that would ripple
into firmware. Seeding the re-solve with the previous allocation makes the
minimal-disturbance rung load-bearing: *change only what the edit forced.*

### (b) On a locked design: a fork with a series bump

`watchy_v1_reva` is the shipped rev. It author-pins the full board GPIO map and
**freezes both groups** at its emit:

```python
class WatchyRevA(Refinement, of="watchy_v1", emits="watchy_v1_reva"):
    ops = _BINDS + _pins()
    freeze = ("external-interface", "firmware-facing")   # locks fire here
```

Now the *same* btn3 move is no longer an ordinary edit — it changes a **locked**
decision. Doing it silently is precisely a `LOCK_VIOLATION`. The legal move is to
**fork the series**: `watchy_v1_revb` applies the btn3 override *and* declares a
`fork`, which bumps the series A → B, records where it came from, refires the
locks in the new series, and restamps every artifact:

```python
class WatchyRevB(Refinement, of="watchy_v1", emits="watchy_v1_revb"):
    ops = _BINDS + _pins(overrides=(("btns.btn3", G["GPIO37"]),))
    freeze = ("external-interface", "firmware-facing")
    fork = {"of": "watchy_v1_reva", "series": "B",
            "reason": "btn3 GPIO move ... against locked firmware-facing@1"}
```

A legal fork off a locked parent emits a `lifecycle` record — the fork verdict,
plus the two tamper probes that keep it honest:

<!-- cwd: wyred-examples -->
<!-- pythonpath: wyred/src -->
```console
$ OUT=$(mktemp -d); LOG=$(mktemp)
$ python3 -m wyred.emit --corpus-dir corpus --out "$OUT" > "$LOG" 2>&1
$ grep 'lifecycle:' "$LOG"
       lifecycle: legal fork clean; tamper-without-fork -> ['LOCK_VIOLATION']; hand-edited series -> ['SERIES_UNJUSTIFIED'] (watchy_v1_revb.lifecycle.json)
$ cd "$OUT"
$ ls watchy_v1_reva.baseline.json watchy_v1_reva.connlock.json
watchy_v1_reva.baseline.json
watchy_v1_reva.connlock.json
$ python3 -m json.tool watchy_v1_revb.lifecycle.json
{
    "artifact": "watchy_v1_revb",
    "child_stamp": { "locks": { "external-interface": 1, "firmware-facing": 1 }, "series": "B" },
    "forked_from": "watchy_v1_reva",
    "legal_fork_codes": [],
    "new_series": "B",
    "ok": true,
    "parent_stamp": { "locks": { "external-interface": 1, "firmware-facing": 1 }, "series": "A" },
    "tamper_locked_edit_codes": [ "LOCK_VIOLATION" ],
    "tamper_series_hand_edit_codes": [ "SERIES_UNJUSTIFIED" ]
}
$ python3 -c 'import json; d=json.load(open("watchy_v1_revb.l1.json")); print("series:", d["series"]); print("forked_from:", json.dumps(d["forked_from"]))'
series: B
forked_from: {"reason": "btn3 GPIO move (the v1.5->v2.0 BTN_3 pin-move change class) against locked firmware-facing@1", "series": "A"}
# expect: lifecycle: legal fork clean
# expect: "forked_from": "watchy_v1_reva"
# expect: "new_series": "B"
# expect: series: B
```

The record says the fork is legal (`ok: true`, `legal_fork_codes: []`), carries
the parent → child stamp transition (`A` → `B`, locks refired at version 1), and
the layer-1 doc now records `forked_from` naming series A and the reason. Rev A,
being a locked emit whose freeze covers a connector group, retained both a
`baseline` and a `connlock`.

The two `tamper_*` fields are the honesty check baked into the record. They are
the engine asserting *what the gate must catch if someone cheats*:

- **`tamper_locked_edit_codes: ["LOCK_VIOLATION"]`** — apply the btn3 edit to
  rev A's locked record **without** forking, and the lock gate must fire
  `LOCK_VIOLATION`.
- **`tamper_series_hand_edit_codes: ["SERIES_UNJUSTIFIED"]`** — hand-edit the
  series string to "B" **without** a `forked_from` record, and the gate must
  fire `SERIES_UNJUSTIFIED`.

## The pinmapdiff story: two diffs, independently re-derived

ECO and fork produce two different diff-and-verdict artifacts, and it is worth
seeing them side by side. Both are emitted **only when their feature is
declared**, and — this is the load-bearing part — **neither is trusted on the
engine's word.** Each is a self-certifying record that a from-disk consumer
re-derives independently, so a doctored record disagrees with the re-derivation
and the run goes red.

| feature declared | artifact | answers | if the record lies |
|---|---|---|---|
| `incumbents` (ECO) | `pinmapdiff` | what allocation/terminals moved; did anything sticky get disturbed | `PINMAPDIFF_DISAGREE` / `MINIMAL_DISTURBANCE_NOT_OK` |
| `fork` off a locked parent | `lifecycle` | is this a legal series fork; do the tamper probes still fire | `LIFECYCLE_DISAGREE` / `LIFECYCLE_NOT_OK` |
| freeze covering `connector_pinout` | `connlock` | are the locked connector rows intact in-series | `CONNLOCK_DISAGREE` / `CONNECTOR_LOCK_VIOLATION` |

Those codes are the audit's; each row links back to the
[finding-code catalog](../members/wyred-audit/finding-codes.md), which also ships
runnable tamper fixtures that fire each one on demand. The point of this table is
not the codes — it is that **the lifecycle model is enforced, not asserted.**

You can watch that enforcement directly. Point the audit at the tree you just
emitted, tree-only, and it re-derives every baseline, fork, connector-lock, and
ECO record from disk and compares field by field:

<!-- cwd: wyred-examples -->
<!-- pythonpath: wyred/src, wyred-audit/src -->
```console
$ OUT=$(mktemp -d)
$ python3 -m wyred.emit --corpus-dir corpus --out "$OUT" >/dev/null
$ python3 -m wyred_audit --tree "$OUT" 2>&1 | grep -E '\[3/5\]|PASS (baselines|lifecycle|connlock|pinmapdiff)|AUDIT:'
[3/5] external-baseline verification (harness re-derivation + tamper gates)
PASS baselines: 4 retained baseline(s) byte-identical to the harness re-derivation; lock gates clean
PASS lifecycle: 1 fork record(s) agree with the harness re-derivation (legal fork + both tamper probes)
PASS connlock: 3 connector-lock record(s) agree with the audit re-derivation (gate + both tamper probes)
PASS pinmapdiff: 1 ECO record(s) agree with the audit re-derivation (pin-map diff + minimal disturbance)
AUDIT: PASS (0 finding(s))
# expect: PASS lifecycle:
# expect: PASS pinmapdiff:
# expect: AUDIT: PASS
```

Four independent re-derivations, all agreeing with what the engine wrote. A
tree-only audit loudly skips the stages that need an engine checkout (it says
so); what it *can* do from disk alone is exactly the lifecycle heart — which is
why lock and fork records are worth trusting. The audit's full stage matrix and
consumer forms are its [reference pages](../members/wyred-audit/finding-codes.md);
where the audit sits in the end-to-end pipeline is the
[workflow guide](../workflow/index.md).

## Where to next

- **[Authoring I — the declarative surface](declarative-surface.md)** — the
  modules, demands, pools, and buses this tutorial allocates and locks.
- **[The workflow guide](../workflow/index.md)** — emit → gate → audit → export,
  and what each stage proves about a locked, forked design.
- **[Emitted artifacts](../members/wyred/artifacts.md)** — the only-when-declared
  rule and the full conditional-artifact table.
- **[Audit finding codes](../members/wyred-audit/finding-codes.md)** — every
  lifecycle verdict, with runnable tamper fixtures.
- **[Concepts & glossary](../concepts/index.md)** and the
  [artifact-kind index](../members/wyred-contract/artifact-kinds.md) — the
  two-layer model and the map from each kind to its schema.
