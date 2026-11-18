#!/usr/bin/env python3
"""Collapse departure observations into one row per departure event.

Event identity is (trip, stop_id, theoretical_ms). The final delay is the last
REALTIME observation strictly before the scheduled time, as specified for the
archive. We also keep post-schedule observations so terminal and ghost
behaviour can be studied separately.

Local calendar fields use Europe/Warsaw. Stop sequence and first/last flags are
derived per trip and service day, which lets route and stop statistics exclude
terminal arrivals.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import duckdb

DATA = Path("/private/var/folders/2y/1bsn02s15h10sbtw8y9cfpk00000gn/T/opencode/pt-data")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=DATA)
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--memory", default="8GB")
    args = ap.parse_args()
    work = args.data / "work"
    dep = work / "departures.parquet"
    out = work / "events.parquet"
    con = duckdb.connect()
    con.execute(f"PRAGMA threads={args.threads}")
    con.execute(f"PRAGMA memory_limit='{args.memory}'")

    con.execute(f"""
    CREATE TEMP VIEW obs AS
    SELECT
      trip, stop_id, route, route_id, headsign, theoretical_ms, estimated_ms,
      snapshot_ms, delay_s, vehicle_code, vehicle_service, scheduled_start_ms, "group",
      (theoretical_ms - snapshot_ms) / 60000.0 AS lead_min
    FROM read_parquet('{dep}')
    WHERE status = 'REALTIME'
      AND delay_s BETWEEN -1800 AND 7200
    """)

    con.execute(f"""
    CREATE TEMP TABLE ev AS
    SELECT
      trip, stop_id,
      any_value(route) AS route,
      any_value(route_id) AS route_id,
      any_value(headsign) AS headsign,
      theoretical_ms,
      any_value(estimated_ms) AS estimated_ms,
      any_value(vehicle_code) AS vehicle_code,
      any_value(vehicle_service) AS vehicle_service,
      any_value(scheduled_start_ms) AS scheduled_start_ms,
      any_value("group") AS "group",
      count(*) FILTER (WHERE snapshot_ms <= theoretical_ms) AS n_obs,
      count(*) FILTER (WHERE snapshot_ms > theoretical_ms) AS n_post,
      min(snapshot_ms) AS first_snap_ms,
      max(snapshot_ms) FILTER (WHERE snapshot_ms <= theoretical_ms) AS last_snap_ms,
      max(snapshot_ms) AS last_snap_all_ms,
      arg_max(delay_s, snapshot_ms) FILTER (WHERE snapshot_ms <= theoretical_ms) AS final_delay,
      arg_max(delay_s, snapshot_ms) AS last_delay_all,
      arg_max(delay_s, snapshot_ms) FILTER (WHERE lead_min BETWEEN 0 AND 10) AS delay_at_0_10,
      arg_max(delay_s, snapshot_ms) FILTER (WHERE lead_min BETWEEN 10 AND 15) AS delay_at_10_15,
      arg_max(delay_s, snapshot_ms) FILTER (WHERE lead_min BETWEEN 15 AND 30) AS delay_at_15_30
    FROM obs
    GROUP BY trip, stop_id, theoretical_ms
    """)

    con.execute(f"""
    COPY (
      WITH e AS (
        SELECT
          *,
          (theoretical_ms - last_snap_ms) / 60000.0 AS last_lead_min,
          (theoretical_ms - first_snap_ms) / 60000.0 AS first_lead_min,
          (last_snap_all_ms - theoretical_ms) / 60000.0 AS post_span_min,
          cast(timezone('Europe/Warsaw', to_timestamp(theoretical_ms / 1000)) AS DATE) AS local_date,
          extract(hour FROM timezone('Europe/Warsaw', to_timestamp(theoretical_ms / 1000))) AS local_hour,
          extract(dow FROM timezone('Europe/Warsaw', to_timestamp(theoretical_ms / 1000))) AS local_dow,
          strftime(timezone('Europe/Warsaw', to_timestamp(theoretical_ms / 1000)), '%Y-%m') AS month
        FROM ev
      ),
      seq AS (
        SELECT *,
          row_number() OVER (PARTITION BY trip, local_date ORDER BY theoretical_ms) AS stop_seq,
          count(*) OVER (PARTITION BY trip, local_date) AS n_stops
        FROM e
      )
      SELECT
        s.*,
        s.stop_seq = 1 AS is_first,
        s.stop_seq = s.n_stops AS is_last,
        r.route_type,
        t.stop_name
      FROM seq s
      LEFT JOIN read_csv_auto('{args.data}/gtfs/routes.txt') r
        ON CAST(r.route_short_name AS VARCHAR) = s.route
      LEFT JOIN read_csv_auto('{args.data}/gtfs/stops.txt') t
        ON CAST(t.stop_id AS VARCHAR) = s.stop_id
    ) TO '{out}' (FORMAT PARQUET, COMPRESSION ZSTD)
    """)
    n = con.execute(f"SELECT count(*) FROM '{out}'").fetchone()[0]
    print(f"events: {n:,} -> {out} ({out.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
