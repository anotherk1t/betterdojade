#!/usr/bin/env python3
"""Compute the findings used in docs/INSIGHTS.md and the chart inputs.

All calculations run on the Mac against the Parquet tables. Outputs land in
pt-data/out/ (outside the repository). The headline numbers are also printed
and written to metrics.json for a quick sanity check.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import duckdb
import pandas as pd

DATA = Path(os.environ.get("PT_DATA", "/private/var/folders/2y/1bsn02s15h10sbtw8y9cfpk00000gn/T/opencode/pt-data"))
WORK = DATA / "work"
OUT = DATA / "out"
DOCS = Path(__file__).resolve().parent.parent / "docs" / "analysis"

RECENT = "\"group\"='recent' and n_obs>0 and final_delay between -1800 and 7200"
RIDER = RECENT + " and not is_last"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    DOCS.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute("PRAGMA threads=8")
    con.execute("PRAGMA memory_limit='8GB'")
    con.execute(f"CREATE VIEW events AS SELECT * FROM read_parquet('{WORK / 'events.parquet'}')")
    con.execute(f"CREATE VIEW departures AS SELECT * FROM read_parquet('{WORK / 'departures.parquet'}')")
    con.execute(f"CREATE VIEW alerts AS SELECT * FROM read_parquet('{WORK / 'alerts.parquet'}')")
    con.execute(f"CREATE VIEW gps AS SELECT * FROM read_parquet('{WORK / 'gps.parquet'}')")
    con.execute(f"CREATE VIEW gtfsrt AS SELECT * FROM read_parquet('{WORK / 'gtfsrt.parquet'}')")

    m: dict[str, object] = {}

    def save(df: pd.DataFrame, name: str) -> None:
        df.to_csv(OUT / f"{name}.csv", index=False)

    def q(sql: str) -> pd.DataFrame:
        return con.execute(sql).fetchdf()

    # --- overall summary -------------------------------------------------
    summary = q(f"""
    SELECT count(*) AS events,
      round(avg(final_delay), 1) AS mean_s,
      quantile_cont(final_delay, 0.5) AS median_s,
      quantile_cont(final_delay, 0.9) AS p90_s,
      quantile_cont(final_delay, 0.99) AS p99_s,
      round(100.0 * sum(final_delay > 300) / count(*), 2) AS pct_gt5,
      round(100.0 * sum(final_delay > 600) / count(*), 2) AS pct_gt10,
      round(100.0 * sum(final_delay < -120) / count(*), 2) AS pct_early2
    FROM events WHERE {RIDER}
    """)
    save(summary, "summary")
    m["summary"] = summary.iloc[0].to_dict()

    # --- hour x weekday heatmap -----------------------------------------
    heat = q(f"""
    SELECT local_dow, local_hour, count(*) AS n,
      round(avg(final_delay) / 60.0, 2) AS mean_min,
      round(quantile_cont(final_delay, 0.9) / 60.0, 2) AS p90_min
    FROM events WHERE {RIDER}
    GROUP BY 1, 2 ORDER BY 1, 2
    """)
    save(heat, "heatmap")

    # --- routes ----------------------------------------------------------
    routes = q(f"""
    SELECT route, count(*) AS n,
      round(avg(final_delay), 1) AS mean_s,
      round(quantile_cont(final_delay, 0.5), 1) AS median_s,
      round(quantile_cont(final_delay, 0.9), 1) AS p90_s,
      round(quantile_cont(final_delay, 0.99), 1) AS p99_s,
      round(100.0 * sum(final_delay > 300) / count(*), 2) AS pct_gt5,
      round(100.0 * sum(final_delay > 600) / count(*), 2) AS pct_gt10,
      round(100.0 * sum(final_delay < -120) / count(*), 2) AS pct_early2,
      any_value(route_type) AS route_type
    FROM events WHERE {RIDER}
    GROUP BY 1 HAVING count(*) > 500
    ORDER BY mean_s
    """)
    routes["rank"] = range(1, len(routes) + 1)
    save(routes, "routes")
    m["route_count"] = int(len(routes))
    for r in ("131", "N16", "262", "110", "127"):
        row = routes[routes.route == r]
        if len(row):
            m[f"route_{r}"] = row.iloc[0].to_dict()

    # --- tram / bus split (routes present in the current GTFS) ----------
    modes = q(f"""
    SELECT CASE route_type WHEN 900 THEN 'Tram' WHEN 700 THEN 'Bus' ELSE 'Not in current GTFS' END AS mode,
      count(*) AS n, round(avg(final_delay), 1) AS mean_s,
      round(quantile_cont(final_delay, 0.9), 1) AS p90_s,
      round(100.0 * sum(final_delay > 600) / count(*), 2) AS pct_gt10
    FROM events WHERE {RIDER}
    GROUP BY 1 ORDER BY mean_s
    """)
    save(modes, "modes")
    m["modes"] = modes.to_dict("records")

    # --- terminal effect on two contested routes ------------------------
    contested = q(f"""
    SELECT route,
      count(*) FILTER (WHERE NOT is_last) AS n_rider,
      round(avg(final_delay) FILTER (WHERE NOT is_last), 1) AS mean_rider_s,
      round(100.0 * sum(CASE WHEN NOT is_last AND final_delay > 600 THEN 1 ELSE 0 END)
        / nullif(count(*) FILTER (WHERE NOT is_last), 0), 2) AS pct10_rider,
      count(*) AS n_all,
      round(avg(final_delay), 1) AS mean_all_s,
      round(100.0 * sum(CASE WHEN final_delay > 600 THEN 1 ELSE 0 END) / count(*), 2) AS pct10_all
    FROM events WHERE {RECENT} AND route IN ('131', 'N16')
    GROUP BY 1 ORDER BY 1
    """)
    save(contested, "contested_routes")
    m["contested"] = contested.to_dict("records")

    # --- lead-time drift -------------------------------------------------
    lead = q("""
    SELECT floor((e.theoretical_ms - d.snapshot_ms) / 60000.0 / 2) * 2 AS lead_bucket,
      count(*) AS n,
      round(avg(e.final_delay - d.delay_s), 1) AS bias_s,
      round(avg(abs(e.final_delay - d.delay_s)), 1) AS mae_s,
      round(quantile_cont(abs(e.final_delay - d.delay_s), 0.9), 1) AS p90_abs_s
    FROM departures d
    JOIN events e ON d.trip = e.trip AND d.stop_id = e.stop_id AND d.theoretical_ms = e.theoretical_ms
    WHERE d."group" = 'recent' AND d.status = 'REALTIME'
      AND d.delay_s BETWEEN -1800 AND 7200 AND d.snapshot_ms <= e.theoretical_ms
      AND e.n_obs > 0 AND NOT e.is_last
    GROUP BY 1 HAVING count(*) > 1000 ORDER BY 1
    """)
    lead = lead[lead.lead_bucket <= 30]
    save(lead, "lead_drift")
    m["lead_drift"] = lead[lead.lead_bucket.isin([0, 10, 20, 28])].to_dict("records")

    # --- on-time illusion ------------------------------------------------
    illusion = q(f"""
    SELECT count(*) AS n,
      round(100.0 * sum(CASE WHEN final_delay > 60 THEN 1 ELSE 0 END) / count(*), 1) AS pct_gt1,
      round(100.0 * sum(CASE WHEN final_delay > 180 THEN 1 ELSE 0 END) / count(*), 1) AS pct_gt3,
      round(100.0 * sum(CASE WHEN final_delay > 300 THEN 1 ELSE 0 END) / count(*), 1) AS pct_gt5
    FROM events WHERE {RIDER} AND delay_at_10_15 BETWEEN -60 AND 60
    """)
    save(illusion, "on_time_illusion")
    m["illusion"] = illusion.iloc[0].to_dict()

    # --- worst day: 29 October, hourly against a baseline ----------------
    day = q(f"""
    WITH x AS (
      SELECT local_hour,
        avg(final_delay) FILTER (WHERE local_date = DATE '2026-10-29') / 60.0 AS d29,
        avg(final_delay) FILTER (WHERE local_date <> DATE '2026-10-29') / 60.0 AS base,
        count(*) FILTER (WHERE local_date = DATE '2026-10-29') AS n29,
        count(*) FILTER (WHERE local_date <> DATE '2026-10-29') AS nbase
      FROM events WHERE {RIDER}
      GROUP BY 1
    )
    SELECT local_hour, round(d29, 2) AS oct29_min, round(base, 2) AS baseline_min, n29, nbase
    FROM x ORDER BY 1
    """)
    save(day, "worst_day")
    m["worst_day"] = day.to_dict("records")

    worst_window = q(f"""
    SELECT CASE WHEN local_date = DATE '2026-10-29' THEN 'oct29' ELSE 'other' END AS day,
      count(*) AS n, round(avg(final_delay), 1) AS mean_s,
      round(quantile_cont(final_delay, 0.9), 1) AS p90_s,
      round(100.0 * sum(final_delay > 600) / count(*), 1) AS pct10
    FROM events WHERE {RIDER} AND local_hour BETWEEN 15 AND 19
    GROUP BY 1
    """)
    save(worst_window, "worst_window")
    m["worst_window"] = worst_window.to_dict("records")

    day_routes = q(f"""
    SELECT route, count(*) AS n,
      round(avg(final_delay) FILTER (WHERE local_date = DATE '2026-10-29'), 1) AS oct29_s,
      round(avg(final_delay) FILTER (WHERE local_date <> DATE '2026-10-29'), 1) AS other_s,
      round(avg(final_delay) FILTER (WHERE local_date = DATE '2026-10-29')
        - avg(final_delay) FILTER (WHERE local_date <> DATE '2026-10-29'), 1) AS excess_s
    FROM events WHERE {RIDER} AND local_hour BETWEEN 15 AND 19
      AND route IN ('2','3','5','6','9','10','11','12','63')
    GROUP BY 1 ORDER BY excess_s DESC
    """)
    save(day_routes, "worst_day_routes")
    m["worst_day_routes"] = day_routes.to_dict("records")

    # --- phantom "2 minutes away" departures -----------------------------
    con.execute("""
    CREATE TEMP VIEW eta AS
    SELECT trip, stop_id,
      count(*) FILTER (WHERE estimated_ms - snapshot_ms BETWEEN 0 AND 180000) AS n_eta,
      min(snapshot_ms) FILTER (WHERE estimated_ms - snapshot_ms BETWEEN 0 AND 180000) AS first_eta,
      max(snapshot_ms) FILTER (WHERE estimated_ms - snapshot_ms BETWEEN 0 AND 180000) AS last_eta
    FROM departures
    WHERE status = 'REALTIME' AND delay_s BETWEEN -1800 AND 7200 AND "group" = 'recent'
    GROUP BY 1, 2
    """)
    con.execute("""
    CREATE TEMP VIEW phantom AS
    SELECT e.route, e.stop_id, e.stop_name, e.is_last,
      eta.n_eta, eta.last_eta - eta.first_eta AS span_ms,
      (eta.n_eta >= 4 AND eta.last_eta - eta.first_eta >= 600000) AS is_phantom
    FROM events e LEFT JOIN eta ON e.trip = eta.trip AND e.stop_id = eta.stop_id
    WHERE e."group" = 'recent'
    """)
    phantom_routes = q("""
    SELECT route, count(*) AS n_events, sum(CASE WHEN is_phantom THEN 1 ELSE 0 END) AS phantom_n,
      round(100.0 * sum(CASE WHEN is_phantom THEN 1 ELSE 0 END) / count(*), 2) AS phantom_pct
    FROM phantom GROUP BY 1 HAVING count(*) > 500 ORDER BY phantom_pct DESC
    """)
    save(phantom_routes, "phantom_routes")
    phantom_summary = q("""
    SELECT count(*) AS n_events, sum(CASE WHEN is_phantom THEN 1 ELSE 0 END) AS phantom_n,
      round(100.0 * sum(CASE WHEN is_phantom THEN 1 ELSE 0 END) / count(*), 3) AS phantom_pct,
      sum(CASE WHEN is_phantom AND is_last THEN 1 ELSE 0 END) AS phantom_at_last,
      sum(CASE WHEN is_phantom AND stop_name IS NULL THEN 1 ELSE 0 END) AS phantom_non_gdansk
    FROM phantom
    """)
    save(phantom_summary, "phantom_summary")
    m["phantom"] = phantom_summary.iloc[0].to_dict()

    # --- delay propagation along a trip ---------------------------------
    prop = q(f"""
    SELECT least(9, cast(floor((stop_seq - 1) * 10.0 / n_stops) AS INT)) AS progress_bin,
      count(*) AS n,
      round(avg(final_delay), 1) AS all_mean_s,
      round(avg(final_delay) FILTER (WHERE route = '262'), 1) AS r262_mean_s,
      count(*) FILTER (WHERE route = '262') AS r262_n
    FROM events WHERE {RIDER}
    GROUP BY 1 ORDER BY 1
    """)
    save(prop, "propagation")
    m["propagation"] = prop.to_dict("records")

    trip_gain = q(f"""
    WITH tt AS (
      SELECT trip, local_date, any_value(route) AS route, count(*) AS n,
        arg_min(final_delay, theoretical_ms) AS first_delay,
        arg_max(final_delay, theoretical_ms) AS last_delay,
        max(final_delay) FILTER (WHERE NOT is_last) AS penult_delay
      FROM events WHERE {RECENT}
      GROUP BY 1, 2 HAVING count(*) >= 6
    )
    SELECT count(*) AS n_trips,
      round(avg(penult_delay - first_delay), 1) AS mean_gain_s,
      quantile_cont(penult_delay - first_delay, 0.5) AS median_gain_s,
      round(100.0 * sum(penult_delay - first_delay > 300) / count(*), 1) AS pct_gain_gt5,
      round(100.0 * sum(last_delay < penult_delay - 120) / count(*), 1) AS pct_recover2
    FROM tt
    """)
    save(trip_gain, "trip_gain")
    m["trip_gain"] = trip_gain.iloc[0].to_dict()

    # --- night / day -----------------------------------------------------
    night = q(f"""
    SELECT CASE WHEN route LIKE 'N%' THEN 'Night' ELSE 'Day' END AS class,
      count(*) AS n, round(avg(final_delay), 1) AS mean_s,
      round(quantile_cont(final_delay, 0.9), 1) AS p90_s,
      round(100.0 * sum(final_delay > 600) / count(*), 2) AS pct10
    FROM events WHERE {RIDER} GROUP BY 1 ORDER BY 1
    """)
    save(night, "night")
    m["night"] = night.to_dict("records")

    night_routes = q(f"""
    SELECT route, count(*) AS n, round(avg(final_delay), 1) AS mean_s,
      round(quantile_cont(final_delay, 0.9), 1) AS p90_s
    FROM events WHERE {RIDER} AND route LIKE 'N%'
    GROUP BY 1 HAVING count(*) > 300 ORDER BY mean_s DESC
    """)
    save(night_routes, "night_routes")

    # --- early routes ----------------------------------------------------
    early = q(f"""
    SELECT route, count(*) AS n,
      round(100.0 * sum(final_delay < -120) / count(*), 2) AS early2_pct,
      round(100.0 * sum(final_delay < -60) / count(*), 2) AS early1_pct
    FROM events WHERE {RIDER}
    GROUP BY 1 HAVING count(*) > 1000 ORDER BY early2_pct DESC
    """)
    save(early, "early_routes")
    m["early"] = early.head(8).to_dict("records")

    # --- bunching --------------------------------------------------------
    con.execute(f"""
    CREATE TEMP VIEW pairs AS
    WITH x AS (
      SELECT route, stop_id, stop_name, headsign, local_date, theoretical_ms,
        theoretical_ms + final_delay * 1000 AS actual_ms,
        lag(theoretical_ms) OVER (PARTITION BY route, stop_id, headsign, local_date ORDER BY theoretical_ms) AS prev_th,
        lag(theoretical_ms + final_delay * 1000) OVER (PARTITION BY route, stop_id, headsign, local_date ORDER BY theoretical_ms) AS prev_act
      FROM events WHERE {RIDER}
    )
    SELECT *, theoretical_ms - prev_th AS sched_gap, actual_ms - prev_act AS act_gap
    FROM x WHERE prev_th IS NOT NULL
    """)
    bunch = q("""
    SELECT count(*) AS n_pairs, sum(CASE WHEN act_gap <= 120000 THEN 1 ELSE 0 END) AS bunched,
      round(100.0 * sum(CASE WHEN act_gap <= 120000 THEN 1 ELSE 0 END) / count(*), 2) AS pct
    FROM pairs WHERE sched_gap BETWEEN 300000 AND 1800000 AND stop_name IS NOT NULL
    """)
    save(bunch, "bunching")
    m["bunching"] = bunch.iloc[0].to_dict()
    bunch_routes = q("""
    SELECT route, count(*) AS n, sum(CASE WHEN act_gap <= 120000 THEN 1 ELSE 0 END) AS bunched,
      round(100.0 * sum(CASE WHEN act_gap <= 120000 THEN 1 ELSE 0 END) / count(*), 2) AS pct
    FROM pairs WHERE sched_gap BETWEEN 300000 AND 1800000 AND stop_name IS NOT NULL
    GROUP BY 1 HAVING count(*) > 500 ORDER BY pct DESC
    """)
    save(bunch_routes, "bunching_routes")
    bunch_stops = q("""
    SELECT stop_id, any_value(stop_name) AS stop_name, count(*) AS n,
      sum(CASE WHEN act_gap <= 120000 THEN 1 ELSE 0 END) AS bunched,
      round(100.0 * sum(CASE WHEN act_gap <= 120000 THEN 1 ELSE 0 END) / count(*), 1) AS pct
    FROM pairs WHERE sched_gap BETWEEN 300000 AND 1800000 AND stop_name IS NOT NULL
    GROUP BY 1 HAVING count(*) > 300 ORDER BY pct DESC
    """)
    save(bunch_stops, "bunching_stops")

    # --- alerts ----------------------------------------------------------
    causes = q("""
    WITH u AS (SELECT url, any_value(title) AS title FROM alerts GROUP BY url)
    SELECT CASE
      WHEN lower(title) LIKE '%test%' THEN 'Test'
      WHEN lower(title) LIKE '%opóźnie%' THEN 'Delays'
      WHEN lower(title) LIKE '%awaryjna zmiana tras%' OR lower(title) LIKE '%zmiana tras%'
        OR lower(title) LIKE '%zmian tras%' THEN 'Route change'
      WHEN lower(title) LIKE '%zawieszenie%' OR lower(title) LIKE '%brak obsługi%'
        OR lower(title) LIKE '%nieobsługiwan%' OR lower(title) LIKE '%zawieszony%' THEN 'Stop closed'
      WHEN lower(title) LIKE '%awaria%' THEN 'Breakdown'
      WHEN lower(title) LIKE '%wstrzymanie%' OR lower(title) LIKE '%wznowienie%'
        OR lower(title) LIKE '%przywróc%' OR lower(title) LIKE '%powrót%' THEN 'Restore/service'
      WHEN lower(title) LIKE '%honorowanie%' THEN 'Ticket acceptance'
      ELSE 'Other' END AS cause,
      count(*) AS n
    FROM u GROUP BY 1 ORDER BY n DESC
    """)
    save(causes, "alert_causes")
    m["alert_causes"] = causes.to_dict("records")
    m["alert_unique_urls"] = int(q("SELECT count(DISTINCT url) AS n FROM alerts").iloc[0, 0])
    m["alert_unique_titles"] = int(q("SELECT count(DISTINCT title) AS n FROM alerts").iloc[0, 0])

    longest = q("""
    SELECT title, lines, min(to_timestamp(publish_from / 1000)) AS published,
      max(to_timestamp(publish_to / 1000)) AS ends,
      round(max((publish_to - publish_from) / 86400000.0), 1) AS days
    FROM alerts WHERE publish_to > 0
    GROUP BY 1, 2 ORDER BY days DESC LIMIT 5
    """)
    save(longest, "alerts_longest")
    m["alerts_longest"] = longest.to_dict("records")

    # --- GPS quirks ------------------------------------------------------
    gps_summary = q("""
    SELECT count(*) AS n, count(DISTINCT snapshot_ms) AS snapshots,
      count(DISTINCT vehicle_code) AS vehicles, count(DISTINCT route) AS routes,
      sum(CASE WHEN lat = 0 AND lon = 0 THEN 1 ELSE 0 END) AS null_island,
      max(speed) AS max_speed
    FROM gps
    """)
    save(gps_summary, "gps_summary")
    m["gps"] = gps_summary.iloc[0].to_dict()

    # --- feed cadence ----------------------------------------------------
    cadence = q("""
    WITH d AS (SELECT DISTINCT snapshot_ms FROM departures WHERE "group" = 'recent'),
    a AS (SELECT DISTINCT snapshot_ms FROM alerts),
    g AS (SELECT DISTINCT snapshot_ms FROM gps),
    r AS (SELECT DISTINCT snapshot_ms FROM gtfsrt)
    SELECT 'departures' AS feed,
      count(*) AS snapshots, round(avg(gap) / 1000.0, 1) AS mean_gap_s
    FROM (SELECT snapshot_ms, snapshot_ms - lag(snapshot_ms) OVER (ORDER BY snapshot_ms) AS gap FROM d) WHERE gap IS NOT NULL
    UNION ALL
    SELECT 'alerts', count(*), round(avg(gap) / 1000.0, 1)
    FROM (SELECT snapshot_ms, snapshot_ms - lag(snapshot_ms) OVER (ORDER BY snapshot_ms) AS gap FROM a) WHERE gap IS NOT NULL
    UNION ALL
    SELECT 'gps', count(*), round(avg(gap) / 1000.0, 1)
    FROM (SELECT snapshot_ms, snapshot_ms - lag(snapshot_ms) OVER (ORDER BY snapshot_ms) AS gap FROM g) WHERE gap IS NOT NULL
    UNION ALL
    SELECT 'gtfsrt', count(*), round(avg(gap) / 1000.0, 1)
    FROM (SELECT snapshot_ms, snapshot_ms - lag(snapshot_ms) OVER (ORDER BY snapshot_ms) AS gap FROM r) WHERE gap IS NOT NULL
    """)
    save(cadence, "cadence")
    m["cadence"] = cadence.to_dict("records")

    # --- GTFS-RT cross-check --------------------------------------------
    rt = q("""
    SELECT count(*) AS stop_updates, count(DISTINCT snapshot_ms) AS snapshots,
      count(DISTINCT trip_id) AS trips, count(DISTINCT stop_id) AS stops,
      round(avg(arrival_delay), 1) AS mean_delay_s,
      round(quantile_cont(arrival_delay, 0.9), 1) AS p90_delay_s,
      round(100.0 * sum(arrival_delay > 600) / count(*), 2) AS pct10,
      count(DISTINCT route_id) AS distinct_route_ids
    FROM gtfsrt
    """)
    save(rt, "gtfsrt")
    m["gtfsrt"] = rt.iloc[0].to_dict()

    # --- terminal vs rider-facing summary --------------------------------
    naive = q(f"""
    SELECT count(*) AS events, round(avg(final_delay), 1) AS mean_s,
      round(quantile_cont(final_delay, 0.9), 1) AS p90_s,
      round(100.0 * sum(final_delay > 600) / count(*), 2) AS pct10
    FROM events WHERE {RECENT}
    """)
    save(naive, "summary_with_terminals")
    m["with_terminals"] = naive.iloc[0].to_dict()

    (OUT / "metrics.json").write_text(json.dumps(m, indent=2, default=str))
    print(json.dumps(m, indent=2, default=str))


if __name__ == "__main__":
    main()
