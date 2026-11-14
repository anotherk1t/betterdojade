# betterdojade — Semester End Goal

**Status:** Agreed target for the final semester  
**Team:** Iga Rybak, Roman Protsenko, Yan Bahrou  
**Target date:** Friday 22 January 2027 (confirm against the university calendar)

## 1. One-sentence goal

By the target date, we can run a repeatable **5-minute demo** of the existing app showing:

- transit + MEVO + own-bike route planning;
- MEVO availability;
- delay predictions and the backtest dashboard;
- a green test suite and CI;
- a complete report, technical documentation, and presentation.

This is a **finish-and-present** goal with one focused frontend redesign — not a new product or a platform rewrite.

## 2. Demo acceptance criteria

The demo is done when all of these are true:

1. The app starts with one documented command, or from the public URL.
2. A fixed origin/destination returns at least one route.
3. A transit route shows legs, times, and map geometry.
4. A MEVO route shows station availability, or a clear “unknown” state.
5. The “Own bike” toggle changes the result.
6. The delay dashboard loads and shows the backtest.
7. No console errors during the demo.
8. `npm run test:run` and `npm run build` pass.
9. The demo runs in under 5 minutes without manual fixes.
10. A backup recording exists in case the live demo fails.

## 3. Semester scope (~200 h)

This is the realistic remaining scope. Each workstream must produce something visible in the demo.

| Workstream | Hours | Owner | Demoable output |
|---|---:|---|---|
| Frontend redesign | ~60 | Iga + Yan | Light, responsive UI matching Iga’s prototype; faster load |
| MOTIS routing backend | ~60 | Roman + Yan | MOTIS client, updated GTFS/RT, route quality benchmark |
| Delay backend | ~45 | Yan + Roman | Hosted LightGBM prediction API + dashboard |
| Local preferences | ~10 | Iga + Yan | Theme/mode preferences saved locally |
| Finish and package | ~25 | all | Demo, tests, CI, docs, report, presentation |
| **Total** | **~200** | | |

### 3.1 Frontend redesign

Use Iga’s prototype as the target, but keep the existing vanilla JS/Vite stack.

- Light theme by default, dark theme optional.
- Responsive desktop and mobile layout.
- Sidebar, mode tabs, route cards, MEVO markers, and route-detail view.
- Performance work: lazy-load shapes, cluster or limit map markers, remove unused code, keep the initial bundle small.
- Do not rebuild the app in a new framework.

### 3.2 Routing backend

Both engines were measured on a Tri-City extract (`18.35,54.25,18.75,54.55`).

| Metric | GraphHopper | MOTIS |
|---|---:|---:|
| Import peak RSS | 4.53 GiB | 0.79 GiB |
| Server idle RSS | 2.29 GiB | 65–78 MB |
| Server after PT load | 2.84 GiB | 82–95 MB |
| Import time | 38 s | 4 s |
| Route query | foot/bike/PT 200 | walk/bike/PT 200 |

GraphHopper's 4–6 GB is mostly **import** memory. With a Tri-City extract, `MMAP`, no CH/LM, no elevation, and `-Xmx2g`, the server runs at ~2.3 GiB idle and ~2.8 GiB under PT load. Trimming GTFS to the bbox reduces the graph to ~730 MB and RSS to ~2.0 GiB at `-Xmx1536m`.

**Decision: switch to MOTIS.** The memory difference is decisive: ~0.8 GB import and ~0.1 GB runtime versus 4.5 GB import and ~2.5 GB runtime. A full test with current data confirmed it:

| Full MOTIS test (Nov 2026) | Result |
|---|---:|
| Import | 3.52 s, 842 MB peak |
| Data dir | 151 MB |
| Server idle | 107.5 MB |
| Server after queries | 175 MB, stable |
| Transit / bike / walk / multimodal | all HTTP 200 |
| Gdańsk GTFS-RT | 250/250 entities matched, `realTime: true` |
| MEVO GBFS | works with official feed + `Client-Identifier` |

The cheap import is a major advantage: refreshing GTFS and rebuilding the MOTIS graph takes seconds, so a scheduled data-refresh job is practical.

MOTIS migration tasks:

- add a `src/routing/motis.js` client for `/api/v6/plan`;
- map MOTIS itineraries/legs into the existing route model;
- keep GTFS shapes or use MOTIS geometry;
- configure GTFS-RT trip updates;
- use the official MEVO GBFS feed (`https://gbfs.urbansharing.com/rowermevo.pl/gbfs.json` + `Client-Identifier`); the old `mevo-middleware.fly.dev` no longer resolves;
- add a daily/weekly GTFS refresh + MOTIS re-import job;
- keep GraphHopper/BRouter as a bike-quality fallback if needed.

Data caveats:

- Gdańsk GTFS is a 15-day feed (expires 2026-11-25), so a refresh job is mandatory for the January demo;
- Polregio is taken from the unified Polish trains feed; no current Polregio-only official feed was found;
- GTFS-RT currently covers Gdańsk only; SKM/Gdynia/Polregio show `realTime: false`.

**Bike-quality benchmark (15 Tri-City ODs):**

- MOTIS returned a direct bike route for all 15, including the 1.59 km Gdańsk Główny → Stare Miasto route.
- Distance is competitive: median MOTIS/best = **1.00**, 12/15 within 2 %, 14/15 within 8 %.
- One hard failure: Gdańsk Główny → Brzeźno is **11.24 km vs 7.38–8.10 km** (+52 %), with a ~4 km out-and-back loop and 3.9 km unpaved, including 2.0 km of sand. GraphHopper, BRouter, and Google route directly.
- Aggregate mix: MOTIS **82 % cycle / 5 % major / 5 % unpaved**; GraphHopper 79/4/1; BRouter trekking 79/2/3. Excluding Brzeźno, MOTIS is 80/5/2.3 — essentially BRouter trekking.
- Weaknesses: permissive surface weighting, no turn-by-turn instructions, no elevation model, no explicit signal cost, and conservative ETAs (~8–12 % slower than Google/GH). Walk ETAs are 15–18 % longer.

**Decision: MOTIS-only for the semester, with guardrails.** Keep GraphHopper/BRouter as a fallback if the demo needs turn-by-turn, hill-aware bike routing, or consistently clean surfaces.

Guardrails:

- use `maxMatchingDistance=250`;
- post-filter routes with >10 % unpaved or obvious sand/loops;
- handle pedestrian-only destinations explicitly;
- label bike routing as beta in the UI.

Shared task: **refresh the GTFS feeds**. The current feeds cover March 2026 and are expired for a November demo; route queries otherwise return walk-only.

### 3.3 Delay backend

The neural network is not the winner. Independent validation (November 2026) confirmed the LightGBM result:

| Evaluation window | LightGBM MAE | ZTM MAE | Gain |
|---|---:|---:|---:|
| Published holdout (21–29 Apr) | 64.49 s | 115.12 s | 50.63 s (44.0 %) |
| Newest slice (1–7 May) | 62.47 s | 119.23 s | 56.76 s (47.6 %) |
| Retrained through 29 Apr | 63.58 s | 109.70 s | 46.12 s (42.0 %) |

The old 64.35 s vs 99.71 s figure came from a 700k-row March sample with a leaky snapshot split; it should not be the headline.

**Latest window (25 Oct–1 Nov 2026):**

| Metric | LightGBM | ZTM |
|---|---:|---:|
| MAE | **67.51 s** | 90.03 s |
| RMSE | 121.09 | 151.65 |
| Route wins | **67/89** | 22 losses |

- Relative gain is 25.0 %, lower than May because ZTM itself improved from 119.2 s to 90.0 s.
- The model loses at **0–5 min** by 2.42 s, but wins at 5–15 (+14.28 s) and 15–30 (+35.05 s).
- `obs_total` skew is small in the October regime (+0.75 s) because there are few >30 min leads; at long leads it is large (May online ~86 s). Retraining with the online definition or dropping `obs_total` gives ~58 s on May and ~59.5 s on October.
- Live predictor is healthy: 2,212–2,396 predictions, 63 routes, sane model-vs-ZTM divergence. But the collector now writes every 5 min, so predictions refresh every ~5 min instead of 60 s.

**Recommendation: shadow/limited hosting now, not primary.**

- Gate lead times <5 min and the worst routes to ZTM: 131, 307, 256, 179, 269, 176, 166, 213, 123, 911.
- Restore the 90 s collector cadence.
- Retrain on recent data with the online `obs_total` definition, or drop `obs_total`.
- Then promote route by route.

This is a strong backend deliverable and fits the “better than official” story without training a new model family.

### 3.4 Local preferences

Do not build accounts. Use `localStorage` for:

- light/dark/auto theme;
- default mode (MEVO/Walk/Transit);
- “Own bike” default;
- home/work locations.

Call it **local preferences**, not accounts. Cookies are only needed if the server must read the preference. Cross-device accounts are out of scope.

### 3.5 Finish and package

- Merge PR #3 and remove the random mock fallback.
- Show “availability unknown” honestly when the feed fails.
- Keep the transit-stop layer working from the bundled snapshot.
- Add a clear “routing unavailable” message.
- Add a one-command local demo.
- Add the build step to CI and keep tests green.
- Update report, README, docs, and presentation.

## 4. What we will not do

- No native mobile app; the Figma design is a responsive web redesign.
- No e-scooter support. Dott’s GBFS API is private/authenticated and the Gdańsk feed returns 404.
- No accounts, password changes, car mode, or turn-by-turn navigation.
- No new neural-network research; LightGBM is the model.
- No new transit operators or architecture rewrite.
- No production SLA for the external backends.

## 5. Why this is enough for grading

The course guide values a professionally managed project over a chaotic “finished” product. This target gives:

- a working demo;
- visible task-board history;
- branches, PRs, reviews, and commits from all three members;
- automated tests and CI;
- technical documentation;
- a final report and presentation.

The existing technical work plus this semester’s finishing work covers the project scope. Track the actual hours on the board rather than inventing new features to fill them.

## 6. Deadline and checkpoints

| Checkpoint | Date |
|---|---|
| End goal agreed; board cleaned; tickets created | 17 Nov 2026 |
| PR #3 merged; local demo running; GraphHopper memory baseline measured | 24 Nov 2026 |
| MEVO availability and stops verified; Figma implementation started | 1 Dec 2026 |
| Redesigned layout/theme complete; routing spike decision (keep GH or MOTIS) | 8 Dec 2026 |
| Hosted delay API working; route cards integrated | 15 Dec 2026 |
| Tests, CI, docs complete | 22 Dec 2026 |
| Winter break / buffer | 23 Dec–3 Jan |
| QA, screenshots, slides | 10 Jan 2027 |
| **Feature freeze** | 11 Jan 2027 |
| **Code freeze** | 15 Jan 2027 |
| Report/docs freeze | 20 Jan 2027 |
| Rehearsal | 20–21 Jan 2027 |
| **Presentation and submission** | 22 Jan 2027 |

If the real deadline is earlier, drop the UI polish first and keep the demo, report, and process evidence.

## 7. Trello cleanup

Target lists: **Backlog → This Sprint → In Progress → Review → Done → Icebox**.

Immediate moves:

- Move **documentation!!!!**, **tests**, and **ci/cd github actions** from Backlog to **This Sprint**.
- Merge PR #3, then move **check available mevo bikes** to **Done**.
- Split **web page redesign** into implementation tickets: layout, light/dark theme, route cards, mobile, performance.
- Verify **delay prediction**, then move it to **Review/Done**; add the hosted API as a new ticket.
- Move **User accounts?** to **Icebox**; add a small **local preferences** ticket instead.
- Archive **merito lab backend wm** if it is unrelated.
- Add tickets for: local demo, routing memory spike, MOTIS fallback spike, hosted delay API, error states, report, technical docs, presentation, rehearsal.

Every card needs an owner, estimate, acceptance criteria, and a linked PR or artifact.

## 8. Success checklist

- [ ] One-command local demo
- [ ] Redesigned light UI on desktop and mobile
- [ ] Route search works for a fixed A→B
- [ ] Transit, MEVO, and own-bike results visible
- [ ] MEVO availability honest
- [ ] Delay dashboard loads
- [ ] Hosted LightGBM prediction API responds
- [ ] Local preferences persist theme/mode
- [ ] Tests and build pass
- [ ] CI runs on PRs
- [ ] Report updated
- [ ] Technical docs committed
- [ ] Presentation and backup recording ready
- [ ] All three members have visible commits, PRs, and reviews
- [ ] Full rehearsal completed
