# Changelog

All notable changes to `selec-em-modbus`. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `EM4M` (EM4M-3P-C-100A) and `EM2M` (EM2M-1P-C-100A) device models on
  modbus-connection, with live and energy components.
- `max_power` per model, to tell a counter reset or wrap from an ordinary
  fall.
- EM4M byte order from register 40070, serial number, wiring, dual source and
  DG running state, plus derived grid and DG power.
- Setup, run by the first poll, reads only the EM4M's word order and serial
  number; every meter has its settings blocks.
- Settings read with each energy poll and written with
  `async_write_setting()`, which reads the value back: EM4M wiring (40004),
  dual source (40011), backlight off (40015) and input terminals (40046); EM2M
  backlight off (40013).
- A quiet gap on the line around each meter's requests: 200 ms for the EM2M,
  100 ms for the EM4M (`message_spacing`).
- A 2 s reply timeout asked of the connection (`REPLY_TIMEOUT`).
- `async_validate()` to check that a unit answers like the chosen model.
- `script/query.py` to read a meter from the command line.
- Licensed under the GNU LGPL v3.0 or later.
