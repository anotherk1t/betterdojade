#!/usr/bin/env bash
# Pull the seasonal sample described in docs/SEASONAL.md.
#
# Usage:
#   PT_DATA=/path/to/pt-seasonal-data ZTM_HOST=yan@192.168.0.129 \
#     ./analysis/01_pull_seasonal.sh
#
# The collector host is only used for file listing and rsync. No parsing or
# aggregation runs there.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PT_DATA="${PT_DATA:-/private/var/folders/2y/1bsn02s15h10sbtw8y9cfpk00000gn/T/opencode/pt-seasonal-data}"
ZTM_HOST="${ZTM_HOST:-yan@192.168.0.129}"
REMOTE_DATA="${REMOTE_DATA:-/home/yan/bikerouter/data}"
WEATHER_START="${WEATHER_START:-2026-03-01}"
WEATHER_END="${WEATHER_END:-2026-11-17}"

mkdir -p "$PT_DATA/raw" "$PT_DATA/gtfs" "$PT_DATA/weather"

python3 "$ROOT/analysis/00_select_seasonal.py" \
  --host "$ZTM_HOST" --data "$REMOTE_DATA" \
  --out "$PT_DATA/sample_manifest.txt"

cut -f1 "$PT_DATA/sample_manifest.txt" > "$PT_DATA/sample_paths.txt"

rsync -a --files-from="$PT_DATA/sample_paths.txt" \
  "$ZTM_HOST:$REMOTE_DATA/" "$PT_DATA/raw/"

# Current GTFS catalog, used for route type, stop names, and mode matching.
if [ ! -f "$PT_DATA/gtfs/routes.txt" ]; then
  curl -sL --max-time 120 \
    'https://ckan.multimediagdansk.pl/dataset/c24aa637-3619-4dc2-a171-a23eec8f2172/resource/30e783e4-2bec-4a7d-bb22-ee3e3b26ca96/download/gtfsgoogle.zip' \
    -o "$PT_DATA/gtfs.zip"
  unzip -o -q "$PT_DATA/gtfs.zip" stops.txt routes.txt trips.txt -d "$PT_DATA/gtfs"
fi

# Daily historical weather for Gdańsk, joined by local date in the analysis.
curl -sL --max-time 120 \
  "https://archive-api.open-meteo.com/v1/archive?latitude=54.352&longitude=18.646&start_date=$WEATHER_START&end_date=$WEATHER_END&daily=temperature_2m_mean,temperature_2m_max,temperature_2m_min,precipitation_sum,rain_sum,snowfall_sum,wind_speed_10m_max,wind_gusts_10m_max,sunrise,sunset,daylight_duration&timezone=Europe%2FWarsaw" \
  -o "$PT_DATA/weather/weather_daily.json"

du -sh "$PT_DATA/raw"
exit 0
