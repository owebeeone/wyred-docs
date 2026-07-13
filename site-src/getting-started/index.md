# Getting started

This guide takes you from a fresh workspace to a **gate-green board**: you set
up the workspace, author a ~10-line intent, emit it, read the artifacts the
engine produced, and run the oracle that renders a verdict. Every command below
is executed end-to-end by the doc-test runner (plan step 1.2), so what you read
is what actually runs.

You author *intent* — rails, a bus, a handful of roles. You never place a part
number or wire a pin: the engine resolves layer 1 (what you asked for) into
layer 2 (a bound netlist) and writes both to disk. The gate then re-reads those
artifacts and proves they describe one consistent design.

## Set up the workspace

wyred lives in a **gwz-managed workspace** — one root repository that
materializes every member (`wyred`, `wyred-harness`, `wyred-examples`, and the
rest) at pinned revisions. Install `gwz` and bring the workspace up as
documented at the [gwz-cli site](https://owebeeone.github.io/gwz-cli/); the
root `AGENTS_GWZ.md` has the exact incantation for this workspace. In short:

```bash
# install gwz (see the gwz-cli site for other options)
curl --proto '=https' --tlsv1.2 -LsSf \
  https://github.com/owebeeone/gwz-cli/releases/latest/download/gwz-installer.sh | sh

gwz clone <workspace-git-url>   # if you haven't cloned it yet
cd <workspace>
gwz materialize --lock          # bring every member up at its pinned revision
gwz status                      # confirm the members are present
```

Those commands clone and materialize member repositories, so they are shown for
reference rather than executed here. Once the workspace is materialized, the
engine is importable — which is the one thing this guide needs, and which *is*
checked:

<!-- pythonpath: wyred/src -->
```console
$ python3 -c "import wyred; print('wyred ready')"
wyred ready
# expect: wyred ready
```

Everything below runs from the workspace root. The engine source is under
`wyred/src`; the reference designs and the end-to-end driver are in
`wyred-examples/`.

## Author your first board

Your board is a **module marked as an intent**. It declares the design's power
rails, a ground, an I2C bus, and the roles that live on them — a 5 V supply, an
LDO regulator down to +3V3, an I2C-master MCU, and one addressed temperature
sensor. It is modelled on the corpus's `intent_01_sensor_node.py` (the reference
copy lives at `wyred-examples/corpus/intent_01_sensor_node.py`), trimmed to a
single sensor.

Save this as `hello_board.py` — you can also
[download it](hello_board.py) — next to the corpus's shared parts library
(`wyred-examples/corpus/lib_parts.py`), which defines the `Supply`, `Ldo`,
`I2cMcu`, and `TempSensor` roles it composes with `use()`:

```python
"""My first board — a sensor node, trimmed from the corpus's intent_01."""

from wyred import Module, bus, ground, rail, use
from corpus.lib_parts import I2cMcu, Ldo, Supply, TempSensor


class HelloBoard(Module, intent="hello_board"):
    expected_l1 = ()

    vbus = rail("VBUS", 5.0)
    v33 = rail("+3V3", 3.3)
    gnd = ground("GND")
    i2c0 = bus("I2C0", "i2c", companions=("i2c_pullup_pair",), i2c_speed="fast")

    supply = use(Supply, volts=5.0, rail_name="VBUS")
    reg = use(Ldo)                          # defaults: 5 V in -> 3.3 V on +3V3
    mcu = use(I2cMcu)
    sensor = use(TempSensor, addr=0x48)
```

A few things to notice, each of which the tutorials cover in depth:

- **`expected_l1 = ()`** is your assertion that this intent is *clean* at layer
  1 — you expect no errors from the layer-1 oracle. An intent that expects to
  fail lists its codes here instead; that is how the corpus documents its
  negative cases.
- **You say only the delta.** `use(Ldo)` takes the regulator's defaults
  (5 V in, 3.3 V out); you override only what differs, like the supply's
  `volts=5.0` or the sensor's `addr=0x48`.
- **`i2c_speed="fast"` is a lever, not a wire.** It is an attribute on the bus;
  the engine turns it into the right pull-up values downstream. You will see it
  surface in the BOM below.

The full authoring surface — modules, params, `late()`, demand/provide,
rails/buses — is the subject of
[Authoring I](../tutorials/declarative-surface.md).

## Emit it

`emit` **discovers** the corpus (importing a module registers it),
**elaborates** each intent, **resolves** every declared-clean layer 1 to a bound
layer-2 netlist, and writes the artifacts to `--out`. It renders no verdict — it
ends at artifacts on disk. The full flag set is in the
[`emit` reference](../members/wyred/emit.md).

The block below puts your board in a throwaway corpus (reusing `lib_parts.py`)
and emits it. When you follow along you would instead save `hello_board.py`
into a corpus directory of your own and run the last command:

<!-- cwd: wyred-examples -->
<!-- pythonpath: wyred/src -->
```console
$ mkdir -p "$WYRED_DOCS_SANDBOX/corpus"
$ cp corpus/__init__.py corpus/lib_parts.py "$WYRED_DOCS_SANDBOX/corpus"/
$ cp ../wyred-docs/site-src/getting-started/hello_board.py "$WYRED_DOCS_SANDBOX/corpus"/
$ cd "$WYRED_DOCS_SANDBOX"
$ python3 -m wyred.emit --corpus-dir corpus --out tree
elaborated 1 document(s); artifacts land in .../tree

PASS law-2 sweep: all 11 registered modules instantiate with zero args

== emit: layer 1 -> layer 2 (resolver + data paths) ==
EMIT hello_board                  declared codes=[]

RESULT: PASS (1 artifact(s), 0 failure(s))
$ ls tree/hello_board.*
tree/hello_board.alloc.json
tree/hello_board.bom.json
tree/hello_board.l1.json
tree/hello_board.l2.json
tree/hello_board.pinmap.json
tree/hello_board.records.json
# expect: EMIT hello_board
# expect: RESULT: PASS (1 artifact
# expect: hello_board.l1.json
# expect: hello_board.records.json
```

Read the last two lines: `EMIT hello_board declared codes=[]` means your intent
resolved with an empty layer-1 code set — clean, as you declared. `RESULT: PASS`
means emit hit no engine-level defect (non-determinism, a resolver refusing a
declared-clean layer 1, a broken zero-arg sweep). That is emit's honesty check,
**not** a design verdict — the verdict is the gate's job, below.

## Read the artifacts

Your one board produced **six files**. Each is a JSON document whose shape is
fixed by a schema in `wyred-contract/schemas/` — this page never restates those
shapes; it links to the [artifact reference](../members/wyred/artifacts.md),
whose table maps every kind to its schema, and to the artifact-kind index under
[Concepts](../concepts/index.md).

### `l1.json` — what you asked for

Layer 1 is your intent as the oracle reads it: the rails, ground, and bus you
declared, and each role with its `demands` and `capabilities`. No parts, no
nets — just the design's vocabulary.

<!-- cwd: wyred-examples -->
<!-- pythonpath: wyred/src -->
```console
$ mkdir -p "$WYRED_DOCS_SANDBOX/corpus"
$ cp corpus/__init__.py corpus/lib_parts.py "$WYRED_DOCS_SANDBOX/corpus"/
$ cp ../wyred-docs/site-src/getting-started/hello_board.py "$WYRED_DOCS_SANDBOX/corpus"/
$ cd "$WYRED_DOCS_SANDBOX"
$ python3 -m wyred.emit --corpus-dir corpus --out tree >/dev/null
$ python3 -m json.tool tree/hello_board.l1.json
{
    "buses": [ { "iface": "i2c", "name": "I2C0",
                 "attrs": { "companions": ["i2c_pullup_pair"], "i2c_speed": "fast" } } ],
    "grounds": [ { "name": "GND" } ],
    "layer": 1,
    "rails": [ { "name": "VBUS", "volts": 5.0 }, { "name": "+3V3", "volts": 3.3 } ],
    "roles": [
        { "id": "supply", "kind": "supply",
          "capabilities": [ { "iface": "power", "rail": "VBUS", "volts": 5.0 } ] },
        "...  reg, mcu ...",
        { "id": "sensor", "kind": "sensor",
          "demands": [ { "id": "sensor.pwr", "iface": "power", "volts": 3.3 },
                       { "id": "sensor.i2c", "iface": "i2c", "bus": "I2C0",
                         "attrs": { "i2c_addr": 72 } } ] }
    ],
    "series": "A"
}
# expect: "layer": 1
# expect: "kind": "sensor"
```

Every role you wrote is here, with the *demands* the engine will have to satisfy
(the sensor demands power at 3.3 V and an I2C attachment at address `72` = 0x48).
The L1 shape is EMIT_CONTRACT Part B — see
[reading the schemas](../members/wyred-contract/reading-the-schemas.md).

### `bom.json` — what it costs

The bill of materials is where *say-only-the-delta* becomes visible: you
authored **4** components (supply, LDO, MCU, sensor), and the engine generated
**6** more from your declarations — decoupling caps for the powered roles, the
LDO's input/output caps, and two I2C pull-ups it derived from your
`i2c_speed="fast"` lever.

<!-- cwd: wyred-examples -->
<!-- pythonpath: wyred/src -->
```console
$ mkdir -p "$WYRED_DOCS_SANDBOX/corpus"
$ cp corpus/__init__.py corpus/lib_parts.py "$WYRED_DOCS_SANDBOX/corpus"/
$ cp ../wyred-docs/site-src/getting-started/hello_board.py "$WYRED_DOCS_SANDBOX/corpus"/
$ cd "$WYRED_DOCS_SANDBOX"
$ python3 -m wyred.emit --corpus-dir corpus --out tree >/dev/null
$ python3 -m json.tool tree/hello_board.bom.json
{
    "artifact": "hello_board",
    "authored_total": 4,
    "component_total": 10,
    "generated_total": 6,
    "line_items": [
        { "authored": false, "kind": "resistor", "qty": 2, "value": "2.2k",
          "refdes": ["R1", "R2"],
          "derived": { "R1": "pull-up 2.2k for i2c_speed=fast (author lever) on bus I2C0 ..." } },
        { "authored": true, "kind": "mcu", "qty": 1, "refdes": ["U2"], "value": "MCU-I2C" },
        "...  the other eight line items ..."
    ],
    "stamp": { "series": "A", "locks": {} }
}
# expect: "authored_total": 4
# expect: "component_total": 10
```

The `derived` note on each generated part records *why* it exists — the pull-ups
name the `i2c_speed=fast` lever that produced them. That provenance is the whole
point: nothing appears without a reason the engine can cite.

### The other four, at a glance

`l2.json` is the resolved netlist (nets + bound components); `alloc.json` binds
each role to a refdes the solver chose; `pinmap.json` gives every component's
terminals and the net each lands on; `records.json` is the consolidated
resolution record. Their headline facts:

<!-- cwd: wyred-examples -->
<!-- pythonpath: wyred/src -->
```console
$ mkdir -p "$WYRED_DOCS_SANDBOX/corpus"
$ cp corpus/__init__.py corpus/lib_parts.py "$WYRED_DOCS_SANDBOX/corpus"/
$ cp ../wyred-docs/site-src/getting-started/hello_board.py "$WYRED_DOCS_SANDBOX/corpus"/
$ cd "$WYRED_DOCS_SANDBOX"
$ python3 -m wyred.emit --corpus-dir corpus --out tree >/dev/null
$ python3 -c 'import json; d=json.load(open("tree/hello_board.l2.json")); print("l2 nets  ", sorted(n["name"] for n in d["nets"]))'
l2 nets   ['+3V3', 'GND', 'I2C0_SCL', 'I2C0_SDA', 'VBUS']
$ python3 -c 'import json; print("alloc    ", json.load(open("tree/hello_board.alloc.json"))["bindings"])'
alloc     {'mcu': 'U2', 'reg': 'U1', 'sensor': 'U3', 'supply': 'PS1'}
$ python3 -c 'import json; c=json.load(open("tree/hello_board.pinmap.json"))["components"]; nets=set(t["net"] for x in c for t in x["terminals"]); print("pinmap   ", len(c), "components wired to", len(nets), "nets")'
pinmap    10 components wired to 5 nets
$ python3 -c 'import json; print("records  ", json.load(open("tree/hello_board.records.json"))["resolutions"])'
records   {'mcu.pwr': 'rail:+3V3', 'reg.vin': 'rail:VBUS', 'sensor.i2c': 'bus:I2C0', 'sensor.pwr': 'rail:+3V3'}
# expect: I2C0_SDA
# expect: 'mcu': 'U2'
# expect: 10 components wired to 5 nets
# expect: bus:I2C0
```

The bus you named `I2C0` became two nets, `I2C0_SCL` and `I2C0_SDA`; the solver
bound your `mcu` role to refdes `U2`; and `records.json` shows how each demand
resolved (`sensor.i2c` → `bus:I2C0`). The full field-by-field meaning of each
kind is in the [artifact reference](../members/wyred/artifacts.md).

## Run the gate — read a verdict

`emit` writes artifacts; the **gate** renders the verdict. It re-reads the tree
from disk (it never imports the engine) and runs six stages — determinism, the
layer-1 oracle, the layer-2 stack, the cross-path differential, a SPICE
operating-point check, and a **counter-probe battery** that proves the
differential can still catch a doctored artifact. The stages and exit codes are
in the [gate reference](../members/wyred-harness/gate.md).

That battery is why the gate certifies a whole **corpus** at once rather than a
lone board: to prove itself it must watch every differential code fire, and that
needs a real board and a SPICE deck present in the tree (see
[the counter-probe battery](../members/wyred-harness/gate.md#the-counter-probe-battery-and-the-lobotomy-verdict)).
So you gate your board *alongside* a battery-complete corpus. Here you drop it
into the reference corpus and gate the lot; your board rides along and earns its
own verdict:

<!-- cwd: wyred-examples -->
<!-- pythonpath: wyred/src -->
```console
$ cp -r corpus "$WYRED_DOCS_SANDBOX/corpus"
$ cp ../wyred-docs/site-src/getting-started/hello_board.py "$WYRED_DOCS_SANDBOX/corpus"/
$ WS="$(cd .. && pwd)"
$ cd "$WYRED_DOCS_SANDBOX"
$ python3 -m wyred.emit --corpus-dir corpus --out tree >/dev/null
$ python3 "$WS/wyred-harness/harness/gate.py" --tree tree --corpus-dir corpus
PASS hello_board                  codes=[] (expected [])  L2=PASS
PASS cross-path + spice counter-probe battery: 30/30 probes fired
RESULT: PASS (21 artifact(s), 0 failure(s))
# expect: PASS hello_board
# expect: RESULT: PASS
```

There it is: `PASS hello_board codes=[] (expected [])` — the oracle agrees your
layer 1 is clean, exactly as you declared — and the run ends `RESULT: PASS`.
That is a gate-green board.

!!! note "Gating your board alone is red — by design"
    Point the gate at a tree that holds only `hello_board` and it **fails**: the
    battery reports probes that "never found an applicable artifact," because a
    lone sensor node has no connector and no SPICE deck for them to fire against.
    That is not a defect — it is the gate refusing to certify a differential it
    could not fully exercise (the *lobotomy verdict*). Give it a battery-complete
    corpus and it goes green. The mechanics are in the
    [gate reference](../members/wyred-harness/gate.md#the-counter-probe-battery-and-the-lobotomy-verdict).

## The whole pipeline in one command

The gate is one stage of the end-to-end driver. `run_gate.py` in
`wyred-examples/` runs **emit → gate → audit → probes → placement → KiCad
round-trip** in order, each stage composed at the process level, and
**loud-skips** any stage whose tools or ground-truth are absent (no ngspice, no
KiCad checkout) rather than passing silently. It is what proves the reference
designs on every change:

<!-- cwd: wyred-examples -->
```console
$ python3 run_gate.py --out "$WYRED_DOCS_SANDBOX/out"
------------------------------------------------------------------------
  1/4 emit (wyred)                             ...
  2/4 gate (wyred-harness)                     ...
  ...
  total                                        ...
RUN_GATE: PASS (...)
# expect: RUN_GATE: PASS
```

What each stage *proves* — and how to read a loud skip — is the subject of the
[workflow guide](../workflow/index.md).

## Where to next

- **[Authoring I — the declarative surface](../tutorials/declarative-surface.md)**
  — modules, params, `late()`, demand/provide, rails/buses, companions.
- **[Authoring II — allocation & lifecycle](../tutorials/allocation-lifecycle.md)**
  — pools and symbolic allocation, refinements, locks, baselines, ECO vs fork.
- **[The workflow guide](../workflow/index.md)** — the full intent → emit → gate
  → audit → KiCad → bench pipeline, and what each stage proves.
- **[Concepts & glossary](../concepts/index.md)** — the two-layer model,
  provenance, and the artifact-kind index.
- **[Reference](../reference/index.md)** — the per-member CLI and vocabulary
  pages, aggregated from each member's own `docs/`.
