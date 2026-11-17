#!/usr/bin/env python3
"""Re-run the headline checks on the current 11-17 November window.

The historical findings use the gzipped 2026 archive at ~91 s cadence. The
current uncompressed archive uses a 5-minute cadence, so this script keeps the
two regimes separate rather than pooling them.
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


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute("PRAGMA threads=8")
    con.execute("PRAGMA memory_limit='8GB'")
    con.execute(f"CREATE VIEW events AS SELECT * FROM read_parquet('{WORK / 'events.parquet'}')")
    con.execute(f"CREATE VIEW departures AS SELECT * FROM read_parquet('{WORK / 'departures.parquet'}')")

    def q(sql: str) -> pd.DataFrame:
        return con.execute(sql).fetchdf()

    def rider(group: str) -> str:
        return (
            f"\"group\"='{group}' AND n_obs>0 AND NOT is_last "
            "AND final_delay BETWEEN -1800 AND 7200"
        )

    summary = q(f"""
    SELECT "group", count(*) AS n,
      round(avg(final_delay), 1) AS mean_s,
      round(quantile_cont(final_delay, 0.5), 1) AS median_s,
      round(quantile_cont(final_delay, 0.9), 1) AS p90_s,
      round(100.0 * sum(final_delay > 600) / count(*), 2) AS pct_gt10,
      round(avg(last_lead_min), 1) AS avg_last_lead_min
    FROM events WHERE "group" IN ('recent', 'current') AND n_obs > 0 AND NOT is_last
      AND final_delay BETWEEN -1800 AND 7200
    GROUP BY 1 ORDER BY 1
    """)
    summary.to_csv(OUT / "current_summary.csv", index=False)

    modes = q(f"""
    SELECT "group",
      CASE route_type WHEN 900 THEN 'Tram' WHEN 700 THEN 'Bus' ELSE 'Other' END AS kind,
      count(*) AS n, round(avg(final_delay), 1) AS mean_s,
      round(quantile_cont(final_delay, 0.9), 1) AS p90_s,
      round(100.0 * sum(final_delay > 600) / count(*), 2) AS pct_gt10
    FROM events WHERE "group" IN ('recent', 'current') AND n_obs > 0 AND NOT is_last
      AND final_delay BETWEEN -1800 AND 7200
    GROUP BY 1, 2 ORDER BY 1, 2
    """)
    modes.to_csv(OUT / "current_modes.csv", index=False)

    route_rows = []
    for group in ("recent", "current"):
        df = q(f"""
        SELECT route, count(*) AS n, round(avg(final_delay), 1) AS mean_s,
          round(quantile_cont(final_delay, 0.5), 1) AS median_s,
          round(quantile_cont(final_delay, 0.9), 1) AS p90_s,
          round(100.0 * sum(final_delay > 600) / count(*), 2) AS pct_gt10
        FROM events WHERE {rider(group)} GROUP BY 1
        HAVING count(*) > 500 ORDER BY mean_s
        """)
        df["rank"] = range(1, len(df) + 1)
        df["n_routes"] = len(df)
        df["group"] = group
        route_rows.append(df)
    route_table = pd.concat(route_rows, ignore_index=True)
    route_table.to_csv(OUT / "current_routes.csv", index=False)
    route_stats = q(f"""
    SELECT "group", route, count(*) AS n, round(avg(final_delay), 1) AS mean_s,
      round(quantile_cont(final_delay, 0.5), 1) AS median_s,
      round(quantile_cont(final_delay, 0.9), 1) AS p90_s,
      round(100.0 * sum(final_delay > 600) / count(*), 2) AS pct_gt10
    FROM events WHERE "group" IN ('recent', 'current') AND n_obs > 0 AND NOT is_last
      AND final_delay BETWEEN -1800 AND 7200 AND route IN ('262', '131', 'N16')
    GROUP BY 1, 2 ORDER BY 1, 2
    """)

    thu = q(f"""
    SELECT "group", count(*) AS n, round(avg(final_delay), 1) AS mean_s,
      round(quantile_cont(final_delay, 0.9), 1) AS p90_s
    FROM events WHERE "group" IN ('recent', 'current') AND n_obs > 0 AND NOT is_last
      AND final_delay BETWEEN -1800 AND 7200 AND local_dow = 4 AND local_hour = 16
    GROUP BY 1 ORDER BY 1
    """)
    thu.to_csv(OUT / "current_thursday16.csv", index=False)

    # Same check on Friday 16:00, the closest complete weekday afternoon in
    # the current window (Thursday 12 November is missing 11:00-21:00).
    fri = q(f"""
    SELECT "group", count(*) AS n, round(avg(final_delay), 1) AS mean_s,
      round(quantile_cont(final_delay, 0.9), 1) AS p90_s
    FROM events WHERE "group" IN ('recent', 'current') AND n_obs > 0 AND NOT is_last
      AND final_delay BETWEEN -1800 AND 7200 AND local_dow = 5 AND local_hour = 16
    GROUP BY 1 ORDER BY 1
    """)
    fri.to_csv(OUT / "current_friday16.csv", index=False)

    phantom_rows = []
    for group, min_obs in (("recent", 4), ("current", 3)):
        con.execute(f"""
        CREATE OR REPLACE TEMP VIEW eta AS
        SELECT trip, stop_id,
          count(*) FILTER (WHERE estimated_ms - snapshot_ms BETWEEN 0 AND 180000) AS n_eta,
          min(snapshot_ms) FILTER (WHERE estimated_ms - snapshot_ms BETWEEN 0 AND 180000) AS first_eta,
          max(snapshot_ms) FILTER (WHERE estimated_ms - snapshot_ms BETWEEN 0 AND 180000) AS last_eta
        FROM departures
        WHERE "group" = '{group}' AND status = 'REALTIME'
          AND delay_s BETWEEN -1800 AND 7200
        GROUP BY 1, 2
        """)
        overall = q(f"""
        SELECT count(*) AS n_events,
          sum(CASE WHEN n_eta >= {min_obs} AND last_eta - first_eta >= 600000 THEN 1 ELSE 0 END) AS phantom_n
        FROM events e LEFT JOIN eta ON e.trip = eta.trip AND e.stop_id = eta.stop_id
        WHERE e."group" = '{group}'
        """).iloc[0]
        r114 = q(f"""
        SELECT count(*) AS n, sum(CASE WHEN n_eta >= {min_obs} AND last_eta - first_eta >= 600000 THEN 1 ELSE 0 END) AS phantom_n
        FROM events e LEFT JOIN eta ON e.trip = eta.trip AND e.stop_id = eta.stop_id
        WHERE e."group" = '{group}' AND e.route = '114'
        """).iloc[0]
        n, ph = int(overall.n_events or 0), int(overall.phantom_n or 0)
        n114, ph114 = int(r114.n or 0), int(r114.phantom_n or 0)
        phantom_rows.append({
            "group": group, "min_observations": min_obs,
            "n_events": n, "phantom_n": ph,
            "phantom_pct": round(100 * ph / n, 2) if n else None,
            "route114_n": n114, "route114_phantom": ph114,
            "route114_pct": round(100 * ph114 / n114, 2) if n114 else None,
        })
    phantom = pd.DataFrame(phantom_rows)
    phantom.to_csv(OUT / "current_phantom.csv", index=False)

    bunch_rows = []
    for group in ("recent", "current"):
        pairs = q(f"""
        WITH x AS (
          SELECT route, stop_id, stop_name, headsign, local_date, theoretical_ms,
            theoretical_ms + final_delay * 1000 AS actual_ms,
            lag(theoretical_ms) OVER (PARTITION BY route, stop_id, headsign, local_date ORDER BY theoretical_ms) AS prev_th,
            lag(theoretical_ms + final_delay * 1000) OVER (PARTITION BY route, stop_id, headsign, local_date ORDER BY theoretical_ms) AS prev_act
          FROM events WHERE {rider(group)}
        )
        SELECT *, theoretical_ms - prev_th AS sched_gap,
          actual_ms - prev_act AS act_gap
        FROM x WHERE prev_th IS NOT NULL
        """)
        eligible = pairs[pairs.sched_gap.between(300000, 1800000) & pairs.stop_name.notna()]
        overall = len(eligible)
        bunched = int((eligible.act_gap <= 120000).sum())
        top = {}
        for route in ("M32", "T8"):
            sub = eligible[eligible.route == route]
            top[route] = round(100 * (sub.act_gap <= 120000).mean(), 2) if len(sub) else None
        bunch_rows.append({
            "group": group, "n_pairs": overall, "bunched": bunched,
            "pct": round(100 * bunched / overall, 2) if overall else None,
            "m32_pct": top["M32"], "t8_pct": top["T8"],
        })
    bunch = pd.DataFrame(bunch_rows)
    bunch.to_csv(OUT / "current_bunching.csv", index=False)

    # Assemble the compact comparison table used in docs/INSIGHTS.md.
    def get(group: str, frame: pd.DataFrame, col: str):
        row = frame[frame["group"] == group]
        return None if row.empty else row.iloc[0][col]

    def route(group: str, name: str, col: str):
        row = route_stats[(route_stats["group"] == group) & (route_stats.route == name)]
        return None if row.empty else row.iloc[0][col]

    hist = summary[summary["group"] == "recent"].iloc[0]
    curr = summary[summary["group"] == "current"].iloc[0]
    hist_tram = modes[(modes["group"] == "recent") & (modes.kind == "Tram")].iloc[0]
    curr_tram = modes[(modes["group"] == "current") & (modes.kind == "Tram")].iloc[0]
    hist_bus = modes[(modes["group"] == "recent") & (modes.kind == "Bus")].iloc[0]
    curr_bus = modes[(modes["group"] == "current") & (modes.kind == "Bus")].iloc[0]
    hist_ph = phantom[phantom["group"] == "recent"].iloc[0]
    curr_ph = phantom[phantom["group"] == "current"].iloc[0]
    hist_b = bunch[bunch["group"] == "recent"].iloc[0]
    curr_b = bunch[bunch["group"] == "current"].iloc[0]

    def fmt(value, digits=0, pct=False):
        if value is None or (isinstance(value, float) and pd.isna(value)):
            return "n/a"
        return f"{value:.{digits}f}{' %' if pct else ''}"

    comparison = [
        ("Rider-facing departures", f"{int(hist.n):,}", f"{int(curr.n):,}", "count",
         "Current window is 6.2 days, not 14"),
        ("Mean / p90 delay", f"{hist.mean_s:.0f} / {hist.p90_s:.0f} s", f"{curr.mean_s:.0f} / {curr.p90_s:.0f} s", "seconds",
         "Current looks lower; not like-for-like"),
        ("Median delay", f"{hist.median_s:.0f} s", f"{curr.median_s:.0f} s", "seconds",
         "Lower, but the gap/holiday skew the current window"),
        ("Over 10 minutes", f"{hist.pct_gt10:.1f} %", f"{curr.pct_gt10:.1f} %", "share",
         "Lower in current"),
        ("Tram mean / over 10 min", f"{hist_tram.mean_s:.1f} s / {hist_tram.pct_gt10:.1f} %",
         f"{curr_tram.mean_s:.1f} s / {curr_tram.pct_gt10:.1f} %", "seconds / share",
         "Holds: trams remain near schedule"),
        ("Bus mean / over 10 min", f"{hist_bus.mean_s:.0f} s / {hist_bus.pct_gt10:.1f} %",
         f"{curr_bus.mean_s:.0f} s / {curr_bus.pct_gt10:.1f} %", "seconds / share",
         "Holds: the tram/bus gap survives"),
        ("Route 262 mean / over 10 min", f"{route('recent','262','mean_s'):.0f} s / {route('recent','262','pct_gt10'):.1f} %",
         f"{route('current','262','mean_s'):.0f} s / {route('current','262','pct_gt10'):.1f} %", "seconds / share",
         "Still bad, no longer last: 4th of 167 by mean"),
        ("Route 131 mean / N16 mean", f"{route('recent','131','mean_s'):.1f} s / {route('recent','N16','mean_s'):.0f} s",
         f"{route('current','131','mean_s'):.1f} s / {route('current','N16','mean_s'):.0f} s", "seconds",
         "Holds: both remain good; N16 has 482 events"),
        ("Thursday 16:00 mean", f"{float(get('recent', thu, 'mean_s')):.0f} s" if get('recent', thu, 'mean_s') is not None else "n/a",
         f"{float(get('current', thu, 'mean_s')):.0f} s" if get('current', thu, 'mean_s') is not None else "n/a",
         "seconds", "Current untestable: 10.4 h gap on Thu 12 Nov"),
        ("Phantom ETAs, network", f"{hist_ph.phantom_pct:.2f} %", f"{curr_ph.phantom_pct:.2f} %", "share",
         "Lower in current"),
        ("Phantom ETAs, route 114", f"{hist_ph.route114_pct:.1f} %", f"{curr_ph.route114_pct:.2f} %", "share",
         "Does not reproduce at the same rate"),
        ("Bunching, network / M32 / T8", f"{hist_b.pct:.2f} % / {hist_b.m32_pct:.1f} % / {hist_b.t8_pct:.1f} %",
         f"{curr_b.pct:.2f} % / {curr_b.m32_pct:.1f} % / {curr_b.t8_pct:.1f} %", "share",
         "Direction holds; lower in current"),
    ]
    comp = pd.DataFrame(comparison, columns=["metric", "historical", "current", "unit", "note"])
    comp.to_csv(OUT / "current_comparison.csv", index=False)
    comp.to_json(OUT / "current_comparison.json", orient="records", indent=2, force_ascii=False)

    print(comp.to_string(index=False))
    print("\nThursday 16:00 rows:")
    print(thu.to_string(index=False))
    print("\nFriday 16:00 rows (proxy):")
    print(fri.to_string(index=False))
    print("\nPhantom:")
    print(phantom.to_string(index=False))
    print("\nBunching:")
    print(bunch.to_string(index=False))
    print("\nRoute ranks:")
    print(route_table[route_table.route.isin(["262", "131", "N16"])].to_string(index=False))

    (OUT / "current_metrics.json").write_text(json.dumps({
        "summary": summary.to_dict("records"),
        "modes": modes.to_dict("records"),
        "routes": route_table[route_table.route.isin(["262", "131", "N16"])].to_dict("records"),
        "thursday16": thu.to_dict("records"),
        "friday16": fri.to_dict("records"),
        "phantom": phantom.to_dict("records"),
        "bunching": bunch.to_dict("records"),
    }, indent=2, default=str))


if __name__ == "__main__":
    main()
