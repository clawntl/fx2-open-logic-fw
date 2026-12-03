# fx2-open-logic-fw: FX2LP logic analyzer firmware

Original C for SDCC. `src/main.c` firmware, `src/protocol.h` constants, `PROTOCOL.md` host reference.

Build (SDCC 4.6 on PATH, or pass -Sdcc): `powershell -ExecutionPolicy Bypass -File build.ps1`
Test (device bound to WinUSB, Logic 2 closed): `python test/load.py`, `python test/capture.py`, `python test/soak.py 2 20 10`
Signals (ESP32-S3 GPIO1-8 to CH1-8, common GND, needs esptool): `python test/signals.py COMx`

Chip note: on the CBM9002A clone, FIFORESET must use 0x80, 0x02, 0x00. With 0x82 for the middle write the FIFO is
not cleared, and later captures run at the previous period.

Not done yet: USB suspend power-down, 16-bit capture, pattern output.
Not tested: full-speed USB, genuine Cypress FX2LP.

`build/fx2la.ihx` is the prebuilt image (RAM upload only; the board's EEPROM is never written).

## Licence

GNU Affero General Public License v3.0 only. See [LICENSE](LICENSE).
