import argparse
import csv
import io
import json
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
SOURCES = {
    "gdansk": "https://ckan.multimediagdansk.pl/dataset/c24aa637-3619-4dc2-a171-a23eec8f2172/resource/30e783e4-2bec-4a7d-bb22-ee3e3b26ca96/download/gtfsgoogle.zip",
    "gdynia": "https://api.zdiz.gdynia.pl/pt/gtfs.zip",
    "skm": "https://www.skm.pkp.pl/gtfs-mi-kpd.zip",
    "polregio": "https://mkuran.pl/gtfs/polish_trains.zip",
}


def rows(feed, name):
    if name in feed.namelist():
        with feed.open(name) as raw:
            yield from csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig"))


def validate(path, today):
    with zipfile.ZipFile(path) as feed:
        for name in ("stops", "routes", "trips", "stop_times"):
            if not next(rows(feed, name + ".txt"), None):
                raise ValueError(f"{path.name}: missing or empty {name}")
        info = next(rows(feed, "feed_info.txt"), {})
        calendars = list(rows(feed, "calendar.txt"))
        dates = [r["date"] for r in rows(feed, "calendar_dates.txt") if r["exception_type"] == "1"]
        starts = dates + [r["start_date"] for r in calendars]
        ends = dates + [r["end_date"] for r in calendars]
        if not starts:
            raise ValueError(f"{path.name}: empty service calendar")
        start = max(min(starts), info.get("feed_start_date") or min(starts))
        end = min(max(ends), info.get("feed_end_date") or max(ends))
        if not datetime.strptime(start, "%Y%m%d").date() <= today <= datetime.strptime(end, "%Y%m%d").date():
            raise ValueError(f"{path.name}: outside service range {start}..{end}")
        return {"start": start, "end": end}


def prepare(stage):
    target = stage / "data" / "gtfs"
    target.mkdir(parents=True)
    metadata = {}
    for name, url in SOURCES.items():
        print(f"Downloading {name}", flush=True)
        source = stage / f"{name}-source.zip"
        with urlopen(Request(url, headers={"User-Agent": "betterdojade-gtfs/1.0"}), timeout=120) as response:
            with source.open("wb") as stream:
                shutil.copyfileobj(response, stream)
            metadata[name] = {
                "url": url,
                "lastModified": response.headers.get("Last-Modified"),
                "fetchedAt": datetime.now(timezone.utc).isoformat(),
            }
        if name == "polregio":
            subset = stage / "pr.zip"
            subprocess.run([sys.executable, ROOT / "extract_polregio.py", source, subset], check=True)
            source = subset
        output = target / f"{name}.zip"
        subprocess.run([sys.executable, ROOT / "trim_gtfs.py", source, output], check=True)
        metadata[name].update(validate(output, datetime.now(ZoneInfo("Europe/Warsaw")).date()))
        print(name, metadata[name], flush=True)
    (target / "manifest.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")


def rename(src, dst):
    for attempt in range(5):
        try:
            src.rename(dst)
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.5)


def refresh(binary, root=ROOT):
    data = root / "data"
    config = root / "config.yml"
    osm = data / "tricity.osm.pbf"
    if not config.is_file() or not osm.is_file():
        raise FileNotFoundError("Prepare config.yml and data/tricity.osm.pbf first")
    with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory(dir=data) as incoming_dir:
        stage = Path(temp)
        prepare(stage)
        shutil.copyfile(config, stage / "config.yml")
        shutil.copyfile(osm, stage / "data" / osm.name)
        subprocess.run([binary, "import", "-d", "data/motis-data"], cwd=stage, check=True)
        imported = stage / "data" / "motis-data"
        for required in ("tt.bin", "config.yml", "matches.bin"):
            path = imported / required
            if not path.is_file() or not path.stat().st_size:
                raise ValueError(f"Incomplete import: {required}")
        for name in ("gtfs", "motis-data"):
            shutil.move(stage / "data" / name, Path(incoming_dir) / name)
        backup = data / datetime.now().strftime("previous-%Y%m%d-%H%M%S")
        backup.mkdir()
        moves = []
        try:
            for name in ("gtfs", "motis-data"):
                active = data / name
                if active.exists():
                    rename(active, backup / name)
                    moves.append((backup / name, active))
                incoming = Path(incoming_dir) / name
                rename(incoming, active)
                moves.append((active, incoming))
        except OSError:
            for src, dst in reversed(moves):
                rename(src, dst)
            backup.rmdir()
            raise
        if not any(backup.iterdir()):
            backup.rmdir()
        else:
            print(f"Previous version: {backup}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--motis", default="motis")
    args = parser.parse_args()
    binary = shutil.which(args.motis)
    if not binary:
        parser.error("MOTIS executable not found")
    refresh(Path(binary).resolve())
