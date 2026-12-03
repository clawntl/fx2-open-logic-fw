# SPDX-License-Identifier: AGPL-3.0-only
"""Upload an Intel HEX image to FX2 RAM and wait for the firmware to appear."""
import os, sys, time
from wu import *

def hexrecs(path):
    out = []
    for l in open(path):
        l = l.strip()
        if not l.startswith(":"): continue
        r = bytes.fromhex(l[1:]); assert sum(r) & 255 == 0, l
        if r[3] == 1: break
        if r[3] == 0: out.append(((r[1] << 8) | r[2], r[4:4 + r[0]]))
    return out

def load(path):
    recs = hexrecs(path); d = opn()
    print("before: pipes", d.pipes())
    d.ctl(0x40, 0xA0, 0xE600, 0, b"\x01")
    for a, b in recs: d.ctl(0x40, 0xA0, a, 0, b)
    bad = 0
    for a, b in recs:
        o = a & 1                       # odd-address reads shift on this chip
        bad += d.ctl(0xC0, 0xA0, a - o, 0, (len(b) + o + 1) & ~1)[o:o + len(b)] != b
    print("records", len(recs), "readback mismatches", bad); assert not bad
    try: d.ctl(0x40, 0xA0, 0xE600, 0, b"\x00")
    except OSError as e: print("run:", e)
    d.close(); t = time.time(); time.sleep(0.4)
    while time.time() - t < 10:
        try:
            d = opn()
            if d.ctl(0xC0, 0xC0, 0, 0, 12)[:4] == b"FXLA":
                print("back after %.2f s" % (time.time() - t)); return d
            d.close()
        except OSError: pass
        time.sleep(0.05)
    sys.exit("firmware did not come back")

if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    d = load(sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "..", "build", "fx2la.ihx"))
    print("speed", d.speed(), "pipes", d.pipes())
    print("info", d.ctl(0xC0, 0xC0, 0, 0, 12).hex(" "))
    print("status", d.ctl(0xC0, 0xC3, 0, 0, 4).hex(" "))
    print("device", d.ctl(0x80, 6, 0x100, 0, 18).hex(" "))
    for i in (1, 2): print("string", i, d.ctl(0x80, 6, 0x300 + i, 0x409, 255)[2:].decode("utf-16le"))
    try:
        e = d.ctl(0xC0, 0xC4, 0, 0, 16); print("eeprom 00-0f", e.hex(" "), "id %016X" % int.from_bytes(e[8:], "little"))
    except OSError as x: print("eeprom", x)
    for what, a in (("bad request", (0xC0, 0xCF, 0, 0, 4)), ("clocks 1", (0x40, 0xC1, 1, 0, b"")), ("clocks 1538", (0x40, 0xC1, 1538, 0, b""))):
        try: d.ctl(*a); print(what, "ACCEPTED (wrong)")
        except OSError as x: print(what, "refused", x)
    print("still alive", d.ctl(0xC0, 0xC3, 0, 0, 4).hex(" "))
    d.close()
