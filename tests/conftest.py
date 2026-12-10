"""Fixtures: Selec meters on modbus-connection's in-memory mock backend."""

from __future__ import annotations

from collections.abc import Mapping

import pytest
from modbus_connection import WordOrder
from modbus_connection.encode import encode_float32
from modbus_connection.mock import MockModbusUnit

from selec_em_modbus import EM2M, EM4M

# Readings from a three-phase meter on mains, by input register.
EM4M_LIVE: dict[int, float] = {
    0x00: 231.2,  # V1N
    0x02: 229.8,  # V2N
    0x04: 232.5,  # V3N
    0x06: 231.17,  # average LN
    0x08: 399.9,  # V12
    0x0A: 400.6,  # V23
    0x0C: 401.8,  # V31
    0x0E: 400.77,  # average LL
    0x10: 12.345,  # I1
    0x12: 8.21,  # I2
    0x14: 10.5,  # I3
    0x16: 10.352,  # average current
    0x18: 2.731,  # kW1
    0x1A: 1.802,  # kW2
    0x1C: 2.344,  # kW3
    0x1E: 0.512,  # kVAr1
    0x20: 0.301,  # kVAr2
    0x22: 0.402,  # kVAr3
    0x24: 2.854,  # kVA1
    0x26: 1.887,  # kVA2
    0x28: 2.441,  # kVA3
    0x2A: 6.877,  # total kW
    0x2C: 1.215,  # total kVAr
    0x2E: 7.182,  # total kVA
    0x30: 0.957,  # PF1
    0x32: 0.955,  # PF2
    0x34: 0.96,  # PF3
    0x36: 0.957,  # average PF
    0x38: 50.02,  # frequency
}

EM4M_ENERGY: dict[int, float] = {
    0x3A: 1234.12,  # mains kWh
    0x3C: 210.5,  # mains kVArh
    0x3E: 1290.33,  # mains kVAh
    0x40: 56.78,  # DG kWh
    0x42: 9.1,  # DG kVArh
    0x44: 60.02,  # DG kVAh
    0x46: 9.876,  # max demand kW
    0x48: 2.1,  # max demand kVAr
    0x4A: 10.2,  # max demand kVA
    0x4C: 410.1,  # import kWh1
    0x4E: 400.2,  # import kWh2
    0x50: 480.6,  # import kWh3
    0x52: 0.0,  # export kWh1
    0x54: 0.0,  # export kWh2
    0x56: 0.0,  # export kWh3
    0x58: 1290.9,  # total import kWh
    0x5A: 0.0,  # total export kWh
    0x5C: 70.1,  # import kVArh1
    0x5E: 65.2,  # import kVArh2
    0x60: 84.3,  # import kVArh3
    0x62: 0.0,  # export kVArh1
    0x64: 0.0,  # export kVArh2
    0x66: 0.0,  # export kVArh3
    0x68: 219.6,  # total import kVArh
    0x6A: 0.0,  # total export kVArh
    0x6C: 430.4,  # kVAh1
    0x6E: 420.5,  # kVAh2
    0x70: 499.45,  # kVAh3
}

EM2M_LIVE: dict[int, float] = {
    0x0E: 1.234,  # active power
    0x10: 0.21,  # reactive power
    0x12: 1.252,  # apparent power
    0x14: 229.7,  # voltage
    0x16: 5.45,  # current
    0x18: 0.986,  # power factor
    0x1A: 49.98,  # frequency
}

EM2M_ENERGY: dict[int, float] = {
    0x00: 3456.78,  # total kWh
    0x02: 3456.78,  # import kWh
    0x04: 0.0,  # export kWh
    0x06: 400.1,  # total kVArh
    0x08: 400.1,  # import kVArh
    0x0A: 0.0,  # export kVArh
    0x0C: 3501.2,  # kVAh
    0x1C: 2.345,  # max demand kW
    0x1E: 0.4,  # max demand kVAr
    0x20: 2.4,  # max demand kVA
}

EM4M_SERIAL = 0x00A1B2C3


def floats(values: Mapping[int, float], word_order: WordOrder) -> dict[int, list[int]]:
    """Encode each float into its two registers in ``word_order``."""
    return {
        address: encode_float32(value, word_order=word_order)
        for address, value in values.items()
    }


def seed_em4m(
    unit: MockModbusUnit,
    *,
    word_order: WordOrder = "big",
    dg_running: bool = False,
    dual_source: bool = True,
) -> None:
    """Load an EM4M's registers onto ``unit`` in ``word_order``."""
    unit.input.update(floats(EM4M_LIVE, word_order))
    unit.input.update(floats(EM4M_ENERGY, word_order))
    unit.input[0x2AC] = [EM4M_SERIAL >> 16, EM4M_SERIAL & 0xFFFF]
    unit.input[0x2C6] = int(dg_running)
    unit.holding[4] = 0  # 3P4W
    unit.holding[11] = int(dual_source)
    unit.holding[15] = 60  # backlight off after a minute
    unit.holding[46] = 0  # supply on the bottom terminals
    unit.holding[70] = 1 if word_order == "big" else 0


def seed_em2m(unit: MockModbusUnit) -> None:
    """Load an EM2M's registers onto ``unit``; its floats are word-swapped."""
    unit.input.update(floats(EM2M_LIVE, "little"))
    unit.input.update(floats(EM2M_ENERGY, "little"))
    unit.holding[13] = 30  # backlight off after 30 s


@pytest.fixture
def em4m(mock_modbus_unit: MockModbusUnit) -> EM4M:
    """A big-endian EM4M on mains."""
    seed_em4m(mock_modbus_unit)
    return EM4M(mock_modbus_unit)


@pytest.fixture
def em2m(mock_modbus_unit: MockModbusUnit) -> EM2M:
    """An EM2M."""
    seed_em2m(mock_modbus_unit)
    return EM2M(mock_modbus_unit)
