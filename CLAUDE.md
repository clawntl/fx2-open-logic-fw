# CLAUDE.md

FX2LP (CY7C68013A / CBM9002A clone) 8-channel logic analyzer firmware in C for SDCC, AGPL-3.0-only.
It is loaded into RAM over USB; nothing is stored on the board.

## Layout
- `src/main.c` firmware; `src/protocol.h` host-visible constants; `src/fx2regs.h` register map (only what is used)
- `PROTOCOL.md` host reference. Change it together with `protocol.h`, and bump `PROTO_VERSION` on incompatible changes
- `build/fx2la.ihx` prebuilt image, the only tracked file in `build/`
- `test/` Windows host tests over WinUSB: `wu.py` wrapper, `load.py`, `capture.py`, `soak.py`, `signals.py`

## Build
`powershell -ExecutionPolicy Bypass -File build.ps1` (`-Sdcc <path>` if not on PATH). Use SDCC 4.6.0.
CI (`.github/workflows/build.yml`) rebuilds and fails if the committed `.ihx` differs, so rebuild and commit it with any source change.

## Test (needs the analyzer connected, Logic 2 closed)
1. `python test/load.py` uploads the built image, checks identity and refused requests
2. `python test/capture.py` rates, overrun, stop/restart, abandoned captures
3. `python test/soak.py 2 20 10` long 24 MS/s runs (clocks, seconds, repeats)
4. `python test/signals.py COMx` real signals: ESP32-S3 GPIO1-8 to CH1-8, common GND, needs esptool.
   Drives the ESP32 from its ROM bootloader; its flash is not written

CI only compiles; it cannot run these. Say so if a change was not tested on hardware.
Always check the measured sample rate after a restart, not just that data arrived: that is how the FIFORESET bug hid.

## Rules
- Never write the EEPROM (it holds the VID/PID boot header and the device ID)
- Never drive port B: it is wired to the user's circuit
- Do not copy code from Saleae images or from GPL fx2lafw
- Every wait on hardware that may be absent (I2C) must be bounded
- The 8051 does not touch sample data: GPIF -> EP2 AUTOIN -> USB

## Chip facts (measured on the CBM9002A; genuine Cypress untested)
- FIFORESET must be 0x80, 0x02, 0x00. With 0x82 as the middle write the FIFO is not cleared and the next capture keeps the old period
- Odd-address A0 *reads* return data from address-1; odd-address writes to RAM are fine
- Writing GPIFABORT through A0 while the firmware runs appeared to have no effect; change registers from firmware instead
- EP2 buffers 2048 B (4 x 512), about 85 us at 24 MS/s. Full stops the GPIF and is reported as overrun
- Waveform memory (E400) does not read back meaningfully over A0
- E6xx registers need `SYNC()` between accesses where the TRM requires it

## Capture invariant
A capture ended by STOP or overrun delivers exactly one transfer-ending short packet (possibly zero length) after its last sample.
Discard, bus reset and SET_CONFIGURATION/SET_INTERFACE deliver none.
Hosts send STOP with wValue=1 (discard) before queueing reads.

## Not done
USB suspend, 16-bit capture, pattern output. Full-speed USB is untested.
