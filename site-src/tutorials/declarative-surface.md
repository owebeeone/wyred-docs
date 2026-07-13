# Authoring I — the declarative surface

[Getting started](../getting-started/index.md) ran one board end to end;
[Authoring II](allocation-lifecycle.md) is about governing a design **over time**.
This tutorial is the layer in between: the **vocabulary you use to describe a
board** — the marker declarations you write in a module's class body, and what
each one means at layer 1. Everything [Authoring II](allocation-lifecycle.md)
allocates and locks is written with the primitives below.

There is one thing to author, and it is **intent**. You never place a part
number, mint a refdes, or wire a pin — you declare *what the design is*, in
design vocabulary, and let the engine resolve layer 1 (what you asked for) into
layer 2 (the bound netlist). This page teaches the declarations; the JSON
*shapes* they serialize to are fixed by the schemas under
`wyred-contract/schemas/` and indexed by the
[artifact-kind table](../members/wyred-contract/artifact-kinds.md) — pages here
explain and link, they never restate a schema.

Five reference intents carry the whole surface, each a real file under
`wyred-examples/corpus/`:

- **`intent_01_sensor_node`** — rails, a ground, an I2C bus, and roles that
  *demand* and *provide*. The clean baseline.
- **`intent_06_module_reuse`** — one composite instantiated twice; the
  `param` + `late()` cascade and minted identity.
- **`intent_05b_nonequivalent`** — an interface-family match that the engine
  refuses to guess, and escalates instead.
- **`intent_04_oscillator`** — a demand met by a provide across a family, with
  companion parts generated from the declaration.
- **`intent_08_three_phase_bridge`** — the one primitive the 01–06 intents
  don't use: the authored `bond` (a ground star point).

Everything below runs from the workspace root, exactly as in
[Getting started](../getting-started/index.md): the engine is on `wyred/src`,
the corpus lives in `wyred-examples/corpus/`, and each block emits into a
throwaway directory (`$(mktemp -d)`) and reads the layer-1 artifacts back.

!!! note "The declarative surface *is* layer 1"
    A class body is a set of **declarations**, not code that runs: `param`,
    `demand`, `provide`, `rail`, `ground`, `bond`, `bus`, `pool`, `use`. The
    engine *harvests* them in order — there is no `build()` call site anywhere,
    and declaring a class is what registers it. What you write is layer 1; what
    the engine resolves it to is layer 2. This tutorial is about writing layer
    1. The normative meaning of every emitted field is
    `wyred-contract/EMIT_CONTRACT.md` and the schemas — see
    [reading the schemas](../members/wyred-contract/reading-the-schemas.md).

## Modules, params, and `late()`

Everything is a subclass of the one `Module` base — a primitive role and a
whole board are the same kind of thing, and a composite is usable anywhere a
primitive is (composition by closure). The shared parts library
(`wyred-examples/corpus/lib_parts.py`) is nothing but small `Module` subclasses;
here is its power `Supply`:

```python
class Supply(Module):
    kind = "supply"
    volts = param(3.3)
    rail_name = param("+3V3")
    out = provide("power", volts=late("volts"), rail=late("rail_name"))
```

Two rules are load-bearing already. First, **every `param` has a default**, so
every module instantiates with zero arguments — that is what makes
`use(Supply)` legal with no overrides, and what lets you **say only the delta**:
`use(Supply, volts=5.0, rail_name="VBUS")` states the two deviations and inherits
the rest. Second, **`late("field")` is deferred binding**: `late("volts")` is not
`3.3`, it is *"whatever this instance's `volts` param resolves to at
elaboration."* When a parent overrides `volts`, the provide's contracted voltage
follows — a parameter cascades into a declaration's attributes with zero manual
threading.

The cascade earns its keep when a composite injects its own params into a child
it `use()`s. `intent_06_module_reuse` wraps a sensor in a reusable module and
threads its address straight through:

```python
class SensorWithDecoupling(Module):
    kind = "sensor_module"
    addr = param(0x48)
    supply_volts = param(3.3)
    sensor = use(TempSensor, addr=late("addr"),
                 supply_volts=late("supply_volts"))


class SensorPair(Module, intent="intent_06_module_reuse"):
    expected_l1 = ()
    v33 = rail("+3V3", 3.3)
    gnd = ground("GND")
    i2c0 = bus("I2C0", "i2c", companions=("i2c_pullup_pair",))
    supply = use(Supply)
    mcu = use(I2cMcu)
    s1 = use(SensorWithDecoupling)             # 0x48 by default
    s2 = use(SensorWithDecoupling, addr=0x49)  # say only the deviation
```

`s2` states nothing but its address; `late("addr")` carries that `0x49` into the
inner `TempSensor`'s I2C demand. And **identity is minted by the substrate**, not
by you: each role's id is a dotted instance path derived from the attribute name,
so the two composites become `s1.sensor` and `s2.sensor` — two instances of one
class that can never collide, with no refdes written anywhere. Emit it and read
the roles back:

<!-- cwd: wyred-examples -->
<!-- pythonpath: wyred/src -->
```console
$ OUT=$(mktemp -d)
$ python3 -m wyred.emit --corpus-dir corpus --out "$OUT" >/dev/null
$ cd "$OUT"
$ python3 -c 'import json; d=json.load(open("intent_06_module_reuse.l1.json")); print("role ids:", [r["id"] for r in d["roles"]])'
role ids: ['supply', 'mcu', 's1', 's1.sensor', 's2', 's2.sensor']
$ python3 -c 'import json; d=json.load(open("intent_06_module_reuse.l1.json")); addr=lambda rid:[dm["attrs"]["i2c_addr"] for r in d["roles"] if r["id"]==rid for dm in r["demands"] if dm["iface"]=="i2c"][0]; print("s1.sensor addr:", addr("s1.sensor")); print("s2.sensor addr:", addr("s2.sensor"))'
s1.sensor addr: 72
s2.sensor addr: 73
# expect: 's1.sensor', 's2', 's2.sensor'
# expect: s1.sensor addr: 72
# expect: s2.sensor addr: 73
```

`s1.sensor` kept the `0x48` (72) default; `s2.sensor` carries the `0x49` (73) you
stated once — the whole point of `param` + `late()`: **the deviation is the only
thing that appears twice, and everything else is generated identically for each
instance.**

## Demand, provide, and interface families

A role says what it **needs** with `demand(iface, …)` and what it **supplies**
with `provide(iface, …)`. Both are *symbolic and typed*: a demand is "a uart" or
"power at 3.3 V," never a unit name or a pin. The regulator role in `lib_parts`
does both at once — it demands power on its input and provides power on the rail
it drives:

```python
class Ldo(Module):
    kind = "regulator"
    vin_volts = param(5.0)
    vout_volts = param(3.3)
    rail_name = param("+3V3")
    vin = demand("power", volts=late("vin_volts"))
    vout = provide("power", volts=late("vout_volts"), rail=late("rail_name"),
                   companions=("input_cap", "output_cap"))
```

Matching a demand to a provide is a **total, structural** check performed at
compose time: the engine compares interface family and parameters (a `power`
demand carries a contracted voltage), and every candidate pairing returns either
an *accept* with a proof or a *reject* with a reason — never a silent mismatch,
and never a runtime surprise. A `power` demand at 3.3 V against a 5 V rail is
rejected at elaboration, with the voltage stated in the reason. Emit
`intent_01_sensor_node` and read the resolved demands: the LDO bridges `VBUS`
(5 V demand) to `+3V3` (3.3 V provide), and the MCU provides `i2c_master`:

<!-- cwd: wyred-examples -->
<!-- pythonpath: wyred/src -->
```console
$ OUT=$(mktemp -d)
$ python3 -m wyred.emit --corpus-dir corpus --out "$OUT" >/dev/null
$ cd "$OUT"
$ python3 -c 'import json; d=json.load(open("intent_01_sensor_node.l1.json")); reg=[r for r in d["roles"] if r["id"]=="reg"][0]; print("reg demands: ", [(x["iface"], x["volts"]) for x in reg["demands"]]); print("reg provides:", [(x["iface"], x["rail"], x["volts"]) for x in reg["capabilities"]])'
reg demands:  [('power', 5.0)]
reg provides: [('power', '+3V3', 3.3)]
$ python3 -c 'import json; d=json.load(open("intent_01_sensor_node.l1.json")); mcu=[r for r in d["roles"] if r["id"]=="mcu"][0]; print("mcu provides:", [x["iface"] for x in mcu["capabilities"]])'
mcu provides: ['i2c_master']
$ python3 -c 'import json; d=json.load(open("intent_01_sensor_node.l1.json")); print("sensor.i2c ->", json.load(open("intent_01_sensor_node.records.json"))["resolutions"]["sensor_a.i2c"])'
sensor.i2c -> bus:I2C0
# expect: [('power', 5.0)]
# expect: [('power', '+3V3', 3.3)]
# expect: ['i2c_master']
# expect: sensor.i2c -> bus:I2C0
```

The MCU declares `i2c_master`, yet the sensor demanded plain `i2c` — and the two
matched. That is the **interface-family** rule: a provider satisfies a demand
when its iface is the same string *or* a qualified member of the family, so
`i2c_master` provides `i2c` and `uart_bitbang` provides `uart`. Families let a
concrete provider stand in for an abstract need without either side naming the
other.

Families also create the possibility of *ambiguity*, and the engine's response
to ambiguity is the interesting part. `intent_05b_nonequivalent` puts two
`uart`-family providers in one design — the MCU's hardware UART pool and a
bit-banged GPIO role:

```python
class BitBangUart(Module):
    kind = "gpio_bitbang"
    txrx = provide("uart_bitbang")   # uart-family, but NOT pool-equivalent
```

Both can satisfy the peripheral's `demand("uart")`, and no pool declares them
interchangeable, so **the engine refuses to guess.** It allocates nothing for
that demand and emits an *escalation* carrying an UNSAT-core-style explanation —
which candidates conflict and what minimal relaxation resolves it:

<!-- cwd: wyred-examples -->
<!-- pythonpath: wyred/src -->
```console
$ OUT=$(mktemp -d)
$ python3 -m wyred.emit --corpus-dir corpus --out "$OUT" >/dev/null
$ cd "$OUT"
$ python3 -c 'import json; e=json.load(open("intent_05b_nonequivalent.l1.json"))["escalations"][0]; print("code:", e["code"]); print("msg: ", e["msg"]); [print("  -", c) for c in e["conflict"]]; print("relax:", e["relaxation"])'
code: AMBIGUOUS_NONEQUIV
msg:  demand 'periph.uart' is satisfiable by 2 non-equivalent provider classes; the engine refuses to guess
  - periph.uart demands 'uart' (qty 1)
  - pool 'mcu.uarts' provides it (3 unit(s); 'uart' provides 'uart')
  - role 'bitbang' capability provides it ('uart_bitbang' provides 'uart')
  - the 2 candidate classes are not declared equivalent (no single pool spans them) and no selection policy or default is declared
relax: declare default=<candidate> on demand 'periph.uart' (the policy), or pin one provider via a layer-2 refinement
# expect: AMBIGUOUS_NONEQUIV
# expect: the engine refuses to guess
# expect: 'uart_bitbang' provides 'uart'
# expect: pin one provider via a layer-2 refinement
```

Read the conflict list: both candidates carry their family proof (`'uart'
provides 'uart'`, `'uart_bitbang' provides 'uart'`), and the escalation names the
exact ways out — declare a default (a policy), or pin one provider in a layer-2
refinement. This is the difference between *ambiguity among declared-equivalent
pool units* (an allocation the solver makes silently — see
[Authoring II](allocation-lifecycle.md#pools-and-symbolic-allocation)) and
*ambiguity across non-equivalent classes* (an escalation the author must
resolve). The escalation codes are the oracle's vocabulary, not this page's; the
[audit finding-code catalog](../members/wyred-audit/finding-codes.md) is where
each one is defined.

## Rails, grounds, bonds, and buses

The declarations above live on *roles*. The **connectivity primitives** live on
the board (or on any composite that owns a scope): `rail`, `ground`, `bond`, and
`bus`. `intent_01_sensor_node` declares three of the four:

```python
class SensorNode(Module, intent="intent_01_sensor_node"):
    expected_l1 = ()
    vbus = rail("VBUS", 5.0)
    v33 = rail("+3V3", 3.3)
    gnd = ground("GND")
    i2c0 = bus("I2C0", "i2c", companions=("i2c_pullup_pair",),
               i2c_speed="fast")   # the lever: fast-mode pull-up values
    supply = use(Supply, volts=5.0, rail_name="VBUS")
    reg = use(Ldo)                  # 5 V in -> 3.3 V on +3V3
    mcu = use(I2cMcu)
    sensor_a = use(TempSensor)      # default addr 0x48
    sensor_b = use(TempSensor, addr=0x49)
```

- **`rail(name, volts)`** is a scoped power rail, *functionally* named in design
  vocabulary — `"+3V3"`, `"VBUS"`, `"VIN"`, KiCad-style, never a part pin name
  like `VCC`. Rails are scoped: a composite can bring its own, and a demand
  resolves to the nearest compatible rail in scope.
- **`ground(name, role=…)`** is one unified 0 V return, partitioned by *role*
  tags (analog / digital / power / reference), never split into separate nets.
- **`bus(name, iface, …)`** is a shared multi-drop interface instance; demands
  attach by naming it, and per-`(bus, address)` uniqueness is an intent-level
  static check (a duplicate I2C address is caught at layer 1 — that is exactly
  `intent_03_addr_collision`'s `ADDR_COLLISION`). Extra keyword attributes such
  as `i2c_speed="fast"` are **levers, not wires**: knobs the engine reads
  downstream, here to size the bus's pull-ups.

Emit and read the board's connectivity — rails, the single ground, and the bus
with its lever and companion carried as attributes:

<!-- cwd: wyred-examples -->
<!-- pythonpath: wyred/src -->
```console
$ OUT=$(mktemp -d)
$ python3 -m wyred.emit --corpus-dir corpus --out "$OUT" >/dev/null
$ cd "$OUT"
$ python3 -c 'import json; d=json.load(open("intent_01_sensor_node.l1.json")); print("rails:  ", [(r["name"], r["volts"]) for r in d["rails"]]); print("grounds:", [g["name"] for g in d["grounds"]]); print("buses:  ", [(b["name"], b["iface"], b["attrs"]) for b in d["buses"]])'
rails:   [('VBUS', 5.0), ('+3V3', 3.3)]
grounds: ['GND']
buses:   [('I2C0', 'i2c', {'companions': ['i2c_pullup_pair'], 'i2c_speed': 'fast'})]
# expect: [('VBUS', 5.0), ('+3V3', 3.3)]
# expect: grounds: ['GND']
# expect: 'i2c_speed': 'fast'
```

The bus is *declared* at layer 1 as one named interface; it *expands* into nets
(`I2C0` → `I2C0_SCL` / `I2C0_SDA`) only at layer 2 — [Getting
started](../getting-started/index.md#read-the-artifacts) shows that expansion,
and this page stays on the declaration.

The fourth primitive, **`bond`**, is the one the 01–06 intents never need, so
this section borrows `intent_08_three_phase_bridge` — a BLDC driver whose power
island brings its own `VBUS48` / `+12V` rails and a power-return ground, then
ties that return to signal ground at a named star point:

```python
class ThreePhaseBridge(Module):
    kind = "three_phase_bridge"
    vbus48 = rail("VBUS48", 48.0)
    v12 = rail("+12V", 12.0)
    pgnd = ground("PGND", role="power")   # the island's power-return ground
    bus_src = use(Supply, volts=48.0, rail_name="VBUS48")
    drv_src = use(Supply, volts=12.0, rail_name="+12V")
    # ... three half-bridges resolve against these island rails ...


class BldcDrive(Module, intent="intent_08_three_phase_bridge"):
    expected_l1 = ()
    v33 = rail("+3V3", 3.3)
    gnd = ground("GND")
    star = bond("star1", "GND", "PGND")   # authored star point — never implicit
    supply = use(Supply)
    mcu = use(PwmMcu)
    drive = use(ThreePhaseBridge)
```

`bond(name, *joins)` is a **first-class, authored net-tie** joining ground names.
This is the deliberate rule that makes it necessary: *grounds are never merged
implicitly.* Two grounds at the same nominal 0 V stay separate nets — the power
return `PGND` and the signal ground `GND` become one node only because you wrote
the `star1` bond. Emit and read both the scoped power ground and the bond:

<!-- cwd: wyred-examples -->
<!-- pythonpath: wyred/src -->
```console
$ OUT=$(mktemp -d)
$ python3 -m wyred.emit --corpus-dir corpus --out "$OUT" >/dev/null
$ cd "$OUT"
$ python3 -c 'import json; d=json.load(open("intent_08_three_phase_bridge.l1.json")); print("grounds:", json.dumps(d["grounds"])); print("bonds:  ", json.dumps(d["bonds"]))'
grounds: [{"name": "GND"}, {"name": "PGND", "role": "power", "scope": "drive"}]
bonds:   [{"joins": ["GND", "PGND"], "name": "star1"}]
# expect: "name": "PGND", "role": "power"
# expect: "joins": ["GND", "PGND"]
# expect: "name": "star1"
```

`PGND` carries `role: "power"` and a `scope: "drive"` — it was declared inside
the `drive` composite, so its identity is namespaced by that path the same way
role ids are. The bond records exactly the two names it joins, and nothing joins
that you did not write.

## Companions and provenance

Look again at the declarations above and you will see a recurring keyword:
`companions=(…)`. A companion is a **support part the engine will generate from a
declaration** — decoupling on a power demand, input/output caps on a regulator's
output, pull-ups on a fast I2C bus, load caps on a crystal. You declare the
*hole* at layer 1; the layer-2 elaborator fills it. `lib_parts`' MCU and crystal
each declare theirs:

```python
class Mcu(Module):
    kind = "mcu"
    supply_volts = param(3.3)
    pwr = demand("power", volts=late("supply_volts"),
                 companions=("decoupling_cap",))

class Crystal(Module):
    kind = "crystal"
    osc = provide("oscillator", companions=("load_cap", "load_cap"))
```

The crystal declares *two* `load_cap` companions because a two-pin crystal takes
two load capacitors — the declaration is the count. `intent_04_oscillator`
composes an MCU that demands `oscillator` with a `Crystal` that provides it, and
nothing else:

```python
class ClockedMcu(Mcu):
    osc = demand("oscillator")

class McuWithClock(Module, intent="intent_04_oscillator"):
    expected_l1 = ()
    v33 = rail("+3V3", 3.3)
    gnd = ground("GND")
    supply = use(Supply)
    mcu = use(ClockedMcu)
    xtal = use(Crystal)
```

The companions are carried on the layer-1 declaration, then generated into the
BOM with a **`derived` note that cites the declaration that produced each one** —
this is *provenance*, the rule that nothing the engine emits appears without a
reason it can name. Emit and read the crystal's declared companions, then the
generated parts they became:

<!-- cwd: wyred-examples -->
<!-- pythonpath: wyred/src -->
```console
$ OUT=$(mktemp -d)
$ python3 -m wyred.emit --corpus-dir corpus --out "$OUT" >/dev/null
$ cd "$OUT"
$ python3 -c 'import json; d=json.load(open("intent_04_oscillator.l1.json")); xtal=[r for r in d["roles"] if r["id"]=="xtal"][0]; print("xtal capability companions:", xtal["capabilities"][0]["attrs"]["companions"])'
xtal capability companions: ['load_cap', 'load_cap']
$ python3 -c 'import json; b=json.load(open("intent_04_oscillator.bom.json")); print("authored:", b["authored_total"], "generated:", b["generated_total"]); [print(rd, "->", note) for li in b["line_items"] if not li.get("authored", True) for rd,note in sorted(li["derived"].items())]'
authored: 3 generated: 3
C1 -> decoupling for mcu.pwr
C2 -> load cap 0 for xtal: 2*(CL-Cstray) = 2*(12.5-2.5) = 20pF
C3 -> load cap 1 for xtal: 2*(CL-Cstray) = 2*(12.5-2.5) = 20pF
```

Three authored roles, three generated parts, and **every generated part names
its cause**: `C1` is the MCU's decoupling, `C2` / `C3` are the crystal's two load
caps — carrying not just *which* declaration produced them but the value the
engine computed (`2*(CL-Cstray)`). The same mechanism turns the I2C bus's
`i2c_speed="fast"` lever into two sized pull-ups with a `derived` note naming the
lever, which [Getting
started](../getting-started/index.md#bomjson-what-it-costs) reads on a live
board.

!!! info "Declared at layer 1, valued at layer 2"
    Companions are the demand-driven generation hook: the declaration is where
    the *hole* is stated (and it rides in the `l1` artifact), but the part, its
    quantity, and its `derived` value are computed by the layer-2 elaborator and
    appear in the `bom`. That split is why a layer-1 read shows companion
    *names* and a BOM read shows companion *parts* — two views of one
    declaration. The `bom`'s field-by-field contract, including the `derived`
    note, is the [emitted-artifacts reference](../members/wyred/artifacts.md),
    not this page.

## Where to next

- **[Authoring II — allocation & lifecycle](allocation-lifecycle.md)** — pools
  and symbolic allocation, refinements (pin/bind), locks and baselines, and ECO
  vs fork, all over the vocabulary you just wrote.
- **[Getting started](../getting-started/index.md)** — these same primitives on
  one board, emitted and gated end to end.
- **[The workflow guide](../workflow/index.md)** — intent → emit → gate → audit
  → export, and what each stage proves.
- **[Emitted artifacts](../members/wyred/artifacts.md)** — the field-by-field
  shape of `l1`, `bom`, and the rest.
- **[Concepts & glossary](../concepts/index.md)** and the
  [artifact-kind index](../members/wyred-contract/artifact-kinds.md) — the
  two-layer model and the map from each kind to its schema.
