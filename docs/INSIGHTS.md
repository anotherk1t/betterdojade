# Gdańsk Transit, Measured

**What 17.5 million departures say about punctuality, ghost buses, and the 4 p.m. peak**

A data note for the betterdojade project. All numbers below come from the
collected ZTM Gdańsk feeds, not from a running production service.

## Method

The sample is 25,542 files (3.1 GB) copied from the collector host:

| Feed | Files | What was kept | Window |
|---|---:|---|---|
| Departures, full cadence | 13,268 | every snapshot | 18 Oct – 1 Nov 2026 |
| Departures, long run | 2,659 | one snapshot every 2 hours | 7 Mar – 18 Oct 2026 |
| Alerts | 5,518 | one snapshot per hour | 19 Mar – 17 Nov 2026 |
| GPS positions | 1,699 | the full GPS archive | 11 – 17 Nov 2026 |
| GTFS-RT trip updates | 2,398 | full cadence | 12 – 17 Nov 2026 |

The departure files contain 101,411,425 observations. They collapse to
17,458,115 unique departure events with at least one pre-scheduled
observation, identified by `(trip, stop, theoretical time)`. The
full-cadence window contributes 3,520,118 events; after removing
terminal arrivals, 3,358,139 remain. That rider-facing set is the basis for
most findings.

Delay is the last `delayInSeconds` observed strictly before the scheduled
time. Times are localised to Europe/Warsaw. “Terminal arrivals excluded” means
the last stop of each trip is dropped, because a late arrival at a terminus is
not a wait a boarding passenger experiences. The long-run sample is used only
for seasonal shape, never for precise tails.

## Findings

### 1. The network is mostly on time; one departure in 25 is badly late

**Median +22 seconds. Mean +1.7 minutes. 3.9 % over 10 minutes.**

Across 3.36 million rider-facing departures, the 90th percentile is 5.1
minutes and the 99th is 20.1 minutes. One in ten departures is more than five
minutes late; one in 25 is more than ten. The distribution is not a bell: most
departures sit close to schedule, while a long tail does the damage. Including
terminal arrivals makes the network look worse — mean 2.2 minutes, 6.3 % over
ten minutes — but much of that is buses and trams arriving late at the end of
their run, not passengers waiting to board. Stop rankings are more fragile:
the worst named waits are Bysewo 05 and Oliwa PKP 04 (6.2 minutes mean;
27–29 % over ten), but each is a route-mix effect rather than a single
bottleneck.

*Caveat:* the final value is ZTM’s last prediction before departure, not a
measured arrival. It is the best ground truth the archive contains, but it
will understate a bus that keeps slipping after its scheduled time.

### 2. Thursday 4 p.m. is the week’s worst hour

**Thursday 16:00–16:59: 7.6 minutes mean, 21 minutes at the 90th percentile.**

The afternoon peak is sharp and asymmetric. At 15:00 the network averages 5.0
minutes; at 16:00 it peaks at 7.6; by 20:00 it is back near one minute. Thursday
is the worst weekday even after removing 29 October: 2.3 minutes mean versus
1.9 on Friday. Sunday is a different city — most hours average under a minute.

![Weekday-hour delay heatmap](analysis/hour_heatmap.png)

*Caveat:* one autumn fortnight. School terms, weather, and construction all
change the shape; the peak is real within the window, not an annual constant.

### 3. Buses carry the delay; trams mostly don’t

**Trams: −3 seconds mean, 0.4 % over 10 minutes. Buses: +2.5 minutes mean,
6.8 % over 10 minutes.**

Among the two million departures whose route appears in the current GTFS
catalogue, the gap is stark: a 2.6-minute difference in means and a 17-fold
difference in the share of severely late departures. Trams run on dedicated
track; buses share the road with cars, deliveries, and roadworks. The result is
not a small scheduling effect but a different reliability regime.

![Route scatter: mean delay versus 90th percentile](analysis/route_scatter.png)

*Caveat:* only 59 % of departures matched the current GTFS routes. The
unmatched group averages 1.6 minutes; many are seasonal or retired routes. The
direction of the tram/bus gap is stable, but the exact ratio is a
matched-subset number.

### 4. Route 262 is the network’s outlier

**6.8 minutes mean. 21.6 minutes at the 90th percentile. 25 % over 10
minutes. Last of 181 routes.**

Route 262 has 23,137 rider-facing departures in the window. Its mean is four
times the network average, 38 % of its departures are more than five minutes
late, and at 17:00 its mean reaches 18.9 minutes. Both main directions are bad:
Przymorze SKM averages 6.8 minutes, Jaworzniaków 7.6. This is not a single-stop
artefact; it is a route-level pattern.

*Caveat:* the route crosses the Świętokrzyska/Guderskiego corridor, which
generated repeated incident alerts during the window. Part of the average is
incident-driven; remove 27–29 October and route 262 is still last at 6.3
minutes.

### 5. Route 131 and N16 are not the villains — terminal arrivals are

**Route 131: 15 seconds mean, rank 17 of 181. N16: 76 seconds, rank 77 of 181.**

The two routes that the delay model gates are close to the best in the network
for boarding passengers. Route 131’s 90th percentile is 40 seconds; only 0.3 %
of its departures are more than ten minutes late. Add terminal arrivals and its
mean jumps to 2.0 minutes, with 6.0 % over ten minutes. N16 goes from 1.3 to 1.9
minutes. The reputation comes from the last stop, not the stops where people
get on.

| Route | Rider mean | Rider p90 | Rider >10 min | Rank | With terminal mean | With terminal >10 min |
|---|---:|---:|---:|---:|---:|---:|
| 131 | 15 s | 40 s | 0.3 % | 17 / 181 | 2.0 min | 6.0 % |
| N16 | 1.3 min | 3.7 min | 0.4 % | 77 / 181 | 1.9 min | 3.5 % |

*Caveat:* the special handling may be about prediction variance rather than
lateness, and this table does not measure variance at the terminal. It does
show that a route-level “bad route” label is wrong for boarding passengers.

### 6. The earlier the estimate, the more it moves — always upward

**At 28 minutes out, ZTM’s own estimate moves 139 seconds before departure, 88
of them later. At 10 minutes, 82 seconds and 44 later.**

The revision curve is almost linear and one-sided. ZTM does not wobble around
the truth; it starts optimistic and adds delay as the vehicle gets closer. The
practical consequence: of 1.50 million departures shown on time (within ±60
seconds) 10–15 minutes out, 27.2 % ended more than a minute late, 3.6 % more
than three minutes late, and 0.6 % more than five minutes late.

![Revision of ZTM's estimate by lead time](analysis/lead_time_drift.png)

*Caveat:* this measures revisions of ZTM’s estimate, not error against the
physical arrival. The pattern could be a real late-breaking process or a
systematic smoothing bias in the feed. Either way, the number a rider sees at
28 minutes is not the number they will see at the kerb.

### 7. One tram breakdown cost an afternoon

**29 October, 15:00–19:00: 5.6 minutes mean versus 2.9 on other days.
21 % over 10 minutes versus 9 %.**

At 14:58 an alert reported a tram 5 failure at Wojska Polskiego. The 16:00 hour
then averaged 7.6 minutes across the network, with a 90th percentile of 21
minutes. The routes named in the alert moved most: line 11 +86 seconds, line 12
+74, line 5 +61, line 6 +48, line 9 +39, against their own same-hours baseline.

![29 October delay by hour](analysis/worst_day.png)

*Caveat:* the alert and the peak line up in time, but the archive cannot prove
that the tram failure caused every extra minute. Other incidents and weather
are not in the sample.

### 8. Route 114’s buses are always two minutes away

**6,491 departures sat at a 0–3 minute ETA for at least 10 minutes. Route 114
accounts for 928 of them — 14.4 % of its departures.**

This is the “two-minute ghost”: the vehicle never arrives, but the countdown
never grows. One route 114 trip was scheduled for 07:44; at 08:02 it showed
20.5 minutes of delay while still displaying a 2.2-minute ETA; by 08:17 the
delay was 36.0 minutes and the ETA was still 2.4 minutes. All 928 route-114 phantoms are
at stops absent from the Gdańsk GTFS — the Chylonia leg beyond the
Gdańsk boundary.

![Phantom ETA rate by route](analysis/phantom_eta.png)

*Caveat:* “phantom” means the feed’s ETA failed, not necessarily that the bus
failed to run. The cross-boundary stops are outside the Gdańsk feed’s metadata,
which is the likely mechanism. A rider at those stops still sees the same broken
countdown.

### 9. Bunching is rare — except on the replacement lines

**0.50 % of 1.41 million eligible pairs arrived within two minutes of each
other. M32: 2.9 %. T8: 2.6 %.**

A pair is eligible when two departures of the same route, stop, and headsign
were scheduled 5–30 minutes apart, so a two-minute gap is genuine bunching
rather than a frequent service. The network rate is low. The exceptions are
concentrated: the T8 replacement bus and M32 run five to six times the average,
and route 199 follows at 1.6 %.

| Route | Eligible pairs | Bunched within 2 min | Rate |
|---|---:|---:|---:|
| M32 | 23,352 | 686 | 2.9 % |
| T8 | 28,809 | 735 | 2.6 % |
| 199 | 58,445 | 927 | 1.6 % |
| 127 | 47,015 | 634 | 1.3 % |
| 110 | 19,753 | 259 | 1.3 % |

*Caveat:* these are predicted departure times. The table also excludes stops
without a Gdańsk name; include stops outside Gdańsk and routes 153 and 185 jump to 5.3 % and
4.5 %, but that is the same boundary artefact as the phantom ETAs, not real
bunching.

### 10. Delay builds along the route, and recovery is rare

**Mean predicted delay rises from 33 seconds at the first stop to 3.3 minutes
near the end. Route 262 goes from 3.1 to 9.5 minutes.**

Across 145,517 trips with at least six stops, 21.4 % gain more than five
minutes between their first stop and their penultimate one; only 4.7 % recover
more than two minutes at the terminal. Late trips tend to stay late, and the
last leg usually adds delay rather than absorbing it.

![Delay by trip progress](analysis/delay_propagation.png)

*Caveat:* “recovery” is measured on predictions, and the terminal point is an
arrival, not a departure. The shape is useful for product buffers; it is not a
claim about layover operations.

### 11. Night buses are quieter and slightly more punctual

**Night: 1.5 minutes mean, 4.1 minutes at the 90th percentile. Day: 1.7
minutes and 5.1 minutes.**

The night network is not the wild west. Its share of departures over ten
minutes late is 2.2 %, versus 4.0 % during the day. The exceptions are N65
(3.7 minutes mean, though only 336 departures) and N9 (2.7 minutes, 2,836
departures). N16 is at 1.3 minutes.

| Class | Departures | Mean | p90 | Over 10 min |
|---|---:|---:|---:|---:|
| Day | 3,275,669 | 1.7 min | 5.1 min | 4.0 % |
| Night | 82,470 | 1.5 min | 4.1 min | 2.2 % |

*Caveat:* a fortnight in autumn, not a full year of nights. Night routes also
serve different streets and fewer passengers, so the comparison is descriptive.

### 12. Route 512 leaves early more than any other route

**8.4 % of its departures are more than two minutes early. The network rate is
0.6 %.**

Route 512, which runs to Sobieszewo and Przegalina, is the early-running
outlier; 14.8 % of its departures are more than a minute early. Among trams,
route 11 (3.2 %) and route 2 (2.9 %) are the repeat offenders. Early running is
less visible than lateness but just as damaging: a bus that leaves two minutes
early is a missed connection for anyone who planned to the timetable.

*Caveat:* departure predictions at timepoints can include schedule padding, so
some “early” is the feed catching up rather than a bus physically leaving
early.

### 13. Alerts are mostly about delays, and one detour lasted 23 days

**337 unique alerts. 123 are delay notices (36.5 %), 70 are route changes
(20.8 %), 27 are stop closures (8.0 %).**

The longest-running restriction in the sample is a detour for line 183 around
Łanowa: 30 September to 24 October, 23.5 days. The alert feed is not dominated
by construction megaprojects; it is dominated by the everyday friction of a
city — delays, emergency reroutes, and stops that quietly stop being served.

| Cause | Unique alerts | Share |
|---|---:|---:|
| Delays | 123 | 36.5 % |
| Route change | 70 | 20.8 % |
| Other | 59 | 17.5 % |
| Restore / service | 38 | 11.3 % |
| Stop closed | 27 | 8.0 % |
| Ticket acceptance | 10 | 3.0 % |
| Breakdown | 9 | 2.7 % |
| Test | 1 | 0.3 % |

*Caveat:* the sample is one alert snapshot per hour, and the same alert can
persist for days. Counts are deduplicated by URL, not by affected trip.

## Bizarre corner

- **A production alert titled “Test.”** Published 16 April 2026 for lines 10
  and 12. The body is two words: “komunikat testowy.” It stayed in the public
  feed.
- **The 100/195 copy-paste.** On 28 August 2026 at 14:04, two alerts appeared
  together: one says line 100 is suspended, the other says line 195, and both
  are tagged `["195"]` with the same “powody techniczne” text. A rider on line
  195 sees a notice that line 100 is suspended.
- **Null Island, Gdańsk edition.** 63 of 318,619 GPS records place a vehicle at
  exactly `(0, 0)`. Each one creates a phantom 6,280 km jump on the next fix;
  58 such jumps appear in six days. The buses are not teleporting to the Gulf
  of Guinea.
- **Depots are listed as passenger stops.** “Zajezdnia WRZESZCZ T2” has 2,426
  departures and 55.8 % over ten minutes late; “Zajezdnia NOWY PORT T2” has
  3,561 and 42.2 %. They are depots, not places to wait, and they quietly
  inflate any naive stop ranking.

## What this means for betterdojade

- **Show a range, not a point.** At 28 minutes out, ZTM’s own estimate moves by
  139 seconds and is 88 seconds too optimistic. A single ETA at that lead time
  is false precision; a predicted interval is the honest product.
- **Use mode and route priors, not one global buffer.** Buses average 2.5
  minutes late while trams average three seconds early. Route 262 needs a much
  larger cushion; route 131 does not. A uniform buffer would over-pad trams and
  under-protect the worst buses.
- **Guard the edges.** Terminal arrivals and cross-boundary stops produce
  six-minute route averages and two-minute ghosts. Flag or suppress those rows
  instead of feeding them to a model as ordinary departures.

## Data-quality notes

- **Sample:** 25,542 files, 3.1 GB, 101,411,425 departure observations, 17.46 M
  unique events. The full-cadence window is 18 October – 1 November 2026; the
  long-run sample covers 7 March – 18 October.
- **Cadence is not the documented cadence.** The departure collector writes
  every 91.2 seconds, not every five minutes. GTFS-RT arrives every 3.0
  minutes; GPS every 5.4 minutes.
- **The archive stops before “today.”** The last departure snapshot is 1
  November 2026, 08:18 local. Alerts and GTFS-RT continue to 17 November. There
  is a nine-day hole in alerts and trip updates, 2–10 November, and GPS starts
  only on 11 November. Departures and GPS never overlap.
- **Terminal arrivals matter.** Naive event means include the last stop of each
  trip: mean 2.2 minutes and 6.3 % over ten minutes, versus 1.7 minutes and
  3.9 % for rider-facing stops. Every headline above uses the rider-facing set
  unless it says otherwise.
- **The long-run sample is sparse.** One snapshot every two hours means only
  1.9 M of 15.2 M long-run events have a last observation within five minutes
  of scheduled time. Monthly comparisons use that subset and are directional
  only.
- **Two zero-byte departure files and two empty alert files** were skipped.
  The 337 alert count is deduplicated by URL; 5,518 hourly snapshots produced
  1,687 alert rows because most snapshots contain no active alert.
- **A small number of delay values are implausible.** The raw feed contains
  delays up to ±86,485 seconds, which look like day-boundary errors. Rows
  outside −30 minutes/+2 hours were excluded (61,567 observations, 0.06 %).
- **GTFS-RT has no route id.** All 6.73 M stop-time updates carry an empty
  `route_id`; a consumer must recover the route from `trip_id` or the static
  feed. The feed’s mean delay (1.8 minutes) is close to the departure feed’s
  rider-facing mean, which is a useful cross-check.
- **GPS is otherwise well behaved.** Reported speed is capped at 80 km/h, no
  vehicle code appears twice in one snapshot, and the only impossible jumps are
  the 63 Null Island records.
- **No weather, no observed arrivals.** Weather, incidents, and actual
  door-to-door arrival times are outside the archive. Causal statements are
  limited to what the alerts and timestamps support.
