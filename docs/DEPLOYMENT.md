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
