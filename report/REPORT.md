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
| Yan Bahrou | 82091 | Team Lead / Data Engineer | Team lead and data engineer: project coordination, frontend architecture, GraphHopper PT integration, Cloudflare Workers deployment, ZTM/MEVO data collection and cleaning, ML model training and evaluation (NN, LightGBM, XGBoost), live prediction service, delays dashboard, testing and CI. |

### 4. Project Objective

To build a publicly accessible, multimodal route planning web application for the Tri-City area (Gdańsk, Sopot, Gdynia) that:

combines ZTM Gdańsk and ZKM Gdynia public transit with MEVO city bike-sharing into a single journey planner,

provides accurate delay predictions for upcoming transit departures using machine learning, addressing the known inaccuracy of official ZTM delay estimates at longer time horizons,

solves the “last-mile” gap between MEVO docking stations and the user’s true destination.

### 5. Methodology

Agile, iterative development with feature-branched GitHub workflow and pull-request-based code review.

Data-driven ML development: continuous data collection → profiling → cleaning → model training → backtesting → shadow deployment.

Hybrid deployment: the static frontend is served by Cloudflare Workers; the delay-prediction service runs as a lightweight Python service on the data-collection host and is exposed through a Cloudflare Tunnel; GraphHopper runs on a dedicated server due to its memory and CPU requirements.

### 6. Project Results

Frontend web application – deployed at https://maps.anotherk1t.beer, integrating a Leaflet map, multi-modal routing via GraphHopper, ZTM/ZKM GTFS data, and a MEVO station layer. The GBFS availability integration (PR #3) adds live bike/dock counts, availability badges, and availability-aware multimodal routing; the current production build uses the bundled station snapshot until that branch is merged.

Delay prediction ML service – a LightGBM model achieving MAE of 64.49 s (vs. ZTM baseline MAE of 115.12 s, a 44.0 % improvement) on the published held-out split; on the newest 1–7 May slice it reaches 62.47 s vs. 119.23 s (47.6 % improvement). Served by a self-hosted Python prediction service exposed via Cloudflare Tunnel at delays.anotherk1t.beer/predictions.

Data pipeline – an automated collection and cleaning pipeline reducing ~41.58 M raw rows to ~1.65 M REALTIME model-ready records, implemented with the Python scripts documented in Appendix A.

### 7. Implementation Timeframe

March 2026 – June 2026 (implementation); final documentation November 2026.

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

Multi-modal routing via GraphHopper (configured with Tri-City GTFS data and the PT module), supporting transit-only, bike-only, and combined transit + bike routes.

Overlay layers for transit stops, MEVO stations, train stations, and live vehicle positions.

Own-bike mode toggle allowing users to plan routes using their personal bicycle alongside public transit.

Hybrid deployment: the static frontend is served via Cloudflare Workers, while routing requests are proxied to a self-hosted GraphHopper instance on a dedicated server; the prediction API runs on the collector host behind a Cloudflare Tunnel.

Data collection and ML pipeline:

A Python scraper (scrape_estimations.py) polling three ZTM endpoints: departures, GPS positions, and service alerts.

A cleaning pipeline (clean_estimations.py) handling deduplication, status-aware filtering, midnight-wraparound correction, and outlier flagging.

Training scripts for three model families: a PyTorch MLP neural network (train_delay_nn.py), LightGBM, and XGBoost with prediction-history features (train_tree_delay_models.py).

A live delay prediction API served by a Python service on the collector host, providing per-departure predictions refreshed every 60 seconds.

A public-facing delays dashboard (/delays) showing model predictions alongside ZTM estimates, with held-out backtest results.

### 3. Methodology

Development workflow: The team used a GitHub-based, feature-branch workflow with pull-request-based review before merging into main. This enforced code quality and prevented integration issues. The production environment uses a hybrid architecture: the static frontend is served by Cloudflare Workers, GraphHopper runs on a dedicated server, and the delay-prediction service runs on the data-collection host.

Frontend: Vanilla JavaScript with Vite as the build tool, chosen for minimal dependency overhead and fast hot-module replacement during development. Leaflet.js was selected over heavier mapping frameworks because it is lightweight, well-documented, and sufficient for the 2D tile-based map visualization required. GraphHopper was used as the routing engine because it supports the GTFS PT (public transit) module, which is a prerequisite for combined transit + bike routing in the Tri-City GTFS network. Vitest provides unit and integration coverage, and GitHub Actions runs the test suite on every push and pull request.

Data collection: The ZTM Gdańsk open data API (ckan2.multimediagdansk.pl) provides real-time departure predictions at approximately 5-minute intervals (source cadence). The live prediction service polls the trained model and refreshes its output every 60 seconds (display cadence); these two intervals are independent – the model consumes the most recent ZTM snapshot available at each refresh. A long-running collector was deployed on a remote host to gather a training dataset large enough for meaningful ML evaluation.

ML modelling strategy:

- A neural network (PyTorch MLP with categorical embeddings for route and time features) was trained as a baseline deep-learning approach.

- Tree-based models (LightGBM and XGBoost) were trained with additional prediction-history features (prior ZTM predictions and their deltas), reflecting the hypothesis that the trajectory of ZTM estimates over time is more informative than a single snapshot.

- Models were evaluated on a held-out test set using Mean Absolute Error (MAE) against both a naive on-time baseline and the ZTM prediction.

- Route-level backtesting was performed to identify routes where the model consistently outperforms ZTM, supporting a selective shadow-mode rollout strategy.

### 4. Work / Action Schedule

| Phase | Activities | Status |
|---|---|---|
| Phase 1 – Research & setup | Requirements analysis, ZTM/MEVO API research, GraphHopper setup, Vite + Cloudflare project scaffolding | Complete |
| Phase 2 – Frontend MVP | Leaflet map, origin/destination input, GraphHopper routing, transit stop and MEVO station layers | Complete |
| Phase 3 – Data collection | Scraper deployment on remote host, continuous polling of departures and GPS positions | Complete |
| Phase 4 – Data cleaning | Deduplication pipeline, status-aware filtering, midnight-wraparound fix, QA report | Complete |
| Phase 5 – ML model training | Neural network, LightGBM, XGBoost training and evaluation; route-level backtesting | Complete |
| Phase 6 – Live prediction service | Python prediction service exposed via Cloudflare Tunnel; delays dashboard with live table and backtest section | Complete |
| Phase 7 – Polishing & deployment | MEVO availability API (PR #3), live vehicle tracking, on-time departure filtering, CI via GitHub Actions | Implemented (PR #3 pending merge) |

The project followed the planned schedule. Phase 4–5 (data work) took longer than initially estimated due to the volume of data requiring cleaning (~41.58 M raw rows) and the iterative nature of feature engineering.

### 5. Results and Achievements

Frontend application:

A working multimodal route planner deployed at https://maps.anotherk1t.beer, with the frontend served by Cloudflare Workers and routing handled by a self-hosted GraphHopper instance.

Map layers for MEVO docking stations, train stations, and live vehicle positions, plus a transit-stop layer backed by a bundled ZTM stop snapshot.

Multi-modal routing supporting bus, tram, SKM, PKM, Polregio, MEVO bikes, and own bike, with mode icons and formatted leg descriptions in route results.

MEVO station availability: the GBFS integration (PR #3) provides live bike/dock counts with a 60-second cache, concurrent-fetch guard, and availability badges; the current production build uses the bundled snapshot until the branch is merged.

Automated testing suite with Vitest (unit + integration tests; 77 tests passing at final verification) and GitHub Actions CI.

Delay prediction ML system:

Dataset: ~1.65 M clean, REALTIME-status departure records processed from ~41.58 M raw rows collected over several weeks.

Neural network (MLP): MAE 142.63 s vs. ZTM baseline 176.50 s – improvement of 33.87 s (~19.2 %). Evaluated on an earlier, pre-cleaning data snapshot; the higher ZTM baseline reflects that snapshot’s longer-horizon composition and is not directly comparable to the tree-model baselines below.

LightGBM (best model): MAE 64.49 s vs. ZTM baseline 115.12 s on the published held-out split (44.0 % improvement), and 62.47 s vs. 119.23 s on the newest 1–7 May slice (47.6 %). The earlier 64.35 s figure came from a 700k-row March sample with a leaky snapshot split and is not used as the headline.

XGBoost: MAE 63.31 s vs. ZTM baseline 110.00 s on the 1–7 May slice (42.4 % improvement); the earlier 67.49 s vs. 99.71 s result used the original split.

Route-level analysis: 91 of 92 routes beat ZTM on the 1–7 May slice (only the low-volume N16 loses); 90 of 92 on the 21–29 April reproduction. An earlier snapshot showed route-dependent behaviour (N9 underperformed), which motivated route-level monitoring and a gated rollout strategy.

The prediction service was deployed at delays.anotherk1t.beer/predictions during the project, refreshed every 60 seconds and consumed by the public delays dashboard.

Independent validation (November 2026): the published 64.49 s result was reproduced at 64.61 s on the 21–29 April holdout. On the newest 1–7 May slice the exported model scored 62.47 s vs. ZTM 119.23 s (47.6 % gain), and a model retrained only through 29 April scored 63.58 s vs. 109.70 s. The earlier 64.35 s figure came from a 700k-row March sample with a leaky snapshot split and is not used as the headline. A train/serve skew remains: the offline `obs_total` feature is approximated online; without retraining, live MAE rises to ~86 s. Retraining with the online definition or dropping `obs_total` restores ~65 s.

Operational status (November 2026): the frontend and the static delay dashboard are available, while the GraphHopper routing backend and the live prediction API are currently offline. The system can be demonstrated locally by starting the Tri-City GraphHopper instance on port 8989 and running the Vite development server.

### 6. Risk Analysis

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| ZTM API availability / format changes | Medium | High | Defensive parsing; error boundaries in the data pipeline; fallback to ZTM estimates if model unavailable |
| GraphHopper routing engine instability | Medium | High | GraphHopper runs as a separate service; failed route requests are handled without crashing the UI and return a no-routes message. |
| MEVO API changes | Medium | Medium | Bundled station snapshot is the fallback; the GBFS integration caches responses and tolerates feed failures. |
| Training data quality (duplication, anomalies) | High (occurred) | High | Mitigated by building a dedicated cleaning pipeline; ~94.7 % reduction after filtering and deduplication |
| ML model overfitting | Medium | Medium | Held-out test split; route-level backtesting on unseen routes |
| GraphHopper server unavailability | Medium | High | Application remains usable for map layers and predictions; routing returns a no-routes message until the backend is restored. |
| Data privacy (ZTM data licensing) | Low | Low | ZTM Gdańsk and MEVO both publish open data under explicitly open licences |

The most significant challenge encountered was data quality: approximately 94.7 % of raw collected records were removed as duplicates or out-of-scope rows (41.58 M rows reduced to 2.19 M after filtering and deduplication). This was addressed by implementing a deduplication step keyed on stable departure identity fields (route, trip, stop, scheduled departure time) before any cleaning or modelling.

A secondary challenge was the route-dependent nature of model performance. Initial results showed that a globally trained model improved average MAE but degraded accuracy on a subset of routes. This was addressed by designing a route-level evaluation workflow and recommending selective promotion (shadow mode first, then route-by-route rollout).

### 7. Conclusions and Recommendations

betterdojade demonstrates that it is feasible to build a working multimodal transit planner for the Gdańsk region using publicly available open data and a hybrid infrastructure combining serverless edge compute with a self-hosted routing engine. The two core objectives were achieved:

A functional multi-modal routing frontend combining transit and MEVO bike sharing was deployed and is publicly accessible at https://maps.anotherk1t.beer; route calculation requires the GraphHopper backend to be running.

A machine learning delay prediction model (LightGBM) was trained and deployed that improves upon official ZTM estimates by 44–48 % on held-out windows (64.49 s vs. 115.12 s; 62.47 s vs. 119.23 s).

Recommendations for subsequent stages:

1. Route-gated shadow deployment: Continue running the LightGBM model in shadow mode. Promote predictions route by route, falling back to ZTM for routes where the model underperforms.

2. Real-time feedback loop: Collect actual arrival times to enable online model retraining and continuous improvement.

3. MEVO last-mile optimization: Merge and productionise the GBFS availability integration from PR #3 so routing can avoid empty origin stations and full destination stations.

4. Trip-level delay propagation: Build a segment that propagates upstream delays through a trip’s stop sequence, improving accuracy for stops far from the terminus.

5. Additional transit operators: Expand GTFS coverage to include the full ZKM Gdynia timetable and regional operators for complete Tri-City routing.

6. User accounts and saved journeys: Add authentication and route saving to increase user engagement.

## Bibliography

ZTM Gdańsk – Open Data portal: https://ztm.gda.pl/ztm/otwarte-dane,a,3099

MEVO – Open Data (real-time station feed): https://rowermevo.pl/open-data/realtime

OpenStreetMap contributors – Map data: https://www.openstreetmap.org/

GraphHopper – Open-source routing engine: https://github.com/graphhopper/graphhopper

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
│   │   ├── csa.js               # Connection scan algorithm (implemented, not active – GraphHopper handles PT routing)
│   │   ├── graph.js             # Route graph construction
│   │   ├── multimodal.js        # Multi-modal routing logic
│   │   ├── graphhopper.js       # GraphHopper API client
│   │   └── geo.js               # Geographic utilities
│   └── ui/
│       ├── map.js               # Leaflet map setup
│       ├── layers.js            # Map overlay layers (stops, MEVO, live vehicles)
│       ├── search.js            # Origin/destination search
│       └── results.js           # Route results rendering
├── public/
│   └── delays.html              # Delay predictions dashboard
├── dev_tools/
│   └── scripts/
│       ├── scrape_estimations.py
│       ├── clean_estimations.py
│       ├── train_delay_nn.py
│       └── train_tree_delay_models.py
├── tests/                       # Vitest unit and integration tests
└── index.html
```
Note: the Python ML pipeline and large data artifacts are kept in the project workspace; the version-controlled repository contains the frontend, tests, and public data needed to run the app. The large data/ directory is excluded from Git.

### Appendix B — ML Model Performance Summary

| Model | MAE (seconds) | Baseline MAE | Improvement |
|---|---|---|---|
| LightGBM (published holdout) | 64.49 | 115.12 | +50.63 s (44.0 %) |
| LightGBM (1–7 May) | 62.47 | 119.23 | +56.76 s (47.6 %) |
| XGBoost (1–7 May) | 63.31 | 110.00 | +46.69 s (42.4 %) |
| MLP (earlier snapshot) | 142.63 | 176.50 | +33.87 s (19.2 %) |

¹ MLP evaluated on an earlier pre-cleaning snapshot; not directly comparable to the LightGBM/XGBoost evaluation windows below.

Independent validation (November 2026) reproduced the 64.49 s published holdout at 64.61 s and measured 62.47 s on the newest 1–7 May slice. The earlier 64.35 s figure came from a 700k-row March sample with a leaky snapshot split and is not used as the headline. Live caveat: `obs_total` is approximated online; without retraining, live MAE rises to ~86 s, while retraining with the online definition or dropping `obs_total` restores ~65 s.

### Appendix C — Data Pipeline Statistics

| Stage | Record count |
|---|---|
| Raw collected rows | 41,580,919 |
| After deduplication | 2,187,722 |
| REALTIME model-ready subset | 1,655,446 (1,649,557 non-outlier) |
| Distinct Gdańsk routes | 94 |
| Model training sample | 700,000 |

### Appendix D — Live Links and Operational Status

https://maps.anotherk1t.beer/delays

Status (November 2026): frontend and dashboard online; routing and live prediction backends offline.

Repository: https://github.com/anotherk1t/betterdojade

Frontend: https://maps.anotherk1t.beer
