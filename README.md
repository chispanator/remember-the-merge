# Remember the Merge

A browser-based, car-by-car traffic simulation of San Antonio's **US 281 McAllister Freeway, I-35 to Loop 1604**, built on the corridor's real lane and ramp layout.

Every driver has their own desired speed, following gap, braking style and comfort in curves (Intelligent Driver Model for car following, MOBIL for lane changes). The page shows every lane live, a half-mile close-up, a space-time diagram of stop-and-go waves, and controls for direction, time of day, demand, driver mix, trucks and curve behavior.

## Run locally

No build step. Open `index.html` in a browser, or serve the folder:

```bash
python3 -m http.server 8000
```

## Deploy

Static site on Netlify, published from the repo root (see `netlify.toml`). No build command.

## Docs

- [`docs/handoff.md`](docs/handoff.md): model details, corridor data, OSM extraction method, calibration notes and the roadmap.

## Data and attribution

- Road geometry © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), available under the ODbL.
- 2022 TxDOT AADT counts via [Texas Highway Man](https://texashighwayman.com/us281n.shtml).
- Treiber, Hennecke & Helbing (2000), IDM · Kesting, Treiber & Helbing (2007), MOBIL.
