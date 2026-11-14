# Data Sources and Refresh

## Sources

| Data | Source | Cadence |
|---|---|---|
| ZTM departures | `ckan2.multimediagdansk.pl/departures` | ~5 min |
| ZTM GPS | `ckan2.multimediagdansk.pl/gpsPositions?v=2` | ~15 s |
| ZTM alerts | `files.cloudgdansk.pl/d/otwarte-dane/ztm/bsk.json` | ~5 min |
| ZTM GTFS | ZTM CKAN GTFS resource | updated periodically |
| ZTM GTFS-RT | `ckan2.multimediagdansk.pl/gtfs-rt?feed=tripUpdates` | realtime |
| MEVO GBFS | `gbfs.urbansharing.com/rowermevo.pl/gbfs.json` + `Client-Identifier` | ~30 s |
| Polregio | unified Polish trains GTFS feed | periodic |
| Gdynia / SKM | operator GTFS portals | periodic |

## Current constraints

- Gdańsk GTFS is a **15-day feed**; refresh before every demo.
- GTFS-RT currently covers **Gdańsk only**.
- Gdynia/SKM feeds expire; validate calendar coverage before import.
- MEVO station snapshot is bundled as fallback; live GBFS is preferred.
- Collected data is large: ~49 GB estimations, ~9.5 GB delays, ~837 MB alerts (Nov 2026).

## Refresh policy

- Daily: GTFS feeds, MEVO snapshot, transit stops.
- On change: MOTIS re-import (seconds, not minutes).
- Monthly: retrain delay model, refresh vocab/priors, re-evaluate gates.
