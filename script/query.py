#!/usr/bin/env python3

"""Query a Selec meter and print every value."""

from __future__ import annotations

import argparse
import asyncio
import logging

from modbus_connection import ModbusError
from modbus_connection.cli_helper import (
    add_connection_args,
    connect_from_args,
    print_component,
)

from selec_em_modbus import EM4M, MODELS, SelecValidationError

# Serial adapters and RTU-over-TCP gateways, plus Modbus TCP converters.
CONNECTIONS = (("serial", "rtu"), ("tcp", "socket"))

EXAMPLES = """examples:
  # an EM4M on a USB RS485 adapter, unit 10
  uv run script/query.py /dev/ttyUSB0 --transport serial --model em4m --unit 10
  # an EM2M behind a gateway forwarding RTU frames over TCP
  uv run script/query.py socket://192.168.1.50:8899 --transport serial \\
      --model em2m --unit 11
  # an EM4M behind a Modbus TCP converter
  uv run script/query.py 192.168.1.50 --port 502 --model em4m --unit 10
"""


async def query(args: argparse.Namespace) -> int:
    """Read the meter once and print every component."""
    connection = await connect_from_args(args)
    try:
        meter = MODELS[args.model](connection.for_unit(args.unit))
        try:
            await meter.async_validate()
        except SelecValidationError as err:
            print(f"warning: {err}")
        live = await meter.async_update_live()
        energy = await meter.async_update_energy()
        print(f"Model: {meter.model}")
        if isinstance(meter, EM4M):
            print(f"Serial number: {meter.serial_number}")
            print(f"Word order: {meter.word_order}")
            print(f"Wiring: {meter.wiring}")
            print(f"Dual source: {meter.dual_source}")
            print(f"Grid power: {meter.grid_power} kW")
            print(f"DG power: {meter.dg_power} kW")
        print()
        print_component(meter.live, title="Live")
        print()
        print_component(meter.energy, title="Energy")
        for name in meter.energy_components[1:]:
            component = getattr(meter, name)
            if component is not None:
                print()
                print_component(component, title=name.capitalize())
        failed = {**live.failed, **energy.failed}
        for name, cause in failed.items():
            print(f"failed: {name}: {cause}")
        return 1 if failed else 0
    finally:
        await connection.close()


def main() -> int:
    """Parse the arguments and run the query."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    add_connection_args(parser, connections=CONNECTIONS)
    parser.add_argument("--model", choices=sorted(MODELS), required=True)
    parser.add_argument("--unit", type=int, default=1, help="Modbus unit (slave) id")
    parser.add_argument("--debug", action="store_true", help="log every request")
    args = parser.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.debug else logging.WARNING)
    try:
        return asyncio.run(query(args))
    except ModbusError as err:
        print(f"error: {err}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
