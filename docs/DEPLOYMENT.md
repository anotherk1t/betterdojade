# Deployment

## One-command demo

```bash
python3 -m venv .venv-demo
.venv-demo/bin/pip install -r services/delay/requirements.txt
./scripts/demo.sh start --open
```

`scripts/demo.sh` starts the frontend, delay service, status service, and MOTIS when the required paths are configured. See `docs/DEMO.md`.

## Local demo

Prerequisites: Node 22.12+, Python 3.12, MOTIS binary, Tri-City OSM/GTFS data.

```bash
npm install
npm run dev
```

Delay service:

```bash
cd services/delay
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python delay_service.py --models model --estimations /path/to/estimations --port 8091
```

MOTIS:

```bash
cd /path/to/motis
./motis import
./motis server
```

Status service:

```bash
MOTIS_URL=http://127.0.0.1:8080 \
DELAY_URL=http://127.0.0.1:8091 \
GTFS_DIR=/path/to/gtfs \
PORT=8092 \
python3 services/status/status_service.py
```

## Current deployment

The delay API runs on the data-collection host as a systemd user service:

- Host: `yan@192.168.0.129`
- Unit: `delay-service.service`
- Port: `127.0.0.1:8091`
- Model: `services/delay/model`
- Snapshots: `data/estimations`
- Poll: 60 s

The collector runs as `bikerouter-collectors.service` on the same host. It polls
ZTM departures, GPS positions, and alerts every 5 minutes, and GTFS-RT every
3 minutes. Linger is enabled, so both user services start without an interactive
login.

From the Mac, expose the API on localhost with:

```bash
./scripts/tunnel.sh start
```

Then start the demo with `DELAY_REMOTE=1 ./scripts/demo.sh start`.

To update the service code on the collector host:

```bash
rsync -a --exclude '__pycache__' services/delay/ \
  yan@192.168.0.129:/home/yan/bikerouter/services/delay/
ssh yan@192.168.0.129 'systemctl --user restart delay-service.service'
```

The collector host has a deployed copy, not a Git checkout.

## Hosted setup

- Frontend: Cloudflare Workers / static assets.
- Routing: MOTIS on a small host; GraphHopper fallback optional.
- Delay API: `services/delay/` behind Cloudflare Tunnel or a reverse proxy.
- Status API: `services/status/` behind the same tunnel or reverse proxy.
- Do not expose the homeserver directly; only the tunnel/proxy.

## Health checks

```bash
curl http://127.0.0.1:8091/healthz
curl http://127.0.0.1:8091/predictions | head
curl http://127.0.0.1:8092/healthz
curl http://127.0.0.1:8092/status
curl http://127.0.0.1:8080/api/v1/health
```

## Deployment files

- `services/delay/Dockerfile`
- `services/delay/docker-compose.yml`
- `services/delay/delay-service.service`
- `services/delay/cloudflared.example.yml`
- `services/status/Dockerfile`
- `services/status/docker-compose.yml`
- `services/status/status-service.service`
- `services/status/cloudflared.example.yml`
- `scripts/demo.sh`
