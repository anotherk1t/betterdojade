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

The selection is bounded at about 6.9 GB and 27,251 files. It keeps two
departure regimes separate:

- historical `.json.gz`: every snapshot for the last 14 days, plus one snapshot
  every two hours for the rest of the archive;
- current `.json`: every snapshot in the last 7 days (11–17 November 2026,
  about five-minute cadence);
- hourly alerts, the full GPS archive, and the last five days of GTFS-RT.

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

Process files one at a time; do not load the 6.9 GB of mixed gzipped and plain
JSON into memory.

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
"$PT_VENV/bin/python" analysis/06_current_check.py
"$PT_VENV/bin/python" analysis/05_charts.py
```

`04_findings.py` writes the historical CSV inputs and `metrics.json` to
`$PT_DATA/out/`. `06_current_check.py` writes `current_comparison.csv`,
`current_*.csv`, and `current_metrics.json`. `05_charts.py` writes six 150 dpi
PNGs to `docs/analysis/`; the current comparison is table-only.

## Notes

- The historical gzipped archive ends on 1 November 2026, so “last 14 days” is
  anchored to the final `.json.gz` file. The uncompressed archive starts on
  11 November. There is a ~10-day departure gap (1–11 November), and a
  10.4-hour hole inside the current window on 12 November (11:00–21:00).
  If either archive grows, rerun step 2.
- Cadence is not one number: historical `.json.gz` is sampled every ~91 seconds;
  current `.json` is sampled every ~5 minutes. The current window has 1,703
  files but 1,670 distinct snapshot timestamps.
- Current departures overlap GPS (11–17 November). The historical departures
  end before the GPS archive starts, so the two cannot be joined there.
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
