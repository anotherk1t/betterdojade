#!/usr/bin/env python3
"""Seasonal metrics for the ZTM Gdańsk archive, March-October 2026.

Reads the Parquet tables built by 02_build_tables.py and 03_events.py from the
full-day seasonal sample described in docs/SEASONAL.md. Outputs CSV inputs for
08_seasonal_charts.py and a metrics.json summary under $PT_DATA/out/.

Definitions follow docs/INSIGHTS.md: a departure event is
(trip, stop, theoretical time); final delay is the last REALTIME observation
strictly before scheduled time; terminal arrivals are excluded from
rider-facing metrics; delay is bounded to -1800..+7200 s; local time is
Europe/Warsaw; mode comes from the current GTFS catalogue.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import duckdb
import pandas as pd

from seasonal_config import HOLIDAYS, sample_dates

DATA = Path(os.environ.get("PT_DATA", "/private/var/folders/2y/1bsn02s15h10sbtw8y9cfpk00000gn/T/opencode/pt-seasonal-data"))
WORK = DATA / "work"
OUT = DATA / "out"
WEATHER = DATA / "weather" / "weather_daily.json"
CURRENT = Path(os.environ.get(
    "PT_CURRENT_DATA",
    "/private/var/folders/2y/1bsn02s15h10sbtw8y9cfpk00000gn/T/opencode/pt-data",
))

WEEKDAY = "local_dow BETWEEN 1 AND 5"


def standardize(df: pd.DataFrame, group: str, strata: list[str]) -> pd.DataFrame:
    """Direct standardization over strata, renormalising over cells present."""
    total = df.groupby(strata, observed=True).n.sum()
    weights = total / total.sum()
    out = []
    for key, part in df.groupby(group, observed=True):
        w = weights.reindex(part.set_index(strata).index).fillna(0.0).to_numpy()
        if w.sum() == 0:
            continue
        out.append({group: key, "std_mean_s": float((part.mean_s.to_numpy() * w).sum() / w.sum()),
                    "n": int(part.n.sum())})
    return pd.DataFrame(out)


def weighted_effect(cells: pd.DataFrame, value: str, flag: str, weight: str = "n") -> dict:
    """Mean difference between two flag values within matched cells."""
    p = cells.pivot_table(index=[c for c in cells.columns if c not in (flag, value, weight)],
                          columns=flag, values=[value, weight])
    v = p[value]
    w = p[weight]
    if True not in v.columns or False not in v.columns:
        return {"diff_s": None, "cells": 0}
    ok = v[True].notna() & v[False].notna()
    if not ok.any():
        return {"diff_s": None, "cells": 0}
    diff = (v.loc[ok, True] - v.loc[ok, False])
    # Harmonic mean of the two cell sizes keeps a huge cell from dominating.
    ww = 2 / (1 / w.loc[ok, True] + 1 / w.loc[ok, False])
    return {"diff_s": float((diff * ww).sum() / ww.sum()), "cells": int(ok.sum())}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute("PRAGMA threads=6")
    con.execute("PRAGMA memory_limit='16GB'")
    con.execute(f"CREATE VIEW raw_events AS SELECT * FROM read_parquet('{WORK / 'events.parquet'}')")
    con.execute(f"CREATE VIEW raw_dep AS SELECT * FROM read_parquet('{WORK / 'departures.parquet'}')")
    con.execute(f"CREATE VIEW alerts_all AS SELECT * FROM read_parquet('{WORK / 'alerts.parquet'}')")

    holidays_sql = ",".join(f"DATE '{d}'" for d in HOLIDAYS)
    dates_sql = ",".join(f"DATE '{d}'" for d in sorted(sample_dates()))
    con.execute(f"""
    CREATE VIEW ev AS
    SELECT *,
      CASE
        WHEN local_date BETWEEN DATE '2026-03-01' AND DATE '2026-05-31' THEN 'Spring'
        WHEN local_date BETWEEN DATE '2026-06-01' AND DATE '2026-08-31' THEN 'Summer'
        WHEN local_date BETWEEN DATE '2026-09-01' AND DATE '2026-10-31' THEN 'Autumn'
        ELSE 'Tail' END AS season,
      CASE WHEN route_type = 900 THEN 'Tram'
           WHEN route_type = 700 THEN 'Bus'
           ELSE 'Unmatched' END AS mode,
      local_date IN ({holidays_sql}) AS is_holiday,
      local_date BETWEEN DATE '2026-10-26' AND DATE '2026-10-30' AS is_late_oct,
      CASE
        WHEN local_date IN ({holidays_sql}) THEN 'Holiday'
        WHEN local_date BETWEEN DATE '2026-06-27' AND DATE '2026-08-31' THEN 'Summer break'
        WHEN local_date <= DATE '2026-06-26' OR local_date >= DATE '2026-09-01' THEN 'School term'
        ELSE 'Other' END AS term_class
    FROM raw_events
    WHERE "group" = 'seasonal' AND n_obs > 0 AND final_delay BETWEEN -1800 AND 7200
      AND local_date IN ({dates_sql})
    """)
    con.execute("CREATE VIEW rider AS SELECT * FROM ev WHERE NOT is_last")
    con.execute("""
    CREATE VIEW core AS
    SELECT * FROM rider
    WHERE NOT is_late_oct AND local_date < DATE '2026-11-01'
    """)
    con.execute("CREATE VIEW normal AS SELECT * FROM core WHERE NOT is_holiday")

    m: dict[str, object] = {}

    def q(sql: str) -> pd.DataFrame:
        return con.execute(sql).fetchdf()

    def save(df: pd.DataFrame, name: str) -> None:
        df.to_csv(OUT / f"{name}.csv", index=False)

    # --- sample shape ----------------------------------------------------
    shape = q("""
    SELECT count(*) AS events, count(*) FILTER (WHERE NOT is_last) AS rider_events,
      count(DISTINCT local_date) AS days, count(DISTINCT route) AS routes,
      round(avg(last_lead_min) FILTER (WHERE NOT is_last), 2) AS mean_last_lead_min,
      round(100.0 * sum(CASE WHEN mode <> 'Unmatched' AND NOT is_last THEN 1 ELSE 0 END)
        / nullif(count(*) FILTER (WHERE NOT is_last), 0), 1) AS matched_pct
    FROM ev
    WHERE NOT is_late_oct AND local_date < DATE '2026-11-01'
    """)
    save(shape, "sample_shape")
    m["shape"] = shape.iloc[0].to_dict()

    sample_days = q("""
    SELECT CASE
        WHEN is_late_oct THEN 'Incident window (26-30 Oct)'
        WHEN local_date = DATE '2026-11-01' THEN 'Partial tail (1 Nov)'
        WHEN is_holiday THEN 'Public holiday'
        ELSE 'Normal week day' END AS class,
      count(DISTINCT local_date) AS days, count(*) AS rider_events
    FROM rider GROUP BY 1 ORDER BY 1
    """)
    save(sample_days, "sample_days")
    m["sample_days"] = sample_days.to_dict("records")

    obs = q("""
    SELECT count(*) AS observations, count(DISTINCT snapshot_ms) AS snapshots
    FROM raw_dep WHERE "group" = 'seasonal'
    """)
    save(obs, "sample_observations")
    m["observations"] = obs.iloc[0].to_dict()

    daily_counts = q("""
    SELECT local_date, count(*) AS n FROM rider GROUP BY 1 ORDER BY 1
    """)
    save(daily_counts, "daily_counts")
    m["daily_counts"] = daily_counts.to_dict("records")

    # --- monthly summary -------------------------------------------------
    monthly = q("""
    SELECT month, mode, count(*) AS n,
      round(avg(final_delay), 1) AS mean_s,
      round(quantile_cont(final_delay, 0.5), 1) AS median_s,
      round(quantile_cont(final_delay, 0.9), 1) AS p90_s,
      round(quantile_cont(final_delay, 0.99), 1) AS p99_s,
      round(100.0 * sum(final_delay > 300) / count(*), 2) AS pct_gt5,
      round(100.0 * sum(final_delay > 600) / count(*), 2) AS pct_gt10,
      round(100.0 * sum(final_delay < -120) / count(*), 2) AS pct_early2
    FROM normal GROUP BY 1, 2 ORDER BY 1, 2
    """)
    save(monthly, "monthly")
    m["monthly"] = monthly.to_dict("records")

    month_overall = q("""
    SELECT month, count(*) AS n, round(avg(final_delay), 1) AS mean_s,
      round(quantile_cont(final_delay, 0.5), 1) AS median_s,
      round(quantile_cont(final_delay, 0.9), 1) AS p90_s,
      round(quantile_cont(final_delay, 0.99), 1) AS p99_s,
      round(100.0 * sum(final_delay > 300) / count(*), 2) AS pct_gt5,
      round(100.0 * sum(final_delay > 600) / count(*), 2) AS pct_gt10
    FROM normal GROUP BY 1 ORDER BY 1
    """)
    save(month_overall, "month_overall")
    m["month_overall"] = month_overall.to_dict("records")

    # --- month x hour ----------------------------------------------------
    month_hour = q("""
    SELECT month, local_hour, count(*) AS n,
      round(avg(final_delay) / 60.0, 2) AS mean_min,
      round(quantile_cont(final_delay, 0.9) / 60.0, 2) AS p90_min
    FROM normal GROUP BY 1, 2 ORDER BY 1, 2
    """)
    save(month_hour, "month_hour")

    # --- Thursday 16:00 across months ------------------------------------
    thu16 = q("""
    SELECT month, local_hour, count(*) AS n,
      round(avg(final_delay), 1) AS mean_s,
      round(quantile_cont(final_delay, 0.5), 1) AS median_s,
      round(quantile_cont(final_delay, 0.9), 1) AS p90_s
    FROM normal
    WHERE local_dow = 4 AND local_hour BETWEEN 15 AND 17
    GROUP BY 1, 2 ORDER BY 1, 2
    """)
    save(thu16, "thursday_16")
    m["thursday_16"] = thu16.to_dict("records")

    peak_hour = q("""
    WITH h AS (
      SELECT month, local_hour, avg(final_delay) / 60.0 AS mean_min, count(*) AS n
      FROM normal WHERE local_hour BETWEEN 5 AND 22
      GROUP BY 1, 2 HAVING count(*) > 500
    )
    SELECT month, local_hour AS peak_hour, round(mean_min, 2) AS peak_min, n
    FROM h QUALIFY row_number() OVER (PARTITION BY month ORDER BY mean_min DESC) = 1
    ORDER BY month
    """)
    save(peak_hour, "peak_hour")

    evening_month = q("""
    SELECT month, count(*) AS n, round(avg(final_delay) / 60.0, 2) AS mean_min,
      round(quantile_cont(final_delay, 0.9) / 60.0, 2) AS p90_min,
      round(100.0 * sum(final_delay > 600) / count(*), 2) AS pct_gt10
    FROM normal WHERE local_hour BETWEEN 17 AND 19
    GROUP BY 1 ORDER BY 1
    """)
    save(evening_month, "evening_month")
    m["evening_month"] = evening_month.to_dict("records")

    # --- day of week by season -------------------------------------------
    dow = q(f"""
    SELECT season, local_dow, count(*) AS n,
      round(avg(final_delay) / 60.0, 2) AS mean_min,
      round(quantile_cont(final_delay, 0.9) / 60.0, 2) AS p90_min,
      round(100.0 * sum(final_delay > 600) / count(*), 2) AS pct_gt10
    FROM normal WHERE season <> 'Tail'
    GROUP BY 1, 2 ORDER BY 1, 2
    """)
    save(dow, "dow_season")

    weekend = q(f"""
    SELECT season,
      CASE WHEN {WEEKDAY} THEN 'Weekday' ELSE 'Weekend' END AS day_type,
      count(*) AS n, round(avg(final_delay) / 60.0, 2) AS mean_min,
      round(quantile_cont(final_delay, 0.9) / 60.0, 2) AS p90_min,
      round(100.0 * sum(final_delay > 600) / count(*), 2) AS pct_gt10
    FROM normal WHERE season <> 'Tail'
    GROUP BY 1, 2 ORDER BY 1, 2
    """)
    save(weekend, "season_daytype")

    # --- school term vs summer break -------------------------------------
    term = q(f"""
    SELECT term_class, count(*) AS n,
      round(avg(final_delay), 1) AS mean_s,
      round(quantile_cont(final_delay, 0.5), 1) AS median_s,
      round(quantile_cont(final_delay, 0.9), 1) AS p90_s,
      round(100.0 * sum(final_delay > 600) / count(*), 2) AS pct_gt10
    FROM normal WHERE term_class IN ('School term', 'Summer break') AND {WEEKDAY}
    GROUP BY 1
    """)
    save(term, "term_summary")

    term_cells = q(f"""
    SELECT term_class, local_dow, local_hour, count(*) AS n,
      avg(final_delay) AS mean_s
    FROM normal WHERE term_class IN ('School term', 'Summer break') AND {WEEKDAY}
    GROUP BY 1, 2, 3
    """)
    term_std = standardize(term_cells, "term_class", ["local_dow", "local_hour"])
    save(term_std, "term_standardized")
    m["term"] = {"raw": term.to_dict("records"), "standardized": term_std.to_dict("records")}

    jul_aug = q("""
    SELECT CASE WHEN month IN ('2026-07', '2026-08') THEN 'Jul-Aug'
                WHEN month IN ('2026-09', '2026-10') THEN 'Sep-Oct' END AS window,
      count(*) AS n, round(avg(final_delay), 1) AS mean_s,
      round(quantile_cont(final_delay, 0.9), 1) AS p90_s,
      round(100.0 * sum(final_delay > 600) / count(*), 2) AS pct_gt10
    FROM normal WHERE month BETWEEN '2026-07' AND '2026-10' AND local_dow BETWEEN 1 AND 5
    GROUP BY 1 ORDER BY 1
    """)
    save(jul_aug, "jul_aug_vs_sep_oct")
    jac = q("""
    SELECT CASE WHEN month IN ('2026-07', '2026-08') THEN 'Jul-Aug' ELSE 'Sep-Oct' END AS window,
      local_dow, local_hour, count(*) AS n, avg(final_delay) AS mean_s
    FROM normal WHERE month BETWEEN '2026-07' AND '2026-10' AND local_dow BETWEEN 1 AND 5
    GROUP BY 1, 2, 3
    """)
    ja_std = standardize(jac, "window", ["local_dow", "local_hour"])
    save(ja_std, "jul_aug_standardized")
    m["jul_aug"] = {"raw": jul_aug.to_dict("records"), "standardized": ja_std.to_dict("records")}

    # --- holidays --------------------------------------------------------
    hol = q(f"""
    SELECT local_date, count(*) AS n,
      round(avg(final_delay), 1) AS mean_s,
      round(quantile_cont(final_delay, 0.5), 1) AS median_s,
      round(quantile_cont(final_delay, 0.9), 1) AS p90_s,
      round(100.0 * sum(final_delay > 600) / count(*), 2) AS pct_gt10
    FROM rider WHERE is_holiday AND local_date < DATE '2026-11-01'
    GROUP BY 1 ORDER BY 1
    """)
    save(hol, "holidays")

    hol_base = q(f"""
    WITH h AS (
      SELECT local_date, any_value(local_dow) AS local_dow, any_value(month) AS month,
        avg(final_delay) AS mean_s, count(*) AS n
      FROM rider WHERE is_holiday AND local_date < DATE '2026-11-01' GROUP BY 1
    ), b AS (
      SELECT month, local_dow, avg(final_delay) AS base_s, count(*) AS base_n
      FROM core WHERE NOT is_holiday
      GROUP BY 1, 2
    )
    SELECT h.local_date, h.local_dow, h.month, h.n, round(h.mean_s, 1) AS mean_s,
      round(b.base_s, 1) AS baseline_s, round(h.mean_s - b.base_s, 1) AS diff_s,
      b.base_n
    FROM h LEFT JOIN b USING (month, local_dow) ORDER BY 1
    """)
    save(hol_base, "holiday_baseline")
    m["holidays"] = hol_base.to_dict("records")

    hol_cells = q(f"""
    SELECT is_holiday, month, local_dow, local_hour, count(*) AS n, avg(final_delay) AS mean_s
    FROM core GROUP BY 1, 2, 3, 4
    """)
    hol_std = standardize(hol_cells, "is_holiday", ["month", "local_dow", "local_hour"])
    save(hol_std, "holiday_standardized")
    m["holiday_standardized"] = hol_std.to_dict("records")

    # --- mode gap by month ----------------------------------------------
    mode_month = q("""
    SELECT month, mode, count(*) AS n, round(avg(final_delay), 1) AS mean_s,
      round(quantile_cont(final_delay, 0.9), 1) AS p90_s,
      round(100.0 * sum(final_delay > 600) / count(*), 2) AS pct_gt10
    FROM normal WHERE mode IN ('Bus', 'Tram')
    GROUP BY 1, 2 ORDER BY 1, 2
    """)
    save(mode_month, "mode_month")

    mode_gap = q("""
    WITH x AS (
      SELECT month,
        avg(final_delay) FILTER (WHERE mode = 'Bus') AS bus_s,
        avg(final_delay) FILTER (WHERE mode = 'Tram') AS tram_s,
        100.0 * sum(CASE WHEN mode = 'Bus' AND final_delay > 600 THEN 1 ELSE 0 END)
          / nullif(count(*) FILTER (WHERE mode = 'Bus'), 0) AS bus_pct10,
        100.0 * sum(CASE WHEN mode = 'Tram' AND final_delay > 600 THEN 1 ELSE 0 END)
          / nullif(count(*) FILTER (WHERE mode = 'Tram'), 0) AS tram_pct10
      FROM normal WHERE mode IN ('Bus', 'Tram') GROUP BY 1
    )
    SELECT month, round(bus_s, 1) AS bus_mean_s, round(tram_s, 1) AS tram_mean_s,
      round(bus_s - tram_s, 1) AS gap_s,
      round(bus_pct10, 2) AS bus_pct10, round(tram_pct10, 2) AS tram_pct10
    FROM x ORDER BY 1
    """)
    save(mode_gap, "mode_gap")
    m["mode_gap"] = mode_gap.to_dict("records")

    # --- routes ----------------------------------------------------------
    routes_month = q("""
    SELECT route, month, count(*) AS n, round(avg(final_delay), 1) AS mean_s,
      round(quantile_cont(final_delay, 0.9), 1) AS p90_s,
      round(100.0 * sum(final_delay > 600) / count(*), 2) AS pct_gt10
    FROM normal WHERE route IS NOT NULL
    GROUP BY 1, 2 HAVING count(*) > 100 ORDER BY 1, 2
    """)
    save(routes_month, "routes_month")

    route_change = q("""
    WITH s AS (
      SELECT route, any_value(mode) AS mode,
        count(*) FILTER (WHERE month IN ('2026-07', '2026-08')) AS n_summer,
        avg(final_delay) FILTER (WHERE month IN ('2026-07', '2026-08')) AS summer_s,
        count(*) FILTER (WHERE month IN ('2026-09', '2026-10')) AS n_autumn,
        avg(final_delay) FILTER (WHERE month IN ('2026-09', '2026-10')) AS autumn_s,
        quantile_cont(final_delay, 0.9) FILTER (WHERE month IN ('2026-09', '2026-10')) AS autumn_p90
      FROM normal WHERE route IS NOT NULL AND month BETWEEN '2026-07' AND '2026-10'
      GROUP BY 1
    )
    SELECT route, mode, n_summer, n_autumn,
      round(summer_s, 1) AS summer_s, round(autumn_s, 1) AS autumn_s,
      round(autumn_s - summer_s, 1) AS change_s,
      round(autumn_p90, 1) AS autumn_p90
    FROM s WHERE n_summer >= 500 AND n_autumn >= 500
    ORDER BY change_s DESC
    """)
    save(route_change, "route_change")
    m["route_change_up"] = route_change.head(8).to_dict("records")
    m["route_change_down"] = route_change.tail(8).to_dict("records")

    focus = q("""
    SELECT route, month, count(*) AS n, round(avg(final_delay), 1) AS mean_s,
      round(quantile_cont(final_delay, 0.9), 1) AS p90_s,
      round(100.0 * sum(final_delay > 600) / count(*), 2) AS pct_gt10
    FROM normal WHERE route IN ('262', '131', 'N16', '114')
    GROUP BY 1, 2 ORDER BY 1, 2
    """)
    save(focus, "focus_routes")
    m["focus_routes"] = focus.to_dict("records")

    # --- late-October incident window vs the core weeks -------------------
    late = q("""
    SELECT CASE
        WHEN is_late_oct THEN 'Late Oct (26-30)'
        WHEN local_date BETWEEN DATE '2026-10-05' AND DATE '2026-10-11' THEN 'Oct core week'
        WHEN local_date BETWEEN DATE '2026-09-21' AND DATE '2026-09-27' THEN 'Sep core week'
        ELSE 'Other core' END AS window,
      count(*) AS n, round(avg(final_delay), 1) AS mean_s,
      round(quantile_cont(final_delay, 0.9), 1) AS p90_s,
      round(100.0 * sum(final_delay > 600) / count(*), 2) AS pct_gt10
    FROM rider
    WHERE is_late_oct OR local_date BETWEEN DATE '2026-09-21' AND DATE '2026-10-11'
    GROUP BY 1 ORDER BY 1
    """)
    save(late, "late_october")
    m["late_october"] = late.to_dict("records")

    late_262 = q("""
    SELECT CASE
        WHEN is_late_oct THEN 'Late Oct (26-30)'
        WHEN local_date BETWEEN DATE '2026-10-05' AND DATE '2026-10-11' THEN 'Oct core week'
        WHEN local_date BETWEEN DATE '2026-09-21' AND DATE '2026-09-27' THEN 'Sep core week'
        ELSE 'Other core' END AS window,
      count(*) AS n, round(avg(final_delay), 1) AS mean_s,
      round(quantile_cont(final_delay, 0.9), 1) AS p90_s,
      round(100.0 * sum(final_delay > 600) / count(*), 2) AS pct_gt10
    FROM rider WHERE route = '262'
      AND (is_late_oct OR local_date BETWEEN DATE '2026-09-21' AND DATE '2026-10-11')
    GROUP BY 1 ORDER BY 1
    """)
    save(late_262, "late_october_262")
    m["late_october_262"] = late_262.to_dict("records")

    late_mode = q("""
    SELECT CASE WHEN is_late_oct THEN 'Late Oct (26-30)' ELSE 'Oct core week' END AS window,
      mode, count(*) AS n, round(avg(final_delay), 1) AS mean_s,
      round(100.0 * sum(final_delay > 600) / count(*), 2) AS pct_gt10
    FROM rider WHERE mode IN ('Bus', 'Tram')
      AND (is_late_oct OR local_date BETWEEN DATE '2026-10-05' AND DATE '2026-10-11')
    GROUP BY 1, 2 ORDER BY 1, 2
    """)
    save(late_mode, "late_october_mode")
    m["late_october_mode"] = late_mode.to_dict("records")

    # --- route 262: incident days vs structural --------------------------
    r262_days = q("""
    WITH a AS (
      SELECT DISTINCT cast(timezone('Europe/Warsaw', to_timestamp(publish_from / 1000)) AS DATE) AS d
      FROM alerts_all
      WHERE lines LIKE '%"262"%' OR title LIKE '%262%' OR content LIKE '% 262 %'
    )
    SELECT local_date, count(*) AS n, round(avg(final_delay), 1) AS mean_s,
      round(quantile_cont(final_delay, 0.9), 1) AS p90_s,
      max(CASE WHEN a.d IS NOT NULL THEN 1 ELSE 0 END) AS has_262_alert
    FROM rider e LEFT JOIN a ON e.local_date = a.d
    WHERE route = '262'
    GROUP BY 1 ORDER BY 1
    """)
    save(r262_days, "r262_days")

    r262_cmp = q("""
    WITH a AS (
      SELECT DISTINCT cast(timezone('Europe/Warsaw', to_timestamp(publish_from / 1000)) AS DATE) AS d
      FROM alerts_all
      WHERE lines LIKE '%"262"%' OR title LIKE '%262%' OR content LIKE '% 262 %'
    ), x AS (
      SELECT e.local_date, max(CASE WHEN a.d IS NOT NULL THEN 1 ELSE 0 END) AS alert_day,
        count(*) AS n, avg(e.final_delay) AS mean_s
      FROM rider e LEFT JOIN a ON e.local_date = a.d
      WHERE e.route = '262' GROUP BY 1
    )
    SELECT CASE WHEN alert_day THEN '262 alert day' ELSE 'other day' END AS class,
      count(*) AS days, sum(n) AS n, round(avg(mean_s), 1) AS day_mean_s,
      round(avg(mean_s) FILTER (WHERE month >= '2026-09'), 1) AS autumn_day_mean_s
    FROM (SELECT *, strftime(local_date, '%Y-%m') AS month FROM x)
    GROUP BY 1
    """)
    save(r262_cmp, "r262_alert_compare")
    m["r262_alert_compare"] = r262_cmp.to_dict("records")

    r262_excl = q("""
    WITH x AS (
      SELECT local_date, count(*) AS n, avg(final_delay) AS mean_s
      FROM rider WHERE route = '262' AND month IN ('2026-09', '2026-10')
      GROUP BY 1
    ), ranked AS (
      SELECT *, row_number() OVER (ORDER BY mean_s DESC) AS rk FROM x
    )
    SELECT 'all autumn days' AS set, round(sum(mean_s * n) / sum(n), 1) AS mean_s,
      count(*) AS days, sum(n) AS n FROM x
    UNION ALL
    SELECT 'excl. worst 3 days', round(sum(mean_s * n) / sum(n), 1), count(*), sum(n)
    FROM x WHERE local_date NOT IN (SELECT local_date FROM ranked WHERE rk <= 3)
    """)
    save(r262_excl, "r262_exclusion")
    m["r262_exclusion"] = r262_excl.to_dict("records")

    # --- worst days ------------------------------------------------------
    worst = q("""
    WITH d AS (
      SELECT local_date, count(*) AS n, round(avg(final_delay), 1) AS mean_s,
        round(quantile_cont(final_delay, 0.9), 1) AS p90_s,
        round(100.0 * sum(final_delay > 600) / count(*), 2) AS pct_gt10
      FROM rider GROUP BY 1 HAVING count(*) >= 3000
    ), a AS (
      SELECT cast(timezone('Europe/Warsaw', to_timestamp(publish_from / 1000)) AS DATE) AS d,
        string_agg(DISTINCT title, ' | ') AS titles
      FROM alerts_all GROUP BY 1
    )
    SELECT d.*, a.titles FROM d LEFT JOIN a ON d.local_date = a.d ORDER BY mean_s DESC LIMIT 12
    """)
    save(worst, "worst_days")
    m["worst_days"] = worst.head(6).to_dict("records")

    # --- alerts by month -------------------------------------------------
    alert_month = q("""
    WITH u AS (
      SELECT url, any_value(title) AS title, min(publish_from) AS first_from
      FROM alerts_all GROUP BY url
    )
    SELECT strftime(cast(timezone('Europe/Warsaw', to_timestamp(first_from / 1000)) AS DATE), '%Y-%m') AS month,
      count(*) AS unique_alerts
    FROM u WHERE first_from > 0 GROUP BY 1 ORDER BY 1
    """)
    save(alert_month, "alert_month")
    m["alert_month"] = alert_month.to_dict("records")

    # --- propagation -----------------------------------------------------
    prop = q("""
    SELECT season,
      least(9, cast(floor((stop_seq - 1) * 10.0 / n_stops) AS INT)) AS progress_bin,
      count(*) AS n, round(avg(final_delay) / 60.0, 2) AS mean_min
    FROM normal WHERE season <> 'Tail'
    GROUP BY 1, 2 ORDER BY 1, 2
    """)
    save(prop, "propagation")

    gain = q("""
    WITH tt AS (
      SELECT trip, local_date, any_value(season) AS season, any_value(month) AS month,
        count(*) AS n,
        arg_min(final_delay, theoretical_ms) AS first_delay,
        arg_max(final_delay, theoretical_ms) FILTER (WHERE NOT is_last) AS penult_delay
      FROM normal GROUP BY 1, 2 HAVING count(*) >= 6
    )
    SELECT season, count(*) AS n_trips,
      round(avg(penult_delay - first_delay), 1) AS mean_gain_s,
      round(quantile_cont(penult_delay - first_delay, 0.5), 1) AS median_gain_s,
      round(100.0 * sum(penult_delay - first_delay > 300) / count(*), 1) AS pct_gain_gt5
    FROM tt WHERE season <> 'Tail' GROUP BY 1 ORDER BY 1
    """)
    save(gain, "trip_gain")
    m["trip_gain"] = gain.to_dict("records")

    gain_mode = q("""
    WITH tt AS (
      SELECT trip, local_date, any_value(mode) AS mode, count(*) AS n,
        arg_min(final_delay, theoretical_ms) AS first_delay,
        arg_max(final_delay, theoretical_ms) FILTER (WHERE NOT is_last) AS penult_delay
      FROM normal GROUP BY 1, 2 HAVING count(*) >= 6
    )
    SELECT mode, count(*) AS n_trips, round(avg(penult_delay - first_delay), 1) AS mean_gain_s
    FROM tt WHERE mode IN ('Bus', 'Tram') GROUP BY 1 ORDER BY 1
    """)
    save(gain_mode, "trip_gain_mode")

    # --- bunching --------------------------------------------------------
    con.execute("""
    CREATE TEMP VIEW pairs AS
    WITH x AS (
      SELECT route, stop_id, stop_name, headsign, local_date, month, theoretical_ms,
        theoretical_ms + final_delay * 1000 AS actual_ms,
        lag(theoretical_ms) OVER (PARTITION BY route, stop_id, headsign, local_date ORDER BY theoretical_ms) AS prev_th,
        lag(theoretical_ms + final_delay * 1000) OVER (PARTITION BY route, stop_id, headsign, local_date ORDER BY theoretical_ms) AS prev_act
      FROM normal
    )
    SELECT *, theoretical_ms - prev_th AS sched_gap, actual_ms - prev_act AS act_gap
    FROM x WHERE prev_th IS NOT NULL
    """)
    bunch = q("""
    SELECT month, count(*) AS n_pairs,
      sum(CASE WHEN act_gap <= 120000 THEN 1 ELSE 0 END) AS bunched,
      round(100.0 * sum(CASE WHEN act_gap <= 120000 THEN 1 ELSE 0 END) / count(*), 2) AS pct
    FROM pairs WHERE sched_gap BETWEEN 300000 AND 1800000 AND stop_name IS NOT NULL
    GROUP BY 1 ORDER BY 1
    """)
    save(bunch, "bunching_month")
    m["bunching_month"] = bunch.to_dict("records")

    bunch_routes = q("""
    SELECT month,
      count(*) FILTER (WHERE route = 'M32') AS m32_pairs,
      round(100.0 * sum(CASE WHEN route = 'M32' AND act_gap <= 120000 THEN 1 ELSE 0 END)
        / nullif(count(*) FILTER (WHERE route = 'M32'), 0), 2) AS m32_pct,
      count(*) FILTER (WHERE route = 'T8') AS t8_pairs,
      round(100.0 * sum(CASE WHEN route = 'T8' AND act_gap <= 120000 THEN 1 ELSE 0 END)
        / nullif(count(*) FILTER (WHERE route = 'T8'), 0), 2) AS t8_pct
    FROM pairs WHERE sched_gap BETWEEN 300000 AND 1800000 AND stop_name IS NOT NULL
    GROUP BY 1 ORDER BY 1
    """)
    save(bunch_routes, "bunching_routes")
    m["bunching_routes"] = bunch_routes.to_dict("records")

    bunch_season = q("""
    SELECT CASE WHEN month BETWEEN '2026-03' AND '2026-05' THEN 'Spring'
                WHEN month BETWEEN '2026-06' AND '2026-08' THEN 'Summer'
                ELSE 'Autumn' END AS season,
      count(*) AS n_pairs,
      round(100.0 * sum(CASE WHEN act_gap <= 120000 THEN 1 ELSE 0 END) / count(*), 2) AS pct,
      round(100.0 * sum(CASE WHEN route = 'M32' AND act_gap <= 120000 THEN 1 ELSE 0 END)
        / nullif(count(*) FILTER (WHERE route = 'M32'), 0), 2) AS m32_pct,
      round(100.0 * sum(CASE WHEN route = 'T8' AND act_gap <= 120000 THEN 1 ELSE 0 END)
        / nullif(count(*) FILTER (WHERE route = 'T8'), 0), 2) AS t8_pct
    FROM pairs WHERE sched_gap BETWEEN 300000 AND 1800000 AND stop_name IS NOT NULL
    GROUP BY 1 ORDER BY 1
    """)
    save(bunch_season, "bunching_season")
    m["bunching_season"] = bunch_season.to_dict("records")

    # --- weather ---------------------------------------------------------
    weather_ok = WEATHER.exists()
    m["weather_available"] = weather_ok
    if weather_ok:
        w = json.loads(WEATHER.read_text())["daily"]
        wf = pd.DataFrame(w)
        wf["date"] = pd.to_datetime(wf["time"]).dt.date
        wf["sunrise_ms"] = (
            pd.to_datetime(wf["sunrise"]).dt.tz_localize("Europe/Warsaw").astype("int64") // 1_000_000
        )
        wf["sunset_ms"] = (
            pd.to_datetime(wf["sunset"]).dt.tz_localize("Europe/Warsaw").astype("int64") // 1_000_000
        )
        wf["temp_anomaly"] = wf["temperature_2m_mean"] - wf.groupby(
            pd.to_datetime(wf["time"]).dt.strftime("%Y-%m")
        )["temperature_2m_mean"].transform("mean")
        wf["wet"] = wf["precipitation_sum"] >= 1.0
        wf["rain_bin"] = pd.cut(wf["precipitation_sum"], [-0.01, 0.2, 2, 10, 100],
                                labels=["dry", "0.2-2 mm", "2-10 mm", ">10 mm"])
        wf["temp_bin"] = pd.cut(wf["temp_anomaly"], [-99, -3, 0, 3, 99],
                                labels=["<-3 C", "-3..0 C", "0..3 C", ">3 C"])
        wf["wind_bin"] = pd.cut(wf["wind_speed_10m_max"], [0, 15, 25, 35, 200],
                                labels=["<15 km/h", "15-25", "25-35", ">35"])
        con.register("weather", wf[[
            "date", "temperature_2m_mean", "precipitation_sum", "rain_sum",
            "snowfall_sum", "wind_speed_10m_max", "wind_gusts_10m_max",
            "sunrise_ms", "sunset_ms", "temp_anomaly", "wet", "rain_bin",
            "temp_bin", "wind_bin",
        ]])

        daily = q("""
        WITH d AS (
          SELECT local_date, count(*) AS n, avg(final_delay) AS mean_s,
            quantile_cont(final_delay, 0.9) AS p90_s,
            100.0 * sum(final_delay > 600) / count(*) AS pct_gt10
          FROM normal GROUP BY 1
        )
        SELECT d.*, w.temperature_2m_mean AS temp_c, w.precipitation_sum AS precip_mm,
          w.wind_speed_10m_max AS wind_kmh, w.wet, w.rain_bin, w.temp_bin,
          strftime(d.local_date, '%Y-%m') AS month,
          extract(dow FROM d.local_date) AS local_dow
        FROM d JOIN weather w ON d.local_date = w.date
        WHERE d.n >= 1000 ORDER BY d.local_date
        """)
        save(daily, "weather_daily")
        m["weather_days"] = int(len(daily))

        rain = q("""
        SELECT w.wet, count(*) AS n, round(avg(e.final_delay), 1) AS mean_s,
          round(quantile_cont(e.final_delay, 0.9), 1) AS p90_s,
          round(100.0 * sum(e.final_delay > 600) / count(*), 2) AS pct_gt10
        FROM normal e JOIN weather w ON e.local_date = w.date
        GROUP BY 1 ORDER BY 1
        """)
        save(rain, "weather_rain")

        daily["day_type"] = daily.local_dow.isin([0, 6]).map({True: "Weekend", False: "Weekday"})
        rain_daily = daily.groupby("wet", as_index=False).agg(
            days=("mean_s", "size"), mean_s=("mean_s", "mean"),
            median_s=("mean_s", "median"), p90_s=("p90_s", "mean"))
        save(rain_daily, "weather_rain_daily")
        m["rain_daily"] = rain_daily.to_dict("records")

        rain_cells = daily.groupby(["month", "day_type", "wet"], as_index=False).agg(
            n=("mean_s", "size"), mean_s=("mean_s", "mean"))
        save(rain_cells, "weather_rain_daily_cells")
        m["rain_effect_month_daytype"] = weighted_effect(rain_cells, "mean_s", "wet")

        rain_month = daily.groupby(["month", "wet"], as_index=False).agg(
            n=("mean_s", "size"), mean_s=("mean_s", "mean"))
        m["rain_effect_month"] = weighted_effect(rain_month, "mean_s", "wet")

        rain_bins = q("""
        SELECT w.rain_bin, count(*) AS n, count(DISTINCT e.local_date) AS days,
          round(avg(e.final_delay), 1) AS mean_s,
          round(quantile_cont(e.final_delay, 0.9), 1) AS p90_s,
          round(100.0 * sum(e.final_delay > 600) / count(*), 2) AS pct_gt10
        FROM normal e JOIN weather w ON e.local_date = w.date
        GROUP BY 1 ORDER BY 1
        """)
        save(rain_bins, "weather_rain_bins")
        m["rain_bins"] = rain_bins.to_dict("records")

        temp = q("""
        SELECT w.temp_bin, count(*) AS n, count(DISTINCT e.local_date) AS days,
          round(avg(e.final_delay), 1) AS mean_s
        FROM normal e JOIN weather w ON e.local_date = w.date
        GROUP BY 1 ORDER BY 1
        """)
        save(temp, "weather_temp")
        m["temp_bins"] = temp.to_dict("records")

        temp_daily = daily.groupby("temp_bin", as_index=False, observed=True).agg(
            days=("mean_s", "size"), mean_s=("mean_s", "mean"))
        save(temp_daily, "weather_temp_daily")
        m["temp_daily"] = temp_daily.to_dict("records")

        wind = q("""
        SELECT w.wind_bin, count(*) AS n, count(DISTINCT e.local_date) AS days,
          round(avg(e.final_delay), 1) AS mean_s
        FROM normal e JOIN weather w ON e.local_date = w.date
        GROUP BY 1 ORDER BY 1
        """)
        save(wind, "weather_wind")

        evening = q("""
        SELECT e.month, e.local_hour,
          count(*) FILTER (WHERE e.theoretical_ms > w.sunset_ms) AS n_dark,
          round(avg(e.final_delay) FILTER (WHERE e.theoretical_ms > w.sunset_ms) / 60.0, 2) AS dark_min,
          count(*) FILTER (WHERE e.theoretical_ms <= w.sunset_ms) AS n_light,
          round(avg(e.final_delay) FILTER (WHERE e.theoretical_ms <= w.sunset_ms) / 60.0, 2) AS light_min
        FROM normal e JOIN weather w ON e.local_date = w.date
        WHERE e.local_hour BETWEEN 16 AND 21
        GROUP BY 1, 2 ORDER BY 1, 2
        """)
        save(evening, "evening_light")

        light_cells = q("""
        SELECT (e.theoretical_ms > w.sunset_ms) AS after_dark, e.month, e.local_hour,
          count(*) AS n, avg(e.final_delay) AS mean_s
        FROM normal e JOIN weather w ON e.local_date = w.date
        WHERE e.local_hour BETWEEN 16 AND 21
        GROUP BY 1, 2, 3
        """)
        m["dark_effect"] = weighted_effect(light_cells, "mean_s", "after_dark")

    # --- current November check (optional, different cadence) ------------
    current = CURRENT / "work" / "events.parquet"
    if current.exists():
        con.execute(f"""
        CREATE VIEW nov AS
        SELECT *,
          CASE WHEN route_type = 900 THEN 'Tram' WHEN route_type = 700 THEN 'Bus'
               ELSE 'Unmatched' END AS mode
        FROM read_parquet('{current}')
        WHERE "group" = 'current' AND n_obs > 0 AND final_delay BETWEEN -1800 AND 7200
          AND NOT is_last
        """)
        nov = q("""
        SELECT '2026-11 (current, 5 min)' AS month, mode, count(*) AS n,
          round(avg(final_delay), 1) AS mean_s,
          round(quantile_cont(final_delay, 0.5), 1) AS median_s,
          round(quantile_cont(final_delay, 0.9), 1) AS p90_s,
          round(100.0 * sum(final_delay > 600) / count(*), 2) AS pct_gt10,
          round(avg(last_lead_min), 2) AS mean_last_lead_min
        FROM nov GROUP BY 1, 2 ORDER BY 2
        """)
        save(nov, "november_check")
        m["november_check"] = nov.to_dict("records")
        nov_hour = q("""
        SELECT local_hour, count(*) AS n, round(avg(final_delay) / 60.0, 2) AS mean_min
        FROM nov GROUP BY 1 ORDER BY 1
        """)
        save(nov_hour, "november_hour")
        m["november_hour"] = nov_hour.to_dict("records")

    (OUT / "seasonal_metrics.json").write_text(json.dumps(m, indent=2, default=str))
    print(json.dumps(m, indent=2, default=str)[:6000])


if __name__ == "__main__":
    main()
