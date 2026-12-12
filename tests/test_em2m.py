"""The EM2M register map and word order."""

from __future__ import annotations

import pytest
from modbus_connection.mock import MockModbusUnit

from selec_em_modbus import EM2M, SelecValidationError

from .conftest import EM2M_ENERGY, EM2M_LIVE, seed_em4m


async def test_live_values(em2m: EM2M) -> None:
    report = await em2m.async_update_live()

    assert report.updated == {"live"}
    assert em2m.live.active_power == 1.234
    assert em2m.live.voltage == 229.7
    assert em2m.live.current == 5.45
    assert em2m.live.power_factor == 0.986
    assert em2m.frequency == 49.98


async def test_every_float_decodes_to_the_seeded_value(em2m: EM2M) -> None:
    await em2m.async_update_live()
    await em2m.async_update_energy()

    for component, seeded in ((em2m.live, EM2M_LIVE), (em2m.energy, EM2M_ENERGY)):
        for name, resolved in component.resolved_fields.items():
            assert getattr(component, name) == pytest.approx(
                seeded[resolved.address], abs=1e-3
            ), name


async def test_energy_values(em2m: EM2M) -> None:
    report = await em2m.async_update_energy()

    assert report.updated == {"energy", "settings"}
    assert em2m.energy.import_active_energy == 3456.78
    assert em2m.energy.max_demand_active_power == 2.345
    # 276 V at 100 A.
    assert EM2M.max_power == 27.6


async def test_reads_per_poll(em2m: EM2M, mock_modbus_unit: MockModbusUnit) -> None:
    await em2m.async_update_live()
    await em2m.async_update_energy()

    assert [
        (event.register_type, event.address, event.count)
        for event in mock_modbus_unit.read_events
    ] == [
        ("holding", 13, 1),  # setup: does the meter serve its settings
        ("input", 14, 14),  # live
        ("input", 0, 34),  # energy and max demand in one block
        ("holding", 13, 1),  # settings
    ]


async def test_validate_rejects_an_em4m(mock_modbus_unit: MockModbusUnit) -> None:
    seed_em4m(mock_modbus_unit)
    meter = EM2M(mock_modbus_unit)

    with pytest.raises(SelecValidationError):
        await meter.async_validate()


async def test_backlight_setting(em2m: EM2M, mock_modbus_unit: MockModbusUnit) -> None:
    await em2m.async_update_energy()
    assert em2m.settings is not None
    assert em2m.settings.backlight_off == 30

    await em2m.async_write_setting("settings", "backlight_off", 0)

    assert mock_modbus_unit.holding[13] == 0
    assert em2m.settings.backlight_off == 0


def test_meter_keeps_the_line_quiet_around_its_requests(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    EM2M(mock_modbus_unit)

    assert mock_modbus_unit.message_spacing == 0.2
    assert mock_modbus_unit.required_timeout == 2.0
