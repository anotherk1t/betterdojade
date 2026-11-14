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
- Dockerized setup for quick local development.
- Uses GraphHopper and Leaflet for routing and map visualization.

## Project Status

The implementation project was completed in June 2026. The frontend is deployed at
[https://maps.anotherk1t.beer](https://maps.anotherk1t.beer), and the delay-analysis dashboard is at
[https://maps.anotherk1t.beer/delays](https://maps.anotherk1t.beer/delays).

At the time of final verification (November 2026), the routing backend and the delay
prediction API are offline. The frontend, map layers, public data, test suite, and static backtest
results remain available. A local demo can be run by starting the Tri-City GraphHopper instance on
port 8989 and then running `npm run dev`.

Known gaps:
- The MEVO GBFS availability integration is implemented on the
  [`feat/mevo-availability-api`](https://github.com/anotherk1t/betterdojade/pull/3) feature branch and
  is not merged into `main`; the production build uses the bundled station snapshot.
- Route calculation requires the external routing service.
- The large ML dataset and training artifacts are kept locally; the repository contains the
  application, tests, and public data needed to run the frontend.

## Future Work
- Merge and productionise the MEVO availability integration.
- **Enhanced UI/UX**: Further polish the route-planning flow and accessibility.
- **Tri-City Vehicle Tracking**: Continue improving vehicle tracking.
- **Scooter ride sharing support**: Real-time availability of scooters from various operators.
- **Predictive Analytics**: Extend the delay model with online retraining and route-gated rollout.
- **Money-Saving Route Finder**: Route optimization across ZTM, ZKM, SKM, and Polregio tariffs.
- **Crowd prediction**: Predict crowding from historical data and time of day.

## GraphHopper Integration
This application heavily relies on an external [GraphHopper](https://github.com/graphhopper/graphhopper) routing engine to calculate multimodal routes. 
- betterdojade expects a GraphHopper instance (configured with the `pt` public transit module and Tri-City GTFS data) to be running alongside it.
- **Vite Proxy**: In development mode, Vite automatically proxies all requests made to `/graphhopper/*` directly to `http://localhost:8989` (or the Docker host), avoiding any CORS issues.
- **Routing Modules**: The logic for interacting with GraphHopper's Route and PT APIs is encapsulated in `src/routing/graphhopper.js` and `src/routing/multimodal.js`.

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


