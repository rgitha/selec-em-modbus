# selec-em-modbus

Read Selec energy meters over Modbus, as typed Python objects rather than
register numbers.

The library maps the meters' register sets onto
[modbus-connection](https://github.com/home-assistant-libs/modbus-connection)'s device model:
you hand it a `ModbusUnit`, poll it, and read values as attributes. It owns no
connection and no I/O policy: the caller does. Many meters on one RS485 bus
share one connection, each as its own unit.

## Supported devices

**`EM4M`** reads the EM4M-3P-C-100A three-phase, dual-source (mains and DG)
meter: per-phase and average voltages, currents, active, reactive and apparent
power, power factor, frequency, DG sensing, mains and DG energy, per-phase
import and export energy, maximum demand and the serial number.

Setup, run by the first poll, reads the meter's float word order from holding
register 40070 (ABCD or CDAB) and its serial number. A meter that refuses the
word order register is read big-endian (ABCD).

**`EM2M`** reads the EM2M-1P-C-100A single-phase meter: active, reactive and
apparent power, voltage, current, power factor, frequency, energy and maximum
demand. Its floats are always word-swapped (CDAB), as the sheet specifies.

## Line timing

Each meter asks its connection for quiet on the line before and after its
requests (`message_spacing`); the connection keeps the longer of the two
meters' gaps between one exchange and the next.

- The EM4M takes a request straight after its own reply. It keeps 100 ms
  (`MESSAGE_SPACING`).
- An EM2M misses any request that comes within about 30 ms of its own reply,
  and after an EM2M's reply the next request to another meter is less reliable
  until about 200 ms. It keeps 200 ms.

Measured on a 9600 baud line with one EM4M and three EM2Ms: with 200 ms one
request in about 80 went unanswered after an EM2M's reply, against about one in
ten at 30 ms. An EM2M live poll then takes about 0.3 s of the line and an EM4M
live poll about 0.45 s, so three EM2Ms and an EM4M all polled every 2 s keep it
about two thirds busy; slower EM2M polling leaves more room.

Each meter also asks its connection for a 2 s reply timeout
(`REPLY_TIMEOUT`). The meters answer within about 0.3 s, and an unanswered
request holds the line until the timeout runs out. modbus-connection uses the
longest timeout any device on the connection asks for, so a slower device
sharing it still gets its own; and it can only lengthen the timeout of a link
that is already open, so the 2 s takes effect from when the link next opens.

## Live and energy groups

Each meter is polled in two groups, so a caller can read them on different
schedules:

- `async_update_live()` reads what changes from second to second: voltage,
  current, power, power factor, frequency and DG state.
- `async_update_energy()` reads the cumulative counters, maximum demand and the
  settings.

On an EM4M, a live poll is two requests (the float block and the DG flag) and
an energy poll is three (the counters, 40004-40015 and 40046). On an EM2M, each
poll is one request plus 40013 with the energy poll.

## Settings

The meters' settings are components of their own, read with each energy poll
and written with `async_write_setting(component, field, value)`. A write is
read back, and `SelecWriteError` is raised if the meter keeps another value.

| Setting | EM4M | EM2M |
|---|---|---|
| `wiring`: 3P4W, 3P3W, 1P2W on L1, L2 or L3 | `settings`, 40004 | |
| `dual_source`: tell mains from DG by the DG input (0 or 1) | `settings`, 40011 | |
| `backlight_off`: seconds to backlight off, 0-7200 (0 keeps it on) | `settings`, 40015 | `settings`, 40013 |
| `input_terminals`: supply in at the bottom or top | `terminals`, 40046 | |

```python
await meter.async_write_setting("settings", "backlight_off", 600)
```

Every meter has its settings blocks; one the meter refuses lands in the energy
poll's `failed`, like any other read that fails. The line settings (baud rate, parity and stop bits) are not covered:
they are set on the front panel, together with the bus.

## Energy counters

Energy is reported as the registers read, as the meter's display shows it. A
register wraps from 99999.99 to 0, and a reset from the meter's menu or over
Modbus clears it. The sheets list rollover counters, but leave unclear what they
count and whether a reset clears them, so they are not read.

`max_power` gives the most power a model can measure (rated voltage times Imax,
in kW). An energy counter cannot move faster than that, so a caller can tell a
reset or a wrap from an ordinary fall, such as a net counter during export:

```python
hours = elapsed.total_seconds() / 3600
if previous - current > meter.max_power * hours + 1:
    ...  # reset or wrap
```

## DG power split

The EM4M attributes energy to the DG while its DG sensing input is active, but
reports one set of power readings. `grid_power` and `dg_power` split the total
active power by the DG state: on mains, all of it is grid power; while the DG
runs, all of it is DG power.

## Usage

```python
import asyncio

from modbus_connection import ModbusSerialParams
from modbus_connection.tmodbus import ModbusConnection
from selec_em_modbus import EM2M, EM4M


async def main() -> None:
    connection = ModbusConnection(
        ModbusSerialParams(device="/dev/ttyUSB0", baudrate=9600)
    )
    try:
        mains = EM4M(connection.for_unit(10))
        ups = EM2M(connection.for_unit(11))
        await mains.async_validate()

        await mains.async_update_live()
        await mains.async_update_energy()
        await ups.async_update_live()

        print("Mains voltage L1:", mains.live.voltage_l1_n, "V")
        print("Mains power:", mains.live.active_power_total, "kW")
        print("Grid power:", mains.grid_power, "kW")
        print("DG power:", mains.dg_power, "kW")
        print("Grid energy:", mains.energy.mains_active_energy, "kWh")
        print("UPS power:", ups.live.active_power, "kW")
    finally:
        await connection.close()


asyncio.run(main())
```

`async_validate()` reads the live group once and checks the frequency is
within 40-70 Hz, which catches the wrong model or unit id before setup
completes. It raises `SelecValidationError` otherwise.

## Datasheet notes

- The EM4M sheet labels 30058, 30060 and 30062 all "Total Net kVAh (MAINS)".
  They are read as the mains kWh, kVArh and kVAh, matching the DG set at
  30064-30068.
- The sheets do not state units. Power is read as kW, kvar and kVA, and energy
  as kWh, kvarh and kVAh, which match the meters' displays.
- DG sensing (30710) is read as the low bit of the register.
- The serial number (30684) is read as a 32-bit value and printed as hex.
- Mains energy (30058 to 30062) is the meter's energy while the DG is off,
  which is grid energy. The fields keep the sheet's "mains" names.
- The rollover counters (31149 to 31173 on the EM4M, 30149 to 30155 on the
  EM2M) are not read; see Energy counters.

## Checking a real meter

`script/query.py` reads a meter once and prints every value:

```bash
uv run script/query.py /dev/ttyUSB0 --transport serial --model em4m --unit 10
```

```bash
uv run script/query.py socket://192.168.1.50:8899 --transport serial --model em2m --unit 11
```

## Develop

```bash
uv sync
uv run pytest
uv run ruff format --check .
uv run ruff check .
uv run mypy
```

The tests run against modbus-connection's in-memory mock backend, so they need
no hardware.

## License

GNU Lesser General Public License v3.0 or later; see
[COPYING.LESSER](COPYING.LESSER), which builds on the GNU GPL in
[COPYING](COPYING), and [NOTICE](NOTICE).

Software that uses selec-em-modbus may carry any licence. A modified copy of
selec-em-modbus itself must be shared under the LGPL when it is distributed.
