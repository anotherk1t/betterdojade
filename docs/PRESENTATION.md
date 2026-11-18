# Final presentation outline

Target: 10 minutes of slides plus a 5-minute demo. Rehearse the demo separately.

## Slide 1 — Title

**betterdojade**  
Multimodal transit and bike route planner for the Tri-City region

- Yan Bahrou (82091)
- Roman Protsenko (78551)
- Iga Rybak (79487)
- Implementation Project, January 2027

## Slide 2 — Problem

Three gaps in existing tools:

1. ZTM reports the current delay, not the delay when the vehicle reaches the user.
2. MEVO solves the last mile, but is not integrated into journey planning.
3. No Tri-City tool combines transit, MEVO, and an own bike in one route search.

## Slide 3 — Goal and scope

Goal: one route planner that compares transit, MEVO, and own-bike journeys, with better delay estimates.

In scope:

- Transit, MEVO, own-bike, and multimodal routes.
- Delay predictions and a public backtest dashboard.
- Light, responsive interface with local preferences.
- Open data and a small hosting footprint.

Out of scope:

- Accounts, car routing, turn-by-turn navigation, e-scooters.

## Slide 4 — Architecture

```text
Browser (Vite + Leaflet)
  ├── MOTIS routing API
  ├── ZTM departure, GPS, and alert feeds
  ├── MEVO GBFS
  ├── delay prediction API
  └── status API
```

- Frontend: vanilla JavaScript, Vite, Leaflet.
- Routing: MOTIS with OSM, GTFS, GTFS-RT, and GBFS.
- Delay model: 38-feature LightGBM served by a small Python API.
- Status API: checks MOTIS, GTFS freshness, GTFS-RT, MEVO, and the delay service.

## Slide 5 — Routing engine choice

Measured on the Tri-City extract:

| Metric | GraphHopper | MOTIS |
|---|---:|---:|
| Import time | 38 s | 3.52 s |
| Import peak RSS | 4.53 GiB | 842 MB |
| Server idle RSS | 2.29 GiB | 107.5 MB |
| Server under load | 2.84 GiB | 175 MB |

Decision: MOTIS. The memory difference makes the service practical on a small host. GraphHopper remains a fallback.

## Slide 6 — Data pipeline

- Collectors poll ZTM departures, GPS positions, and service alerts.
- Raw data: ~41.58 M rows.
- After deduplication and filtering: ~1.65 M model-ready departure records.
- GTFS feeds from Gdańsk, Gdynia, SKM, PKM, and Polregio; MEVO GBFS; OpenStreetMap.
- Refresh: GTFS daily, MOTIS re-import in seconds, model monthly.

## Slide 7 — Delay model

Model: LightGBM, `regression_l1`, 38 features, 2,500 trees.

Features include:

- route, stop, vehicle service, headsign;
- lead time, hour, day of week;
- current delay, previous observations, trend and observation span;
- route, stop, and route-by-lead-time priors.

Guardrails:

- route gates: `131`, `N16`;
- fall back to ZTM when `|ZTM delay| > 1200 s`.

## Slide 8 — Delay results

| Window | Model MAE | ZTM MAE | Gain |
|---|---:|---:|---:|
| 25 Oct – 1 Nov 2026 | **56.47 s** | 90.03 s | +33.56 s (37.3 %) |
| 1 – 7 May 2026 | **62.13 s** | 119.15 s | +57.02 s (47.9 %) |

- Raw MAE without gates: 57.16 s and 62.53 s.
- 88 of 89 October routes beat ZTM; only route 131 loses.
- No `obs_total` feature, so training and serving use the same inputs.

## Slide 9 — What the data says

Three headline findings from 3.36 million rider-facing departures:

- Trams average 3 seconds early; buses 2.5 minutes late.
- Route 262 is the historical outlier at 6.8 minutes mean and 25 % over 10 minutes late; route 131 is punctual (17/181) but hard to predict.
- ZTM’s own estimate drifts upward: 139 seconds of movement at 28 minutes out, 88 of them later.

![Route scatter: mean delay versus the 90th percentile](analysis/route_scatter.png)

Source: ZTM Gdańsk, 18 Oct – 1 Nov 2026. Last pre-departure prediction; terminal arrivals excluded.

## Slide 10 — What changes with the seasons

From 69 sampled days, March–early November 2026:

- August is the low month: 61 s mean; October 87 s (+42 %).
- Summer weekends average 0.74 min; autumn weekdays 1.50 min.
- The 4 p.m. peak is year-round; the “Thursday” label came from one autumn fortnight.

![Monthly delay by mode](analysis/seasonal_monthly.png)

Source: ZTM Gdańsk seasonal sample. Terminal arrivals excluded. One full week per month plus holidays.

## Slide 11 — Frontend

- Light theme by default, dark theme optional.
- Sidebar, mode tabs, route cards, and route details.
- Layers: transit stops, MEVO stations, train stations, vehicle positions.
- Responsive layout; local preferences instead of accounts.
- Bundled transit-stop snapshot avoids the ZTM CORS limitation.

Show one screenshot of the route result and one of the mobile layout.

## Slide 12 — Testing and operations

- 77 frontend tests, 46 status-service tests, 4 delay-predictor tests.
- Production build passes.
- GitHub Actions: frontend build and tests, delay predictor, status service.
- Status page reports each dependency and its freshness.
- One-command local demo: `./scripts/demo.sh start --open`.

## Slide 13 — Demo

Five-minute sequence:

1. Transit route across Gdańsk.
2. MEVO or own-bike alternative.
3. Delay dashboard: backtest and recent predictions.
4. Status page.
5. Tests and CI.

Backup: recorded run and static dashboard.

## Slide 14 — Limitations

- MOTIS bike routing is beta; one known poor case is Gdańsk Główny → Brzeźno.
- GTFS-RT covers Gdańsk only.
- MEVO can fall back to a snapshot and must be labelled as sample data.
- Delay model is a limited rollout with route and delay gates.
- Public hosting of the routing and prediction services is still a deployment task.

## Slide 15 — Conclusion

- The planner combines transit, MEVO, and own-bike routes in one interface.
- MOTIS cuts routing memory from gigabytes to about 175 MB.
- The delay model improves MAE by 37–48 % over ZTM on held-out windows.
- The remaining work is integration, deployment, and rehearsal.

Questions.

## Speaker notes

- Keep each slide under 45 seconds.
- On the seasonal slide, give August versus October and the summer-weekend gap; do not repeat the “Thursday” claim.
- Put the architecture and data slides before the model details.
- Do not read the tables; state the conclusion and one number.
- Run the demo from a prepared state; do not install or debug on stage.
- If a service fails, switch to the recorded run and continue.
