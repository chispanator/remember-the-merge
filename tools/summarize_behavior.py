"""Average the lane-camper / weaver sweep over seeds and print markdown tables.

Usage:
    python tools/summarize_behavior.py data/sweeps/nb-pm-2025-behavior.csv

Rows are scenarios in URL-hash form (camp=, weave=, wag=, seed=). The per-type
columns (typ*, camp*, weave*) are human passenger cars only, sampled every 10 s
from 4:30 to 6:00 PM: mph, lane changes and hard-brake events per vehicle-hour,
and share of time in the left lane.
"""
import csv
import sys
from collections import defaultdict


def key_of(scn):
    kv = dict(p.split("=") for p in scn.split("&"))
    return int(kv.get("camp", 0)), int(kv.get("weave", 0)), float(kv.get("wag", 1))


def mean(rows, f):
    v = [float(r[f]) for r in rows if r.get(f) not in ("", None)]
    return sum(v) / len(v) if v else None


def main(path):
    g = defaultdict(list)
    for r in csv.DictReader(open(path)):
        g[key_of(r["scenario"])].append(r)
    base = g[(0, 0, 1.0)]
    b = {f: mean(base, f) for f in ("meanTT", "peakTT", "hardBrakes", "outPerHour", "maxWait")}
    print("| Campers | Weavers | Aggr. | Mean trip | Peak trip | Hard brakes | Out, veh/h | Max waiting | n |")
    print("|---|---|---|---|---|---|---|---|---|")
    for k in sorted(g, key=lambda k: (k[1] > 0 and k[0] > 0, k[1] > 0, k)):
        rows = g[k]
        m = {f: mean(rows, f) for f in b}
        d = lambda f, nd=1: f"{m[f]:.{nd}f}" + ("" if k == (0, 0, 1.0) else f" ({(m[f] - b[f]) / b[f] * 100:+.0f}%)")
        print(f"| {k[0]}% | {k[1]}% | {k[2] if k[1] else '-'} | {d('meanTT')} | {d('peakTT')} | {d('hardBrakes')} | "
              f"{m['outPerHour']:,.0f} | {m['maxWait']:,.0f} | {len(rows)} |")
    print("\nPer driver type (human passenger cars): mph / lane changes per veh-h / hard brakes per veh-h / left-lane share\n")
    print("| Campers | Weavers | Aggr. | Typical | Campers | Weavers |")
    print("|---|---|---|---|---|---|")
    for k in sorted(g, key=lambda k: (k[1] > 0 and k[0] > 0, k[1] > 0, k)):
        rows = g[k]
        cell = lambda p: " / ".join("-" if mean(rows, p + f) is None else f"{mean(rows, p + f):.{nd}f}"
                                    for f, nd in (("Mph", 1), ("LcPerVh", 1), ("HbPerVh", 1), ("LeftShare", 2)))
        print(f"| {k[0]}% | {k[1]}% | {k[2] if k[1] else '-'} | {cell('typ')} | {cell('camp')} | {cell('weave')} |")


if __name__ == "__main__":
    main(sys.argv[1])
