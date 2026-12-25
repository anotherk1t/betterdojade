# Dott e-scooters in the Tri-City

**Checked:** 2026-12-17 UTC · **Scope:** Gdańsk, Gdynia and Sopot · **Base:** `47c6cfa`

## TL;DR

**No-go for live local routing or map markers. Go for an access request.**
[Dott lists all three cities](https://ridedott.com/pl/nasze-lokalizacje/).
Its public GBFS 2.3 catalogue supplied no matching vehicle feeds for them.
The [partner API](https://ridedott.dev/docs/services/gbfs/introduction/) requires authorization.
The first question for Dott is whether one regional identifier covers all three cities
and whether a university project can display and route on that data.

The [probe](dott/probe.js) confirmed that public Dott feeds work in Hannover.
This is a technical control only. Keep the existing travel choices unchanged.
A missing feed means **unknown availability**. An empty fleet requires a valid,
current response with zero vehicles.

## Public discovery experiment

The [WoBike note](https://github.com/ubahnverleih/WoBike/blob/master/Dott.md)
provides the country and city URL templates. It is a community reference.
I used ordinary HTTPS GET requests with `Accept: application/json`, without
cookies, API keys, a client identifier or an authorization header. No private
endpoint was queried. Paths below are relative to
`https://gbfs.api.ridedott.com/public/v2/`.

| Path | HTTP | Result on the check date |
| --- | ---: | --- |
| [countries/pl/gbfs.json](https://gbfs.api.ridedott.com/public/v2/countries/pl/gbfs.json) | 200 | Only `gbfs_versions` under `data.en.feeds` |
| [gbfs_versions.json](https://gbfs.api.ridedott.com/public/v2/gbfs_versions.json) | 200 | Only 2.3, pointing to the global catalogue |
| [gbfs.json](https://gbfs.api.ridedott.com/public/v2/gbfs.json) | 200 | 393 entries, one version link and seven feeds each for 56 regions. No Tri-City match |
| [gdansk/gbfs.json](https://gbfs.api.ridedott.com/public/v2/gdansk/gbfs.json) | 404 | `ERR_REGION_NOT_FOUND` |
| [gdynia/gbfs.json](https://gbfs.api.ridedott.com/public/v2/gdynia/gbfs.json) | 404 | `ERR_REGION_NOT_FOUND` |
| [sopot/gbfs.json](https://gbfs.api.ridedott.com/public/v2/sopot/gbfs.json) | 404 | `ERR_REGION_NOT_FOUND` |
| [warsaw/gbfs.json](https://gbfs.api.ridedott.com/public/v2/warsaw/gbfs.json) | 404 | Same error despite a [historical registry entry](https://mobilitydatabase.org/feeds/gbfs/gbfs-dott-warsaw) |

A 404 only rules out that public path at the time of the request. The catalogue
and the Poland result provide independent checks against a city spelling issue.
Neither proves that a private regional feed is available. The [MobilityData registry](https://github.com/MobilityData/gbfs/blob/master/systems.csv)
also had no Dott entry for these three cities.

### Municipal evidence

I queried the public CKAN `package_search` action with `q=Dott`, `q=hulajnog*`
and `q=GBFS`. These are catalogue searches. They cannot rule out unpublished
operator agreements or differently indexed datasets.

| City | Findings |
| --- | --- |
| Gdańsk | [CKAN](https://ckan.multimediagdansk.pl/api/3/action/package_search?q=GBFS) returned 0, 0 and 0 datasets. The [2026 summer restrictions](https://media.gdansk.pl/komunikaty/872588/wracaja-letnie-ograniczenia-dla-hulajnog-w-srodmiesciu) illustrate why hard-coded zones would expire. |
| Gdynia | [CKAN](https://otwartedane.gdynia.pl/api/3/action/package_search?q=GBFS) returned 0, 0 and 5. All five GBFS resources point to MEVO. The [city's scooter guide](https://www.gdynia.pl/mieszkaniec/gdynia-mobilna%2C7582/wypozycz-i-jedz-e-hulajnogi-wgdyni%2C562550) names Dott. |
| Sopot | The [municipal announcement](https://www.sopot.pl/aktualnosc/12633/hulajnogi-elektryczne-w-sopocie-nowe-rozwiazania-poprawia-bezpieczenstwo) identifies Dott and discusses exclusion zones. I found no public Dott feed in the municipal material reviewed. |

## Positive control and proof of concept

All seven Hannover resources linked by the global catalogue returned HTTP 200.
The first vehicle snapshot was stamped **21:08:05 UTC**. The feeds have
independent timestamps. These are point-in-time observations.

| GBFS file | Observation |
| --- | --- |
| `system_information` | `dott-hannover`, Europe/Berlin, Android and iOS rental links. No license field in this response |
| `vehicle_types` | `dott_scooter`, electric, form factor `scooter`, nominal maximum range 30 km |
| `free_bike_status` | 1,898 records with coordinates, battery fraction (0.08–1), remaining range, report time and rental links. All reported both flags false. TTL 300 seconds |
| `station_information`, `station_status` | 62 records each, including virtual station metadata and renting/returning flags |
| `geofencing_zones` | 1,571 features. Rules included `ride_allowed`, `ride_through_allowed`, `station_parking`, `maximum_speed_kph` and vehicle type scope |
| `system_pricing_plans` | One plan described EUR 0.49 to unlock and EUR 0.22/min. No Polish tariff was verified |

Run from the repository root with Node 22.12+ after `npm ci`. Only the two
probe commands make network requests.

```sh
node docs/spikes/dott/probe.js gdansk
node docs/spikes/dott/probe.js hannover
npm run test:run -- docs/spikes/dott
npm run test:run
npm run build
```

The probe matches exact Dott-hosted vehicle type and status links in the
English 2.3 catalogue, rejects redirects and joins by vehicle type ID.
It prints aggregates only. A second snapshot at **21:18:12 UTC** yielded
1,899 Hannover scooter records with coordinates, battery and range. All
1,899 were marked enabled and unreserved. Gdańsk returned
`no matching public feed pair`. The two counts can change between requests.
The flags do not guarantee a successful unlock, adequate range or a legal trip.

Four offline Vitest cases cover regional isolation, mixed fleets and flags,
HTTP 429 and malformed vehicle data. All 85 tests passed on this branch
(81 existing plus 4 new). The production build passed. No fleet snapshot,
vehicle ID or coordinate dump is committed.

## Access and reuse

The [Dott partner guide](https://ridedott.dev/docs/services/gbfs/guides/authentication/)
describes provisioned credentials and a newly signed JWT in the
`Authorization: Bearer` header for each request. The [zone guide](https://ridedott.dev/docs/services/gbfs/faq/GBFS-supported-zones/)
requires confirmation of regional access. The partner site also links a
[v3.0 specification](https://ridedott.dev/docs/gbfs/v3.0/). Public discovery
advertised 2.3 only. Confirm version and regional scope during onboarding.

The public Poland discovery response allowed cross-origin reads. CORS does
not establish redistribution rights. I found no Tri-City reuse license,
publication permission, service guarantee or rate limit. Do not extrapolate
the Warsaw registry license to other cities. Ask [Dott](https://help.ridedott.com/en/articles/224-get-in-touch-with-the-dott-team)
to route the request to Partner Integrations. Include the academic purpose,
cities, expected polling frequency, map display, routing use and retention
period. Request written terms for attribution, caching, derived routes, fees,
quotas and deletion. No credentials were requested or used in this experiment.

## Integration path if access is granted

1. **Validate the local feed first.** Ask for the authoritative region IDs, a
   test environment, all required feeds and cross-city return rules. For a
   private feed, sign requests on a server with protected credentials. A
   static MOTIS header cannot issue a new JWT on every poll. Cache only as
   permitted, respect TTL and HTTP cache directives, back off on 429 and
   exclude stale or missing records from planning.
2. **Start with a Leaflet layer.** Use a separate layer for scooters, markers
   in latitude/longitude order and GeoJSON for zones. Display report age,
   available range and battery only when present. Distinguish parking,
   no-start, speed and through-ride rules. Hide unavailable vehicles and
   avoid persisting identifiers. Hand off booking to the operator.
3. **Run an isolated MOTIS test.** The [v2.11.4 API](https://github.com/motis-project/motis/blob/v2.11.4/openapi.yaml)
   supports `RENTAL`, provider selectors and `directRentalFormFactors`,
   `preTransitRentalFormFactors` and `postTransitRentalFormFactors`.
   Confirm how the importer maps Dott's `scooter` to the MOTIS enum
   (`SCOOTER_STANDING` or `SCOOTER_SEATED`) with a known local vehicle.
   Keep the provider separate from MEVO. The mapper in [PR #13](https://github.com/anotherk1t/betterdojade/pull/13)
   currently classifies every rental as a bike. It would need a distinct
   scooter type, icon, cost and route rules.
4. **Gate routing on feasibility.** Check walk to pickup, battery margin,
   the entire ride geometry against active restrictions, permitted return,
   walk to the platform and transfer time. Test a boundary crossing, a
   seasonal closure, a forbidden return and a stale feed. Suppress the
   scooter option if rules cannot be verified. No local Dott itinerary,
   reservation, fare or map layer was tested here.

Until these checks pass, keep MEVO, walking and transit as the alternatives.
A link to the operator's location page can support manual discovery without
claiming a vehicle is available.
