# Remember the Merge: San Antonio Traffic Modeler

Handoff for moving the project into Claude Code, using the standard GitHub → Netlify setup.

## 1. What it is

A browser-based, car-by-car (microscopic) traffic simulation of **US 281 (McAllister Freeway) from I-35 to Loop 1604** in San Antonio, built on the corridor's real lane and ramp layout. Every vehicle is its own agent with its own desired speed, following gap, acceleration, braking, politeness and comfort in curves. It shows:

- a live strip of every lane with each car colored by speed
- a zoomable half-mile close-up
- a space-time diagram (speed by location over time) showing stop-and-go waves moving backward
- live stats: trip time, average speed, throughput, vehicles waiting at entrances
- controls for direction, day type, time of day, demand, driver mix, trucks, cruise-control share and curve behavior
- one-click experiment presets

The name puns on "Remember the Alamo". Proposed Netlify site name: `remember-the-merge`, with `rememberthemerge` or `remember-the-merge-satx` as fallbacks.

Current version is also live as a private Claude artifact: https://claude.ai/artifact/XfyokRffZgNpYJU9JEzDdT

## 2. Files

| File | Purpose |
|---|---|
| `index.html` | The entire app: HTML, CSS and JS in one file. No dependencies except the Google Fonts Overpass stylesheet. No build step. |
| `docs/handoff.md` | This document |
| `data/stars-us281.json`, `data/raw/` | TxDOT STARS II count stations, AADT, hourly volumes (§5) |
| `data/sweeps/` | Raw sweep runs (one row per scenario and seed) |
| `tools/sweep.js` | Headless batch runs (Playwright) |
| `tools/summarize_sweep.py` | Averages sweep runs over seeds; prints the §7 tables and writes the `SWEEP` chart data |
| `tools/project_stations.py`, `tools/build_stars_us281.py` | Station positions on the chains, and the STARS JSON build |

### Suggested repo layout

```
remember-the-merge/
├── index.html          # the app (deploy root)
├── README.md           # short public description + OSM attribution
├── netlify.toml        # optional; see §8
├── data/               # future: corridor JSON files split out of index.html
│   └── us281.json
└── tools/
    └── extract_osm.js  # future: the Overpass extraction from §6, as a script
```

## 3. Deploy (Netlify)

- Static site. Netlify deploys automatically from GitHub `main`. The build step copies only `index.html` into `dist/` and publishes that, so `data/`, `docs/` and `tools/` stay off the site.
- `netlify.toml`:

```toml
[build]
  command = "rm -rf dist && mkdir dist && cp index.html dist/"
  publish = "dist"

[[headers]]
  for = "/*"
  [headers.values]
    X-Content-Type-Options = "nosniff"
    Referrer-Policy = "strict-origin-when-cross-origin"
```

- **Attribution is required** under OpenStreetMap's ODbL license: keep "© OpenStreetMap contributors" with a link to https://www.openstreetmap.org/copyright visible on the page. It's already in the sources line at the bottom of `index.html`.
- Custom domain later: point a Gandi domain at the Netlify site.

## 4. Model

### Car following: Intelligent Driver Model (IDM; Treiber, Hennecke & Helbing 2000)

`a = a_max · [1 − (v/v0)^4 − (s*/s)^2]`, where `s* = s0 + v·T + v·Δv / (2√(a·b))`

Per-driver parameters (σ scaled by the "Variety" slider, `vr`):

| Param | Cars | Trucks |
|---|---|---|
| Desired-speed factor `f` × limit | 1.07 ± 0.06·vr (0.85–1.3) | capped at 63 mph |
| Time gap `T` (s) | 0.9 ± 0.3·vr (0.6–2.4); was 1.2 (0.7–2.4) before the Dec 2026 recalibration | +0.4 |
| Max accel `a` (m/s²) | 1.0 ± 0.3·vr | 0.6 |
| Comfortable decel `b` (m/s²) | 1.6 ± 0.3·vr | 1.3 |
| Length (m) | 4.8 | 16 |
| Min gap `s0` (m) | 2 | 2 |
| Curve-comfort multiplier `lat` | 1 ± 0.18·vr | |
| MOBIL politeness `p` | 0.25 ± 0.2·vr | |

- **Inattention noise:** an Ornstein–Uhlenbeck acceleration wobble, `n ← 0.96n + 0.28·N(0,1)·noise·0.5`, applied to human drivers (not AVs). Default `noise` = 0.3 (was 0.5 before reaction time was added).
- **Reaction time:** a first-order lag on human acceleration, `a_applied += (a_wanted − a_applied)·min(1, DT/τ)`, with `τ = react × τF`, `react` default 0.6 s (slider 0–1.5) and per-driver `τF = 1 ± 0.25·vr` (0.6–1.4). Braking harder than 4 m/s² bypasses the lag. A pure 0.8 s delay (replaying the acceleration chosen 0.8 s earlier) was tried first and made the corridor collapse (42 min mean trip); a delay with trend-anticipation was worse. The lag with `react` 0.6 and `noise` 0.3 reproduces the earlier baseline (about 21 min mean, 29 min peak, seeds 1–2).
- **Time step:** 0.25 s. Ballistic update with overlap clamping, front to back, in each lane.

### Lane changes: MOBIL (Kesting, Treiber & Helbing 2007)

- Incentive: `Δa_self + p·(Δa_newFollower + Δa_oldFollower) > 0.2 − bias`
- Safety: new follower's deceleration must stay above −4 m/s² (−6 when urgent)
- Lanes are indexed from the median: **0 = leftmost**, and the rightmost lane is `countAt(s) − 1`. Lanes are added and dropped **on the right**.
- **Exiting drivers:** from 2,000 m before the exit, a bias toward moving right ramps from 0.4 to 3.0, and they won't move left.
- **Lane ending ahead:** within 1,800 m (900 m before the Dec 2026 recalibration), a bias toward moving left ramps from 0.4 to 3.4, and drivers won't move into a lane that is about to end.
- **Discretionary changes:** small keep-right bias (0.1), and a −0.1 bias against moving left.
- Each driver re-evaluates every 0.7–1.3 s, with a 3–5 s cooldown after a change.
- Politeness `p` varies by driver (0.25 ± 0.2, 0–0.8), so low-politeness drivers already tend to stay put when someone faster is behind them. Passing on the right is allowed.

### Lane campers and weavers (rule-breakers)

Optional shares of human passenger cars (`P.camp`, `P.weave`, URL `camp`, `weave`, `wag`), both 0 by default. With both at 0 the model is identical car for car to the one the sweeps used (checked on seed 1 with 20% assertive AVs: same positions and hard-brake count after 40 min).

- Which drivers: one uniform per car from `hash32(c.id,31)`. Campers come from the bottom of the range and weavers from the top, so raising a share only adds drivers, and no stream draws change.
- **Campers (`c.bh='K'`):** desired-speed factor capped at 1.02, politeness 0, no keep-right bias (`c.kr=0`). In `tryLC`, if nobody is within 150 m ahead, or the car ahead isn't slower, they make no discretionary change at all. Mandatory moves (exits, lane ends) are unchanged.
- **Weavers (`c.bh='V'`):** aggressiveness `g = wag × U(0.6, 1.4)`. Desired-speed factor +0.08g, time gap × (1 − 0.25g) (min 0.6 s), acceleration +0.3g, politeness 0, no keep-right bias, threshold `lcT = 0.2 − 0.1g` (min 0.02), minimum gap 2/(1+g) m (min 0.8), accepts new-follower braking up to 4·(1+0.4g) m/s², and re-checks and cooldowns scaled by 1/(1+1.2g).
- First look (seed 1 only; see the 3-seed sweep in §7):
  - 15% campers: mean trip 18.5 vs 17.8 min, hard braking +16%. Campers change lanes about a third less than other drivers.
  - 10% weavers at 1.5×: weavers average 39 mph against about 32 mph for everyone else, with 2.5× the lane changes and 40% of their time in the left lane. Corridor trip time didn't get worse on this seed.
  - Neither result has been swept over seeds yet.

### Autonomous vehicles

Two sliders set the share of passenger cars (not trucks) that are AVs; together they cap at 100%. The driving styles are assumptions for experimenting, not measured from either fleet. Every AV of a type is identical (no spread from the Variety slider).

| Param | Cautious (Waymo-style, `W`) | Assertive (Cybercab-style, `C`) | Wave-damping (CIRCLES-style, `D`) |
|---|---|---|---|
| Desired-speed factor `f` | 1.00 | 1.05 | 1.00 |
| Time gap `T` (s) | 1.2 (was 1.6) | 0.75 (was 1.0) | 0.9 (was 1.2) |
| Max accel `a` / comfortable decel `b` (m/s²) | 1.0 / 1.5 | 1.4 / 2.0 | 1.0 / 1.5 |
| Curve-comfort `lat` | 0.85 | 1.0 | 0.9 |
| MOBIL politeness `p` / threshold | 0.5 / 0.45 | 0.15 / 0.15 | 0.4 / 0.4 |

- No inattention noise and no reaction lag.
- Wave damping (`D` only): `vt` tracks the mean speed of cars in the same lane within 400 m ahead with a 15 s time constant, and the desired speed is capped at `max(vt + 1.5 m/s, 5 m/s)`. With nobody ahead, `vt` relaxes toward the normal desired speed.
- Multi-anticipation: acceleration is the minimum of IDM against the leader and IDM against the second car ahead (gap measured past the leader, never shorter than the gap to the leader).
- Close-up marks them with a cyan (W), magenta (C) or white (D) dot. URL keys `avw`, `avc`, `avd` (percent); the three together cap at 100%.

### Curves

- Curve speed `v_c = √(a_lat · lat_driver · R)`. Default `a_lat` = 2.2 m/s² (0.22 g, slider range 1.0–3.5).
- Anticipation: within 700 m of a curve, `v0 ≤ √(v_c² + 1.6·d)`.

### Ramps

- **Merging:** cars insert into the rightmost lane, two right lanes for 2-lane ramps. If the ramp adds a lane, the zone is [s+5, s+200] m; otherwise [s+30, s+280] m. The car takes the largest gap that meets the minimum front and back gaps and the follower-braking limit.
- **Storage:** each on-ramp holds `lanes × 35` vehicles (`× 80` for freeway connectors), estimated, not measured. Queue beyond that is reported as backed up past the ramp (onto the frontage road or the other freeway). It still enters eventually; the spillback's effect on those roads isn't modeled.
- **Ramp meters** (toggle, off by default; URL `mtr`, rate `mr`): local entrances only, one release per `3600 / (rate × lanes)` s, rate default 900 veh/h per lane. A meter stops holding cars while its queue exceeds storage (queue flush).
- **Forced (zipper) merge:** when a ramp queue is over 8 vehicles, gap requirements drop 40% and the allowed follower braking rises to −6 m/s².
- **Exiting:** each car gets its exit at entry by sampling each downstream exit's `pOff`. A car exits if it reaches the ramp in the ramp's lanes, or in the adjacent lane when that ramp drops a lane. Otherwise it misses the exit and continues. Exiting cars slow toward 24 m/s over the last 200 m.
- **Entry at the upstream end:** a Poisson stream at the boundary flow, inserted into the lane with the biggest gap, with a queue when there is no room.

### Demand

```
hourly flow (veh/h) = AADT(location) × K × D × weekday × demandSlider × peakShape(t)
K: AM 0.062, midday 0.05, PM 0.07
D: 0.56 (midday 0.5)
weekday: 1.10 (or 1.0 for "average day")
peakShape: measured hourly counts at A188 (N of Basse) for this direction, mean of Oct 28–30 2025,
           interpolated between hour midpoints and divided by the busiest hour in the period's first 4 hours
           (midday flat). HP in index.html.
```

Before the Dec 2026 recalibration, peakShape was `0.7 + 0.3·exp(−((t − peak)/3000 s)²)` with the AM peak at 7:45 and the PM peak at 5:15. That held near-peak volume to 8:30 AM, while the counts fall by a third after 8 AM.

### Ramp volume solver (in `plan()`)

1. Each interchange gets a base exchange: 6% of mainline flow per ramp, 12% for freeway connectors (I-410, Loop 1604, I-35).
2. Between consecutive count stations, the gap between the target mainline flow and the running flow is added to on-ramps (if the target is higher) or off-ramps (if lower). Freeway connectors take 3× weight.
3. On-ramp caps: 1,000 veh/h for local ramps, 1,700 veh/h per lane for freeway connectors.
4. `pOff = off / upstream flow`, capped at 0.85.
5. The last stretch (last station to the end) is balanced against the first station beyond the end, if there is one. Before Dec 2026 it wasn't balanced at all, so southbound the I-35 South exit took only its 12% base share. The corridor carries about 140,000 north of the I-35 interchange and 80,000 south of it, so the exit now takes about 43%. Northbound, the Donella and Frontage Rd exits now bring the flow toward the 114,675 north of Loop 1604.

## 5. Corridor data

All positions are **meters along each direction's mainline chain** from the OSM extraction in §6. The northbound chain starts at the south end of the I-37 overlap. The southbound chain starts north of Sonterra/Redland.

- Northbound domain: 2112 → 22202 (I-35 to the Loop 1604 exit), 20.09 km / 12.48 mi
- Southbound domain: 1700 → 23322 (just past the Loop 1604 exit to the I-35 North exit), 21.62 km
- **Converting between directions:** `nb ≈ 25640 − sb` (geographic nearest-point match; error under about 30 m)
- **Display axis:** miles from I-35 = `(nb − 2112) / 1609.34`, total 13.59 mi

### Northbound

```js
lanes: [[2112,2476,3],[2476,2589,4],[2589,2656,3],[2656,3907,4],[3907,6381,3],[6381,8862,4],[8862,8996,5],[8996,10462,4],[10462,11287,5],[11287,11748,4],[11748,13425,3],[13425,13735,4],[13735,14116,5],[14116,15268,4],[15268,15891,5],[15891,17753,4],[17753,18169,5],[18169,18838,4],[18838,19216,5],[19216,21077,4],[21077,21298,5],[21298,22202,4]]
speed (mph): [[2112,6825,60],[6825,22202,65]]
ramps [pos, type, lanes, name, isFreewayConnector]:
 [2476,'on',1,'I-35',1],[2656,'on',1,'I-35',1],[3286,'on',1,'Josephine'],[3907,'off',1,"St. Mary's"],[5035,'on',1,"St. Mary's"],
 [5631,'off',1,'Hildebrand'],[6381,'on',1,'Hildebrand'],[8563,'off',1,'Basse East'],[8996,'off',1,'West Basse'],
 [9748,'off',1,'Jones-Maltsberger'],[10462,'on',2,'Basse / J-M'],[11287,'off',2,'I-410',1],[11748,'off',2,'Airport Blvd'],
 [12199,'off',1,'Airport'],[12596,'off',1,'Isom'],[13425,'on',1,'from I-410',1],[13735,'on',1,'from I-410',1],
 [14116,'off',1,'Nakoma'],[14486,'on',1,'Isom / Nakoma'],[15268,'on',1,'Nakoma'],[15891,'off',1,'Wurzbach'],
 [16973,'off',1,'Bitters'],[17753,'on',1,'Wurzbach'],[18169,'off',1,'Oak Shadows'],[18838,'on',1,'Bitters'],
 [19216,'off',1,'Brook Hollow'],[19893,'off',1,'Thousand Oaks'],[21077,'on',1,'Brook Hollow'],[21298,'off',1,'Donella'],
 [21965,'off',1,'Frontage Rd']
curves [start, end, minRadiusFt, name]:
 [2112,2250,954,'Pearl'],[2275,2725,857,'Pearl / Broadway'],[2725,3400,811,'Josephine S-curve'],[3400,4125,895,"St. Mary's"],
 [4125,4600,1779,'Brackenridge golf course'],[4600,5325,1229,'Brackenridge golf course'],[5525,6450,924,'Zoo / Hildebrand'],
 [6975,7525,2432,'Olmos Dam'],[9350,9825,1160,'Basse / Quarry'],[11175,11800,1419,'I-410 interchange'],
 [14525,15175,1114,'Nakoma to Wurzbach']
```

### Southbound

```js
lanes: [[1700,2305,3],[2305,2614,4],[2614,3773,3],[3773,4529,5],[4529,5557,4],[5557,6279,5],[6279,8785,4],[8785,10384,5],[10384,11743,4],[11743,12933,3],[12933,13329,4],[13329,14439,3],[14439,14622,4],[14622,14929,5],[14929,19302,4],[19302,21740,3],[21740,22926,4],[22926,23322,3]]
speed (mph): [[1700,18841,65],[18841,23322,60]]
ramps:
 [2305,'on',1,'Loop 1604',1],[2614,'off',1,'Donella'],[3773,'on',2,'Loop 1604',1],[4330,'on',1,'Thousand Oaks'],
 [4529,'off',1,'Brook Hollow'],[5557,'on',1,'Brook Hollow'],[6279,'off',1,'Bitters'],[7263,'on',1,'Bitters'],
 [7683,'off',1,'Wurzbach / Nakoma'],[8785,'on',1,'Wurzbach'],[9946,'on',1,'Nakoma'],[10384,'off',2,'San Pedro'],
 [10872,'off',1,'Isom'],[11743,'off',2,'I-410',1],[12298,'off',1,'Airport'],[12933,'on',1,'Airport'],[13329,'off',1,'Sunset'],
 [14439,'on',1,'from I-410',1],[14622,'on',1,'from I-410',1],[14929,'off',2,'Jones-Maltsberger'],[15930,'on',1,'Basse'],
 [16786,'on',1,'Jones-Maltsberger'],[17301,'on',1,'Basse'],[19302,'off',1,'Hildebrand'],[20141,'on',1,'Hildebrand'],
 [20703,'off',1,"St. Mary's"],[21740,'on',1,"St. Mary's"],[22396,'off',1,'Josephine'],[22926,'off',1,'I-35 South',1]
curves:
 [10475,11150,1108,'Wurzbach to Nakoma'],[13875,14475,1313,'I-410 interchange'],[15825,16300,1175,'Quarry / Basse'],
 [18125,18675,2604,'Olmos Dam'],[19175,20150,859,'Hildebrand / Zoo'],[20325,21075,1426,'Brackenridge golf course'],
 [21050,21525,1772,'Brackenridge golf course'],[21525,22275,860,"St. Mary's"],[22300,22950,741,'Josephine S-curve'],
 [23050,23322,868,'Pearl']
```

The two northbound I-35 entrances (2476, 2656) are flagged as freeway connectors. They were missing the flag until Nov 2026, so they had been capped at 1,000 veh/h each like local ramps.

Two cleanups were applied to the raw OSM southbound lanes: a 36 m 6-lane blip at 9946 and an 89 m 5-lane blip at 16786 were merged into the surrounding segments.

### Traffic counts (2025 TxDOT AADT, both directions, mainline only) at northbound chain positions

```js
[[2112,80000],   // ESTIMATE: I-37 traffic continuing north past I-35 (not a count)
 [2725,139913],  // 15H28101  N of I-35                          (derived)
 [5376,148947],  // 15H277    S of Hildebrand                    (derived)
 [6391,149804],  // 15H85     N of Hildebrand                    (derived)
 [9269,132644],  // A188      N of Basse                         (permanent)
 [10675,132647], // 15SP188   S of Sunset / S of Loop 410        (derived)
 [12069,84390],  // 15H28102  Loop 410 interchange, between connectors (derived)
 [13044,77301],  // 15H28103  N of Loop 410, before the I-410 entrances (derived)
 [14025,147576], // 15H28106  S of Nakoma, new station in 2025   (derived)
 [15612,170934], // 15H28104  N of Nakoma / S of Wurzbach        (derived)
 [18733,148918], // A335      N of Oak Shadows                   (permanent)
 [21688,150164], // M1247     S of Loop 1604                     (video counts)
 [24252,114675]] // 15SP330   N of Loop 1604, S of Redland       (derived)
```

Values are mainline only. Positions come from snapping each STARS station's coordinates to the chain (`tools/project_stations.py`). Station details, directional AADT, K/D and Tue-Thu hourly NB/SB volumes are in `data/stars-us281.json`. "Derived" stations have no counts of their own; TxDOT fills them in by volume balancing (AADT code 8).

Where a measured station sits near a derived one, the measured one is used: A188 instead of 15S69A (same value), M1247 instead of 15H28105 (same value), and A335 instead of 15H23. 15H23 (nb 19606, 166,787 derived) is 900 m north of A335 (148,918 measured) with only the Bitters entrance between them, so the two can't both be right.

History of this table:
- Until Nov 2026 it used 2022 values at hand-placed positions, and five of them included frontage roads: 98,867 at 11500, 85,176 at 13000, 176,296 at 13950 (that station is really at 15612, north of Nakoma), 155,645 at 19000 and 158,128 at 21900.
- It then briefly used mainline-only 2022 values. 2022 was low at several stations because of the US 281 expansion work, so it was switched to 2025.

Other counts, for reference (2002 / 2012 / 2017 / 2019 / 2021 / 2022):

- N of Hildebrand: 135k / 155k / 169k / 170k / 136k / 140k
- S of Nakoma: 158k / 189k / 190k / 195k / 116k / 176k
- S of Loop 1604: 111k / 114k / 102k / 107k / 101k / 158k (+39% after the 2022 US 281 expansion)

TxDOT moved several count stations in 2021, so some series break there. The 2022 values for S of Nakoma and S of Loop 1604 in this list include frontage roads (see above).

## 6. How the geometry was extracted (reproducible)

Overpass query, run through the `maps.mail.ru` Overpass mirror because overpass-api.de returned 406/502 that day:

```
[out:json][timeout:90];
way["highway"="motorway"]["ref"~"US 281"](29.42,-98.53,29.63,-98.44)->.m;
node(w.m)->.mn;
way(bn.mn)["highway"="motorway_link"]->.l;
(.m;.l;);
out body geom;
```

Processing steps (JS ran in the browser; port to `tools/extract_osm.js`):

1. Split ways into mainline (`highway=motorway`) and links (`motorway_link`).
2. **Build chains:** find head ways (first node isn't any other mainline way's last node), then follow `lastNode → firstNode`. This gives exactly 2 chains: northbound (107 ways, 15.94 mi) and southbound (98 ways, 15.95 mi).
3. **Distances:** cumulative haversine along each chain.
4. **Lanes and speed:** merge consecutive ways with the same `lanes` and `maxspeed` tags into segments.
5. **Curvature:** resample every 25 m. The radius is the circumcircle of the points at s−100, s, s+100 m (local equirectangular projection at 29.5°N). Keep runs under 4,000 ft and record the minimum radius, then extend each run by 100 m on both sides. The model uses curves under about 2,700 ft.
6. **Ramps:** a link whose first node lies on the chain is an exit (`off`) at that distance; one whose last node lies on it is an entrance (`on`). Names come from `destination:ref`, `destination` and `destination:street`; ramp lanes from the link's `lanes` tag.
7. **Direction cross-reference:** for each southbound point every 250 m, find the nearest northbound point. Result: `nb ≈ 25640 − sb`.

## 7. Calibration status and findings

Results below are from single random runs; treat them as directional.

- **Northbound, weekday PM:** the first breakdown happens at **Nakoma** around 4:45 PM and spreads to Wurzbach, Bitters and Brook Hollow by 5:15. Peak I-35 → 1604 trip time is about 28–30 minutes. Downtown (the I-35 connectors merging into a lane that drops at St. Mary's) is congested from about 4:30.
  - **Cause:** past I-410 the road is 3 lanes for about a mile. Two I-410 connectors (13425, 13735) each add a lane, the Nakoma exit drops one about 380 m later, and the pattern repeats at Wurzbach, all on a curve of about 1,114 ft radius. This matches the observed weekday pattern, which was missed when the model assumed a plain 4-lane cross-section.
- **Southbound, weekday AM:** backups start at the Loop 1604 connector merges and from Wurzbach/Nakoma south, plus around Hildebrand. This matches the known 1604 → Wurzbach morning backup.
- **Curves on vs. off** (earlier version): about 2 minutes difference at the PM peak. Curves trigger waves but aren't the main source of delay; lane drops, weaving and volume dominate.
- **Identical, attentive drivers** cut peak trip time by about 5 minutes (roughly 28 → 23) in the earlier version: the phantom-jam effect.
- **Ramp queues** can grow into the hundreds, mostly on the I-410 connectors and the I-35 connectors. That means demand exceeds what the merge can absorb; on the real road it backs up onto I-410 or the frontage roads.
- **Known IDM behavior:** speeds drop noticeably as flow approaches capacity, so free flow at moderate volume is around 58–62 mph.

### AV share sweep, first pass (Nov 2026; superseded below)

Run before reaction time, the wave-damping type, ramp storage and the I-35 connector fix.

`tools/sweep.js`, northbound weekday PM, 3 seeds per point, metrics over 4:30–6:00 PM. "Waiting" is the most vehicles queued to get on (upstream end plus all on-ramps) at any moment.

| AV style | Share of cars | Mean trip, min | Peak trip, min | Mainline under 20 mph | Max waiting |
|---|---|---|---|---|---|
| none | 0% | 20.6 | 29.1 | 47% | 1,464 |
| Cautious (W) | 10% | 21.2 | 29.8 | 50% | 1,816 |
| | 20% | 21.1 | 28.9 | 52% | 2,189 |
| | 30% | 20.9 | 28.8 | 53% | 2,612 |
| | 50% | 17.2 | 20.3 | 46% | 4,009 |
| | 100% | 14.7 | 17.1 | 51% | 7,748 |
| Assertive (C) | 10% | 20.6 | 28.7 | 48% | 1,259 |
| | 20% | 19.4 | 27.8 | 45% | 1,036 |
| | 30% | 18.5 | 26.8 | 44% | 922 |
| | 50% | 16.6 | 22.6 | 41% | 677 |
| | 100% | 13.8 | 16.3 | 37% | 843 |

- Cautious AVs show no gain up to 30%. The faster trips at 50%+ are not smoothing: their 1.6 s gaps cut capacity, so fewer cars get on and the entry queues grow 3–5×. The mainline gets faster by starving the ramps.
- Assertive AVs help steadily from about 20%: shorter gaps add capacity and the queues shrink. Most of the gain looks like capacity, not wave damping.
- There's no single share where stop-and-go disappears. In this model the PM rush is over capacity at the lane drops and weaves past I-410, and smoothing can't fix overload. The CIRCLES-style smoothing effect should show up best near but below capacity. Next test: demand at 80–90%, and an AV type with human gaps but no wobble, to separate smoothing from capacity.

### AV, damping and ramp-meter sweep (Nov 2026; old counts, superseded below)

`tools/sweep.js`, northbound weekday PM, 3 seeds per row, metrics over 4:30–6:00 PM, with reaction time, ramp storage and the I-35 connector fix. **Hard brakes** = vehicle-seconds braking harder than 2 m/s² per vehicle-hour (a stop-and-go proxy). **Backup** = most vehicles queued beyond full on-ramps at once.

Demand 100% (over capacity at the I-410–Wurzbach weaves):

| Scenario | Mean trip | Peak trip | Hard brakes | Out, veh/h | Max waiting | Backup |
|---|---|---|---|---|---|---|
| No AVs | 21.4 | 29.2 | 36 | 5,903 | 1,661 | 1,038 |
| Cautious 10 / 20 / 30 / 50% | 20.8 / 20.2 / 17.9 / 15.8 | 29.4 / 26.9 / 24.0 / 18.2 | 24 / 16 / 11 / 8 | 5,976 / 6,055 / 6,173 / 5,925 | 2,071 / 2,556 / 3,201 / 4,655 | 1,514 / 2,050 / 2,738 / 4,282 |
| Assertive 10 / 20 / 30 / 50% | 20.3 / 18.9 / 18.1 / 15.8 | 29.5 / 27.8 / 24.6 / 22.2 | 36 / 33 / 32 / 30 | 6,004 / 6,186 / 6,324 / 6,530 | 1,510 / 1,272 / 1,189 / 956 | 1,020 / 898 / 868 / 733 |
| Damping 10 / 20 / 30 / 50% | 20.9 / 19.9 / 19.8 / 17.8 | 29.5 / 28.1 / 25.3 / 20.7 | 16 / 11 / 9 / 8 | 5,977 / 6,065 / 6,044 / 5,925 | 1,802 / 2,019 / 2,545 / 3,707 | 1,261 / 1,588 / 2,127 / 3,338 |
| Ramp meters on | 21.2 | 28.3 | 36 | 5,945 | 1,722 | 1,042 |

Demand 85% (just under capacity):

| Scenario | Mean trip | Peak trip | Hard brakes | Out, veh/h | Max waiting | Backup |
|---|---|---|---|---|---|---|
| No AVs | 14.9 | 18.0 | 26 | 5,798 | 49 | 0 |
| Cautious 10 / 20 / 30 / 50% | 14.7 / 14.5 / 14.8 / 14.3 | 17.6 / 16.5 / 17.7 / 15.5 | 22 / 16 / 13 / 9 | 5,832 / 5,821 / 5,872 / 5,680 | 168 / 407 / 446 / 1,452 | 33 / 278 / 257 / 1,137 |
| Assertive 10 / 20 / 30 / 50% | 14.4 / 13.9 / 13.6 / 13.1 | 16.6 / 15.8 / 15.8 / 13.8 | 25 / 24 / 23 / 22 | 5,844 / 5,921 / 5,958 / 6,048 | 81 / 56 / 41 / 116 | 17 / 6 / 5 / 59 |
| Damping 10 / 20 / 30 / 50% | 14.8 / 14.8 / 14.7 / 15.2 | 17.9 / 18.0 / 16.9 / 17.4 | 15 / 11 / 10 / 9 | 5,799 / 5,823 / 5,783 / 5,623 | 55 / 99 / 335 / 1,003 | 0 / 14 / 174 / 862 |
| Ramp meters on | 14.4 | 16.3 | 24 | 5,850 | 79 | 2 |

Findings:

- **Smoothness and speed are different questions.** Wave-damping AVs cut hard braking by more than half at 10% and by about 70% at 20–30%, at both demand levels. The cut is far bigger than the AVs' own share, so the human drivers behind them are braking less too. But trip time barely moves until 30%+, because delay comes from bottleneck capacity, not from waves.
- **Above about 30%, damping and cautious AVs cost capacity:** entrance queues and spillback grow 2–4×. The mainline gets faster partly by holding cars on the ramps.
- **Assertive AVs are the only type that improves trip time, throughput and queues together,** but they don't reduce hard braking much: they add capacity, they don't damp waves.
- **Ramp meters:** small help near capacity (peak 18.0 → 16.3 min at 85% demand, with almost no added waiting), almost none when over capacity.
- **To answer "what share smooths the flow":** about 10–20% wave-damping vehicles, if smooth means far fewer hard stops. No share of these AV types fixes travel time on a corridor that's over capacity.

### Mainline-only counts (Nov 2026)

All results above used the old count table, which included frontage roads at five stations (§5). Weekday PM, no AVs, seed 1 (same metrics as `tools/sweep.js`, run in the browser):

| Direction | Counts | Mean trip | Peak trip | Under 20 mph | Hard brakes | Out, veh/h | Max waiting | Backup |
|---|---|---|---|---|---|---|---|---|
| Northbound | old (2022 + frontage) | 21.4 | 28.0 | 52% | 36 | 5,793 | 1,838 | 1,116 |
| Northbound | 2022 mainline | 16.0 | 18.8 | 29% | 22 | 5,754 | 768 | 308 |
| Northbound | **2025 mainline (current)** | 18.7 | 23.8 | 45% | 26 | 6,271 | 1,883 | 1,154 |
| Southbound | old (2022 + frontage) | 28.7 | 42.7 | 65% | 36 | 4,863 | 3,355 | 1,816 |
| Southbound | 2022 mainline | 24.5 | 37.1 | 60% | 38 | 4,759 | 429 | 178 |
| Southbound | **2025 mainline (current)** | 30.1 | 42.3 | 64% | 37 | 4,773 | 2,558 | 618 |

With 2025 counts, northbound is over capacity again but less severely than with the old table: peak trip is about 4 minutes shorter, and 6,271 veh/h get through instead of 5,793. Southbound is about the same as with the old table. The AV and ramp-meter tables above used the old counts; the next section re-runs them.

### AV sweep on 2025 counts, 0–100% (Nov 2026, current)

Same setup as the earlier sweep (`tools/sweep.js` metrics, northbound weekday PM, seeds 1–3, metrics over 4:30–6:00 PM), with the 2025 mainline counts and shares up to 100%. Raw runs are in `data/sweeps/nb-pm-2025-counts.csv`; `python tools/summarize_sweep.py data/sweeps/nb-pm-2025-counts.csv` prints these tables. The Impact card in the page charts the same means. These runs used the browser-pane harness (the same code as `tools/sweep.js` with its hook), because Playwright wasn't installed.

**Trip time counts only cars on the freeway.** When AVs cut capacity, fewer cars get on, so trip time can fall while thousands of cars wait at the entrances. Read trip time together with "Out" and "Max waiting".

Demand 100%:

| Scenario | Mean trip | Peak trip | Hard brakes | Out, veh/h | Max waiting | Backup |
|---|---|---|---|---|---|---|
| No AVs | 19.1 | 24.9 | 28 | 6,252 | 1,900 | 1,189 |
| Cautious 10 / 20 / 30 / 50 / 75 / 100% | 19.2 / 19.8 / 19.1 / 16.6 / 15.1 / 13.8 | 24.8 / 25.4 / 24.4 / 18.6 / 16.4 / 14.5 | 20 / 14 / 10 / 9 / 7 / 5 | 6,276 / 6,290 / 6,252 / 5,906 / 5,517 / 4,824 | 2,132 / 2,632 / 3,384 / 4,836 / 6,691 / 9,321 | 1,487 / 2,030 / 2,938 / 4,401 / 6,198 / 8,777 |
| Assertive 10 / 20 / 30 / 50 / 75 / 100% | 18.8 / 18.1 / 17.6 / 16.2 / 14.4 / 13.7 | 25.9 / 25.0 / 22.8 / 20.7 / 16.6 / 15.7 | 29 / 28 / 27 / 27 / 24 / 22 | 6,171 / 6,361 / 6,576 / 6,733 / 6,787 / 6,994 | 1,716 / 1,500 / 1,208 / 1,074 / 1,511 / 1,552 | 1,007 / 987 / 894 / 866 / 1,315 / 1,341 |
| Damping 10 / 20 / 30 / 50 / 75 / 100% | 20.1 / 19.2 / 19.4 / 19.6 / 19.6 / 17.5 | 27.7 / 25.4 / 24.8 / 22.5 / 21.5 / 19.6 | 14 / 9 / 9 / 9 / 9 / 7 | 6,150 / 6,286 / 6,154 / 5,894 / 5,385 / 4,621 | 1,967 / 1,927 / 2,703 / 4,047 / 6,176 / 9,113 | 1,320 / 1,523 / 2,333 / 3,636 / 5,728 / 8,630 |
| Ramp meters on | 19.5 | 24.9 | 29 | 6,204 | 1,916 | 1,070 |

Demand 85%:

| Scenario | Mean trip | Peak trip | Hard brakes | Out, veh/h | Max waiting | Backup |
|---|---|---|---|---|---|---|
| No AVs | 14.5 | 17.1 | 23 | 5,782 | 331 | 216 |
| Cautious 10 / 20 / 30 / 50 / 75 / 100% | 14.6 / 14.9 / 15.1 / 15.0 / 14.4 / 13.6 | 16.7 / 17.2 / 17.8 / 16.9 / 15.3 / 13.8 | 19 / 15 / 12 / 9 / 8 / 7 | 5,890 / 5,954 / 5,768 / 5,887 / 5,329 / 4,676 | 352 / 307 / 615 / 1,095 / 3,109 / 5,713 | 249 / 224 / 452 / 797 / 2,703 / 5,263 |
| Assertive 10 / 20 / 30 / 50 / 75 / 100% | 14.1 / 13.8 / 13.5 / 13.3 / 12.9 / 12.6 | 15.9 / 14.9 / 14.4 / 14.1 / 13.6 / 13.1 | 23 / 23 / 23 / 22 / 22 / 21 | 5,875 / 5,876 / 5,918 / 6,047 / 6,101 / 6,224 | 211 / 217 / 214 / 217 / 301 / 456 | 118 / 113 / 119 / 111 / 239 / 352 |
| Damping 10 / 20 / 30 / 50 / 75 / 100% | 14.4 / 14.7 / 14.8 / 16.2 / 17.6 / 15.7 | 16.5 / 16.4 / 16.6 / 19.1 / 20.2 / 17.0 | 13 / 9 / 7 / 7 / 8 / 9 | 5,835 / 5,931 / 5,953 / 5,803 / 5,337 / 4,571 | 275 / 238 / 236 / 937 / 2,530 / 5,445 | 170 / 142 / 143 / 685 / 2,129 / 4,997 |
| Ramp meters on | 14.6 | 16.9 | 22 | 5,838 | 267 | 185 |

Findings (the earlier conclusions hold, with the curve now extended to 100%):

- **Assertive AVs are still the only type that improves trip time, throughput and queues together.** At 100% demand: peak trip 24.9 → 20.7 min at 50% and 15.7 min at 100%, and throughput rises steadily to 6,994 veh/h (+12%). Queues to get on are lowest at about 50% and creep back up at 75–100%. Hard braking barely changes (28 → 22): they add capacity, they don't damp waves.
- **Wave-damping AVs halve hard braking at 10% and cut it by two-thirds from 20%,** with no capacity cost up to about 20–30%. Past that they cost capacity: at 100% share, throughput falls 26% and about 9,000 cars are waiting to get on.
- **Cautious AVs reduce hard braking steadily (28 → 5 at 100%),** but their 1.6 s gaps cost capacity from about 50%. Their trip-time gains at 50%+ come mostly from holding cars at the entrances: at 100%, 23% less traffic gets through and about 9,300 cars wait.
- **Near capacity (85% demand), 20–30% wave-damping is the sweet spot:** hard brakes 23 → 7–9, with trip time and queues about the same or slightly better. Above 50% it makes trips slower.
- **Ramp meters** make almost no difference with these counts at either demand level.
- **"What share smooths the flow":** 10–20% wave-damping vehicles, if smooth means far fewer hard stops. Only assertive (short-gap) AVs shorten trips without holding traffic back.

### Lane campers and weavers sweep (Nov 2026)

Northbound weekday PM, 100% demand, 4:30–6:00 PM, seeds 1–3, run in the browser with the same metrics as `tools/sweep.js`. Raw runs are in `data/sweeps/nb-pm-2025-behavior.csv`; tables are from `python tools/summarize_behavior.py`. The no-rule-breaker baseline is identical to the AV sweep's "No AVs" row (19.1 / 24.9 min, 6,252 veh/h), so the two sweeps compare directly. Seed-to-seed spread is about ±0.5 min on mean trip and ±1.5 min on peak trip, so changes under about 3% are noise.

| Campers | Weavers | Aggressiveness | Mean trip | Peak trip | Hard brakes | Out, veh/h | Max waiting |
|---|---|---|---|---|---|---|---|
| 0% | 0% | - | 19.1 | 24.9 | 28.3 | 6,252 | 1,900 |
| 5% | 0% | - | 19.6 (+3%) | 25.2 (+1%) | 28.3 (+0%) | 6,186 | 1,921 |
| 10% | 0% | - | 19.3 (+1%) | 25.4 (+2%) | 28.6 (+1%) | 6,203 | 1,876 |
| 15% | 0% | - | 19.3 (+1%) | 23.8 (−4%) | 28.9 (+2%) | 6,160 | 1,821 |
| 25% | 0% | - | 18.8 (−1%) | 24.8 (−0%) | 27.6 (−2%) | 6,219 | 1,758 |
| 40% | 0% | - | 18.4 (−4%) | 24.7 (−1%) | 27.0 (−5%) | 6,145 | 1,719 |
| 0% | 5% | 1.0 | 18.7 (−2%) | 23.5 (−5%) | 28.9 (+2%) | 6,234 | 1,656 |
| 0% | 10% | 0.5 | 19.1 (−0%) | 24.7 (−1%) | 29.6 (+5%) | 6,283 | 1,552 |
| 0% | 10% | 1.0 | 19.0 (−0%) | 25.5 (+3%) | 30.9 (+9%) | 6,200 | 1,518 |
| 0% | 10% | 1.5 | 18.3 (−4%) | 22.6 (−9%) | 29.8 (+5%) | 6,359 | 1,364 |
| 0% | 10% | 2.0 | 18.8 (−1%) | 25.2 (+1%) | 32.5 (+15%) | 6,227 | 1,326 |
| 0% | 20% | 1.0 | 18.1 (−5%) | 22.9 (−8%) | 32.2 (+14%) | 6,323 | 1,244 |
| 0% | 30% | 1.0 | 17.4 (−9%) | 21.2 (−15%) | 32.1 (+13%) | 6,349 | 1,102 |
| 15% | 10% | 1.0 | 18.6 (−3%) | 23.1 (−7%) | 29.0 (+3%) | 6,315 | 1,421 |

Per driver type (human passenger cars, 3-seed means): mph / lane changes per vehicle-hour / hard-brake events per vehicle-hour / share of time in the left lane.

| Scenario | Typical drivers | Campers | Weavers |
|---|---|---|---|
| None | 29.0 / 26.9 / 12.4 / 0.20 | | |
| 15% campers | 28.6 / 27.4 / 12.6 / 0.19 | 28.7 / 18.7 / 12.0 / 0.24 | |
| 40% campers | 28.8 / 28.0 / 12.2 / 0.18 | 29.2 / 19.2 / 11.4 / 0.22 | |
| 10% weavers ×0.5 | 29.9 / 29.2 / 13.5 / 0.19 | | 34.9 / 55.9 / 12.8 / 0.35 |
| 10% weavers ×1.0 | 30.0 / 29.5 / 14.2 / 0.19 | | 35.9 / 71.3 / 14.4 / 0.38 |
| 10% weavers ×2.0 | 30.7 / 31.1 / 15.4 / 0.20 | | 37.6 / 103.0 / 19.0 / 0.40 |
| 30% weavers ×1.0 | 35.2 / 36.1 / 16.9 / 0.18 | | 40.4 / 87.5 / 17.9 / 0.36 |
| 15% campers + 10% weavers | 31.0 / 30.8 / 13.8 / 0.19 | 31.1 / 20.8 / 13.0 / 0.23 | 36.9 / 75.5 / 14.2 / 0.36 |

Findings:

- **Lane campers make no measurable difference, even at 40%.** They change lanes about 30% less and sit in the left lane a bit more (23% of the time against 19–20%), but trip time, hard braking and throughput stay within seed noise. This is probably the model, not the road. Campers only stay put when the road ahead is open, which is rare in the rush; their desired speed (≤1.02× the limit) is close to everyone else's (1.07× on average); and passing on the right costs nothing in MOBIL. What the model leaves out is the real cost: the slowdown and conflicts when faster drivers queue behind a camper and dart right.
- **Weavers raise hard braking by 5–15%,** growing with share and aggressiveness. Weavers make 2–4× as many lane changes and spend about 38% of their time in the left lane.
- **Weavers gain 6–9 mph over typical drivers in the same traffic** (about 36 against 30 mph at 10%), more as they get more aggressive.
- **But corridor trip time improves with more weavers** (−9% mean and −15% peak at 30%), and typical drivers get faster too. This comes from capacity, not weaving: weavers keep shorter time gaps (down to 0.6 s), which packs more cars per lane, the same mechanism that makes assertive AVs help. The model has no crashes or crash risk, so short gaps cost nothing here. Don't read it as "weaving helps traffic". Separating the gap effect from the lane-change effect (weavers with normal gaps) is a cheap next run.

### Recalibration against observed trip times (Dec 2026)

Check: weekday travel times over NB chain 2,600–11,000 m (just north of I-35 to just south of I-410, 5.2 mi, about 5.0 min at the limit) from one commuter's phone location history, Dec 2025 – Dec 2026 (109 PM northbound and 167 AM southbound trips; raw data not in the repo), against the model's median for non-truck cars entering in the same 15 minutes, 100% demand, seeds 1–3.

Before (T = 1.2 s): PM northbound matched until 4:30, then ran 7.8–8.3 min against about 6–7.3 observed, and stayed jammed after 5:45 when observed traffic was back at free flow (4.6–4.9). AM southbound was far off: 9.3 min at 7:15 (observed 5.4 over 130 trips), 12–18 min from 7:30 to 8:45 (observed about 5).

Diagnosis (AM southbound): queues from two lane drops at exits, Hildebrand (4 → 3) and I-35 South (4 → 3). The model passed only about 5,100 veh/h at A188 while jammed, where TxDOT measured 5,807–6,081 veh/h southbound 7–8 AM with traffic observed at about 60 mph. The 3-lane section stalled at about 1,750 veh/h/lane. Geometry matches OSM.

Changes, each needed (tested one at a time on seed 1; none alone fixed AM southbound):
1. End-of-corridor balancing in the ramp solver (above).
2. Measured hourly peak shape (above).
3. Drivers leave an ending lane from 1,800 m.
4. Human time gap 0.9 s (was 1.2), so lanes reach about 2,000 veh/h before breaking down. Noise and reaction lag eat into IDM's nominal capacity, so T here is a calibration parameter, not a measured headway. AV gaps were scaled by the same 0.75 to keep their relation to people.

After (3 seeds; observed in brackets):

| Stretch, 15-min bin | Model | Observed |
|---|---|---|
| AM SB 7:15 | 6.0–6.2 | 5.4 |
| AM SB 7:30 | 6.4–6.6 | 5.0 |
| AM SB 8:00 | 6.4–8.7 | 4.9 (6 trips) |
| PM NB 16:45–17:30 | 6.1–7.7 | 6.0–7.3 |
| PM NB 17:45–18:15 | 6.2–7.1 | 4.6–4.9 |

- End to end, PM northbound is 19.1–21.4 min mean and 21.3–22.5 min peak, against 19.1 / 24.9 before. The PM jam north of I-410 is kept: about 18–22 mph at Nakoma–Wurzbach at 5:00–5:30 PM.
- AM northbound and midday in both directions run near free flow.
- PM southbound (counter-peak) is still heavily congested: 36 min peak, down from 43. That's likely too high. The model uses D = 0.56 for every direction, while A188 measured only 5,171 veh/h southbound at the PM peak, against about 5,700 in the model.
- Remaining gaps:
  - Model AM peak demand at A188 is about 17% under the measured 6,081 veh/h.
  - Counter-peak demand is too high.
  - Next step: replace `K × D` with measured directional hourly shares (A188: hourly count ÷ 3-day total) and re-check the 3-lane sections.
  - Jams linger 15–30 min longer than observed after the peak in both directions.
- The AV and rule-breaker sweeps above were run before this recalibration. They're superseded by the re-run below.

### Sweeps on the recalibrated model (Dec 2026, current)

All 159 runs, same scenarios as before, northbound weekday PM, 4:30–6:00 PM, seeds 1–3, run with `tools/sweep_node.js` (8 in parallel, about 25 min). Node gives different evenings per seed than a browser; 3-seed means agreed within seed noise on three cases checked against the browser. Raw runs: `data/sweeps/nb-pm-2025-recal-av.csv` and `nb-pm-2025-recal-behavior.csv`. The page's SWEEP constant is from `python tools/summarize_sweep.py data/sweeps/nb-pm-2025-recal-av.csv out.json`. The no-AV baseline varies about ±1.5 min (±7%) between seeds on mean trip.

Demand 100%:

| Scenario | Mean trip | Peak trip | Hard brakes | Out, veh/h | Max waiting | Backup |
|---|---|---|---|---|---|---|
| No AVs | 21.6 | 25.3 | 76 | 6,210 | 1,767 | 1,188 |
| Cautious 10 / 20 / 30 / 50 / 75 / 100% | 19.6 / 21.1 / 18.2 / 17.1 / 15.2 / 13.9 | 22.0 / 23.7 / 20.1 / 19.1 / 16.8 / 14.6 | 62 / 53 / 37 / 24 / 13 / 11 | 6,398 / 6,522 / 6,446 / 6,515 / 6,273 / 5,762 | 1,820 / 2,337 / 2,968 / 3,929 / 5,985 / 8,296 | 1,288 / 2,057 / 2,693 / 3,670 / 5,638 / 7,785 |
| Assertive 10 / 20 / 30 / 50 / 75 / 100% | 18.4 / 18.2 / 18.1 / 14.3 / 13.5 / 12.8 | 22.5 / 20.1 / 21.3 / 15.9 / 15.6 / 13.2 | 70 / 72 / 75 / 58 / 58 / 57 | 6,416 / 6,485 / 6,691 / 6,840 / 7,159 / 7,627 | 1,202 / 1,232 / 1,007 / 1,084 / 1,042 / 982 | 889 / 992 / 785 / 920 / 872 / 791 |
| Damping 10 / 20 / 30 / 50 / 75 / 100% | 21.1 / 20.3 / 19.8 / 19.2 / 18.7 / 17.0 | 24.8 / 23.5 / 22.9 / 21.5 / 20.0 / 18.3 | 37 / 20 / 12 / 11 / 13 / 13 | 6,440 / 6,644 / 6,623 / 6,209 / 5,846 / 5,055 | 1,431 / 1,396 / 1,792 / 3,505 / 5,712 / 8,594 | 1,030 / 1,106 / 1,534 / 3,184 / 5,281 / 8,150 |
| Ramp meters on | 19.5 | 21.7 | 67 | 6,254 | 1,817 | 1,289 |

Demand 85%:

| Scenario | Mean trip | Peak trip | Hard brakes | Out, veh/h | Max waiting | Backup |
|---|---|---|---|---|---|---|
| No AVs | 13.0 | 13.3 | 28 | 5,394 | 221 | 126 |
| Cautious 10 / 20 / 30 / 50 / 75 / 100% | 13.1 / 13.2 / 13.4 / 14.0 / 13.9 / 13.6 | 13.4 / 13.5 / 13.9 / 14.8 / 14.5 / 14.2 | 26 / 25 / 24 / 20 / 13 / 10 | 5,567 / 5,833 / 6,096 / 6,253 / 6,098 / 5,634 | 320 / 352 / 452 / 839 / 1,833 / 4,265 | 190 / 253 / 328 / 650 / 1,555 / 3,858 |
| Assertive 10 / 20 / 30 / 50 / 75 / 100% | 12.9 / 12.8 / 12.7 / 12.5 / 12.3 / 12.2 | 13.3 / 13.0 / 13.0 / 12.7 / 12.5 / 12.3 | 27 / 26 / 24 / 23 / 24 / 27 | 5,398 / 5,410 / 5,452 / 5,472 / 5,588 / 5,937 | 181 / 333 / 118 / 54 / 130 / 334 | 71 / 234 / 50 / 5 / 65 / 266 |
| Damping 10 / 20 / 30 / 50 / 75 / 100% | 13.1 / 13.2 / 13.4 / 15.0 / 16.5 / 15.8 | 13.4 / 13.4 / 13.9 / 16.2 / 17.7 / 17.4 | 18 / 12 / 9 / 6 / 10 / 18 | 5,468 / 5,683 / 5,947 / 6,426 / 5,818 / 5,017 | 295 / 198 / 304 / 276 / 1,549 / 4,495 | 191 / 95 / 194 / 187 / 1,295 / 4,107 |
| Ramp meters on | 13.0 | 13.3 | 28 | 5,380 | 205 | 123 |

Lane campers and weavers (100% demand):

| Campers | Weavers | Aggressiveness | Mean trip | Peak trip | Hard brakes | Out, veh/h | Max waiting |
|---|---|---|---|---|---|---|---|
| 0% | 0% | - | 21.6 | 25.3 | 76.0 | 6,210 | 1,767 |
| 5% | 0% | - | 19.6 (−9%) | 22.8 (−10%) | 72.1 (−5%) | 6,345 | 1,545 |
| 10% | 0% | - | 21.1 (−2%) | 23.8 (−6%) | 75.5 (−1%) | 6,279 | 1,587 |
| 15% | 0% | - | 19.5 (−10%) | 21.4 (−15%) | 69.5 (−9%) | 6,414 | 1,447 |
| 25% | 0% | - | 18.9 (−12%) | 21.6 (−15%) | 69.7 (−8%) | 6,306 | 1,498 |
| 40% | 0% | - | 18.2 (−16%) | 20.0 (−21%) | 65.8 (−13%) | 6,467 | 1,159 |
| 0% | 5% | 1.0 | 20.3 (−6%) | 22.5 (−11%) | 74.9 (−1%) | 6,331 | 1,464 |
| 0% | 10% | 0.5 | 19.9 (−8%) | 22.2 (−12%) | 73.1 (−4%) | 6,411 | 1,236 |
| 0% | 10% | 1.0 | 19.1 (−11%) | 22.3 (−12%) | 75.1 (−1%) | 6,378 | 1,005 |
| 0% | 10% | 1.5 | 17.7 (−18%) | 21.0 (−17%) | 67.2 (−12%) | 6,466 | 854 |
| 0% | 10% | 2.0 | 17.7 (−18%) | 19.5 (−23%) | 69.8 (−8%) | 6,443 | 763 |
| 0% | 20% | 1.0 | 16.8 (−22%) | 18.5 (−27%) | 62.8 (−17%) | 6,515 | 744 |
| 0% | 30% | 1.0 | 15.3 (−29%) | 16.2 (−36%) | 46.8 (−38%) | 6,364 | 503 |
| 15% | 10% | 1.0 | 17.7 (−18%) | 19.4 (−23%) | 68.6 (−10%) | 6,501 | 840 |

Findings, and what changed from the old calibration:

- **Hard braking is about 2.7× higher across the board** (76 against 28 per vehicle-hour with no AVs) because of the shorter human gaps. Nothing checks this metric against real data, so compare it only between scenarios.
- **Assertive AVs are still the only type that improves everything together.**
  - At 50%: mean trip −34%, throughput +10%, fewer cars waiting.
  - At 100%: throughput +23%.
  - Hard braking only falls at 50% and above.
- **Damping AVs are still the best for smoothness:** hard braking −51% at 10% and −74% at 20%, with a small trip-time gain. Above 30% they cut throughput and hold thousands of cars at the entrances, as before.
- **Cautious AVs now help trip time even at 10–30%** (they made it slightly worse on the old model) and cut hard braking steadily. Above 20%, waiting at the entrances grows fast (3,900 at 50%), so part of the trip-time gain is cars held back, as before.
- **Ramp meters:** mean trip −10%, waiting unchanged.
- **Campers now seem to help a little** (−10 to −16% at 15–40%). That's at most twice the seed noise, but it's consistent. They change lanes about a third less and cruise at the limit, so they cause fewer disturbances. The model still has no cost for being stuck behind a camper, so don't read this as a recommendation.
- **Weavers still "help"** (−29% mean trip at 30%), for the same reason as before: their gaps (about 0.68 s at aggressiveness 1) are shorter than everyone else's, which adds capacity, and the model has no crashes. The run separating gap length from lane changes is still worth doing.
- **At 85% demand there's almost no congestion** (13.0 min, near free flow), so only throughput, hard braking and entrance waits move.

## 8. Known gaps and next steps (ordered roughly by value)

1. **Calibrate against TxDOT TransGuide sensor data.** TransGuide covers the whole route. Compare observed speed contours for a typical weekday (Tue–Thu) with the space-time diagram and tune the K/D factors, ramp splits and the I-410 connector volumes.
2. **Ramp-level counts.** Replace the station-gap solver with real ramp volumes if TxDOT or AAMPO publish them, or use turning-movement counts.
3. **Split data out of `index.html`** into `data/us281.json` and load it with `fetch()`, so more corridors (I-10, Loop 410, Loop 1604, I-35) can be added. That would make it a true "San Antonio traffic modeler".
4. **Script the OSM extraction** (§6) to generate corridor JSON automatically from a bounding box and `ref`.
5. **Ramp storage limits:** cap the visible ramp queue at physical storage and show spillback as a separate counter.
6. **Not modeled:** frontage roads, HOV lanes north of Evans, ramp metering, incidents, weather, lane-specific speed limits.
7. ~~**Reproducibility:** add a seeded RNG~~ **Done.** Seeded mulberry32 streams: one per entry point (upstream end, each on-ramp) plus one per car, so the nth car from a given ramp is the same driver in every run with the same seed, even when the scenarios differ (e.g. curves on/off). A run diverges only through the cars' own behavior. Mid-run slider changes or brake taps naturally break exact replay.
8. **Average several runs:** partly done: `tools/sweep.js` runs AV-share scenarios headlessly by seed. Generalize it to any setting and add an in-page batch mode.
9. ~~**State in the URL**~~ **Done.** `#seed=4821&dir=S&per=am&dem=120&var=0&noi=0&crv=0&z=11.6&cr=S3:900`. Defaults are omitted; `seed` is always written. `cr` lists edited curve radii as `<dir><index in GEO>:<feet>`. Editing the hash in the address bar reloads the scenario.
10. **Performance:** fine at about 4,000 cars. For multiple corridors, move the simulation into a Web Worker.

## 9. Code map (`index.html` script)

| Function | Role |
|---|---|
| `GEO`, `STN`, `LABELS`, `PER`, `P` | Corridor data, count stations, axis labels, time periods, live parameters |
| `plan()` | Builds per-direction lanes, speed limits, ramps, curves and lane-end tables; runs the ramp volume solver |
| `reset()` | Sets the clock and seeds cars at near-equilibrium spacing |
| `step()` | One 0.25 s tick: accelerations → lane changes → integration → overlap clamp → exits/removals → forced moves off ended lanes → entry → ramp merges → sampling every 10 s |
| `idm()`, `accIn()` | Car following, including virtual obstacles where a lane ends |
| `mobil()`, `tryLC()` | Lane-change decisions |
| `insertIn()`, `tryMerge()`, `tryEnter()` | Ramp merging and the upstream boundary |
| `sample()` | Space-time column, trip time (median of through trips in the last 10 min, else a snapshot estimate), sparkline, stats |
| `drawStrip()`, `drawZoom()`, `drawST()`, `drawSpark()` | Rendering (canvas, device-pixel-ratio aware) |
| `PRE` | Experiment presets |
| `hash32()`, `rnd()`, `gauss()` | Seeded randomness; streams live on `INIT`, `ENTRY`, each ramp (`r.rng`) and each car (`c.rng`) |
| `toHash()`, `fromHash()`, `save()` | Scenario state in `location.hash` |
| `snapState()`, `loadState()`, `jumpTo()`, `CPS` | Time travel: a checkpoint every 5 sim-minutes (and at `reset()`); rewinding loads the nearest one and fast-forwards. `ffTarget` makes `frame()` step in 30 ms chunks until it's reached. Checkpoints after a rewind point are dropped, since settings may have changed |
| `series`, `stHist`, `rebuildST()` | Per-sample history `[t, trip time, hardN, outTot, waiting, cars]` and space-time columns, kept so a restored state can redraw the diagram |
| `avTop()`, `applyAV()` | The AV card: one total share plus a type (or even mix), written into the `avw`/`avc`/`avd` sliders |
| `runBaseline()`, `BASE`, `metricsAt()`, `updImpact()` | The Impact card: replays the same seed and settings without AVs, without campers and weavers, or without both (`blMode`) to 6:15 PM (or snapshots the current run), then compares at the current clock time |
| `FOL`, `follow()`, `track()`, `ended()`, `updFollow()` | Follow one car: `c.id` (the car's own stream seed) identifies the same driver across runs with the same seed. `track()` records `[t, s, v, lane, hard-brake count]` every second. A restart keeps the old trace as `FOL.prev`, and a baseline run records the same driver into `BFOL`, which becomes `FOL.base`. The panel compares them over the stretch all traces cover |
| `c.nlc`, `c.nhb`, `c.bh`, `c.kr`, `c.mg`, `c.bs`, `c.cf` | Per-car lane-change and hard-brake counts, rule-breaker type, keep-right bias, minimum gap, accepted follower braking (× `P.bsafe`) and lane-check interval factor |
| `tools/sweep_node.js` | Headless sweep in plain Node with a stub DOM (no browser). Same metrics as `tools/sweep.js` plus per-driver-type stats. Different evenings per seed than in a browser; 3-seed means agree |
| `SWEEP`, `drawSweep()` | Sweep means by demand, AV type and share (from `tools/summarize_sweep.py`), charted against AV share |

### Testing approach used

Headless Chrome via Playwright. A test copy of the page exposes `window.__t = {step, P, disp, t, lanes, RAMPS, entryQ, reset}`, then runs `step()` 240 times per simulated minute and reports mean speed per mile every 15 minutes, plus ramp queues. A 2.5-hour scenario takes about 15–25 s.

## 10. Sources

- Road geometry © OpenStreetMap contributors, ODbL (https://www.openstreetmap.org/copyright)
- 2022 TxDOT AADT, lane counts, speed limits and congestion patterns, via Texas Highway Man: https://texashighwayman.com/us281n.shtml
- 2025 TxDOT AADT (mainline, NB/SB), K/D and hourly volumes: TxDOT STARS II / MS2 TCDS, https://txdot.public.ms2soft.com/tcds/tsearch.asp?loc=Txdot&mod=TCDS (Bexar, US0281), saved in `data/stars-us281.json`
- Exit mileposts: https://en.wikipedia.org/wiki/U.S._Route_281_in_Texas
- Treiber, Hennecke & Helbing (2000), "Congested traffic states in empirical observations and microscopic simulations," *Phys. Rev. E* 62 (IDM)
- Kesting, Treiber & Helbing (2007), "General lane-changing model MOBIL for car-following models," *Transportation Research Record* 1999 (MOBIL)
- Background: Lighthill & Whitham (1955), Richards (1956) (LWR model); Sugiyama et al. (2008) (ring-road phantom jams); Stern et al. (2018) and the CIRCLES / I-24 MOTION project (traffic smoothing by automated vehicles)
