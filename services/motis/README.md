# MOTIS routing service (Tri-City)

The app uses MOTIS v2.11.4 for public transport with Gdańsk, Gdynia, SKM,
and Polregio timetables, Gdańsk GTFS-RT and MEVO GBFS.

## Contents

| Path | Purpose |
|---|---|
| `config.example.yml` | MOTIS configuration template; copy to `config.yml` |
| `refresh.py` | Download, validate, stage and activate the four feeds and MOTIS import |
| `trim_gtfs.py` | Clip a GTFS feed to the Tri-City bounding box |
| `extract_polregio.py` | Extract the `PR` agency from the Polish trains feed |
| `api-examples.md` | `/api/v6/plan` examples for transit, bike, walk, and bike + transit |
| `benchmark/` | MOTIS / GraphHopper / BRouter bike-route comparison |

## Data sources

URLs current at the time of the spike (2026-11-11). Re-check each source
before a production refresh.

| Input | URL | Notes |
|---|---|---|
| OSM | `https://download.geofabrik.de/europe/poland/pomorskie-latest.osm.pbf` | Pomorskie extract; clipped to Tri-City |
| Gdańsk GTFS | `https://ckan.multimediagdansk.pl/dataset/c24aa637-3619-4dc2-a171-a23eec8f2172/resource/30e783e4-2bec-4a7d-bb22-ee3e3b26ca96/download/gtfsgoogle.zip` | CKAN resource; rolling 15-day feed |
| Gdynia GTFS | `https://api.zdiz.gdynia.pl/pt/gtfs.zip` | ZDiZ Gdynia |
| SKM GTFS | `https://www.skm.pkp.pl/gtfs-mi-kpd.zip` | PKP SKM Tricity |
| Polregio GTFS | `https://mkuran.pl/gtfs/polish_trains.zip` | Unified Polish trains feed; agency `PR` extracted |
| Gdańsk GTFS-RT | `https://ckan2.multimediagdansk.pl/gtfs-rt?feed=tripUpdates` | GTFS-RT trip updates; protobuf |
| MEVO GBFS | `https://gbfs.urbansharing.com/rowermevo.pl/gbfs.json` | Official feed; requires `Client-Identifier` |
| MOTIS binary | [v2.11.4 release assets](https://github.com/motis-project/motis/releases/tag/v2.11.4) | Use the Linux amd64 build on x86-64 WSL |

### Feed validity

Read the generated `data/gtfs/manifest.json` after each refresh. Gdańsk
provides a rolling 15-day feed. The template uses a 14-day horizon and
keeps `extend_calendar` disabled to avoid inventing scheduled service.

### MEVO GBFS

The official endpoint replaces the old `mevo-middleware.fly.dev` host, which
no longer resolves. Every request needs a `Client-Identifier` header:

```sh
curl -H 'Client-Identifier: bikerouter-motis' \
  'https://gbfs.urbansharing.com/rowermevo.pl/gbfs.json'
```

MOTIS supports per-feed headers, so the identifier is set in
`config.example.yml`. Use a stable, descriptive value for the deployment.

### Gdańsk GTFS-RT

MOTIS polls `https://ckan2.multimediagdansk.pl/gtfs-rt?feed=tripUpdates`
while the server runs (`update_interval: 60`). The endpoint redirects HTTP
to HTTPS. GTFS-RT is configured only for the Gdańsk dataset; Gdynia, SKM,
and Polregio have no feed configured. In responses, adjusted times are
marked with `realTime: true`, `scheduledStartTime` / `scheduledEndTime`, and
`arrivalTimestampReason` / `departureTimestampReason`. Without a feed,
`realTime` is `false` and the reason is `NO_RT_DATA`.

## Build and import

On Linux or WSL use `osmium-tool`, Python 3.10+ with time zone data, and the MOTIS binary on `PATH` (or
referenced as `./motis`).

```sh
cd services/motis
mkdir -p data/gtfs

# 1. OSM extract for the Tri-City area.
curl -fL -o data/pomorskie-latest.osm.pbf \
  'https://download.geofabrik.de/europe/poland/pomorskie-latest.osm.pbf'
osmium extract --bbox 18.35,54.25,18.75,54.55 --overwrite \
  -o data/tricity.osm.pbf data/pomorskie-latest.osm.pbf

cp config.example.yml config.yml
python3 refresh.py --motis ./motis
./motis server -d data/motis-data
```

Use `python3 refresh.py` when `motis` is on PATH. The example listens on
`127.0.0.1:8080`. Set the server host and port before importing if a
different binding is needed. The server reads the imported configuration.

## Refresh

Stop the MOTIS server and any watchers holding the data directory open, then run `python3 refresh.py --motis ./motis` from
`services/motis`, then restart it with `./motis server -d data/motis-data`.
Run this at least weekly with the 14-day horizon. No background job is installed.
Only static GTFS requires this process. GTFS-RT and GBFS refresh at runtime.

The script extracts agency PR, clips all feeds to the Tri-City box, checks
required tables and date bounds in Warsaw, then imports into a temporary
directory. On WSL leave TMPDIR on the Linux filesystem for memory-mapped
files. The script checks the new timetable, street matches and config before
replacing the active directories. Run one refresh at a time. Previous versions
stay under `data/previous-YYYYMMDD-HHMMSS/`. To roll back, stop the server,
move the current `gtfs` and `motis-data` aside, then restore both folders
from one backup. Review old backups periodically to manage disk use.

`data/gtfs/manifest.json` holds source URLs, download times, HTTP modification
dates and effective service bounds. These bounds do not guarantee service on
every day. The clipping script keeps the longest in-box run per trip and
copies transfers unchanged. Run `python3 -m unittest test_refresh` here for
offline validation and rollback tests.

## Health and status data

`GET /api/v1/health` returns `{"rt": true, "gbfs": true}` once at least one
update cycle has completed for every configured feed. It returns HTTP 400
while the first cycle is still running. A connection error or timeout means
the service is down.

Useful status signals:

- GTFS fetch time and `feed_info.txt` start/end dates for each feed;
- MOTIS `/api/v1/health` and a fixed `/api/v6/plan` probe;
- GTFS-RT age from the protobuf `FeedHeader.timestamp` or the upstream
  `Last-Modified` header;
- MEVO GBFS `last_updated` from `station_status.json`;
- predictor endpoint status at
  `https://delays.anotherk1t.be/predictions` (separate from MOTIS; see the
  handover notes).

## API

See `api-examples.md` for transit, bike, walk, and bike + transit requests.
All examples use a local-time timestamp with an explicit offset and
`maxMatchingDistance=250` for bike and walk. Timestamps in responses are
UTC (`Z`).

## Benchmark

See `benchmark/README.md`. The recorded run covers 15 Tri-City origin and
destination pairs and compares MOTIS, GraphHopper, and BRouter.
