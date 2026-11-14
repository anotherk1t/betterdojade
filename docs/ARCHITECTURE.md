# Architecture

## Components

```text
Browser (Vite + Leaflet)
  ├── /graphhopper  → GraphHopper fallback (current)
  ├── /motis        → MOTIS (migration target)
  ├── ZTM departures/GPS/alerts
  ├── MEVO GBFS
  └── delay API /predictions
```

### Frontend
- Vanilla JavaScript, Vite, Leaflet.
- `src/ui/` — map, layers, search, results.
- `src/routing/` — GraphHopper client and multimodal logic; `motis.js` is the migration target.
- `public/` — transit stops snapshot, shapes, train stations, delays dashboard.

### Routing
- MOTIS is the chosen backend: Tri-City OSM + GTFS + GTFS-RT + GBFS.
- GraphHopper remains as a fallback until MOTIS parity is verified.
- Data refresh is cheap: MOTIS import takes seconds; Gdańsk GTFS is a 15-day feed.

### Delay service
- Python HTTP service in `services/delay/`.
- 38-feature LightGBM model (`regression_l1`, no `obs_total`).
- Loads model, priors, vocab, training config, and route gate.
- Serves `/healthz` and `/predictions` with CORS and caching.
- Route gates: `131`, `N16`; `|ZTM| > 1200 s` passthrough.

### Data flow
1. Collectors store ZTM departure snapshots and GTFS-RT.
2. Training pipeline builds feature rows and trains LightGBM.
3. Serving service reads the latest snapshots, maintains per-departure history, and predicts final delay.
4. Dashboard compares model vs ZTM.
