#!/usr/bin/env python3
"""Choose a full-day seasonal sample from the ZTM Gdańsk archive.

The archive runs from 7 March to 1 November 2026 in the historical gzipped
feed. This script keeps one full Monday-Sunday week per month plus the public
holidays that fall outside those weeks. Full days matter: a sparse snapshot
sample gives short observation histories and biases the final-delay proxy by
lead time.

Selection:
  * one full week per month, March-October, at a different week-of-month;
  * Polish public holidays and the long May weekend outside those weeks;
  * a five-day late-October window (26-30 Oct) to study the worst days and
    route 262 without folding that incident into the monthly baseline;
  * one alert snapshot per hour across the whole archive.

The collector host is only asked to list file names and sizes (`find`). All
parsing stays on the Mac.
"""

from __future__ import annotations

import argparse
import subprocess
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from seasonal_config import EXTRA_DAYS, WEEKS, sample_dates

WARSAW = ZoneInfo("Europe/Warsaw")
HOUR_MS = 3_600_000

REMOTE_FIND = (
    "find {base} -name 'departures_*.json.gz' -printf '%s\\t%p\\n'; "
    "find {base} -name 'alerts_*.json' -printf '%s\\t%p\\n'"
)


def epoch_ms(path: str) -> int:
    return int(Path(path).name.rsplit("_", 1)[1].split(".")[0])


def local_date(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=WARSAW).strftime("%Y-%m-%d")


def list_remote(host: str, base: str) -> tuple[list[tuple[int, str, int]], list[tuple[int, str, int]]]:
    cmd = REMOTE_FIND.format(base=base)
    out = subprocess.run(
        ["ssh", host, cmd], text=True, capture_output=True, check=True
    ).stdout
    dep, alerts = [], []
    for line in out.splitlines():
        size, path = line.split("\t", 1)
        ts = epoch_ms(path)
        rel = str(Path(path).relative_to(base))
        row = (ts, rel, int(size))
        (alerts if "/alerts/" in path else dep).append(row)
    return sorted(dep), sorted(alerts)


def pick_hourly(rows: list[tuple[int, str, int]]) -> list[tuple[int, str, int]]:
    """One file per clock hour, the one nearest the middle of the hour."""
    buckets: dict[int, list[tuple[int, str, int]]] = defaultdict(list)
    for row in rows:
        buckets[row[0] // HOUR_MS].append(row)
    chosen = []
    for hour in sorted(buckets):
        target = hour * HOUR_MS + HOUR_MS // 2
        chosen.append(min(buckets[hour], key=lambda r: abs(r[0] - target)))
    return chosen


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="yan@192.168.0.129")
    ap.add_argument("--data", default="/home/yan/bikerouter/data")
    ap.add_argument("--out", default="sample_manifest_seasonal.txt")
    ap.add_argument("--cap-gb", type=float, default=14.0)
    args = ap.parse_args()

    selected = sample_dates()

    dep_all, alerts_all = list_remote(args.host, args.data)
    dep = [r for r in dep_all if local_date(r[0]) in selected]
    alerts = pick_hourly(alerts_all)

    total_gb = sum(r[2] for r in dep) / 1e9
    if total_gb > args.cap_gb:
        raise SystemExit(f"sample is {total_gb:.2f} GB, above the {args.cap_gb} GB cap")

    lines = [f"{rel}\tseasonal\t{ts}" for ts, rel, _ in dep]
    lines += [f"{rel}\talerts\t{ts}" for ts, rel, _ in alerts]
    Path(args.out).write_text("\n".join(lines) + "\n")

    by_month: dict[str, list[int]] = defaultdict(list)
    for ts, _, size in dep:
        by_month[local_date(ts)[:7]].append(size)

    print(f"departures: {len(dep):>6} files, {total_gb:6.2f} GB")
    for month in sorted(by_month):
        sizes = by_month[month]
        print(f"  {month}: {len(sizes):>5} files, {sum(sizes) / 1e9:5.2f} GB")
    print(f"alerts    : {len(alerts):>6} files (1 per hour)")
    print(f"total     : {len(lines):>6} files")
    print(f"days      : {len(selected):>6} ({len(WEEKS)} weeks + {len(EXTRA_DAYS)} extra days)")
    print(f"manifest  : {args.out}")


if __name__ == "__main__":
    main()
