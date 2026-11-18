#!/usr/bin/env python3
"""Build tidy Parquet tables from the sampled raw feeds.

Everything is processed one snapshot at a time; no raw file is loaded whole
into memory. Timestamps are stored as UTC epoch milliseconds and local time is
derived later with the Europe/Warsaw zone.

Outputs (under --work):
  departures.parquet  one row per departure observation
  alerts.parquet      one row per alert per snapshot
  gps.parquet         one row per vehicle per snapshot
  gtfsrt.parquet      one row per stop_time_update per snapshot
"""

from __future__ import annotations

import argparse
import gzip
import html
import json
import re
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from google.transit import gtfs_realtime_pb2

BASE = Path(__file__).resolve().parent.parent
DEFAULT_DATA = Path("/private/var/folders/2y/1bsn02s15h10sbtw8y9cfpk00000gn/T/opencode/pt-data/raw")

DEP_COLS = [
    "snapshot_ms", "stop_id", "route", "route_id", "trip", "headsign",
    "theoretical_ms", "estimated_ms", "delay_s", "status", "vehicle_code",
    "vehicle_service", "scheduled_start_ms", "group",
]

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")


def read_manifest(path: Path) -> pd.DataFrame:
    rows = []
    for line in path.read_text().splitlines():
        rel, group, ts = line.split("\t")
        rows.append((rel, group, int(ts)))
    return pd.DataFrame(rows, columns=["rel", "group", "ts"])


def iso_to_ms(values):
    s = pd.to_datetime(pd.Series(values), format="%Y-%m-%dT%H:%M:%SZ", utc=True)
    return (s.astype("int64") // 1_000_000).astype("int64")


def build_departures(data: Path, work: Path, manifest: Path, jobs: int) -> None:
    import multiprocessing as mp

    files = read_manifest(manifest)
    files = files[files.group.isin(["recent", "long", "current", "seasonal"])].reset_index(drop=True)
    parts = work / "dep_parts"
    parts.mkdir(parents=True, exist_ok=True)
    blocks = [files.iloc[i:i + 120] for i in range(0, len(files), 120)]
    todo = [(i, b, data, parts) for i, b in enumerate(blocks)]
    print(f"departures: {len(files)} files in {len(blocks)} blocks, {jobs} workers", flush=True)

    ctx = mp.get_context("spawn")
    with ctx.Pool(jobs) as pool:
        done = 0
        for n in pool.imap_unordered(_dep_block, todo):
            done += 1
            if done % 10 == 0 or done == len(todo):
                print(f"  {done}/{len(todo)} blocks", flush=True)

    compact = work / "departures.parquet"
    import duckdb

    con = duckdb.connect()
    glob = str(parts / "*.parquet")
    con.execute(
        f"COPY (SELECT * FROM read_parquet('{glob}') ORDER BY snapshot_ms, stop_id) "
        f"TO '{compact}' (FORMAT PARQUET, COMPRESSION ZSTD)"
    )
    print(f"wrote {compact} ({compact.stat().st_size / 1e9:.2f} GB)", flush=True)


def _dep_block(args):
    idx, block, data, parts = args
    part = parts / f"part_{idx:04d}.parquet"
    if part.exists():
        return idx
    out = {c: [] for c in DEP_COLS}
    bad = 0
    for rel, group, snap_ms in block.itertuples(index=False):
        try:
            opener = gzip.open if rel.endswith(".gz") else open
            with opener(data / rel, "rt") as fh:
                payload = json.load(fh)
        except (OSError, json.JSONDecodeError):
            bad += 1
            continue
        for stop_id, stop in payload.items():
            dep = stop.get("departures") or []
            if not dep:
                continue
            n = len(dep)
            out["snapshot_ms"].extend([snap_ms] * n)
            out["stop_id"].extend([str(stop_id)] * n)
            out["group"].extend([group] * n)
            for x in dep:
                out["route"].append(x.get("routeShortName"))
                out["route_id"].append(x.get("routeId"))
                out["trip"].append(x.get("trip"))
                out["headsign"].append(x.get("headsign"))
                out["theoretical_ms"].append(x.get("theoreticalTime"))
                out["estimated_ms"].append(x.get("estimatedTime"))
                out["delay_s"].append(x.get("delayInSeconds"))
                out["status"].append(x.get("status"))
                out["vehicle_code"].append(
                    None if x.get("vehicleCode") in (None, 0, "0") else str(x.get("vehicleCode"))
                )
                out["vehicle_service"].append(x.get("vehicleService"))
                out["scheduled_start_ms"].append(x.get("scheduledTripStartTime"))

    df = pd.DataFrame(out)
    for col in ("theoretical_ms", "estimated_ms", "scheduled_start_ms"):
        df[col] = iso_to_ms(df[col])
    df["route_id"] = pd.to_numeric(df["route_id"], errors="coerce").astype("Int32")
    df["trip"] = pd.to_numeric(df["trip"], errors="coerce").astype("Int64")
    df["delay_s"] = pd.to_numeric(df["delay_s"], errors="coerce").astype("Int32")
    table = pa.Table.from_pandas(df, preserve_index=False)
    pq.write_table(table, part, compression="zstd")
    return idx


def strip_html(value: str | None) -> str:
    if not value:
        return ""
    text = TAG_RE.sub(" ", value)
    return WS_RE.sub(" ", html.unescape(text)).strip()


def iso_any_to_ms(values):
    s = pd.to_datetime(pd.Series(values), errors="coerce", utc=True, format="mixed")
    return (s.astype("int64") // 1_000_000).astype("Int64")


def build_alerts(data: Path, work: Path, manifest: Path) -> None:
    files = read_manifest(manifest)
    files = files[files.group == "alerts"]
    rows = []
    for rel, group, snap_ms in files.itertuples(index=False):
        try:
            with open(data / rel) as fh:
                payload = json.load(fh)
        except (OSError, json.JSONDecodeError):
            continue
        meta = payload.get("metadata") or {}
        for a in payload.get("results") or []:
            rows.append({
                "snapshot_ms": snap_ms,
                "generation_ms": meta.get("generationDate"),
                "lines": json.dumps(a.get("lineNumbers") or []),
                "title": a.get("title"),
                "content": strip_html(a.get("content")),
                "url": a.get("url"),
                "publish_from": a.get("publishFrom"),
                "publish_to": a.get("publishTo"),
            })
    df = pd.DataFrame(rows)
    for col in ("generation_ms", "publish_from", "publish_to"):
        df[col] = iso_any_to_ms(df[col])
    df.to_parquet(work / "alerts.parquet", index=False, compression="zstd")
    print(f"alerts: {len(df):,} rows")


def build_gps(data: Path, work: Path, manifest: Path) -> None:
    import multiprocessing as mp

    files = read_manifest(manifest)
    files = files[files.group == "gps"].reset_index(drop=True)
    blocks = [(i, files.iloc[i:i + 100], data) for i in range(0, len(files), 100)]
    ctx = mp.get_context("spawn")
    with ctx.Pool(6) as pool:
        frames = pool.map(_gps_block, blocks)
    df = pd.concat(frames, ignore_index=True)
    df.to_parquet(work / "gps.parquet", index=False, compression="zstd")
    print(f"gps: {len(df):,} rows")


def _gps_block(args):
    idx, block, data = args
    rows = []
    for rel, group, snap_ms in block.itertuples(index=False):
        with open(data / rel) as fh:
            payload = json.load(fh)
        for v in payload.get("vehicles") or []:
            rows.append({
                "snapshot_ms": snap_ms,
                "route": v.get("routeShortName"),
                "trip_id": v.get("tripId"),
                "headsign": v.get("headsign"),
                "vehicle_code": str(v.get("vehicleCode")) if v.get("vehicleCode") is not None else None,
                "vehicle_service": v.get("vehicleService"),
                "vehicle_id": v.get("vehicleId"),
                "speed": v.get("speed"),
                "direction": v.get("direction"),
                "delay_s": v.get("delay"),
                "lat": v.get("lat"),
                "lon": v.get("lon"),
                "gps_quality": v.get("gpsQuality"),
            })
    return pd.DataFrame(rows)


def build_gtfsrt(data: Path, work: Path, manifest: Path) -> None:
    files = read_manifest(manifest)
    files = files[files.group == "gtfsrt"]
    rows = []
    for rel, group, snap_ms in files.itertuples(index=False):
        msg = gtfs_realtime_pb2.FeedMessage()
        with open(data / rel, "rb") as fh:
            msg.ParseFromString(fh.read())
        header_ms = msg.header.timestamp * 1000
        for e in msg.entity:
            tu = e.trip_update
            if not tu.HasField("trip"):
                continue
            trip = tu.trip
            for s in tu.stop_time_update:
                rows.append({
                    "snapshot_ms": snap_ms,
                    "header_ms": header_ms,
                    "trip_id": trip.trip_id,
                    "route_id": trip.route_id,
                    "direction_id": trip.direction_id,
                    "start_date": trip.start_date,
                    "vehicle_id": tu.vehicle.id if tu.HasField("vehicle") else None,
                    "stop_id": s.stop_id,
                    "stop_sequence": s.stop_sequence,
                    "arrival_delay": s.arrival.delay if s.HasField("arrival") else None,
                    "departure_delay": s.departure.delay if s.HasField("departure") else None,
                    "arrival_time": s.arrival.time if s.HasField("arrival") else None,
                    "departure_time": s.departure.time if s.HasField("departure") else None,
                })
    df = pd.DataFrame(rows)
    df["arrival_time"] = df["arrival_time"] * 1000
    df["departure_time"] = df["departure_time"] * 1000
    df.to_parquet(work / "gtfsrt.parquet", index=False, compression="zstd")
    print(f"gtfsrt: {len(df):,} rows")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=DEFAULT_DATA)
    ap.add_argument("--work", type=Path, default=None)
    ap.add_argument("--kind", choices=["departures", "alerts", "gps", "gtfsrt", "all"], default="all")
    ap.add_argument("--jobs", type=int, default=8)
    args = ap.parse_args()
    work = args.work or args.data.parent / "work"
    manifest = args.data.parent / "sample_manifest.txt"
    work.mkdir(parents=True, exist_ok=True)
    if args.kind in ("departures", "all"):
        build_departures(args.data, work, manifest, args.jobs)
    if args.kind in ("alerts", "all"):
        build_alerts(args.data, work, manifest)
    if args.kind in ("gps", "all"):
        build_gps(args.data, work, manifest)
    if args.kind in ("gtfsrt", "all"):
        build_gtfsrt(args.data, work, manifest)


if __name__ == "__main__":
    main()
