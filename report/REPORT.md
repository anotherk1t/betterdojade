# betterdojade

## Implementation Project Report

**Computer Science programme**

**Gdańsk 2026**

## Project Sheet

Project Title

betterdojade – Multimodal Transit and Bike Route Planner for the Tri-City Region

### 1. Partner Details (Beneficiary, Client, Potential Stakeholder)

| Name | Self-initiated student project. Potential stakeholders include commuters in the Gdańsk–Sopot–Gdynia metropolitan area, ZTM Gdańsk (data provider), and MEVO bike-sharing operator. |
|---|---|
| Address | N/A |

### 2. Instructor for the Implementation Project Course

| Full name | Nikolas Kraljević |
|---|---|
| Academic degree/title | mgr |

### 3. Project Team Members

| Full name | Student ID | Role in the team | Tasks performed in the project |
|---|---|---|---|
| Iga Rybak | 79487 | UI/UX Designer | UI/UX design and usability: sidebar layout, map layer controls, route-result presentation, responsive mobile behaviour, visual consistency, and usability review of the route-planning flow. |
| Roman Protsenko | 78551 | Backend / Integration Developer | Implemented the MEVO GBFS availability integration (station_status feed, 60-second cache, concurrent-fetch guard), availability-aware multimodal routing, availability badges, XSS-safe rendering, and Vitest coverage; addressed code-review feedback and maintained the feature branch. |
| Yan Bahrou | 82091 | Team Lead / Data Engineer | Team lead and data engineer: project coordination, frontend architecture, routing-engine evaluation (MOTIS and GraphHopper), Cloudflare Workers deployment, ZTM/MEVO data collection and cleaning, ML model training and evaluation (NN, LightGBM, XGBoost), delay prediction service, delays dashboard, testing and CI. |

### 4. Project Objective

To build a publicly accessible, multimodal route planning web application for the Tri-City area (Gdańsk, Sopot, Gdynia) that:

combines ZTM Gdańsk and ZKM Gdynia public transit with MEVO city bike-sharing into a single journey planner,

provides accurate delay predictions for upcoming transit departures using machine learning, addressing the known inaccuracy of official ZTM delay estimates at longer time horizons,

solves the “last-mile” gap between MEVO docking stations and the user’s true destination.

### 5. Methodology

Agile, iterative development with feature-branched GitHub workflow and pull-request-based code review.

Data-driven ML development: continuous data collection → profiling → cleaning → model training → backtesting → shadow deployment.

Hybrid deployment: the static frontend is served by Cloudflare Workers; MOTIS provides routing with GraphHopper retained as a fallback; the delay-prediction and status services run as lightweight Python services on the data-collection host. Public deployment of the backend services is pending.

### 6. Project Results

Frontend web application – deployed at https://maps.anotherk1t.beer, integrating a Leaflet map, multimodal routing via MOTIS, ZTM/ZKM GTFS data, and a MEVO station layer. The GBFS availability integration (PR #3) adds current bike/dock counts, availability badges, and availability-aware multimodal routing; the current production build uses the bundled station snapshot until that branch is merged.

Delay prediction ML service – a 38-feature LightGBM model without `obs_total`, using route gates for 131 and N16 and a |ZTM| > 1200 s passthrough. Gated MAE is 56.47 s versus ZTM 90.03 s on 25 October–1 November 2026 (37.3 % improvement) and 62.13 s versus 119.15 s on 1–7 May 2026 (47.9 %). The service runs locally on port 8091; public deployment is pending.

Data pipeline – an automated collection and cleaning pipeline reducing ~41.58 M raw rows to ~1.65 M REALTIME model-ready records, implemented with the Python scripts documented in Appendix A.

### 7. Implementation Timeframe

March 2026 – January 2027 (implementation and finalisation); target submission 22 January 2027.

## Detailed Project Assumptions and Implementation

### Introduction and Project Objectives

betterdojade is a multimodal public transit and city bike route planning application designed for the Gdańsk metropolitan area. The name is a wordplay on the popular Polish transit app “Jakdojade” (“jak dojadę” = “how do I get there”), with “better” reflecting the project’s core intent: to improve upon the shortcomings of existing solutions.

The application targets daily commuters in Gdańsk, Sopot, and Gdynia who currently rely on fragmented tools – separate apps for buses, trams, the SKM regional train, and MEVO bike sharing – with no unified planner.

The potential beneficiary is any transit user in the Tri-City region, and indirectly ZTM Gdańsk and the MEVO operator, as improved planning tools can increase ridership and system trust.

The project has two main objectives:

Routing objective: Provide true multi-modal route planning that combines public transit (bus, tram, SKM, PKM, Polregio) with MEVO city bike-sharing, including correct handling of the walk from a MEVO docking station to the final destination.

Predictive objective: Build a machine learning model that predicts the actual final delay of transit departures more accurately than the official ZTM real-time estimates, particularly at longer time horizons.

### 1. Description of the Problem or Need

Despite the availability of official transit apps and third-party solutions such as Jakdojade,

commuters in Gdańsk face three persistent problems:

Problem 1 – Delay estimation inaccuracy. The official ZTM real-time API reports a vehicle’s current delay but does not model how that delay will propagate to future stops. If a bus departs its terminus 15 minutes late, the ZTM system frequently fails to reflect that its subsequent stops will also be affected. This results in a sharp degradation of estimate accuracy at lead times greater than 10–15 minutes. Our analysis of 1.65 M real-time departure records confirmed this: ZTM MAE reaches ~176 s at longer horizons and improves only close to departure, while the actual arrival time is already determined long before.

Problem 2 – The MEVO “last-mile” gap. MEVO is a station-based e-bike sharing system priced at 30 PLN/month (vs. 58.5–117 PLN/month for a transit pass), making it an attractive alternative or complement. However, no existing app combines a transit leg with a MEVO bike leg. Users must manually consult multiple tools to plan a journey that involves, for example, riding a MEVO bike to a train station, taking the SKM, and walking from the destination station.

Problem 3 – No true multi-modal routing. None of the available tools for the Tri-City region can automatically compute and compare routes that mix cycling (MEVO or own bike) with public transit. Users cannot see whether taking a bike to the first stop is faster than walking, or whether skipping a tram leg entirely in favour of cycling makes sense.

### 2. Scope of Work

The project covered the following activities:

Frontend web application:

Integration of the Leaflet.js map library with a custom sidebar UI for input, routing results, and map layer controls.

Multi-modal routing via MOTIS using an OpenStreetMap extract and Gdańsk, Gdynia, SKM, and Polregio GTFS feeds, supporting transit-only, bike-only, walk, and combined transit + bike routes. GraphHopper is retained as a fallback engine.

Overlay layers for transit stops, MEVO stations, train stations, and vehicle positions.

Own-bike mode toggle allowing users to plan routes using their personal bicycle alongside public transit.

Hybrid deployment: the static frontend is served via Cloudflare Workers; MOTIS runs on the application host (port 8080) with GraphHopper available as a fallback; the delay-prediction (port 8091) and status (port 8092) services run on the collector host.

Data collection and ML pipeline:

A Python scraper (scrape_estimations.py) polling three ZTM endpoints: departures, GPS positions, and service alerts.

A cleaning pipeline (clean_estimations.py) handling deduplication, status-aware filtering, midnight-wraparound correction, and outlier flagging.

Training scripts for three model families: a PyTorch MLP neural network (train_delay_nn.py), LightGBM, and XGBoost with prediction-history features (train_tree_delay_models.py). The served model is the LightGBM variant; the MLP and XGBoost runs are earlier experiments.

A delay prediction API served by a Python service on the collector host, providing per-departure predictions refreshed every 60 seconds.

A status API (port 8092) and `/status.html` page checking MOTIS, GTFS freshness, GTFS-RT age, MEVO GBFS, and the delay predictor.

A public-facing delays dashboard (/delays) showing model predictions alongside ZTM estimates, with held-out backtest results.

### 3. Methodology

Development workflow: The team used a GitHub-based, feature-branch workflow with pull-request-based review before merging into main. This enforced code quality and prevented integration issues. The production environment uses a hybrid architecture: the static frontend is served by Cloudflare Workers, MOTIS provides routing with GraphHopper as a fallback, and the delay-prediction and status services run on the data-collection host.

Frontend: Vanilla JavaScript with Vite as the build tool, chosen for minimal dependency overhead and fast hot-module replacement during development. Leaflet.js was selected over heavier mapping frameworks because it is lightweight, well-documented, and sufficient for the 2D tile-based map visualization required. MOTIS was selected as the primary routing engine because it handles transit, bike, walk, and multimodal queries, supports GTFS and GTFS-RT, and uses far less memory than GraphHopper. GraphHopper is retained only as a fallback. Vitest provides unit and integration coverage, and GitHub Actions runs the test suite and builds the frontend on every push and pull request.

Data collection: The ZTM Gdańsk open data API (ckan2.multimediagdansk.pl) provides real-time departure predictions at approximately 5-minute intervals (source cadence). The prediction service polls the trained model and refreshes its output every 60 seconds (display cadence); these two intervals are independent – the model consumes the most recent ZTM snapshot available at each refresh. A long-running collector was deployed on a remote host to gather a training dataset large enough for meaningful ML evaluation.

ML modelling strategy:

- A neural network (PyTorch MLP with categorical embeddings for route and time features) was trained as a baseline deep-learning approach. It is retained as an earlier experiment.

- Tree-based models (LightGBM and XGBoost) were trained with prediction-history features (prior ZTM predictions and their deltas), reflecting the hypothesis that the trajectory of ZTM estimates over time is more informative than a single snapshot. XGBoost is retained as an earlier experiment.

- The served model is a 38-feature LightGBM with an L1 objective, route/stop/vehicle-service priors, and trend features. It excludes `obs_total`, removing the earlier train/serve skew.

- Models were evaluated on held-out windows using Mean Absolute Error (MAE) against both a naive on-time baseline and the ZTM prediction.

- Route-level backtesting identified routes 131 and N16 as persistent losses; these routes and delays above 1200 s fall back to ZTM.

### 4. Work / Action Schedule

| Phase | Activities | Status |
|---|---|---|
| Phase 1 – Research & setup | Requirements analysis, ZTM/MEVO API research, routing-engine evaluation, Vite + Cloudflare project scaffolding | Complete |
| Phase 2 – Frontend MVP | Leaflet map, origin/destination input, GraphHopper routing, transit stop and MEVO station layers | Complete |
| Phase 3 – Data collection | Scraper deployment on remote host, continuous polling of departures and GPS positions | Complete |
| Phase 4 – Data cleaning | Deduplication pipeline, status-aware filtering, midnight-wraparound fix, QA report | Complete |
| Phase 5 – ML model training | Neural network, LightGBM, XGBoost training and evaluation; route-level backtesting | Complete |
| Phase 6 – Prediction service | Python prediction service (port 8091); delays dashboard with prediction table and backtest section | Complete |
| Phase 7 – Polishing & deployment | MEVO availability API (PR #3), vehicle position tracking, on-time departure filtering, status service (port 8092), CI via GitHub Actions | Implemented (PR #3 pending merge; backend public deployment pending) |

The project followed the planned schedule. Phase 4–5 (data work) took longer than initially estimated due to the volume of data requiring cleaning (~41.58 M raw rows) and the iterative nature of feature engineering. Finalisation continues through January 2027, with a target submission date of 22 January 2027.

### 5. Results and Achievements

Frontend application:

A working multimodal route planner deployed at https://maps.anotherk1t.beer, with the frontend served by Cloudflare Workers and routing handled by MOTIS; GraphHopper remains a fallback.

Routing engine: MOTIS imported the Tri-City network in 3.52 s with 842 MB peak memory and a 151 MB data directory; server memory was 107.5 MB idle and 175 MB after queries. GraphHopper's import peaked at 4.53 GiB and took about 38 s, with 2.3–2.8 GB runtime memory. MOTIS handled transit, bike, walk, and multimodal queries, and Gdańsk GTFS-RT matched 250/250 entities.

Map layers for MEVO docking stations, train stations, and vehicle positions, plus a transit-stop layer backed by a bundled ZTM stop snapshot.

Multi-modal routing supporting bus, tram, SKM, PKM, Polregio, MEVO bikes, and own bike, with mode icons and formatted leg descriptions in route results.

MEVO station availability: the GBFS integration (PR #3) provides current bike/dock counts with a 60-second cache, concurrent-fetch guard, and availability badges; the current production build uses the bundled snapshot until the branch is merged.

Automated testing: 77 Vitest tests (unit + integration), 46 status-service Python tests, and 4 delay-predictor Python tests. GitHub Actions runs the Vitest suite, builds the frontend, and runs the delay predictor tests.

Services: MOTIS on port 8080, the delay-prediction API on port 8091, and the status API on port 8092. The status API checks MOTIS, GTFS freshness, GTFS-RT age, MEVO GBFS, and the delay predictor; `/status.html` presents the results.

Delay prediction ML system:

Dataset: ~1.65 M clean, REALTIME-status departure records processed from ~41.58 M raw rows collected over several weeks.

Neural network (MLP, earlier experiment): MAE 142.63 s vs. ZTM baseline 176.50 s – improvement of 33.87 s (~19.2 %). Evaluated on an earlier, pre-cleaning data snapshot; the higher ZTM baseline reflects that snapshot’s longer-horizon composition and is not directly comparable to the tree-model results below.

LightGBM (served model): a 38-feature model with an L1 objective, no `obs_total`, route/stop/vehicle-service priors, and trend features. Serving gates fall back to ZTM for routes 131 and N16 and for |ZTM| > 1200 s. On 25 October–1 November 2026 it scored 57.16 s raw MAE and 56.47 s gated, versus ZTM 90.03 s – a gain of 33.56 s (37.3 %). On 1–7 May 2026 it scored 62.53 s raw and 62.13 s gated versus ZTM 119.15 s – a gain of 57.02 s (47.9 %).

XGBoost (earlier experiment): MAE 63.31 s vs. ZTM 110.00 s on the 1–7 May slice (42.4 %); this run used a different baseline and is retained for comparison only.

Route-level analysis: 88 of 89 routes beat ZTM on 25 October–1 November 2026; only route 131 loses. On 1–7 May 2026, 90 of 92 routes win (N16 and 131 lose).

Final validation (November 2026): the served model was retrained on September–October 2026 snapshots with priors and encoders built from pre-holdout data only. The May window was fully out-of-time, and the October gain did not reduce May accuracy.

Data observations: an analysis of 3.36 M rider-facing departures from 18 October–1 November 2026 found a median delay of 22 s, a mean of 1.7 min, and 3.9 % of departures more than 10 min late. Trams averaged 3 s early; buses averaged 2.5 min late. Route 262 was the worst route (6.8 min mean), while route 131 was punctual (17th of 181) but difficult to predict. ZTM’s own estimate moved by 139 s on average between 28 min before departure and departure. A 69-day seasonal follow-up found August at 61 s and October at 87 s, with school term adding about 16 s per departure after controls; the afternoon peak persisted, but the weekday did not. The full notes are in `docs/INSIGHTS.md` and `docs/SEASONAL.md`.

Operational status (November 2026): the frontend and delays dashboard are online at https://maps.anotherk1t.beer and https://maps.anotherk1t.beer/delays. The delay API runs as a systemd user service on the data-collection host and serves about 1,900 predictions; MOTIS and the status API run locally for development. Public deployment of the backend services is pending. A local demo runner (`scripts/demo.sh`) starts the frontend and available services.

### 6. Risk Analysis

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| ZTM API availability / format changes | Medium | High | Defensive parsing; error boundaries in the data pipeline; fallback to ZTM estimates if model unavailable |
| MOTIS routing engine instability | Medium | High | MOTIS runs as a separate service; GraphHopper is retained as a fallback; failed route requests are handled without crashing the UI and return a no-routes message. |
| MEVO API changes | Medium | Medium | Bundled station snapshot is the fallback; the GBFS integration caches responses and tolerates feed failures. |
| Training data quality (duplication, anomalies) | High (occurred) | High | Mitigated by building a dedicated cleaning pipeline; ~94.7 % reduction after filtering and deduplication |
| ML model overfitting | Medium | Medium | Held-out test split; route-level backtesting on unseen routes |
| MOTIS server unavailability | Medium | High | Application remains usable for map layers and predictions; routing uses the GraphHopper fallback or returns a no-routes message until the backend is restored. |
| Data privacy (ZTM data licensing) | Low | Low | ZTM Gdańsk and MEVO both publish open data under explicitly open licences |

The most significant challenge encountered was data quality: approximately 94.7 % of raw collected records were removed as duplicates or out-of-scope rows (41.58 M rows reduced to 2.19 M after filtering and deduplication). This was addressed by implementing a deduplication step keyed on stable departure identity fields (route, trip, stop, scheduled departure time) before any cleaning or modelling.

A secondary challenge was the route-dependent nature of model performance. Initial results showed that a globally trained model improved average MAE but degraded accuracy on a subset of routes. This was addressed by route-level evaluation and serving gates that fall back to ZTM for routes 131 and N16 and for |ZTM| > 1200 s.

### 7. Conclusions and Recommendations

betterdojade demonstrates that it is feasible to build a working multimodal transit planner for the Gdańsk region using publicly available open data and a hybrid infrastructure combining serverless edge compute with a self-hosted MOTIS routing engine. The two core objectives were achieved:

A functional multi-modal routing frontend combining transit and MEVO bike sharing was deployed and is publicly accessible at https://maps.anotherk1t.beer; route calculation requires the MOTIS backend (or the GraphHopper fallback) to be running.

A machine learning delay prediction model (LightGBM) was trained and integrated into the local prediction service, improving upon official ZTM estimates by 37–48 % on held-out windows (56.47 s vs. 90.03 s; 62.13 s vs. 119.15 s).

Recommendations for subsequent stages:

1. Route-gated shadow deployment: Continue running the LightGBM model in shadow mode. Promote predictions route by route, keeping the ZTM fallback for routes 131 and N16 and for |ZTM| > 1200 s.

2. Real-time feedback loop: Collect actual arrival times to enable online model retraining and continuous improvement.

3. MEVO last-mile optimization: Merge and productionise the GBFS availability integration from PR #3 so routing can avoid empty origin stations and full destination stations.

4. Trip-level delay propagation: Build a segment that propagates upstream delays through a trip’s stop sequence, improving accuracy for stops far from the terminus.

5. Additional transit operators: Expand GTFS coverage to include the full ZKM Gdynia timetable and regional operators for complete Tri-City routing.

6. User accounts and saved journeys: Add authentication and route saving to increase user engagement.

7. Public backend deployment: Complete the Cloudflare Tunnel deployment of MOTIS, the delay API, and the status API, then publish the `/status.html` page alongside the frontend.

## Bibliography

ZTM Gdańsk – Open Data portal: https://ztm.gda.pl/ztm/otwarte-dane,a,3099

MEVO – Open Data (real-time station feed): https://rowermevo.pl/open-data/realtime

OpenStreetMap contributors – Map data: https://www.openstreetmap.org/

MOTIS – Open-source multimodal routing engine: https://github.com/motis-project/motis

GraphHopper – Open-source routing engine (fallback): https://github.com/graphhopper/graphhopper

Leaflet.js – Interactive maps library: https://leafletjs.com/

Vite – Frontend build tool: https://vitejs.dev/

Cloudflare Workers – Serverless edge compute platform: https://developers.cloudflare.com/workers/

LightGBM – A fast, distributed, high performance gradient boosting framework: https://lightgbm.readthedocs.io/

XGBoost – Scalable and Flexible Gradient Boosting: https://xgboost.readthedocs.io/

PyTorch – Open-source machine learning framework: https://pytorch.org/

General Transit Feed Specification (GTFS) – Reference: https://gtfs.org/

## Appendices

### Appendix A — Repository Structure

```
betterdojade/
├── src/
│   ├── main.js                  # Application entry point
│   ├── style.css
│   ├── routing/
│   │   ├── graphhopper.js       # GraphHopper client (MOTIS migration target)
│   │   ├── csa.js               # Connection scan algorithm (implemented, not active – routing engine handles PT)
│   │   ├── graph.js             # Route graph construction
│   │   ├── multimodal.js        # Multi-modal routing logic
│   │   └── geo.js               # Geographic utilities
│   └── ui/
│       ├── map.js               # Leaflet map setup
│       ├── layers.js            # Map overlay layers (stops, MEVO, vehicle positions)
│       ├── search.js            # Origin/destination search
│       └── results.js           # Route results rendering
├── public/
│   ├── delays.html              # Delay predictions dashboard
│   └── status.html              # Service status page
├── services/
│   ├── delay/                   # Prediction API, model artifacts, training, tests
│   └── status/                  # Dependency health API and tests
├── docs/                        # Architecture, data, deployment, testing, limitations
├── dev_tools/
│   └── scripts/                 # Collection, cleaning, and training scripts
├── tests/                       # Vitest unit and integration tests
└── index.html
```
Note: the Python ML pipeline and large data artifacts are kept in the project workspace; the version-controlled repository contains the frontend, tests, and public data needed to run the app. The large data/ directory is excluded from Git.

### Appendix B — ML Model Performance Summary

| Model | MAE (seconds) | Baseline MAE | Improvement |
|---|---|---|---|
| LightGBM (25 Oct–1 Nov 2026, gated) | 56.47 | 90.03 | +33.56 s (37.3 %) |
| LightGBM (1–7 May 2026, gated) | 62.13 | 119.15 | +57.02 s (47.9 %) |
| XGBoost (earlier experiment, 1–7 May 2026) | 63.31 | 110.00 | +46.69 s (42.4 %) |
| MLP (earlier experiment) | 142.63 | 176.50 | +33.87 s (19.2 %) |

Gated MAE applies the route gates (131, N16) and the |ZTM| > 1200 s passthrough; raw MAE is 57.16 s on 25 October–1 November 2026 and 62.53 s on 1–7 May 2026. The served model uses 38 features, no `obs_total`, and both gates. The XGBoost and MLP rows are earlier experiments and are not directly comparable.

### Appendix C — Data Pipeline Statistics

| Stage | Record count |
|---|---|
| Raw collected rows | 41,580,919 |
| After deduplication | 2,187,722 |
| REALTIME model-ready subset | 1,655,446 (1,649,557 non-outlier) |
| Distinct Gdańsk routes | 94 |
| Model training sample (earlier model) | 700,000 |

### Appendix D — Public Links and Operational Status

https://maps.anotherk1t.beer

https://maps.anotherk1t.beer/delays

Status page (local demo): http://127.0.0.1:5173/status.html?api=http://127.0.0.1:8092

Status (November 2026): frontend and delays dashboard online. MOTIS (port 8080), the delay API (8091), and the status API (8092) are implemented and run locally; public deployment is pending.

Repository: https://github.com/anotherk1t/betterdojade

Frontend: https://maps.anotherk1t.beer
