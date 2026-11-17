# Analysis scripts

These scripts reproduce `docs/INSIGHTS.md` and the charts in `docs/analysis/`.
They assume the raw archive is on the collector host and that the analysis runs
on the Mac. No raw data, Parquet files, or virtual environments belong in the
repository.

## Paths

```sh
export PT_DATA=/private/var/folders/2y/1bsn02s15h10sbtw8y9cfpk00000gn/T/opencode/pt-data
export PT_VENV=/private/var/folders/2y/1bsn02s15h10sbtw8y9cfpk00000gn/T/opencode/pt-venv
export ZTM_HOST=yan@192.168.0.129
```

## 1. Environment

System Python does not have the analysis packages.

```sh
python3 -m venv "$PT_VENV"
"$PT_VENV/bin/pip" install --upgrade pip
"$PT_VENV/bin/pip" install pandas matplotlib pyarrow duckdb gtfs-realtime-bindings
```

## 2. Sample the archive

The selection is bounded: 14 days of full-cadence departures, one departure
snapshot every two hours for the rest of the archive, hourly alerts, all GPS,
and the last five days of GTFS-RT. It copies about 3.1 GB.

```sh
"$PT_VENV/bin/python" analysis/00_select_sample.py \
  --host "$ZTM_HOST" --out "$PT_DATA/sample_manifest.txt"

# Or run the wrapper, which also fetches the current GTFS catalog:
./analysis/01_pull_sample.sh
```

The wrapper runs `rsync` from
`$ZTM_HOST:/home/yan/bikerouter/data/` into `$PT_DATA/raw/` and unpacks
`stops.txt`, `routes.txt`, and `trips.txt` into `$PT_DATA/gtfs/`.

## 3. Build the tables

Process files one at a time; do not load the 3 GB of gzipped JSON into memory.

```sh
"$PT_VENV/bin/python" analysis/02_build_tables.py \
  --data "$PT_DATA/raw" --kind all --jobs 8

"$PT_VENV/bin/python" analysis/03_events.py --data "$PT_DATA"
```

Outputs:

- `$PT_DATA/work/departures.parquet` — one row per departure observation
- `$PT_DATA/work/events.parquet` — one row per `(trip, stop, theoretical time)`
- `$PT_DATA/work/alerts.parquet`, `gps.parquet`, `gtfsrt.parquet`

## 4. Findings and charts

```sh
"$PT_VENV/bin/python" analysis/04_findings.py
"$PT_VENV/bin/python" analysis/05_charts.py
```

`04_findings.py` writes CSV inputs and `metrics.json` to `$PT_DATA/out/`.
`05_charts.py` writes six 150 dpi PNGs to `docs/analysis/`.

## Notes

- The departures archive ends on 1 November 2026, so “last 14 days” is anchored
  to the final file, not to today. If the archive grows, rerun step 2.
- The long-run sample is one snapshot every two hours. It is used for seasonal
  shape only; monthly final-delay estimates are restricted to events whose last
  observation is within five minutes of scheduled time.
- Stop names and route types come from the current GTFS catalog. Some historic
  routes are missing; the mode split in the document says how much of the
  sample matched.
- Terminal arrivals are excluded from rider-facing metrics. Raw events keep the
  `is_last` flag, so both views can be rebuilt.
- “Final delay” is ZTM’s last pre-departure prediction, not a measured arrival.
  Treat it as the best available proxy.
