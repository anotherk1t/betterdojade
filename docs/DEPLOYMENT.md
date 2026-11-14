# Deployment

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

## Hosted setup

- Frontend: Cloudflare Workers / static assets.
- Routing: MOTIS on a small host; GraphHopper fallback optional.
- Delay API: `services/delay/` behind Cloudflare Tunnel or a reverse proxy.
- Do not expose the homeserver directly; only the tunnel/proxy.

## Health checks

```bash
curl http://127.0.0.1:8091/healthz
curl http://127.0.0.1:8091/predictions | head
curl http://127.0.0.1:8080/api/v1/health
```

## Deployment files

- `services/delay/Dockerfile`
- `services/delay/docker-compose.yml`
- `services/delay/delay-service.service`
- `services/delay/cloudflared.example.yml`
