# Status service

Small dependency-health API for the route planner. It backs the page at
`public/status.html` and uses only the Python standard library.

## Checks

| Component | Probe | Healthy | Degraded | Down |
|---|---|---|---|---|
| `motis` | `GET {MOTIS_URL}/api/v1/health` | HTTP 200 with valid JSON flags all `true` | HTTP 4xx, a feed disabled, or > 1500 ms | HTTP 5xx, non-JSON/invalid health response, timeout, connection error |
| `gtfs` | newest `.zip` mtime in `GTFS_DIR` | age ≤ 24 h | age ≤ 7 d | missing directory/archive or older |
| `gtfs_rt` | `FeedHeader.timestamp` in `ZTM_RT_URL` | age ≤ 3 min | age ≤ 15 min | unreachable, invalid protobuf, or older |
| `mevo` | `MEVO_GBFS_URL` discovery → `station_status` feed `last_updated` | age ≤ 5 min and stations non-empty | age ≤ 30 min, empty stations, or missing timestamp | unreachable, invalid response, missing `station_status`, or older |
| `delay` | `GET {DELAY_URL}/healthz` | HTTP 200 and `ok: true` | malformed response | HTTP error, `ok` not true, or connection error |

`overall` is the worst component state: any `down` makes it `down`, otherwise
any `degraded` makes it `degraded`.

Every probe has a 4 s timeout and runs independently, so one failing
dependency never fails the endpoint. Results are cached for 30 s. The
GTFS-RT timestamp is read directly from the protobuf header, so no extra
package is required.

## Endpoints

### `GET /api/status`

Also served at `GET /status` on port 8092 as a legacy alias. Using `/api/status`
keeps the JSON API distinct from the `/status` HTML page route.

```json
{
  "checked_at": 1794660607,
  "overall": "ok",
  "components": {
    "motis": {"status": "ok", "detail": "ready (rt, gbfs)", "latency_ms": 12},
    "gtfs": {"status": "ok", "last_modified": "2026-11-14T09:45:00Z", "age_hours": 3.2},
    "gtfs_rt": {"status": "ok", "age_seconds": 42},
    "mevo": {"status": "ok", "detail": "station_status reachable (660 stations); last update 28s ago"},
    "delay": {"status": "ok", "detail": "healthy; 981 predictions"}
  }
}
```

Missing data is reported as `null` for that component's value fields. The
response includes `Access-Control-Allow-Origin: *` and a 30 s cache header.

### `GET /healthz`

```json
{"ok": true}
```

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `MOTIS_URL` | `http://127.0.0.1:8080` | MOTIS base URL |
| `GTFS_DIR` | `<repo>/services/motis/data/gtfs` | directory containing GTFS `.zip` files |
| `ZTM_RT_URL` | `https://ckan2.multimediagdansk.pl/gtfs-rt?feed=tripUpdates` | ZTM GTFS-RT protobuf feed |
| `MEVO_GBFS_URL` | `https://gbfs.urbansharing.com/rowermevo.pl/gbfs.json` | MEVO GBFS discovery feed |
| `DELAY_URL` | `http://127.0.0.1:8091` | delay-prediction service base URL |
| `PORT` | `8092` | listen port |
| `HOST` | `0.0.0.0` | bind address |
| `MEVO_CLIENT_IDENTIFIER` | `bikerouter-status` | value sent in the required `Client-Identifier` header |

The default `GTFS_DIR` is resolved relative to the repository root, so the
service can be started from any working directory.

## Run

```bash
python3 services/status/status_service.py
```

With an explicit environment:

```bash
MOTIS_URL=http://127.0.0.1:8080 \
GTFS_DIR=/srv/bikerouter/services/motis/data/gtfs \
DELAY_URL=http://127.0.0.1:8091 \
PORT=8092 \
python3 services/status/status_service.py
```

Check it:

```bash
curl -s http://127.0.0.1:8092/healthz
curl -s http://127.0.0.1:8092/api/status | python3 -m json.tool
```

## Status page

The page lives at `public/status.html` and is copied to `dist/status.html` by
`npm run build`.

On `localhost` / `127.0.0.1` it queries `http://127.0.0.1:8092/api/status`
automatically. On other origins it requests `/api/status` from the same origin,
distinct from the `/status` HTML page route. Point it at another API with
either the query parameter:

```text
/status.html?api=http://127.0.0.1:8092/api/status
```

or a global set before the page script runs:

```html
<script>window.STATUS_API_URL = 'https://status.example.com';</script>
```

A base URL, a `/api/status` URL, or a legacy `/status` URL are all accepted.
The page refreshes its data every 60 seconds.

## Deploy

Example systemd unit (adjust paths and user):

```ini
[Unit]
Description=betterdojade status API
After=network-online.target
Wants=network-online.target

[Service]
WorkingDirectory=/opt/bikerouter
Environment=PORT=8092
Environment=MOTIS_URL=http://127.0.0.1:8080
Environment=GTFS_DIR=/opt/bikerouter/services/motis/data/gtfs
Environment=ZTM_RT_URL=https://ckan2.multimediagdansk.pl/gtfs-rt?feed=tripUpdates
Environment=MEVO_GBFS_URL=https://gbfs.urbansharing.com/rowermevo.pl/gbfs.json
Environment=DELAY_URL=http://127.0.0.1:8091
ExecStart=/usr/bin/python3 services/status/status_service.py
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

The same unit is available as `services/status/status-service.service`; copy it
to `/etc/systemd/system/bikerouter-status.service`, then:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now bikerouter-status
```

### Docker

```bash
cd services/status
GTFS_DIR=/opt/bikerouter/services/motis/data/gtfs docker compose up -d --build
```

The Compose file expects MOTIS and the delay service on the host. It maps them
through `host.docker.internal` and mounts the GTFS directory read-only.

### Tunnel

`cloudflared.example.yml` shows the ingress rule for a dedicated hostname.
Alternatively, proxy `/api/status` and `/healthz` on the existing site.

To keep the page's default `/api/status` path working, proxy that path to the
service:

```nginx
location = /api/status {
    proxy_pass http://127.0.0.1:8092/api/status;
    proxy_set_header Host $host;
}

location = /healthz {
    proxy_pass http://127.0.0.1:8092/healthz;
    proxy_set_header Host $host;
}
```

For a separate hostname, expose port 8092 through the existing tunnel or
reverse proxy and use `?api=https://status.example.com/api/status` on the page.

The static page is deployed with the rest of the site:

```bash
npm run build
npm run deploy
```

## Tests

```bash
cd services/status
python3 -m unittest test_status -v
```

The tests mock all HTTP calls and do not require network access.
