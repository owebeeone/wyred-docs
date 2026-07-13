"""My first board — a sensor node, trimmed from the corpus's intent_01.

A 5 V input rail (VBUS) feeds an LDO down to +3V3; an I2C-master MCU and one
addressed temperature sensor share a fast-mode I2C bus. This is layer 1 only:
no part numbers, no pins, no allocations — those are the engine's job, not
mine. `expected_l1 = ()` is my assertion that this intent is clean at layer 1.
"""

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
