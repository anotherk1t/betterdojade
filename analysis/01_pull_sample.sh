#!/usr/bin/env bash
# Pull the bounded sample described in docs/INSIGHTS.md.
#
# Usage:
#   PT_DATA=/path/to/pt-data ZTM_HOST=yan@192.168.0.129 ./analysis/01_pull_sample.sh
#
# The collector host is only used for file listing and rsync. No parsing or
# aggregation runs there.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PT_DATA="${PT_DATA:-/private/var/folders/2y/1bsn02s15h10sbtw8y9cfpk00000gn/T/opencode/pt-data}"
ZTM_HOST="${ZTM_HOST:-yan@192.168.0.129}"
REMOTE_DATA="${REMOTE_DATA:-/home/yan/bikerouter/data}"

mkdir -p "$PT_DATA/raw" "$PT_DATA/gtfs"

python3 "$ROOT/analysis/00_select_sample.py" \
  --host "$ZTM_HOST" --data "$REMOTE_DATA" \
  --out "$PT_DATA/sample_manifest.txt"

cut -f1 "$PT_DATA/sample_manifest.txt" > "$PT_DATA/sample_paths.txt"

rsync -a --files-from="$PT_DATA/sample_paths.txt" \
  "$ZTM_HOST:$REMOTE_DATA/" "$PT_DATA/raw/"

# Current GTFS catalog, used for route type and stop names. It is a small
# static file; the collector keeps no copy in the sample.
curl -sL --max-time 120 \
  'https://ckan.multimediagdansk.pl/dataset/c24aa637-3619-4dc2-a171-a23eec8f2172/resource/30e783e4-2bec-4a7d-bb22-ee3e3b26ca96/download/gtfsgoogle.zip' \
  -o "$PT_DATA/gtfs.zip"
unzip -o -q "$PT_DATA/gtfs.zip" stops.txt routes.txt trips.txt -d "$PT_DATA/gtfs"

du -sh "$PT_DATA/raw"
exit 0
