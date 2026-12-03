# SPDX-License-Identifier: AGPL-3.0-only
"""Signal test. ESP32-S3 GPIO1-8 -> CH1-8, GND joined. usage: signals.py COMx
ESP32 is driven from its ROM bootloader by register writes; its flash is not touched."""
import sys, re
from collections import Counter
from capture import *
import esptool
from esptool.cmds import detect_chip

PINS = list(range(1, 9)); MASK = sum(1 << p for p in PINS); G = 0x60004000; L = 0x60019000
FREQ = [1e6, 2e6, 1e5, 1e4]                       # channel n uses FREQ[n % 4]; 0-3 50 %, 4-7 25 % duty
fails = []
def check(ok, what):
    print(("ok    " if ok else "FAIL  ") + what, flush=True)
    if not ok: fails.append(what)

def capture(d, clocks, secs):
    """Whole capture as bytes, end packet included."""
    rate = 48e6 / clocks; size = max(4096, min(262144, int(rate / 50) // 4096 * 4096))
    discard(d); s = Stream(d, size, 96 if size > 100000 else 32); start(d, clocks)
    t0 = time.perf_counter(); out = []; stopped = False
    while True:
        x = s.next(2000)
        if x is None: s.close(); raise RuntimeError("no end packet, status " + status(d).hex(" "))
        out.append(x)
        if len(x) < size: break
        if not stopped and time.perf_counter() - t0 > secs: stop(d); stopped = True
    st = status(d); s.close(); return b"".join(out), st, len(out[-1])

def rising(data, bit):
    t = data.translate(bytes((v >> bit) & 1 for v in range(256)))
    return [m.start() + 1 for m in re.finditer(b"\x00\x01", t)], t.count(1) / len(t)

def analyse(data, clocks, label, bits=range(8)):
    sr = 48e6 / clocks
    for b in bits:
        e, duty = rising(data, b); f = FREQ[b % 4]
        # too slow to judge: the narrower half must be clearly wider than one sample
        if sr * (0.5 if b < 4 else 0.25) < 1.1 * f: continue
        if sr < 4 * f: continue
        if len(e) < 4: check(False, "%s ch%d: %d edges" % (label, b, len(e))); continue
        per = (e[-1] - e[0]) / (len(e) - 1)
        res = [x - (e[0] + i * per) for i, x in enumerate(e)]
        gaps = Counter(y - x for x, y in zip(e, e[1:]))
        want = 0.5 if b < 4 else 0.25
        # head/tail: partial periods outside the first and last edge must also be plausible
        ht = e[0] <= per + 2 and len(data) - e[-1] <= per + 2
        tol_duty = max(0.02, 1.2 / (sr / f))
        ok = abs(sr / per / f - 1) < 1e-3 and max(gaps) - min(gaps) <= 2 and max(map(abs, res)) < 2.5 and ht and abs(duty - want) < tol_duty
        check(ok, "%s ch%d %.1f Hz duty %.3f gaps %d..%d phase error max %.2f samples, %d edges" % (label, b, sr / per, duty, min(gaps), max(gaps), max(map(abs, res)), len(e)))

esp = detect_chip(sys.argv[1]); print(esp.CHIP_NAME, esp.get_chip_description())
try: esp._post_connect()
except Exception as e: print("post_connect:", e)
wr = lambda a, v: esp.write_reg(a, v & 0xffffffff)
rd = esp.read_reg
def gpio(p, sel=256): wr(0x60009004 + 4 * p, (1 << 12) | (2 << 10) | (1 << 9)); wr(G + 0x554 + 4 * p, sel)
try:
    d = opn(); info = d.ctl(0xC0, 0xC0, 0, 0, 12); print("firmware", info.hex(" ")); assert info[:4] == b"FXLA"
    for p in PINS: gpio(p)
    wr(G + 0x0C, MASK); wr(G + 0x24, MASK)
    def level(): return Counter(capture(d, 12, .05)[0][64:]).most_common(3)
    print("-- wiring"); r = level(); check(r[0][0] == 0 and len(r) == 1, "all low reads 00: %s" % r)
    wr(G + 0x08, MASK); r = level(); check(r[0][0] == 255 and len(r) == 1, "all high reads FF: %s" % r); wr(G + 0x0C, MASK)
    for i, p in enumerate(PINS):
        wr(G + 0x08, 1 << p); r = level(); wr(G + 0x0C, 1 << p)
        check(len(r) == 1 and r[0][0] == 1 << i, "GPIO%d alone -> %s" % (p, [format(a, "08b") for a, _ in r]))
    # LEDC from the 40 MHz crystal, 2-bit resolution
    wr(0x600C0018, rd(0x600C0018) | (1 << 11)); wr(0x600C0020, rd(0x600C0020) & ~(1 << 11)); wr(L + 0xD0, (1 << 31) | 3)
    for i, f in enumerate(FREQ):
        c = 2 | (int(10e6 / f) << 12); wr(L + 0xA0 + 8 * i, c | (1 << 23)); wr(L + 0xA0 + 8 * i, c); wr(L + 0xA0 + 8 * i, c | (1 << 25))
    for ch in range(8):
        b = L + 0x14 * ch; wr(b + 4, 0); wr(b + 8, (2 if ch < 4 else 1) << 4); wr(b + 0xC, 1 << 31); wr(b, (ch % 4) | (1 << 2) | (1 << 4)); gpio(PINS[ch], 73 + ch)
    print("-- rates, full capture from first sample to end packet")
    for c in (2, 3, 4, 5, 6, 12, 48, 240, 256, 257, 480, 960, 1537):
        data, st, tail = capture(d, c, .4 if c < 48 else 1)
        check(st[:2] == b"\x00\x01", "clk %d: %d samples, end packet %d, status %s" % (c, len(data), tail, st.hex(" ")))
        analyse(data, c, "clk %d" % c)
    print("-- 125 ns pulses at 8 MS/s: are misses a steady beat (aliasing) or random?")
    for k_ in range(3):
        data, st, tail = capture(d, 6, .4); e, _ = rising(data, 5); e1, _ = rising(data, 1)
        miss = [x for x, y in zip(e, e[1:]) if y - x > 6]
        clusters = [m for i, m in enumerate(miss) if not i or m - miss[i - 1] > 2000]
        sp = [(b - a) / 8e6 * 1e3 for a, b in zip(clusters, clusters[1:])]
        print("   ch5 edges", len(e), "ch1 edges", len(e1), "ch1 gaps", min(y - x for x, y in zip(e1, e1[1:])), max(y - x for x, y in zip(e1, e1[1:])), "clusters", len(clusters), "spacing ms min/max", (round(min(sp), 3), round(max(sp), 3)) if sp else "-")
        print("   predicted beat ms: %.3f" % (1e3 / abs(8e6 - 4 * 1999776.0)))
    print("-- 5 s at 24 MS/s, 100 kHz and 10 kHz channels")
    data, st, tail = capture(d, 2, 5); check(st[:2] == b"\x00\x01", "%d samples status %s" % (len(data), st.hex(" "))); analyse(data, 2, "long", (2, 3, 6, 7)); del data
    print("-- overrun data (2048 samples at 24 MS/s)")
    discard(d); start(d, 2); time.sleep(.1); d.pol(0x82, 7, 0); data = b""
    while True:
        x = d.rd(0x82, 512, 500); data += x
        if len(x) < 512: break
    check(len(data) == 2048 and status(d)[1] == 2, "overrun %d samples, status %s" % (len(data), status(d).hex(" ")))
    analyse(data, 2, "overrun", (0, 1, 2, 4, 5, 6))
    print("-- 200 short stopped captures: contiguous to the last sample")
    bad = 0
    for i in range(200):
        data, st, tail = capture(d, (2, 3, 4)[i % 3], 0.002 * (i % 5)); e, _ = rising(data, 0); g = [b - a for a, b in zip(e, e[1:])]; n = 48 // (2, 3, 4)[i % 3]
        if st[1] != 1 or min(g) < n - 1 or max(g) > n + 1 or e[0] > n + 1 or len(data) - e[-1] > n + 1: bad += 1
    check(not bad, "bad short captures %d of 200" % bad)
    d.close()
finally:
    for p in PINS: gpio(p)
    wr(G + 0x28, MASK)                                # outputs off
    try: esp.hard_reset()
    except Exception as e: print("reset:", e)
print("FAILURES", len(fails)); [print("  ", f) for f in fails]
