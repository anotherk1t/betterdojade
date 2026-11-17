#!/usr/bin/env python3
"""Choose a bounded, reproducible sample of the collected ZTM archive.

The archive lives on the collector host. This script only lists file names and
timestamps remotely; it never parses the data there. The output is a manifest
for `rsync --files-from`.

Selection:
  * departures, historical recent window: every gzipped snapshot in the last
    14 days of that archive (it stops on 2026-11-01);
  * departures, historical long window: one gzipped snapshot every 2 hours
    across the rest of the archive, for seasonal coverage;
  * departures, current window: every uncompressed snapshot in the last 7
    days (11-17 November 2026, about 5-minute cadence);
  * alerts: one snapshot per hour across the whole archive;
  * GPS: the full GPS archive (it only covers six days);
  * GTFS-RT trip updates: the last five days, full cadence.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

REMOTE_PY = r"""
import glob, json, os, sys
base = sys.argv[1]
out = {}
patterns = {
    "departures": [("estimations", "departures_*.json.gz"),
                   ("estimations", "departures_*.json")],
    "gps": [("estimations", "gps_positions_*.json")],
    "alerts": [("alerts", "alerts_*.json")],
    "delays": [("delays", "trip_updates_*.pb")],
}
for kind, specs in patterns.items():
    rows = []
    for sub, pat in specs:
        for f in glob.glob(os.path.join(base, sub, pat)):
            stem = os.path.basename(f).rsplit(".", 2)[0]
            rows.append((int(stem.split("_")[-1]), os.path.relpath(f, base)))
    out[kind] = sorted(rows)
json.dump(out, sys.stdout)
"""

DAY = 86_400_000
HOUR = 3_600_000


def pick_buckets(rows, start, end, step):
    """One file per fixed-width time bucket, the one nearest its midpoint."""
    chosen = []
    bucket = start
    i = 0
    while bucket < end:
        target = bucket + step // 2
        best = None
        while i < len(rows) and rows[i][0] < bucket + step:
            if best is None or abs(rows[i][0] - target) < abs(best[0] - target):
                best = rows[i]
            i += 1
        if best is not None:
            chosen.append(best)
        bucket += step
    return chosen


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="yan@192.168.0.129")
    ap.add_argument("--data", default="/home/yan/bikerouter/data")
    ap.add_argument("--out", default="sample_manifest.txt")
    ap.add_argument("--recent-days", type=int, default=14)
    ap.add_argument("--current-days", type=int, default=7)
    ap.add_argument("--gps-days", type=int, default=7)
    ap.add_argument("--rt-days", type=int, default=5)
    args = ap.parse_args()

    raw = subprocess.run(
        ["ssh", args.host, "python3 -", args.data],
        input=REMOTE_PY,
        text=True,
        capture_output=True,
        check=True,
    ).stdout
    data = {k: [tuple(x) for x in v] for k, v in json.loads(raw).items()}

    dep = data["departures"]
    dep_gz = [r for r in dep if r[1].endswith(".json.gz")]
    dep_json = [r for r in dep if r[1].endswith(".json")]
    dep_last = dep_gz[-1][0]
    recent_start = dep_last - args.recent_days * DAY
    recent = [r for r in dep_gz if r[0] >= recent_start]
    older = [r for r in dep_gz if r[0] < recent_start]
    long_sample = pick_buckets(older, older[0][0], recent_start, 2 * HOUR)
    current_start = dep_json[-1][0] - args.current_days * DAY
    current = [r for r in dep_json if r[0] >= current_start]

    gps = data["gps"]
    gps_start = gps[-1][0] - args.gps_days * DAY
    gps_sample = [r for r in gps if r[0] >= gps_start]

    alerts = data["alerts"]
    alert_sample = pick_buckets(alerts, alerts[0][0], alerts[-1][0] + 1, HOUR)

    rt = data["delays"]
    rt_start = rt[-1][0] - args.rt_days * DAY
    rt_sample = [r for r in rt if r[0] >= rt_start]

    lines = []
    for group, rows in (
        ("recent", recent),
        ("long", long_sample),
        ("current", current),
        ("gps", gps_sample),
        ("alerts", alert_sample),
        ("gtfsrt", rt_sample),
    ):
        for ts, path in rows:
            lines.append(f"{path}\t{group}\t{ts}")

    out = Path(args.out)
    out.write_text("\n".join(lines) + "\n")

    print(f"departures recent : {len(recent):>6} files (gzipped, 91 s)")
    print(f"departures long   : {len(long_sample):>6} files (2 h buckets)")
    print(f"departures current: {len(current):>6} files (uncompressed, 5 min)")
    print(f"gps               : {len(gps_sample):>6} files")
    print(f"alerts            : {len(alert_sample):>6} files (1 h buckets)")
    print(f"trip updates      : {len(rt_sample):>6} files")
    print(f"total             : {len(lines):>6} files")
    print(f"recent window     : {recent_start} .. {dep_last}")
    print(f"current window    : {current_start} .. {dep_json[-1][0]}")


if __name__ == "__main__":
    main()
