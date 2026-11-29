"""Build data/stars-us281.json from the raw TCDS exports in data/raw/.

Usage (from the repo root):
    python tools/build_stars_us281.py

Inputs:
    data/raw/tcds_station_detail.json   station metadata, AADT history, volume-count dates
    data/raw/chain_positions.json       station positions on the NB/SB chains (tools/project_stations.py)
    data/raw/hourly_by_lane/*.csv       TCDS "Hourly Volume By Lane" reports, one per station and day
"""
import csv
import glob
import json
import os
from datetime import date

RAW = "data/raw"
NB_DOMAIN = (2112, 22202)  # docs/handoff.md section 5

# TCDS has no free-text description for these stations (From/To/At are blank).
# These are derived from each station's chain position and the ramp list in handoff section 5.
DESC = {
    "15H28101": "N of I-35 (between the I-35 entrances and the Josephine entrance)",
    "15H277": "S of Hildebrand (between the St. Mary's entrance and the Hildebrand exit)",
    "15H85": "N of Hildebrand (just past the Hildebrand entrance)",
    "A188": "N of Basse (between the West Basse exit and the Jones-Maltsberger exit)",
    "15S69A": "N of Basse (just S of the Jones-Maltsberger exit)",
    "15SP188": "S of Sunset / S of Loop 410 (after the Basse/J-M entrance, before the I-410 exit)",
    "M2993": "S of Sunset / S of Loop 410 (after the Basse/J-M entrance, before the I-410 exit)",
    "S188": "S of Loop 410 (just before the I-410 exit)",
    "15H28102": "Loop 410 interchange, between the Airport Blvd and Airport exits (mainline between connectors)",
    "15H84": "Loop 410 interchange, between the Airport and Isom exits",
    "15H83": "Loop 410 interchange, just past the Isom exit",
    "15H28103": "N of Loop 410, before the I-410 entrances (mainline between connectors)",
    "15H28106": "S of Nakoma (after both I-410 entrances, before the Nakoma exit)",
    "15H82": "Between the Isom/Nakoma entrance and the Nakoma entrance",
    "15H28104": "N of Nakoma / S of Wurzbach (between the Nakoma entrance and the Wurzbach exit)",
    "15H81": "Between the Wurzbach exit and the Bitters exit",
    "S335": "S of Oak Shadows (between the Wurzbach entrance and the Oak Shadows exit)",
    "A335": "N of Oak Shadows (between the Oak Shadows exit and the Bitters entrance)",
    "15H23": "S of Thousand Oaks (between the Brook Hollow and Thousand Oaks exits)",
    "M1247": "S of Loop 1604 (between the Donella exit and the Frontage Rd exit)",
    "15H28105": "S of Loop 1604 (between the Donella exit and the Frontage Rd exit)",
    "15H24": "S of Loop 1604 (between the Donella exit and the Frontage Rd exit)",
    "15H26": "N of the Loop 1604 interchange (past the NB model domain)",
    "M2994": "N of Loop 1604, S of Redland",
    "15SP330": "N of Loop 1604, S of Redland",
    "S330": "N of Loop 1604, S of Redland",
}

NOTES = {
    "A188": ["Overnight lane-level values look anomalous on some days (e.g. 2025-10-28 1-2 AM NB lane 1 = 1,023 veh). Directional totals include them."],
    "15S69A": ["Only volume count is Mon 2018-09-24 (daily total only, no interval data); no Tue-Thu export."],
    "S335": ["Retired 2014. Hourly-by-lane exports exist for SB only; NB was not reported."],
    "15H26": ["Retired. Only 2021-02-09 has interval data. 3-lane camera count during the 2021-2022 US 281 expansion work; not representative of the current mainline."],
    "M1247": ["Single-day video counts (one per year), 60-min interval. The three latest Tue-Thu counts are exported."],
    "S330": ["Long-term inactive since 2018. Same location as 15SP330, the 'S of Redland' count used in the model."],
    "15H28102": ["Mainline only. Frontage roads at this point: SB 17,685 (2022). The model's 98,867 at nb 11500 is mainline + frontage."],
    "15H28103": ["Mainline only. Frontage roads at this point: NB 7,451 + SB 3,342 (2022). The model's 85,176 at nb 13000 is mainline + frontage."],
    "15H28104": ["Mainline only. Frontage roads at this point: NB 16,753 + SB 3,835 (2022). The model's 176,296 'S of Nakoma' at nb 13950 is this station + frontage, but the station is at nb 15612 (N of Nakoma)."],
    "15H23": ["Mainline only. Frontage roads at this point: NB 9,327 + SB 7,915 (2022). The model's 155,645 at nb 19000 is mainline + frontage."],
    "15H28105": ["Mainline only; same AADT as M1247 (derived from it). Frontage roads at this point: NB 18,517 + SB 19,378 (2022). The model's 158,128 at nb 21900 is mainline + frontage."],
}

# docs/handoff.md section 5, "Traffic counts (2022 TxDOT AADT)" at NB chain positions
HANDOFF = [
    (2112, 80000, None, "estimate, not a count"),
    (2900, 129380, ["15H28101"], None),
    (5400, 138119, ["15H277"], None),
    (6700, 139941, ["15H85"], None),
    (9100, 120476, ["15S69A"], None),
    (10300, 121661, ["15SP188"], None),
    (11500, 98867, ["15H28102", "15H28102SBSR"], "mainline 81,182 + SB frontage 17,685"),
    (13000, 85176, ["15H28103", "15H28103NBSR", "15H28103SBSR"], "mainline 74,383 + frontage 7,451 + 3,342"),
    (13950, 176296, ["15H28104", "15H28104NBSR", "15H28104SBSR"], "mainline 155,708 + frontage 16,753 + 3,835; station is at nb 15612, not 13950"),
    (19000, 155645, ["15H23", "15H23NBSR", "15H23SBSR"], "mainline 138,403 + frontage 9,327 + 7,915"),
    (21900, 158128, ["15H28105", "15H28105NBSR", "15H28105SBSR"], "mainline 120,233 + frontage 18,517 + 19,378"),
    (23900, 92059, ["15SP330"], None),
]

CODES = {"2": "Estimated by Human", "3": "Grown using Growth Factors", "7": "Combined from child AADTs",
         "8": "Modified by Ramp Balancing", "9": "Carried forward from a prior year"}


def station_type(s):
    if s["perm"] == "Yes":
        return "permanent"
    if "Derived" in s["collection"]:
        return "derived"
    return "short-term"


def hour_of(label):
    # "12-1 AM" -> 0, "11-12 AM" -> 11, "12-1 PM" -> 12, "11-12 PM" -> 23
    rng, ap = label.split(" ")
    start = int(rng.split("-")[0])
    if ap == "AM":
        return 0 if start == 12 else start
    return 12 if start == 12 else start + 12


def read_hourly(path, sid):
    rows = list(csv.reader(open(path)))
    hdr = rows[0]
    col = {name: i for i, name in enumerate(hdr)}
    out = {"nb": [None] * 24, "sb": [None] * 24, "total": [None] * 24}
    for r in rows[1:]:
        if r[0] == "TOTAL":
            continue
        h = hour_of(r[0])
        for key, name in (("nb", sid + "_NB"), ("sb", sid + "_SB"), ("total", sid)):
            if name in col:
                out[key][h] = int(r[col[name]])
    for key in list(out):
        if all(v is None for v in out[key]):
            out[key] = None
    lanes = sorted({n.rsplit("_", 1)[0].split("_")[1] for n in hdr[1:] if n.count("_") == 2})
    return out, len(lanes)


def peak(series, hours):
    h = max(hours, key=lambda i: series[i])
    return h, series[h]


def build():
    raw = json.load(open(os.path.join(RAW, "tcds_station_detail.json")))
    pos = json.load(open(os.path.join(RAW, "chain_positions.json")))
    hourly_files = sorted(glob.glob(os.path.join(RAW, "hourly_by_lane", "*.csv")))
    stations = []
    for sid, s in raw["stations"].items():
        p = pos[sid]
        latest = s["aadt"][0] if s["aadt"] else None
        kd = next((r for r in s["aadt"] if r[4] is not None or r[5] is not None), None)
        nb0 = s["nb"][0] if s["nb"] else None
        sb0 = s["sb"][0] if s["sb"] else None
        entry = {
            "location_id": sid,
            "description": DESC[sid],
            "description_source": "derived from coordinates and handoff ramp list; TCDS has no description for this station",
            "station_type": station_type(s),
            "tcds_type": "SPOT",
            "tcds_category": s["category"],
            "perm_station": s["perm"] == "Yes",
            "collection_type": s["collection"],
            "operation_status": s["status"],
            "active": s["active"] == "Yes",
            "lanes_tcds": int(s["lanes"]) if s["lanes"] not in ("", "0") else None,
            "functional_class": s["fc"],
            "control_section": s["control_section"] or None,
            "lat": s["lat"],
            "lon": s["lon"],
            "nb_pos_m": p["nb_pos_m"],
            "sb_pos_m": p["sb_pos_m"],
            "snap_offset_m": max(p["nb_offset_m"], p["sb_offset_m"]),
            "miles_from_i35": round((p["nb_pos_m"] - NB_DOMAIN[0]) / 1609.34, 2),
            "in_model_domain": NB_DOMAIN[0] <= p["nb_pos_m"] <= NB_DOMAIN[1],
            "latest_aadt": None if not latest else {
                "year": latest[0], "aadt": latest[1], "code": latest[2],
                "code_meaning": CODES.get(latest[2], "count-based" if latest[2] is None else latest[2]),
                "nb": nb0[1] if nb0 and nb0[0] == latest[0] else None,
                "sb": sb0[1] if sb0 and sb0[0] == latest[0] else None,
            },
            "k_pct": None if not kd else {"year": kd[0], "k": kd[4], "d": kd[5], "dhv30": kd[3],
                                          "nb_k": next((r[4] for r in s["nb"] if r[0] == kd[0] and len(r) > 4), None),
                                          "sb_k": next((r[4] for r in s["sb"] if r[0] == kd[0] and len(r) > 4), None)},
            "aadt_history": [{"year": r[0], "aadt": r[1], "code": r[2],
                              "nb": next((x[1] for x in s["nb"] if x[0] == r[0]), None),
                              "sb": next((x[1] for x in s["sb"] if x[0] == r[0]), None)} for r in s["aadt"]],
            "volume_count_dates": [{"date": v[0], "interval_min": None if v[1] == "-" else int(v[1]),
                                    "total": int(v[2].replace(",", "")) if v[2] else None} for v in s["vol"]],
            "hourly": [],
            "notes": NOTES.get(sid, []),
        }
        # K% / D% key name kept simple
        entry["k_d"] = entry.pop("k_pct")
        for f in hourly_files:
            fid, d = os.path.basename(f)[:-4].rsplit("_", 1)
            if fid != sid:
                continue
            series, nlanes = read_hourly(f, sid)
            day = date.fromisoformat(d)
            rec = {"date": d, "weekday": day.strftime("%a"), "interval": "hourly",
                   "source": "TCDS Hourly Volume By Lane", "raw_file": f.replace("\\", "/"),
                   "lanes_per_direction": nlanes or None, **series}
            if series["total"] and series["nb"] and series["sb"]:
                tot = sum(series["total"])
                am_h, am_v = peak(series["total"], range(5, 11))
                pm_h, pm_v = peak(series["total"], range(14, 20))
                rec["daily"] = {"nb": sum(series["nb"]), "sb": sum(series["sb"]), "total": tot}
                rec["peaks"] = {
                    "am": {"hour": am_h, "total": am_v, "k": round(am_v / tot, 4),
                           "nb": series["nb"][am_h], "sb": series["sb"][am_h],
                           "d_peak_dir": round(max(series["nb"][am_h], series["sb"][am_h]) / am_v, 3),
                           "peak_dir": "NB" if series["nb"][am_h] > series["sb"][am_h] else "SB"},
                    "pm": {"hour": pm_h, "total": pm_v, "k": round(pm_v / tot, 4),
                           "nb": series["nb"][pm_h], "sb": series["sb"][pm_h],
                           "d_peak_dir": round(max(series["nb"][pm_h], series["sb"][pm_h]) / pm_v, 3),
                           "peak_dir": "NB" if series["nb"][pm_h] > series["sb"][pm_h] else "SB"},
                }
            entry["hourly"].append(rec)
        stations.append(entry)
    stations.sort(key=lambda e: e["nb_pos_m"])

    hand = []
    for nb, v, ids, note in HANDOFF:
        hand.append({"handoff_nb_pos_m": nb, "handoff_aadt_2022": v, "stars_stations": ids,
                     "station_nb_pos_m": pos[ids[0]]["nb_pos_m"] if ids else None,
                     "matches": ids is not None, "includes_frontage_roads": bool(ids and len(ids) > 1),
                     "note": note})

    out = {
        "source": "TxDOT STARS II (MS2 TCDS), https://txdot.public.ms2soft.com/tcds/tsearch.asp?loc=Txdot&mod=TCDS",
        "retrieved": "2026-11-28",
        "search": "County = Bexar, Located On = US0281: 170 records, filtered to US 281 mainline (alias US0281-KG; no ramps, no -XG/-AG frontage roads) between I-35 and just north of Loop 1604",
        "positions": "nb_pos_m / sb_pos_m: meters along the handoff section 5 chains, from snapping TCDS lat/lon to the OSM mainline (tools/project_stations.py). nb + sb is about 25,650 for every station.",
        "fields": {
            "station_type": "permanent = continuous ATR (Perm Station = Yes); short-term = periodic count (video or tube); derived = AADT computed by TxDOT volume balancing, no counts of its own",
            "latest_aadt.code": "TCDS AADT source code; null = based on the station's own counts",
            "k_d": "K% (DHV-30 / AADT) and D% from the most recent year TCDS lists them; nb_k/sb_k are per-direction K%",
            "hourly": "Hour h is h:00-h+1:00 local time. nb/sb/total are vehicles per hour, from TCDS Hourly Volume By Lane (15-min data summed by TCDS for permanent stations)",
            "peaks": "Observed AM (5-11) and PM (14-20) peak hour by two-way total, with K = peak / daily and D = peak-direction share",
        },
        "findings": [
            "Six of the model's twelve 2022 counts match a single STARS mainline station exactly (nb 2900, 5400, 6700, 9100, 10300, 23900).",
            "Five (nb 11500, 13000, 13950, 19000, 21900) equal mainline + frontage-road AADT, not mainline alone. Mainline-only 2022 values there are 81,182 / 74,383 / 155,708 / 138,403 / 120,233.",
            "The 176,296 'S of Nakoma' count belongs to 15H28104 at nb 15612 (N of Nakoma). The station at nb 14025 (15H28106) is new in 2025: 147,576.",
            "Permanent stations A188 and A335 have 15-min data through Dec 2025. On Tue-Thu 2025-10-28..30, the two-way peak hours are 7-8 AM (K 0.066-0.072, D 0.54-0.59 SB) and 3-4 PM (K 0.068-0.072). PM D is 0.55-0.56 NB at A335 but about 0.50-0.52 at A188. The model uses K 0.062 AM / 0.07 PM, D 0.56, and a 5:15 PM peak.",
            "M1247 (S of Loop 1604) peaks later in the PM: 4-6 PM, K 0.077-0.080, D 0.52-0.58 NB.",
        ],
        "handoff_comparison": hand,
        "frontage_road_aadt": {k: v for k, v in raw["frontage_road_aadt"].items() if not k.startswith("_")},
        "stations": stations,
    }
    json.dump(out, open("data/stars-us281.json", "w"), indent=1)
    print(len(stations), "stations,", sum(len(s["hourly"]) for s in stations), "hourly days")


if __name__ == "__main__":
    build()
