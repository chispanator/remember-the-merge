"""Average sweep runs over seeds.

Usage:
    python tools/summarize_sweep.py data/sweeps/nb-pm-2025-counts.csv [out.json]

Prints markdown tables (handoff section 7 style) and optionally writes the
per-demand, per-AV-type means that index.html charts (SWEEP constant).
"""
import csv
import json
import sys
from collections import defaultdict

TYPES = {"avw": "W", "avc": "C", "avd": "D"}
NAMES = {"W": "Cautious", "C": "Assertive", "D": "Damping"}


def key_of(scn):
    kv = dict(p.split("=") for p in scn.split("&"))
    dem = int(kv.get("dem", 100))
    for k, ty in TYPES.items():
        if k in kv:
            return dem, ty, int(kv[k])
    if kv.get("mtr") == "1":
        return dem, "meter", 0
    return dem, "none", 0


def main(path, out=None):
    groups = defaultdict(list)
    for r in csv.DictReader(open(path)):
        groups[key_of(r["scenario"])].append(r)
    mean = {}
    for k, rows in groups.items():
        m = lambda f: sum(float(x[f]) for x in rows) / len(rows)
        mean[k] = {"mean": round(m("meanTT"), 1), "peak": round(m("peakTT"), 1), "hard": round(m("hardBrakes")),
                   "out": round(m("outPerHour")), "wait": round(m("maxWait")), "backup": round(m("maxBackup")),
                   "slow": round(m("slowShare"), 3), "n": len(rows)}
    sweep = {}
    for (dem, ty, share), v in mean.items():
        d = sweep.setdefault(dem, {})
        if ty in ("none", "meter"):
            d[ty] = v
        else:
            d.setdefault(ty, {})[share] = v
    for dem in sorted(sweep, reverse=True):
        d = sweep[dem]
        print(f"\nDemand {dem}%\n")
        print("| Scenario | Mean trip | Peak trip | Hard brakes | Out, veh/h | Max waiting | Backup |")
        print("|---|---|---|---|---|---|---|")
        f = lambda v: f"| {v['mean']} | {v['peak']} | {v['hard']} | {v['out']:,} | {v['wait']:,} | {v['backup']:,} |"
        print("| No AVs " + f(d["none"]))
        for ty in ("W", "C", "D"):
            shares = sorted(d.get(ty, {}))
            cols = [" / ".join(fmt(d[ty][s][m]) for s in shares) for m in ("mean", "peak", "hard", "out", "wait", "backup")]
            print(f"| {NAMES[ty]} {' / '.join(map(str, shares))}% | " + " | ".join(cols) + " |")
        if "meter" in d:
            print("| Ramp meters on " + f(d["meter"]))
    if out:
        json.dump(sweep, open(out, "w"), separators=(",", ":"))


def fmt(v):
    return f"{v:,}" if isinstance(v, int) else str(v)


if __name__ == "__main__":
    main(*sys.argv[1:3])
