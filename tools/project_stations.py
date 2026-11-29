"""Project count-station coordinates onto the US 281 NB/SB mainline chains.

Usage:
    python tools/project_stations.py osm.json data/raw/tcds_station_detail.json data/raw/chain_positions.json

osm.json is the output of the Overpass query in docs/handoff.md section 6.
Chains are built as described there (head ways, then lastNode -> firstNode),
with cumulative haversine distance. Each station is snapped to the nearest
point on each chain (local equirectangular projection at 29.5 N).
"""
import json
import math
import sys


def hav(a, b):
    r = 6371000
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = p2 - p1, math.radians(b[1] - a[1])
    return 2 * r * math.asin(math.sqrt(math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2))


def build_chains(osm):
    ways = [e for e in osm["elements"] if e["type"] == "way"]
    main = [w for w in ways if w["tags"].get("highway") == "motorway"]
    lasts = {w["nodes"][-1] for w in main}
    by_first = {}
    for w in main:
        by_first.setdefault(w["nodes"][0], []).append(w)
    chains = {}
    for head in (w for w in main if w["nodes"][0] not in lasts):
        pts, w, seen = [], head, set()
        while w and w["id"] not in seen:
            seen.add(w["id"])
            g = [(p["lat"], p["lon"]) for p in w["geometry"]]
            pts += g if not pts else g[1:]
            nxt = by_first.get(w["nodes"][-1], [])
            w = nxt[0] if nxt else None
        if len(seen) < 20:
            continue
        s = [0.0]
        for i in range(1, len(pts)):
            s.append(s[-1] + hav(pts[i - 1], pts[i]))
        chains["NB" if pts[-1][0] > pts[0][0] else "SB"] = {"pts": pts, "s": s, "ways": len(seen)}
    return chains


def project(chain, lat, lon):
    kx, ky = 111320 * math.cos(math.radians(29.5)), 110574
    px, py = lon * kx, lat * ky
    best = (float("inf"), 0.0)
    pts, s = chain["pts"], chain["s"]
    for i in range(len(pts) - 1):
        ax, ay = pts[i][1] * kx, pts[i][0] * ky
        bx, by = pts[i + 1][1] * kx, pts[i + 1][0] * ky
        dx, dy = bx - ax, by - ay
        ll = dx * dx + dy * dy
        t = 0 if ll == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / ll))
        d = math.hypot(px - (ax + t * dx), py - (ay + t * dy))
        if d < best[0]:
            best = (d, s[i] + t * (s[i + 1] - s[i]))
    return best


def main(osm_path, stations_path, out_path):
    chains = build_chains(json.load(open(osm_path)))
    for k, c in chains.items():
        print(k, c["ways"], "ways", round(c["s"][-1] / 1609.34, 2), "mi")
    stations = json.load(open(stations_path))["stations"]
    out = {}
    for sid, st in stations.items():
        dn, nb = project(chains["NB"], st["lat"], st["lon"])
        ds, sb = project(chains["SB"], st["lat"], st["lon"])
        out[sid] = {"nb_pos_m": round(nb), "nb_offset_m": round(dn, 1),
                    "sb_pos_m": round(sb), "sb_offset_m": round(ds, 1), "nb_plus_sb": round(nb + sb)}
    json.dump(out, open(out_path, "w"), indent=1)


if __name__ == "__main__":
    main(*sys.argv[1:4])
