# Handoff

**Updated:** 30 November 2026
**Target submission:** Friday 22 January 2027
**Team:** Yan Bahrou (82091), Roman Protsenko (78551), Iga Rybak (79487)

This is the current state of the project and the shortest path to a demo-ready
release. Everything below was verified on 30 November 2026.

## 1. Status at a glance

| Area | State |
|---|---|
| Delay model | Done: 38-feature LightGBM, 56.47 s gated MAE in October |
| Delay service | Done and running on the homeserver |
| Status API and page | Done, tested, not publicly deployed |
| Dashboard wording | Fixed on the integration branch; production still serves the old page |
| Transit stops | Done: bundled snapshot replaces the CORS-blocked ZTM call |
| Demo runner | Done: `scripts/demo.sh`, `scripts/tunnel.sh` |
| Documentation | Done: architecture, data, deployment, testing, insights, seasonal, presentation |
| Report | Done, updated with MOTIS and the final model numbers |
| MOTIS client | Not done: only the handover scaffolding exists |
| Frontend redesign | Not done: only the handover scaffolding exists |
| Public backend | Broken: the delay API returns Cloudflare 530 |

## 2. Where things live

| Thing | Location |
|---|---|
| Repository | `github.com/anotherk1t/betterdojade` |
| Production site | `https://maps.anotherk1t.beer` |
| Production delays page | `https://maps.anotherk1t.beer/delays` |
| Collector and delay API | `yan@192.168.0.129`, port `8091` |
| Local MOTIS | port `8080` |
| Status API | port `8092` |

The homeserver is **data collection and the delay service only**. Training and
analysis run on the Mac.

## 3. Branches

`origin/main` is at `47c6cfa` and already contains Roman’s bike surface
guardrail (10 % unpaved filter plus a beta label).

Our work is not pushed. The complete, merged state is:

```text
integration/rc1
```

It is `origin/main` plus 114 changed files. Check the current tip with
`git log --oneline -1 integration/rc1`.

It contains `origin/main` plus all of the following, in a tested state:

| Branch | Contents | Merge order |
|---|---|---|
| `yan/delay-backend` | 38-feature serving, neutral wording, deployment, CI | 1 |
| `feat/status-page` | status API, status page, packaging, CI | 2 |
| `fix/transit-stops` | bundled stop snapshot | 3 |
| `feat/local-demo` | demo runner, tunnel script, runbook | 4 |
| `chore/docs` | docs, report, insights, seasonal analysis, presentation | 5 |

Notes:

- `fix/no-live-wording` is already contained in `yan/delay-backend`. Do not merge it separately.
- `feat/delay-model-serving` is contained in `yan/delay-backend`.
- `chore/docs-services` is contained in `chore/docs`.
- Merge branches 1–4 first, then `chore/docs` last. The only expected conflict is `public/delays.html`; keep the version from `yan/delay-backend`.
- Delete `docs/handover/yan.md` when merging; it is superseded by this document.

## 4. Verified state of `integration/rc1`

```text
Frontend tests   81 passed (10 files)
Status tests     46 passed
Predictor tests   4 passed
Production build  passes
```

Frontend tests on Node 26 need a localStorage file:

```bash
NODE_OPTIONS="--localstorage-file=$TMPDIR/bikerouter-test" npx vitest run --no-file-parallelism
```

CI uses Node 22 and does not need the workaround.

## 5. What is left, by person

### Iga — frontend redesign

Source: `iga/frontend-redesign` (one commit, handover scaffolding) and the
prototypes in `docs/design/`.

1. Port the prototype to the existing vanilla JS + Vite stack. Do not rebuild in
   a new framework.
2. Light theme by default, dark theme optional.
3. Responsive layout: sidebar, mode tabs, route cards, route details.
4. Preferences in `localStorage`; no accounts.
5. Performance: lazy-load shapes, limit markers, keep the bundle small.
6. Keep the neutral wording already on `integration/rc1` (`Vehicle Positions`,
   `Recent departures`, `updated periodically`). Do not reintroduce “Live”.

### Roman — MOTIS and MEVO

Source: `roman/motis-routing` (one commit, handover scaffolding).

1. MOTIS client in `src/routing/motis.js`, replacing the GraphHopper client for
   normal queries. Keep GraphHopper as a fallback.
2. GTFS refresh script. Gdańsk publishes a short-lived feed; see section 7.
3. MEVO GBFS live availability with the bundled snapshot as fallback and a clear
   “unknown” state.
4. Keep the bike guardrail from `47c6cfa`: `maxMatchingDistance=250`, >10 %
   unpaved filter, beta label.

### Yan — deployment and final packaging

1. Refresh the Gdańsk GTFS feed. It expires **1 December 2026**.
2. Restore the public delay API. `delays.anotherk1t.beer` returns Cloudflare
   error 1033/530; the homeserver no longer has a cloudflared binary or tunnel
   credentials.
3. Deploy the status API and page, then set `STATUS_API_URL` in production.
4. Deploy the frontend from `integration/rc1` so the neutral wording reaches
   production.
5. Retrain or re-export the model after the GTFS/feed change, then re-run the
   backtest.
6. Run the final rehearsal and record a backup.

## 6. How to run the demo

Local, all services:

```bash
python3 -m venv .venv-demo
.venv-demo/bin/pip install -r services/delay/requirements.txt
./scripts/demo.sh start --open
```

Use the homeserver backend instead of a local one:

```bash
./scripts/tunnel.sh start
DELAY_REMOTE=1 ./scripts/demo.sh start --open
```

Check everything:

```bash
./scripts/demo.sh status
./scripts/demo.sh check
```

Stop:

```bash
./scripts/demo.sh stop
./scripts/tunnel.sh stop
```

MOTIS is only started when `MOTIS_BIN` and `MOTIS_DATA` are set. See
`docs/DEMO.md` for the five-minute sequence and the fallback plan.

## 7. Data state

| Feed | Coverage | Notes |
|---|---|---|
| Departures (`.json.gz`) | 7 Mar – 1 Nov 2026, 91 s | 214,157 files, 51 GB |
| Departures (`.json`) | 11 – 30 Nov 2026, 5 min | 5,397 files, 20 days |
| GPS positions | 11 Nov – now, 5 min | |
| Alerts | 19 Mar – now, hourly | |
| GTFS-RT | 7 Mar – now, 3 min | |

**The Gdańsk GTFS feed expires on 1 December 2026.** Refresh it before any
routing demo; an expired feed produces walk-only routes.

Known gaps:

- 12 September: no departures.
- 11–13 September: 46.9 h outage.
- 1–11 November: no departure data.
- 12 November: 10.4 h gap.
- 30 November: 2.3 h gap from a homeserver reboot. Both services auto-started.

## 8. Homeserver state

Both user services are enabled and start without a login (`Linger=yes`):

```text
delay-service.service        active   8091, model services/delay/model
bikerouter-collectors.service active   departures 5 min, GTFS-RT 3 min
```

Current output: **1,647 predictions across 54 routes**, snapshot age under a
minute at check time.

To deploy an update:

```bash
rsync -a --exclude '__pycache__' services/delay/ \
  yan@192.168.0.129:/home/yan/bikerouter/services/delay/
ssh yan@192.168.0.129 'systemctl --user restart delay-service.service'
```

## 9. Production state

- `https://maps.anotherk1t.beer` returns 200 and serves the current app.
- `https://maps.anotherk1t.beer/delays` still serves the old “Live” wording.
- `https://delays.anotherk1t.beer/predictions` returns 530, so the public
  dashboard shows “feed unavailable”.

Nothing in the app or the new pages uses a visible “Live” or “real-time” claim.
The only remaining claims are in the deployed old dashboard and must be removed
by deploying `integration/rc1`.

## 10. Decisions that are settled

- **MOTIS** is the routing engine. Import 3.52 s / 842 MB; runtime 107–175 MB.
  GraphHopper stays only as a fallback.
- **No accounts.** Preferences use `localStorage`.
- **No car mode, no turn-by-turn, no e-scooters.**
- **No visible “Live” or “real-time” claims.** Use “Recent”, “Feed status”,
  “updated periodically”.
- **Commit messages and documents record only the team's own work.** No tool credits or co-author trailers.
- Delay model gates: routes `131`, `N16`, and `|ZTM| > 1200 s`.
- Training runs on the Mac. The homeserver collects data and serves predictions.

## 11. Milestones

| Date | Milestone |
|---|---|
| 1 Dec 2026 | GTFS refreshed; delay API public again |
| 8 Dec 2026 | Branches pushed and merged to `main` via PRs |
| 15 Dec 2026 | MOTIS client merged; frontend redesign merged |
| 22 Dec 2026 | Status API deployed; production wording fixed |
| 8 Jan 2027 | Feature freeze; full rehearsal |
| 15 Jan 2027 | Backup recording, report and slides final |
| 22 Jan 2027 | Submission |

## 12. First actions

1. Push `integration/rc1` for review, then open the five task PRs in the order in section 3.
2. Refresh the GTFS feed; it expires tomorrow.
3. Restore the public delay API.
4. Run `./scripts/demo.sh check` on a clean checkout of `integration/rc1`.
