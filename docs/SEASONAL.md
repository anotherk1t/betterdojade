# Gdańsk Transit, Season by Season

**What 69 sampled days from March to early November 2026 say about the school
year, the summer break, rain, and the routes that never recover**

A seasonal follow-up to `INSIGHTS.md`. All numbers come from the collected ZTM
Gdańsk departure and alert feeds. The dense archive covers 7 March – 1 November
2026, so this is a **spring–autumn** analysis, not a full year: there is no
December–February.

## Method

### Sample

The existing 2-hour long-run sample is too sparse for seasonal delay
comparisons: a departure seen once every two hours has a short and irregular
observation history, and the final-delay proxy depends on lead time. This
analysis uses **full days** instead.

The sample is one full Monday–Sunday week per month plus the public holidays
outside those weeks and a five-day late-October window:

| Month | Week | Extra days |
|---|---|---|
| March | 16–22 | — |
| April | 13–19 | 5–6 (Easter Sunday and Monday) |
| May | 18–24 | 1–3 (Labour Day, long-weekend bridge, Constitution Day) |
| June | 22–28 | 4 (Corpus Christi) |
| July | 6–12 | — |
| August | 17–23 | 15 (Assumption Day) |
| September | 21–27 | — |
| October | 5–11 | 26–30 (late-October incident window) |
| November | — | 1 (archive tail, partial day) |

That is 69 calendar days: 56 days in the eight full weeks, seven public-holiday
days, five late-October days, and one partial day. The **monthly series uses the
56 full-week days only**. Public holidays are analysed separately. The
late-October window contains the 29 October tram failure and is kept out of the
monthly aggregates so one incident does not define autumn. The 1 November tail
is a partial day — the gzipped archive ends at 06:18 local — and is also
excluded from monthly comparisons.

The week-of-month varies on purpose: March is week 3, April week 3, May week 4,
June week 4, July week 2, August week 3, September week 4, October week 2.
One week per month is a compromise: it gives realistic within-day observation
histories without copying the 52 GB archive, but it is a **week-level estimate
for each month**, not a full-month mean.

The copied sample is 61,571 gzipped departure files (13.76 GB) and 5,527 hourly
alert snapshots. It contains 495,018,227 departure observations (61,569
snapshots), which collapse to 16,092,390 events across all 69 days. The 63
complete core days used for the monthly and seasonal comparisons contain
14,571,460 events and 13,900,643 rider-facing departures. The mean last
observation is 1.43 minutes before scheduled time, close to the 91-second feed
cadence rather than the two-hour long-run sample. The collector was used only
for file listing and `rsync`; all parsing, statistics, and plotting ran on the
Mac.

### Definitions

These match `INSIGHTS.md`:

- **Event identity:** `(trip, stop, theoreticalTime)`.
- **Final delay:** the last `REALTIME` observation strictly before the
  scheduled time, in seconds.
- **Rider-facing:** terminal arrivals are excluded, because a late arrival at
  a terminus is not a wait a boarding passenger experiences.
- **Delay filter:** −1,800 to +7,200 seconds. Values outside that range are
  treated as feed errors.
- **Local time:** Europe/Warsaw.
- **Mode:** route type from the current GTFS catalogue (`900` tram, `700` bus).
  Unmatched routes are reported, not silently dropped.
- **Season:** spring = March–May, summer = June–August, autumn =
  September–October.

“Final delay” remains ZTM’s last prediction before departure, not a measured
arrival. It is the best ground truth in the archive, but a bus that keeps
slipping after its scheduled time is understated.

### Caveats that apply throughout

- **One week per month.** Month-to-month differences include the weather and
  incidents of that particular week.
- **Two collector gaps inside sampled weeks.** The archive has a 6.6-hour
  departure gap on 17 April (11:50–18:23) and a 4.7-hour gap on 19 August
  (06:37–11:20). Both lower the event count for those days — 170k events on
  17 April versus 265k on the surrounding weekdays. They remove hours rather
  than bias the remaining ones, but a missing Friday evening in April is not
  neutral.
- **One missing archive day.** 12 September has no departures at all. It is
  outside the sampled weeks.
- **March is partial in the archive.** The dense feed starts on 7 March; the
  sampled March week is 16–22 and is complete.
- **No causal claims from weather.** Weather is joined by calendar day, not by
  hour or location within the city.
- **Matched-mode subset.** 59.3 % of rider-facing events match a route in the
  current GTFS catalogue. The bus/tram split is a matched-subset result; the
  unmatched 40.7 % are kept in the network totals.
- **Multiple comparisons.** Many routes and months are examined. Findings are
  descriptive unless a comparison is explicitly standardised.

## Findings

### 1. August is the floor and October the ceiling — but the year is not a ramp

**Mean final delay: 61.4 seconds in August, 87.0 in October, +41.7 %. The
summer (June–August) average is 68.7 seconds; autumn (September–October) is
83.4 seconds, +21.4 %.**

The monthly path is not monotonic. March is quiet (62.8 s), April and May rise
to 77–80 s, June stays at 77.4 s, July and August fall to 66.9 and 61.4 s, then
September and October climb to 79.8 and 87.0 s. The summer break is the low
season, not the whole second half of the year. The share over ten minutes
follows the same shape: 1.22 % in August, 2.53 % in October.

| Month | Departures | Mean | Median | p90 | > 5 min | > 10 min |
|---|---:|---:|---:|---:|---:|---:|
| March | 1,640,495 | 62.8 s | 11 s | 233 s | 6.9 % | 2.1 % |
| April | 1,551,622 | 77.2 s | 14 s | 254 s | 8.1 % | 3.0 % |
| May | 1,465,384 | 80.0 s | 16 s | 264 s | 8.4 % | 3.0 % |
| June | 1,630,120 | 77.4 s | 21 s | 254 s | 7.8 % | 2.3 % |
| July | 1,634,473 | 66.9 s | 14 s | 227 s | 6.5 % | 2.0 % |
| August | 1,548,915 | 61.4 s | 12 s | 218 s | 5.8 % | 1.2 % |
| September | 1,674,125 | 79.8 s | 19 s | 253 s | 7.8 % | 2.4 % |
| October | 1,670,775 | 87.0 s | 24 s | 268 s | 8.5 % | 2.5 % |

![Monthly delay by mode](analysis/seasonal_monthly.png)

*Caveat:* each month is one week. The August week was wet (51.5 mm, six wet
days), so its low delay is not a dry-weather artefact. The October week had
track works on 5 October, which lifted the tram mean. The path is a seasonal
shape, not a monthly climatology.

### 2. The 4 p.m. peak is an hour, not a weekday

**The peak hour is 16:00 in seven of eight months; August peaks at 15:00.
Thursday 16:00 ranges from 1.9 minutes in August to 5.3 minutes in April. The
worst weekday is Wednesday in autumn (1.68 min), not Thursday (1.26 min).**

The afternoon peak is the stable part of the week: every month has a sharp
15:00–17:00 ridge, and its height follows the season. The weekday attached to
it is not stable. In the autumn weeks, Wednesday averages 1.68 minutes,
Tuesday 1.51, Monday 1.49, Thursday 1.26 and Friday 1.26. In summer, Tuesday
is highest (1.44) and Thursday is 1.21. The “Thursday 4 p.m.” label in
`INSIGHTS.md` came from a single autumn fortnight that included 29 October;
across eight months the hour survives, the weekday does not.

| Month | Thu 15:00 | Thu 16:00 | Thu 17:00 |
|---|---:|---:|---:|
| March | 2.25 min | 2.97 min | 1.47 min |
| April | 3.81 min | 5.28 min | 3.30 min |
| May | 3.09 min | 2.82 min | 1.93 min |
| June | 2.32 min | 2.43 min | 1.65 min |
| July | 2.69 min | 2.98 min | 2.06 min |
| August | 1.88 min | 1.94 min | 1.17 min |
| September | 2.07 min | 2.34 min | 1.32 min |
| October | 2.47 min | 3.20 min | 2.07 min |

![Month by hour heatmap](analysis/seasonal_heatmap.png)

*Caveat:* the heatmap pools all weekdays. A single month has only four or five
Thursdays, so the Thursday column is noisy; the stable statement is about the
16:00 hour, not a particular Thursday.

### 3. Summer weekends are half the delay of autumn weekdays

**Summer weekend: 0.74 minutes mean. Autumn weekday: 1.50 minutes. That is a
2.0× difference and 46 seconds per departure.**

The day-of-week shape is consistent across seasons: Monday–Friday sit between
1.2 and 1.7 minutes in autumn, while Saturday and Sunday are 1.0 and 0.87.
Summer is lower at every position, and its weekend is lower still (0.88 on
Saturday, 0.58 on Sunday; 0.74 pooled across June–August). Spring weekends are
the quietest (0.68). The weekend gap is larger than the bus/tram gap, which is
why a single network average hides two different products.

![Delay by day of week and season](analysis/seasonal_dow.png)

*Caveat:* weekend service is less frequent and serves different trips. The
comparison describes the rider experience; it does not hold distance or route
mix constant.

### 4. School term costs about 16 seconds per departure

**After standardising for hour and weekday, school-term departures average
85.4 seconds versus 69.0 in the summer break: +16.4 seconds, +23.8 %. The
July–August to September–October step is +20.2 seconds (+29.0 %).**

The raw comparison is similar: 85.2 s in term, 70.0 s in the break. The
standardised figure reweights both groups to the same weekday-by-hour
distribution, so it is not a commute-peak composition effect. The July–August
versus September–October contrast is the cleaner end-of-summer test: 69.6 s
versus 89.8 s after the same controls.

| Group | Departures | Mean | Median | p90 | > 10 min |
|---|---:|---:|---:|---:|---:|
| School term (weekdays) | 7,657,361 | 85.2 s | 21 s | 275 s | 2.89 % |
| Summer break (weekdays) | 2,509,258 | 70.0 s | 16 s | 236 s | 1.83 % |

*Caveat:* the term group includes March–May, 22–26 June, and late
September–October; the break group is 27 June–August. Weather and construction
are not controlled. The July/August sampled weeks were wet, which makes the
lower summer level, if anything, conservative.

### 5. Public holidays are usually quieter — except 15 August

**Easter Monday averages 2.1 seconds versus 78.2 on a normal April Monday.
Assumption Day averages 90.1 seconds versus 51.9 on a normal August Saturday.**

Six of the seven holidays are quieter than the same weekday in the same month.
The drops are large on Easter Sunday and Monday (−33 and −76 s), 1 May (−55 s)
and Corpus Christi (−41 s). The exception is 15 August: 90.1 s, 3.49 % over
ten minutes, 38 seconds worse than a normal August Saturday. That is a
holiday-traffic and event effect, not a seasonal one.

| Date | Holiday | Mean | Same weekday/month baseline | Difference |
|---|---|---:|---:|---:|
| 5 Apr | Easter Sunday | 4.8 s | 37.7 s | −32.9 s |
| 6 Apr | Easter Monday | 2.1 s | 78.2 s | −76.1 s |
| 1 May | Labour Day | 29.8 s | 84.9 s | −55.1 s |
| 2 May | Long-weekend bridge | 40.3 s | 47.9 s | −7.5 s |
| 3 May | Constitution Day | 25.2 s | 35.9 s | −10.7 s |
| 4 Jun | Corpus Christi | 38.8 s | 79.8 s | −41.0 s |
| 15 Aug | Assumption Day | 90.1 s | 51.9 s | +38.1 s |

*Caveat:* one day per holiday, and the baseline is the same weekday in the
same month from the sampled week. Weather and city events are not separated.

### 6. Weather is not the missing variable

**Dry days average 71.3 seconds; wet days 69.6 seconds. After matching month
and day type, the wet-day difference is +0.4 seconds. Temperature bins span
68–75 seconds.**

The weather file has daily values for all 262 days from 1 March to 17 November
(Open-Meteo historical archive, no missing days), and all 56 normal sampled days
join. At the daily level, rain does not add delay in this sample; the raw
departure-level comparison even looks better on wet days because the wet weeks
were July and August. The temperature-anomaly bins are also flat: below −3 °C
75 s (2 days), −3 to 0 °C 70 s (30 days), 0 to +3 °C 72 s (16 days), above
+3 °C 68 s (8 days).

![Daily delay by rain and temperature](analysis/seasonal_weather.png)

*Caveat:* this is a null result over 56 days, not proof that weather never
matters. Daily weather cannot capture a downpour at 16:00, and the sampled
summer weeks were unusually wet (July 30.5 mm, August 51.5 mm). The honest read
is that the autumn rise is not explained by rain or temperature in this
sample.

### 7. The bus–tram gap is stable; October’s tram mean is one bad day

**Bus minus tram mean: 72–101 seconds from March to September, 68 seconds in
October. Bus mean rises from 80.1 seconds in August to 110.3 in October; tram
mean rises from −5.9 to +42.2, but the October tram median is still −4 seconds.**

The gap does not widen in autumn. Buses are consistently about 1.5 minutes
worse than trams, and both modes slow down in September–October. October’s tram
mean is dominated by 5 October, when track works produced a 2.17-minute tram
mean; the other six days of that week are between −0.12 and 0.74 minutes. In
the late-October window, trams average 2.9 seconds while buses average 182.2
seconds.

| Month | Bus mean | Bus median | Bus p90 | Bus > 10 | Tram mean | Tram median | Tram p90 | Tram > 10 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| March | 80.6 s | 20 s | 272 s | 2.81 % | −11.0 s | −33 s | 82 s | 0.82 % |
| April | 82.7 s | 24 s | 267 s | 2.59 % | −16.4 s | −29 s | 62 s | 0.46 % |
| May | 87.7 s | 27 s | 282 s | 2.87 % | 16.1 s | −25 s | 104 s | 2.06 % |
| June | 103.1 s | 31 s | 326 s | 3.65 % | 8.8 s | −19 s | 105 s | 0.98 % |
| July | 95.5 s | 23 s | 298 s | 3.60 % | 2.3 s | −22 s | 88 s | 0.77 % |
| August | 80.1 s | 20 s | 247 s | 1.66 % | −5.9 s | −24 s | 83 s | 0.33 % |
| September | 110.0 s | 29 s | 316 s | 3.88 % | 8.7 s | −21 s | 101 s | 1.26 % |
| October | 110.3 s | 30 s | 319 s | 3.67 % | 42.2 s | −4 s | 192 s | 1.91 % |

*Caveat:* the mode split covers 59.3 % of events. The October tram mean is a
single-week tail; the median is the better summary of the typical tram trip.

### 8. Route 262 is always bad; its autumn spike is incident-driven

**Monthly mean: 94.1 seconds in August, 138.9 in September, 233.0 in October.
The late-October window reaches 423.2 seconds, with 26.5 % over ten minutes.
On the two days with a 262 alert, the route averages 450.1 seconds versus
178.1 on other sampled weekdays. Excluding the worst three autumn days still
leaves 210.2 seconds.**

The route never becomes good: its best month is still 1.6 minutes, and its
October p90 is 11.6 minutes. The late-October jump is not a smooth seasonal
effect. Alerts on 27 and 28 October name road incidents at Aleja Havla and
Świętokrzyska/Guderskiego and explicitly list 262. Removing the three worst
days cuts the autumn mean by 55 seconds, but 210 seconds is still 2.8× the
network mean. The structure is bad; the incidents make it worse.

The other three routes named in the brief do not share the problem. Across all
months, 131 stays between −14.3 and +27.2 seconds, 114 between 18.0 and 34.9,
and N16 between 56.5 and 82.5. None reaches 1.4 minutes in any month.

| Route | Mar | Apr | May | Jun | Jul | Aug | Sep | Oct |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 262 | 3.0 | 2.9 | 3.0 | 2.7 | 2.3 | 1.6 | 2.3 | 3.9 |
| 131 | −0.2 | −0.1 | 0.0 | 0.0 | −0.1 | 0.1 | 0.5 | 0.4 |
| N16 | 1.2 | 1.1 | 1.4 | 1.2 | 0.9 | 1.4 | 1.3 | 1.0 |
| 114 | 0.6 | 0.3 | 0.5 | 0.4 | 0.5 | 0.4 | 0.3 | 0.5 |

Minutes, rider-facing departures. Route 262 is weekday-only in this sample,
which is why it has no weekend rows in the daily table.

![Route shift and the four named routes](analysis/seasonal_routes.png)

*Caveat:* the 262 alert match uses the alert publication date and a text match
on the line number. The feed has only seven unique alert URLs that mention 262
in the whole archive, so the incident/non-incident split is coarse. The
remaining 210 seconds is a route-level baseline, not a proven cause.

### 9. The summer-to-autumn shift is route-specific, and service changes confound it

**Largest increases from July–August to September–October: 156 +128 s,
174 +93 s, 115 +89 s, M32 +86 s, 155 +76 s, 262 +69 s. Largest decreases:
100 −119 s, N9 −79 s, 267 −79 s, 252 −76 s, 106 −72 s, T8 −48 s.**

The network average hides opposite movements. Route 156 goes from 0.7 to 2.9
minutes, route 115 from 1.3 to 2.7, and route 100 from 3.0 to 1.0. Some of this
is seasonal traffic; some is service change. M32’s departure count doubles
(16,172 to 31,717), and T8’s falls by a quarter (58,999 to 44,494), so their
delay changes are not like-for-like.

| Route | Jul–Aug mean | Sep–Oct mean | Change | Sep–Oct p90 |
|---|---:|---:|---:|---:|
| 156 | 43.0 s | 171.4 s | +128.4 s | 532 s |
| 174 | 72.0 s | 164.7 s | +92.7 s | 509 s |
| 115 | 75.7 s | 164.3 s | +88.7 s | 453 s |
| M32 | 51.9 s | 138.2 s | +86.3 s | 413 s |
| 155 | 62.8 s | 139.2 s | +76.3 s | 415 s |
| 262 | 117.6 s | 186.7 s | +69.0 s | 557 s |
| 100 | 178.6 s | 59.9 s | −118.7 s | 159 s |
| T8 | 105.6 s | 57.6 s | −48.0 s | 161 s |

*Caveat:* routes with fewer than 500 rider-facing departures in either window
are excluded. Detours, frequency changes, and vehicle changes are not in the
feed, so a route-level change is a signal to investigate, not a seasonal law.

### 10. The worst days are incident days, not season averages

**29 October: 2.63 minutes network mean, 7.7 % over ten minutes. 27 October:
2.15 minutes. 18 May: 2.09 minutes. 28 and 30 October: 1.92 and 1.90 minutes.**

The top of the distribution is made of specific events, and the alert feed
usually names them:

- **29 October, 14:58** — tram 5 breakdown at Wojska Polskiego; lines 5, 6, 9,
  11 and 12 affected. Network mean 2.63 minutes, 7.7 % over ten.
- **27 October, 09:20** — road incident at Aleja Havla; stops Płocka and
  Przemyska closed, lines 120, 162, 175, 208 and 262 rerouted. Network mean
  2.15 minutes.
- **18 May, 07:40** — emergency route change for trams 2, 3, 6, 7, 8, 9, 10 and
  T8; replacement service and ticket acceptance. Network mean 2.09 minutes.
- **28 October, 07:40** — road incident at Świętokrzyska/Guderskiego; lines
  155, 156, 255, 256 and 262 delayed. Network mean 1.92 minutes.
- **30 October, 17:20** — blocked track at Politechnika; replacement buses
  Opera Bałtycka–Strzyża PKM. Network mean 1.90 minutes.

| Date | Weekday | Mean | p90 | > 10 min | Alert theme |
|---|---|---:|---:|---:|---|
| 29 Oct | Thu | 2.63 min | 7.98 min | 7.70 % | Tram 5 breakdown, Wojska Polskiego |
| 27 Oct | Tue | 2.15 min | 6.55 min | 5.57 % | Road incident, Aleja Havla / 262 |
| 18 May | Mon | 2.09 min | 6.13 min | 5.73 % | Emergency tram route change |
| 28 Oct | Wed | 1.92 min | 5.85 min | 4.79 % | Road incident, Świętokrzyska |
| 30 Oct | Fri | 1.90 min | 5.77 min | 4.68 % | Blocked track, Politechnika |
| 7 Oct | Wed | 1.79 min | 5.35 min | 3.50 % | T8/T9/111/158/911 delays |

*Caveat:* the alert feed is sampled hourly and alerts can be published after
the delay begins. The timestamps line up, but the archive cannot prove that
each alert caused every extra minute. Weather and unannounced incidents are
not in the table.

### 11. Delay builds along every trip, and bunching stays rare

**Mean delay rises from 0.39 to 2.95 minutes between the first and last tenth
of a trip in autumn, and from 0.32 to 2.51 in summer. Trip-level first-to-
penultimate gain is 134 seconds in autumn versus 117 in summer. Bunching is
0.48 % of eligible pairs in autumn and 0.32 % in summer.**

The propagation curve has the same shape in every season, with autumn about
0.3–0.4 minutes above summer at every progress point. Autumn also has more
trips that gain more than five minutes (15.1 % versus 13.2 %). Bunching remains
a rare event: M32 is the exception at 2.07 % in autumn (0.61 % in its only
summer month), and T8 is 1.53 % versus 1.33 % in summer.

![Delay by trip progress](analysis/seasonal_propagation.png)

*Caveat:* the curve is built from predictions, not measured arrivals, and the
terminal point is an arrival. The bunching definition uses predicted departure
times and excludes stops without a Gdańsk name; M32 only appears from August,
so its “seasonal” comparison is really August versus September–October.

## November check

The uncompressed archive covers 11–17 November 2026 at a nominal five-minute
cadence. It is not part of the seasonal series: the final observation is on
average 2.9 minutes before departure, versus 1.4 minutes in the 91-second
archive, and the window includes the 11 November holiday. It is still a useful
sanity check.

| Metric | November current window |
|---|---:|
| Rider-facing departures | 1,295,151 |
| Mean / p90 delay | 67.3 s / 234 s |
| Median | 8 s |
| Over 10 minutes | 2.4 % |
| Bus mean / over 10 min | 106.8 s / 4.25 % |
| Tram mean / over 10 min | −18.0 s / 0.40 % |
| Mean last observation | 2.9 min before departure |

The level is lower than the September–October full-cadence result, but the
cadence difference alone can explain part of that. The direction is consistent:
buses carry the delay, trams are near schedule, and the bus/tram gap is about
two minutes.

## What changes with the seasons

- **Summer is the low season, not the whole second half of the year.** August
  averages 61.4 seconds and October 87.0, a 42 % increase, but spring is
  already at 73 seconds and June at 77.
- **The school term adds about 16 seconds per departure** after hour and
  weekday controls; the July–August to September–October step is 20 seconds.
- **The 4 p.m. peak is year-round.** The peak hour is 16:00 in seven of eight
  months. The “Thursday” label was a two-week artefact, not a seasonal law.
- **Summer weekends are a different service level:** 0.74 minutes versus 1.50
  on autumn weekdays.
- **Weather is not the explanation in this sample.** Rain and temperature are
  flat at the daily level; incidents and route structure explain the tail.

## What this means for betterdojade

- **Use a term/season prior, but keep it small.** The term effect is roughly
  16 seconds per departure, not a blanket autumn multiplier. Route and incident
  risk dominate the tail.
- **Keep route-level gates.** Route 262 needs a large cushion in every month;
  131, N16 and 114 do not, even in October. A network-wide seasonal buffer
  would over-pad the good routes and under-protect 262.
- **Do not over-invest in weather features from this sample.** Rain and
  temperature are flat over 56 days. Incident signals, route history, and
  lead-time uncertainty are better uses of model capacity; show a range in
  term and autumn rather than a single ETA.

## Data quality and limitations

- **Sample:** 69 calendar days, 61,571 departure files, 5,527 alert snapshots,
  13.76 GB. The eight full weeks contribute 56 days and 12,815,909 rider-facing
  departures; the seven holidays 1,084,734; the five late-October days
  1,330,470; the 1 November tail 18,090.
- **Event table:** 495,018,227 observations and 61,569 snapshots. The full
  69-day table has 16,092,390 events; the core 63-day table used in the
  comparisons has 14,571,460 events and 13,900,643 rider-facing events. Mean
  last observation 1.43 minutes before departure.
- **One week per month.** Every monthly number is a week-level estimate, not a
  full-month mean. The week-of-month varies to reduce, not eliminate, calendar
  bias.
- **Gaps.** 17 April 11:50–18:23 (6.6 h) and 19 August 06:37–11:20 (4.7 h) are
  inside sampled weeks. 12 September has no departures at all and is outside
  the sample. The dense archive ends on 1 November at 06:18; the 1 November
  tail is a partial morning.
- **Two departure regimes.** The seasonal series uses the 91-second gzipped
  feed only. The November check uses the five-minute uncompressed feed and is
  labelled separately. Mixing them would change the final-delay lead time.
- **Mode matching.** 59.3 % of rider-facing events match a route in the current
  GTFS catalogue. The unmatched 40.7 % are included in network totals but not
  in the bus/tram split. Historic routes may be missing or renamed.
- **Terminal arrivals.** Excluded from every rider-facing metric. Raw events
  keep the `is_last` flag, so the other view can be rebuilt.
- **Final delay is a prediction, not an arrival.** It is ZTM’s last estimate
  before scheduled departure. A vehicle that keeps slipping after that moment
  is understated.
- **Weather is daily and gridded.** Open-Meteo historical archive for
  54.352 N, 18.646 E; 262 days fetched, no missing values. It is joined by local
  date, not by hour or city sub-area. The null result is descriptive.
- **Alerts are hourly and deduplicated by URL.** 343 unique alert URLs appear in
  the sampled snapshots. The 262 incident split uses publication date and a
  text match, so it is coarse.
- **No December–February.** The archive starts on 7 March and ends on 1
  November. This is a spring–autumn analysis, not a full year.
