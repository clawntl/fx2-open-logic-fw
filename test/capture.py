# SPDX-License-Identifier: AGPL-3.0-only
"""Capture tests. The firmware must already be loaded."""
import sys, time, collections
from wu import *
k.CreateEventW.restype = C.c_void_p; k.CreateEventW.argtypes = [C.c_void_p, W.BOOL, W.BOOL, W.LPCWSTR]
k.WaitForSingleObject.argtypes = [C.c_void_p, W.DWORD]; k.WaitForSingleObject.restype = W.DWORD
k.ResetEvent.argtypes = [C.c_void_p]
class OV(C.Structure): _fields_ = [("i", C.c_void_p), ("ih", C.c_void_p), ("o", C.c_ulong), ("oh", C.c_ulong), ("e", C.c_void_p)]
w.WinUsb_GetOverlappedResult.argtypes = [C.c_void_p, C.c_void_p, C.POINTER(C.c_ulong), W.BOOL]

def start(d, clocks): d.ctl(0x40, 0xC1, clocks, 0, b"")
def stop(d): d.ctl(0x40, 0xC2, 0, 0, b"")
def discard(d): d.ctl(0x40, 0xC2, 1, 0, b"")
def status(d): return d.ctl(0xC0, 0xC3, 0, 0, 4)

class Stream:
    def __init__(s, d, size, n):
        s.d, s.size, s.n, s.i = d, size, n, 0; s.q = []
        d.pol(0x82, 3, 0); d.pol(0x82, 7, 1)          # no timeout, RAW_IO
        for _ in range(n):
            ov = OV(); ov.e = k.CreateEventW(None, True, False, None)
            s.q.append((C.create_string_buffer(size), ov))
        for x in s.q: s.sub(x)
    def sub(s, x):
        b, ov = x; k.ResetEvent(ov.e)
        if not w.WinUsb_ReadPipe(s.d.u, 0x82, b, s.size, None, C.byref(ov)) and C.get_last_error() != 997: raise OSError("sub", C.get_last_error())
    def next(s, ms=1000, resub=True):
        x = s.q[s.i]; b, ov = x
        if k.WaitForSingleObject(ov.e, ms): return None
        g = C.c_ulong()
        if not w.WinUsb_GetOverlappedResult(s.d.u, C.byref(ov), C.byref(g), False): raise OSError("read", C.get_last_error())
        data = b.raw[:g.value]
        if resub: s.sub(x)
        s.i = (s.i + 1) % s.n; return data
    def close(s):
        w.WinUsb_AbortPipe(s.d.u, 0x82); g = C.c_ulong()
        for b, ov in s.q: w.WinUsb_GetOverlappedResult(s.d.u, C.byref(ov), C.byref(g), True); k.CloseHandle(ov.e)

def run(d, clocks, secs):
    """Returns dict. Ends via STOP; the end packet must arrive (short transfer)."""
    rate = 48e6 / clocks; size = max(4096, min(512000, int(rate / 50) // 4096 * 4096))
    discard(d); s = Stream(d, size, 64 if size > 100000 else 32); start(d, clocks); t0 = time.perf_counter()
    n = 0; first = last = None; vals = collections.Counter(); stopped = False; res = "no end packet"; tstop = 0
    while True:
        x = s.next(1500)
        t = time.perf_counter()
        if x is None: break
        if len(x) < size:
            res = "end packet %s stop, %.1f ms" % ("after" if stopped else "BEFORE", (t - tstop) * 1e3 if stopped else 0); break
        if first is None: first = t; vals.update(x[:4096])
        elif not stopped: n += len(x); last = t
        if not stopped and t - t0 > secs: stop(d); tstop = time.perf_counter(); stopped = True
    st = status(d); s.close()
    r = n / (last - first) if last and n else 0
    return dict(clocks=clocks, expect=rate, got=r, ppm=(r / rate - 1) * 1e6, res=res, status=st.hex(" "), vals=dict(vals.most_common(2)))

if __name__ == "__main__":
    d = opn()
    for c in (2, 3, 4, 6, 12, 24, 48, 240, 256, 257, 258, 480, 960, 1537):
        r = run(d, c, 2); print("clk %4d expect %9.0f got %11.1f ppm %+8.1f | %s | %s | %s" % (c, r["expect"], r["got"], r["ppm"], r["res"], r["status"], r["vals"]), flush=True)
    print("-- overrun: start at 24 MHz, no reads for 0.5 s, then read")
    start(d, 2); time.sleep(.5); print("status", status(d).hex(" "))
    d.pol(0x82, 7, 0); tot = []; 
    for _ in range(8):
        try: x = d.rd(0x82, 512, 300)
        except OSError as e: tot.append(str(e)); break
        tot.append(len(x))
        if len(x) < 512: break
    print("packets", tot, "status", status(d).hex(" "))
    print("-- 300 start/stop cycles, mixed rates")
    bad = 0
    for i in range(300):
        c = (2, 3, 5, 48, 480, 1537)[i % 6]; s = Stream(d, 65536, 8); start(d, c); time.sleep(0.005 * (i % 4)); stop(d); ok = False
        for _ in range(64):
            x = s.next(500)
            if x is None: break
            if len(x) < 65536: ok = True; break
        st = status(d); s.close()
        if not ok or st[0] or st[1] != 1: bad += 1; print("cycle", i, "clk", c, ok, st.hex(" "))
    print("bad cycles", bad)
    print("-- restart without draining: 50x")
    for i in range(50): start(d, 2); time.sleep(.002)
    r = run(d, 4, 1); print(r["res"], r["status"], "%.1f ppm" % r["ppm"])
    print("-- discard leaves EP2 empty")
    for c, t in ((1537, .03), (2, .01)):
        start(d, c); time.sleep(t); discard(d); d.pol(0x82, 7, 0)
        try: print("clk", c, "LEFTOVER", len(d.rd(0x82, 512, 100)))
        except OSError: print("clk", c, "empty, status", status(d).hex(" "))
    print("-- period after abandoned captures, 120 mixed sequences")
    import random; random.seed(1); bad = 0
    for i in range(120):
        for _ in range(random.randrange(4)):
            start(d, random.choice((2, 3, 6, 12, 480, 1537))); time.sleep(random.choice((0, .002, .02)))
            if random.random() < .3: stop(d)
        c = random.choice((2, 3, 4, 5, 6, 12, 48)); r = run(d, c, .15)
        if abs(r["ppm"]) > 5000 or not r["res"].startswith("end packet after"): bad += 1; print("  want", c, "ppm %.0f" % r["ppm"], r["res"], r["status"])
    print("bad sequences", bad)
    d.close()

