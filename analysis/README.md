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

## 3b. Seasonal sample, March–October 2026

`docs/SEASONAL.md` uses a separate bounded sample: one full Monday–Sunday week
per month plus the public holidays outside those weeks. Full days keep each
departure's observation history realistic; a sparse snapshot sample biases the
final-delay proxy by lead time.

```sh
export PT_DATA=/private/var/folders/2y/1bsn02s15h10sbtw8y9cfpk00000gn/T/opencode/pt-seasonal-data

./analysis/01_pull_seasonal.sh

"$PT_VENV/bin/python" analysis/02_build_tables.py \
  --data "$PT_DATA/raw" --kind departures --jobs 8
"$PT_VENV/bin/python" analysis/02_build_tables.py \
  --data "$PT_DATA/raw" --kind alerts
"$PT_VENV/bin/python" analysis/03_events.py \
  --data "$PT_DATA" --threads 8 --memory 28GB

"$PT_VENV/bin/python" analysis/07_seasonal.py
"$PT_VENV/bin/python" analysis/08_seasonal_charts.py
```

The sample is 61,571 departure files and 5,527 hourly alert files (13.76 GB)
over 69 days. The event build peaks around 23 GB RSS for the 495 M departure
observations; pass a lower `--memory` only if DuckDB can spill to disk.

| Month | Week | Extra days |
|---|---|---|
| March | 16–22 | — |
| April | 13–19 | 5–6 (Easter) |
| May | 18–24 | 1–3 (long weekend) |
| June | 22–28 | 4 (Corpus Christi) |
| July | 6–12 | — |
| August | 17–23 | 15 (Assumption) |
| September | 21–27 | — |
| October | 5–11 | 26–30 (late-October incident window) |
| November | — | 1 (archive tail, partial day) |

The 56 days in the eight full weeks form the monthly series.
The seven public-holiday days are analysed separately. The five late-October
days are an extreme-event window: they contain the 29 October tram failure and
are excluded from monthly aggregates so one incident does not define autumn.
The 1 November tail is a partial day (the gzipped archive ends at 06:18 local)
and is also excluded from monthly comparisons.

`01_pull_seasonal.sh` also downloads the current GTFS catalogue and daily
Open-Meteo weather for Gdańsk into `$PT_DATA/`. `07_seasonal.py` writes the
seasonal CSVs and `seasonal_metrics.json`; `08_seasonal_charts.py` writes six
PNGs to `docs/analysis/`.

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

- The historical gzipped archive ends on 1 November 2026 at 06:18 local, so
  “last 14 days” is anchored to the final `.json.gz` file. The uncompressed
  archive starts on 11 November 13:51. There is a ~10-day departure gap
  (1–11 November), a 10.4-hour hole inside the current window on 12 November
  (10:36–21:00), and no departures at all on 12 September. The seasonal sample
  also contains two shorter collector gaps inside its weeks: 17 April
  11:50–18:23 (6.6 h) and 19 August 06:37–11:20 (4.7 h). Both are flagged in
  `docs/SEASONAL.md`; they lower the event count for those days but do not
  create a delay bias.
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
