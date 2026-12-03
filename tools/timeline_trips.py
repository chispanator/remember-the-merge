"""Extract US 281 corridor trips from a Google Maps Timeline export (on-device format).

Usage:
    python tools/timeline_trips.py osm.json data/private/Timeline.json data/private/us281_trips.csv

Keep the export and the output under data/private/ (git-ignored): they hold personal location history.

For each drive in the export, every location point near the trip (timelinePath points, plus
rawSignals positions with accuracy <= 50 m) is snapped to the NB and SB mainline chains built from
OSM (same chains as tools/project_stations.py, positions in metres of absolute chain distance). A point
counts as on the freeway when it is within MAXD metres of a chain. The longest run of on-freeway points
moving the same way gives the observed stretch: first and last chain position, the times there,
and average speed. Positions are also given as northbound chain distance (SB: 25640 - s) so they line
up with GEO in index.html.
"""
import csv
import json
import math
import sys
from bisect import bisect_left, bisect_right
from datetime import datetime

import numpy as np

sys.path.insert(0, __file__.rsplit("\\", 1)[0].rsplit("/", 1)[0])
from project_stations import build_chains  # noqa: E402

MAXD = 30
# core stretch (northbound chain distance) used to compare trips like for like: just north of I-35 to just south of I-410
CORE = (2600, 11000)
KX, KY = 111320 * math.cos(math.radians(29.5)), 110574
BOX = (29.40, 29.64, -98.53, -98.44)


def ll(s):
    a, b = s.replace("°", "").split(",")
    return float(a), float(b)


def ts(s):
    return datetime.fromisoformat(s)


class Chain:
    def __init__(self, c):
        p = np.array(c["pts"])
        self.ax, self.ay = p[:-1, 1] * KX, p[:-1, 0] * KY
        self.dx, self.dy = p[1:, 1] * KX - self.ax, p[1:, 0] * KY - self.ay
        self.ll = np.maximum(self.dx ** 2 + self.dy ** 2, 1e-9)
        s = np.array(c["s"])
        self.s0, self.ds = s[:-1], s[1:] - s[:-1]

    def project(self, lat, lon):
        px, py = lon * KX, lat * KY
        t = np.clip(((px - self.ax) * self.dx + (py - self.ay) * self.dy) / self.ll, 0, 1)
        d = np.hypot(px - (self.ax + t * self.dx), py - (self.ay + t * self.dy))
        i = int(np.argmin(d))
        return float(d[i]), float(self.s0[i] + t[i] * self.ds[i])


def main(osm_path, tl_path, out_path):
    ch = build_chains(json.load(open(osm_path)))
    C = {k: Chain(v) for k, v in ch.items()}
    d = json.load(open(tl_path, encoding="utf-8"))
    pts = []
    for seg in d["semanticSegments"]:
        for p in seg.get("timelinePath", []):
            pts.append((ts(p["time"]), *ll(p["point"]), "path"))
    for r in d["rawSignals"]:
        p = r.get("position")
        if p and p.get("accuracyMeters", 999) <= 50:
            pts.append((ts(p["timestamp"]), *ll(p["LatLng"]), "raw"))
    pts.sort(key=lambda x: x[0])
    times = [p[0] for p in pts]
    rows = []
    for seg in d["semanticSegments"]:
        a = seg.get("activity")
        if not a or a.get("topCandidate", {}).get("type") not in ("IN_PASSENGER_VEHICLE", "IN_VEHICLE", "DRIVING", None):
            continue
        t0, t1 = ts(seg["startTime"]), ts(seg["endTime"])
        trip = pts[bisect_left(times, t0):bisect_right(times, t1)]
        on = []
        for t, lat, lon, src in trip:
            if not (BOX[0] < lat < BOX[1] and BOX[2] < lon < BOX[3]):
                on.append(None)
                continue
            best = min(((k, *C[k].project(lat, lon)) for k in C), key=lambda x: x[1])
            on.append((t, best[0], best[2], src) if best[1] <= MAXD else None)
        # longest run of consecutive on-freeway points on one chain, moving forward
        runs, cur = [], []
        for p in on:
            if p and cur and p[1] == cur[-1][1] and p[2] >= cur[-1][2] - 50:
                cur.append(p)
            else:
                if len(cur) >= 2:
                    runs.append(cur)
                cur = [p] if p else []
        if len(cur) >= 2:
            runs.append(cur)
        for r in runs:
            dist = r[-1][2] - r[0][2]
            dt = (r[-1][0] - r[0][0]).total_seconds()
            if dist < 1000 or dt <= 0:
                continue
            k = r[0][1]
            nb = (lambda s: s) if k == "NB" else (lambda s: 25640 - s)
            # time at each end of the core stretch, interpolated between points (either direction)
            core = {}
            a_, b_ = (CORE if k == "NB" else (25640 - CORE[1], 25640 - CORE[0]))
            if r[0][2] <= a_ and r[-1][2] >= b_:
                def t_at(x):
                    for i in range(1, len(r)):
                        if r[i][2] >= x:
                            f = (x - r[i - 1][2]) / max(r[i][2] - r[i - 1][2], 1e-6)
                            return r[i - 1][0].timestamp() + f * (r[i][0] - r[i - 1][0]).total_seconds()
                ta, tb = t_at(a_), t_at(b_)
                if tb > ta:
                    core = {"core_enter": datetime.fromtimestamp(ta, r[0][0].tzinfo).strftime("%H:%M:%S"),
                            "core_minutes": round((tb - ta) / 60, 2), "core_mph": round((b_ - a_) / (tb - ta) / 0.44704, 1)}
            gaps = [(r[i][0] - r[i - 1][0]).total_seconds() for i in range(1, len(r))]
            rows.append({
                "date": r[0][0].date().isoformat(), "weekday": r[0][0].strftime("%a"), "dir": k[0],
                "on_time": r[0][0].strftime("%H:%M:%S"), "off_time": r[-1][0].strftime("%H:%M:%S"),
                "s_from": round(r[0][2]), "s_to": round(r[-1][2]),
                "nb_from": round(nb(r[0][2])), "nb_to": round(nb(r[-1][2])),
                "miles": round(dist / 1609.34, 2), "minutes": round(dt / 60, 2), "mph": round(dist / dt / 0.44704, 1),
                "points": len(r), "max_gap_s": round(max(gaps)), "raw_points": sum(p[3] == "raw" for p in r),
                "trip_start": t0.strftime("%H:%M"), "trip_end": t1.strftime("%H:%M"),
                "core_enter": core.get("core_enter", ""), "core_minutes": core.get("core_minutes", ""), "core_mph": core.get("core_mph", ""),
            })
    rows.sort(key=lambda x: (x["date"], x["on_time"]))
    with open(out_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} corridor runs written to {out_path}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
