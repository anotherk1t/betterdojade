# Local demo

A repeatable five-minute demo of the route planner, delay dashboard, and status page.

## Quick start

```bash
npm install
./scripts/demo.sh start --open
```

The script starts what is present in the checkout and skips the rest:

| Component | Default | Started when |
|---|---|---|
| Frontend | `http://127.0.0.1:5173` | always |
| Delay service | `http://127.0.0.1:8091` | `services/delay/`, Python with NumPy + LightGBM, and snapshots exist |
| Status service | `http://127.0.0.1:8092` | `services/status/` exists |
| MOTIS | `http://127.0.0.1:8080` | `MOTIS_BIN` is executable and `MOTIS_DATA` exists |

Stop and inspect:

```bash
./scripts/demo.sh status
./scripts/demo.sh check
./scripts/demo.sh stop
```

Logs and PID files are written to `.demo/`.

The delay service needs NumPy and LightGBM. Create a local virtual environment once:

```bash
python3 -m venv .venv-demo
.venv-demo/bin/pip install -r services/delay/requirements.txt
```

The script uses `.venv-demo/bin/python` automatically when it exists.

## Homeserver delay backend

The delay service can run on the homeserver instead of the local machine. The
frontend still reaches it through a local port:

```bash
./scripts/tunnel.sh start
DELAY_REMOTE=1 ./scripts/demo.sh start --open
```

`tunnel.sh` opens an SSH tunnel to `yan@192.168.0.129` and forwards
`127.0.0.1:8091`. The remote service reads snapshots from
`/home/yan/bikerouter/data/estimations` and serves the packaged model.

Check or stop it:

```bash
./scripts/tunnel.sh status
./scripts/tunnel.sh stop
```

Set `HOMESERVER` or `DELAY_PORT` to override the target or port.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `FRONTEND_PORT` | `5173` | Vite dev server |
| `DELAY_PORT` | `8091` | Delay API |
| `STATUS_PORT` | `8092` | Status API |
| `MOTIS_PORT` | `8080` | MOTIS API |
| `DELAY_ESTIMATIONS` | `data/estimations_demo`, then `data/estimations` | Departure snapshots |
| `DELAY_REMOTE` | `0` | Skip the local delay service and use the tunnel/remote one |
| `GTFS_DIR` | `services/motis/data/gtfs`, then `data/gtfs`, then `data` | GTFS archives for the status check |
| `MOTIS_BIN` | unset | Absolute path to the `motis` binary |
| `MOTIS_DATA` | `services/motis/data/motis-data`, then `data/motis-data` | MOTIS data directory |
| `PYTHON_BIN` | `.venv-demo/bin/python`, then `python3` | Delay service interpreter |

Example with the bundled model and local data:

```bash
MOTIS_BIN=/opt/motis/motis \
MOTIS_DATA=/opt/motis/tricity-data \
DELAY_ESTIMATIONS=data/estimations_demo \
./scripts/demo.sh start --open
```

## Five-minute flow

Rehearse this exact sequence twice before the final demo.

| Time | Step |
|---|---|
| 0:00 | Open the app. Point out the light theme, sidebar, and map layers. |
| 0:30 | Plan a fixed transit route across Gdańsk. Show legs, times, and map geometry. |
| 1:30 | Plan the same trip by MEVO bike or own bike. Show availability or a clear unknown state. |
| 2:15 | Switch between transit, bike, and multimodal results. |
| 2:45 | Open `/delays.html`. Show the backtest and the recent model-vs-ZTM table. |
| 3:45 | Open `/status.html`. Show MOTIS, GTFS freshness, GTFS-RT, MEVO, and delay checks. |
| 4:15 | Show `npm run test:run` and `npm run build` output, or the CI run. |
| 4:45 | Close. |

Avoid setup work during the demo. Start all services beforehand and keep a backup recording ready.

On `localhost`, the delays page uses `http://127.0.0.1:8091/predictions` automatically.
Override it with `?api=http://host:8091/predictions` or `window.DELAYS_API_URL`.

## Before the demo

1. Refresh the Gdańsk GTFS feed. The current feed has a short validity window and expires.
2. Copy recent departure snapshots into `DELAY_ESTIMATIONS`. Data copy only; no processing on the collector host.
3. Start MOTIS and confirm `/api/v1/health` returns ready.
4. Run `./scripts/demo.sh check`.
5. Run `npm run test:run`, `npm run build`, and the Python service tests.
6. Confirm no visible “Live” or “real-time” wording on the app, dashboard, or status page.
7. Record a backup run.

### Refresh departure snapshots

```bash
mkdir -p data/estimations_demo
ssh yan@192.168.0.129 \
  'ls -t /home/yan/bikerouter/data/estimations/departures_*.json* | head -12' \
  | while read -r f; do
      scp "yan@192.168.0.129:$f" data/estimations_demo/
    done
```

Set `DELAY_ESTIMATIONS=data/estimations_demo` when starting the demo.

## Tests

```bash
npm run test:run
npm run build

cd services/delay && python3 -m unittest test_predictor -v
cd services/status && python3 -m unittest test_status -v
```

## Troubleshooting

| Symptom | Check |
|---|---|
| Frontend does not start | Port `5173` free; `node_modules` installed; log in `.demo/logs/frontend.log` |
| Delay service shows no predictions | Snapshots older than the next departures; copy fresh files |
| Delay service fails to import | `numpy` and `lightgbm` installed for `PYTHON_BIN` |
| Status page shows `down` | Expected when MOTIS or the delay service is not running |
| MOTIS does not start | `MOTIS_BIN`, `MOTIS_DATA`, and the MOTIS config are correct |
| Map tiles missing | Network access to the tile server |

## Fallback

If routing or a service fails during the demo:

1. Keep the app open on the pre-planned result.
2. Switch to the static dashboard and the backtest.
3. Show the recorded backup.
4. State the limitation plainly; do not improvise a live fix.
