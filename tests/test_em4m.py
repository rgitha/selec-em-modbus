"""The EM4M register map, word order, setup and DG split."""

from __future__ import annotations

import pytest
from modbus_connection import (
    IllegalDataAddressError,
    ModbusExceptionError,
    ModbusTimeoutError,
)
from modbus_connection.mock import MockModbusUnit

from selec_em_modbus import (
    EM4M,
    Em4mInputTerminals,
    Em4mWiring,
    SelecValidationError,
    SelecWriteError,
)

from .conftest import EM4M_ENERGY, EM4M_LIVE, seed_em4m


def take_reads(unit: MockModbusUnit) -> list[str]:
    """The reads since the last call, in the order they were sent."""
    reads = [
        f"{event.register_type} {event.address} +{event.count}"
        for event in unit.read_events
    ]
    unit.read_events.clear()
    return reads


async def test_live_values(em4m: EM4M) -> None:
    report = await em4m.async_update_live()

    assert report.updated == {"live"}
    assert report.complete
    assert em4m.live.voltage_l1_n == 231.2
    assert em4m.live.voltage_l3_l1 == 401.8
    assert em4m.live.current_l1 == 12.345
    assert em4m.live.active_power_total == 6.877
    assert em4m.live.power_factor_average == 0.957
    assert em4m.frequency == 50.02
    assert em4m.dg_running is False


async def test_every_float_decodes_to_the_seeded_value(em4m: EM4M) -> None:
    await em4m.async_update_live()
    await em4m.async_update_energy()

    for component, seeded in ((em4m.live, EM4M_LIVE), (em4m.energy, EM4M_ENERGY)):
        for name, resolved in component.resolved_fields.items():
            if resolved.address in seeded:
                assert getattr(component, name) == pytest.approx(
                    seeded[resolved.address], abs=1e-3
                ), name


async def test_energy_values(em4m: EM4M) -> None:
    report = await em4m.async_update_energy()

    assert report.updated == {"energy", "settings", "terminals"}
    assert em4m.energy.mains_active_energy == 1234.12
    assert em4m.energy.dg_active_energy == 56.78
    assert em4m.energy.max_demand_active_power == 9.876
    assert em4m.energy.apparent_energy_l3 == 499.45


async def test_setup_reads_word_order_and_serial(em4m: EM4M) -> None:
    await em4m.async_ensure_setup()
    assert em4m.word_order == "big"
    assert em4m.serial_number == "00A1B2C3"
    # The settings come with the energy poll.
    assert em4m.wiring is None

    await em4m.async_update_energy()
    assert em4m.wiring is Em4mWiring.THREE_PHASE_FOUR_WIRE
    assert em4m.dual_source is True
    assert em4m.settings is not None
    assert em4m.settings.backlight_off == 60
    assert em4m.terminals is not None
    assert em4m.terminals.input_terminals is Em4mInputTerminals.BOTTOM
    assert em4m.serial_number == "00A1B2C3"


def test_max_power() -> None:
    # Three phases of 285 V at 100 A.
    assert EM4M.max_power == 85.5


async def test_cdab_meter_is_read_little_endian(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    seed_em4m(mock_modbus_unit, word_order="little")
    meter = EM4M(mock_modbus_unit)

    await meter.async_update_live()

    assert meter.word_order == "little"
    assert meter.live.voltage_l1_n == 231.2
    assert meter.frequency == 50.02


async def test_forced_word_order_skips_the_setting(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    seed_em4m(mock_modbus_unit, word_order="little")
    mock_modbus_unit.holding[70] = 1  # claims ABCD, but the floats say otherwise
    meter = EM4M(mock_modbus_unit, word_order="little")

    await meter.async_update_live()

    assert meter.live.voltage_l1_n == 231.2


async def test_meter_without_endianness_register_reads_big_endian(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    seed_em4m(mock_modbus_unit)
    mock_modbus_unit.fail_read(70, IllegalDataAddressError())
    meter = EM4M(mock_modbus_unit)

    await meter.async_update_live()

    assert meter.word_order == "big"
    assert meter.live.voltage_l1_n == 231.2


async def test_meter_without_settings_still_polls(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    seed_em4m(mock_modbus_unit)
    mock_modbus_unit.fail_read(4, IllegalDataAddressError())
    meter = EM4M(mock_modbus_unit)

    await meter.async_update_live()
    assert meter.live.voltage_l1_n == 231.2

    report = await meter.async_update_energy()
    assert report.updated == {"energy", "terminals"}
    assert set(report.failed) == {"settings"}
    assert meter.dual_source is None
    assert meter.wiring is None


async def test_silent_meter_retries_setup(mock_modbus_unit: MockModbusUnit) -> None:
    seed_em4m(mock_modbus_unit, word_order="little")
    mock_modbus_unit.fail_requests(ModbusTimeoutError())
    meter = EM4M(mock_modbus_unit)

    with pytest.raises(ModbusTimeoutError):
        await meter.async_update_live()

    mock_modbus_unit.fail_requests(None)
    await meter.async_update_live()

    assert meter.word_order == "little"
    assert meter.live.voltage_l1_n == 231.2


@pytest.mark.parametrize(
    ("dg_running", "grid", "dg"),
    [(False, 6.877, 0.0), (True, 0.0, 6.877)],
    ids=["on_mains", "on_dg"],
)
async def test_power_split_by_dg_state(
    mock_modbus_unit: MockModbusUnit, dg_running: bool, grid: float, dg: float
) -> None:
    seed_em4m(mock_modbus_unit, dg_running=dg_running)
    meter = EM4M(mock_modbus_unit)

    await meter.async_update_live()

    assert meter.dg_running is dg_running
    assert meter.grid_power == grid
    assert meter.dg_power == dg


async def test_power_split_unknown_before_a_poll(em4m: EM4M) -> None:
    assert em4m.grid_power is None
    assert em4m.dg_power is None


async def test_dg_flag_reads_bit_zero(mock_modbus_unit: MockModbusUnit) -> None:
    seed_em4m(mock_modbus_unit)
    mock_modbus_unit.input[0x2C6] = 0x0003
    meter = EM4M(mock_modbus_unit)

    await meter.async_update_live()

    assert meter.dg_running is True


async def test_reads_per_poll(em4m: EM4M, mock_modbus_unit: MockModbusUnit) -> None:
    await em4m.async_ensure_setup()
    assert take_reads(mock_modbus_unit) == ["holding 70 +1", "input 684 +2"]

    await em4m.async_update_live()
    assert take_reads(mock_modbus_unit) == ["input 0 +58", "input 710 +1"]

    await em4m.async_update_energy()
    assert take_reads(mock_modbus_unit) == [
        "input 58 +56",
        "holding 4 +12",
        "holding 46 +1",
    ]


async def test_validate_accepts_an_em4m(em4m: EM4M) -> None:
    await em4m.async_validate()


async def test_validate_rejects_an_em2m(mock_modbus_unit: MockModbusUnit) -> None:
    from .conftest import seed_em2m

    seed_em2m(mock_modbus_unit)
    meter = EM4M(mock_modbus_unit)

    with pytest.raises(SelecValidationError):
        await meter.async_validate()


async def test_energy_poll_reads_the_settings(
    em4m: EM4M, mock_modbus_unit: MockModbusUnit
) -> None:
    await em4m.async_ensure_setup()
    mock_modbus_unit.holding[4] = 1  # changed on the front panel
    mock_modbus_unit.holding[46] = 1

    report = await em4m.async_update_energy()

    assert report.updated == {"energy", "settings", "terminals"}
    assert em4m.wiring is Em4mWiring.THREE_PHASE_THREE_WIRE
    assert em4m.terminals is not None
    assert em4m.terminals.input_terminals is Em4mInputTerminals.TOP


@pytest.mark.parametrize(
    ("component", "field", "value", "address"),
    [
        ("settings", "wiring", Em4mWiring.SINGLE_PHASE_L2, 4),
        ("settings", "dual_source", 0, 11),
        ("settings", "backlight_off", 7200, 15),
        ("terminals", "input_terminals", Em4mInputTerminals.TOP, 46),
    ],
)
async def test_write_setting(
    em4m: EM4M,
    mock_modbus_unit: MockModbusUnit,
    component: str,
    field: str,
    value: int,
    address: int,
) -> None:
    await em4m.async_ensure_setup()

    await em4m.async_write_setting(component, field, value)

    assert mock_modbus_unit.holding[address] == int(value)
    assert getattr(getattr(em4m, component), field) == value


@pytest.mark.parametrize(
    ("field", "value"),
    [("wiring", 5), ("dual_source", 2), ("backlight_off", 7201)],
)
async def test_write_rejects_a_value_out_of_range(
    em4m: EM4M, mock_modbus_unit: MockModbusUnit, field: str, value: int
) -> None:
    await em4m.async_ensure_setup()
    writes: list[object] = []
    mock_modbus_unit.on_write(writes.append)

    with pytest.raises(ValueError, match=str(value)):
        await em4m.async_write_setting("settings", field, value)
    assert writes == []


async def test_write_the_meter_ignores(
    em4m: EM4M, mock_modbus_unit: MockModbusUnit
) -> None:
    await em4m.async_ensure_setup()
    # The meter acknowledges the write but keeps its old value.
    mock_modbus_unit.on_write(lambda event: mock_modbus_unit.holding.update({11: 1}))

    with pytest.raises(SelecWriteError, match="dual_source = 0, meter reads 1"):
        await em4m.async_write_setting("settings", "dual_source", 0)


async def test_write_the_meter_refuses(
    em4m: EM4M, mock_modbus_unit: MockModbusUnit
) -> None:
    await em4m.async_ensure_setup()
    mock_modbus_unit.fail_write(15, IllegalDataAddressError())

    with pytest.raises(ModbusExceptionError):
        await em4m.async_write_setting("settings", "backlight_off", 10)


async def test_write_to_a_block_the_meter_lacks(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    seed_em4m(mock_modbus_unit)
    mock_modbus_unit.fail_read(46, IllegalDataAddressError())
    meter = EM4M(mock_modbus_unit)
    await meter.async_ensure_setup()

    # The meter's refusal comes back as a Modbus error.
    with pytest.raises(IllegalDataAddressError):
        await meter.async_write_setting("terminals", "input_terminals", 1)


def test_meter_keeps_the_line_quiet_around_its_requests(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    EM4M(mock_modbus_unit)

    assert mock_modbus_unit.message_spacing == 0.1
    assert mock_modbus_unit.required_timeout == 2.0
