# SPDX-License-Identifier: AGPL-3.0-only
"""Long captures. usage: soak.py CLOCKS SECONDS REPEATS"""
import sys, time
from capture import *
c, secs, reps = int(sys.argv[1]), float(sys.argv[2]), int(sys.argv[3])
d = opn()
for i in range(reps):
    t = time.time(); r = run(d, c, secs)
    print("run %d clk %d %.1fs ppm %+.1f | %s | status %s" % (i, c, time.time() - t, r["ppm"], r["res"], r["status"]), flush=True)
d.close()
