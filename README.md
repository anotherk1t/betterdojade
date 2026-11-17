# betterdojade

betterdojade is a public transit and city bike route planning application designed for the Gdańsk region. It integrates public transit networks (ZTM Gdańsk and ZKM Gdynia) and bike station data (MEVO) to provide multi-modal routing capabilities.

**Project report:** [`report/betterdojade-Implementation-Project-Report.docx`](report/betterdojade-Implementation-Project-Report.docx) · **Markdown version:** [`report/REPORT.md`](report/REPORT.md)

## Why?

Most people who have tried using public transit in Gdańsk have experienced the wonderful feeling of arriving at a bus stop, checking the app, and finding out their bus is delayed by 15+ minutes. But hey, good thing the *previous* delayed bus just arrived! 

Coupled with these constant delays and the rising prices of SKM train tickets, MEVO bike sharing is an attractive option. It costs just 30 PLN / month for 60 e-bike minutes a day, compared to a staggering 117 PLN (or 58.5 PLN for students) for a monthly public transit pass.

Of course, bike sharing has its own problems. It is a station-based system, meaning you usually have to walk from the docking station to your final destination. You cannot easily plan this in the official MEVO app — it forces you to visually scan the map, locate your destination, and manually find the nearest station to it. The only workaround right now is juggling an OSM-based map to find the closest station yourself. On top of that, there's the risk that the station you want to depart from is empty, or your destination station is full (incurring an extra fee).

This project was built to solve these personal frustrations with the current state of map and transit applications, specifically tailored for living in Gdańsk:
- **Lack of True Predictability**: While apps like Jakdojade and ZTM data (the one most likely displayed on the stops) show current vehicle locations and delay estimations, their accuracy is often highly questionable. Most importantly, they lack true predictability — if a bus arrives at its terminus 15 minutes late, these apps fail to account for the fact that its subsequent return journey will also be delayed.
- **The MEVO "Last-Mile" Problem**: No existing app natively handles the walking distance between a MEVO station and your final destination.
- **True Multi-Modal Routing**: No apps can successfully combine bike sharing (or using your own bicycle) with public transit. Biking is often the fastest option, but sometimes a transit leg is faster. If the goal is getting from point A to point B as fast as possible, why not automatically combine the best of both?

## Features
- Multi-modal route planning integrating public transit and bike networks.
- Delay predictions with a public backtest dashboard.
- Dependency status page for routing, GTFS, GTFS-RT, MEVO, and the delay service.
- Dockerized setup for quick local development.
- MOTIS routing backend, with a GraphHopper fallback, and Leaflet map visualization.

## Project Status

The implementation project continues through January 2027. The frontend is deployed at
[https://maps.anotherk1t.beer](https://maps.anotherk1t.beer), and the delay-analysis dashboard is at
[https://maps.anotherk1t.beer/delays](https://maps.anotherk1t.beer/delays).

MOTIS is the selected routing engine. The MOTIS client, delay prediction service, and status
service are implemented and run locally; public deployment is pending. The current frontend still
uses the GraphHopper client until the MOTIS migration lands, and GraphHopper remains a fallback.

Known gaps:
- The MEVO GBFS availability integration is implemented on the
  [`feat/mevo-availability-api`](https://github.com/anotherk1t/betterdojade/pull/3) feature branch and
  is not merged into `main`; the production build uses the bundled station snapshot.
- Route calculation requires an external routing service.
- The large ML dataset and training artifacts are kept locally; the repository contains the
  application, tests, public data, and the packaged delay model.

## Future Work
- Merge and productionise the MEVO availability integration.
- Complete the MOTIS client migration and deploy the routing backend.
- Improve route planning accessibility and mobile polish.
- Extend the delay model with online retraining and a wider gated rollout.
- Add Tri-City tariff comparison.
- Predict crowding from historical data and time of day.

## Routing Backend

MOTIS is the selected routing engine for the Tri-City network. It handles transit, bike, walk, and
multimodal queries with a much smaller memory footprint than GraphHopper:

| Metric | GraphHopper | MOTIS |
|---|---:|---:|
| Import peak RSS | 4.53 GiB | 842 MB |
| Server idle RSS | 2.29 GiB | 107.5 MB |
| Server under load | 2.84 GiB | 175 MB |

The migration is tracked on `roman/motis-routing`. GraphHopper remains available as a fallback:
- betterdojade can use a GraphHopper instance configured with the `pt` public transit module and
  Tri-City GTFS data.
- **Vite proxy**: in development, requests to `/graphhopper/*` are proxied to
  `http://localhost:8989` (or the Docker host).
- **Routing modules**: the GraphHopper client lives in `src/routing/graphhopper.js`; the
  multimodal logic is in `src/routing/multimodal.js`.

## Local Demo

```bash
python3 -m venv .venv-demo
.venv-demo/bin/pip install -r services/delay/requirements.txt
./scripts/demo.sh start --open
```

The script starts the frontend, delay service, status service, and MOTIS when the required paths are
configured. See [`docs/DEMO.md`](docs/DEMO.md) for the five-minute runbook.

## Prerequisites
- Node.js (v22.12+)
- Docker & Docker Compose (optional, for containerized development)

## Installation & Setup

### 1. Running with Docker (Recommended)
You can easily spin up the development environment using Docker Compose:
```bash
docker-compose up --build
```
The application will be accessible at `http://localhost:5173`.

### 2. Running locally (without Docker)
1. Install dependencies:
   ```bash
   npm install
   ```
2. Start the development server:
   ```bash
   npm run dev
   ```

## Building for Production
To build the application for production, run:
```bash
npm run build
```
The optimized files will be generated in the `dist` directory.


