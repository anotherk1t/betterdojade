# LightGBM delay model — validation on the newest homeserver data

**Date of analysis:** 2026-11-11, 13:50–14:55 UTC
**Host:** `yan@192.168.0.129` (homeserver), data under `/home/yan/bikerouter/data/`
**Model evaluated:** `/home/yan/bikerouter/data/results/gdansk_clean/tree_delay_models_dir/delay_fullhist_model.txt` (LightGBM, 500 trees, 20 features, `trained_rows=2,970,397`; the same artifact the live service loads)
**Repo status:** read-only. No files in `/Users/yan/Documents/bikerouter` were modified. Analysis scripts ran from `/tmp/delay-eval` on the homeserver; supporting outputs were copied to this report directory.

---

## Bottom line

- The newest **complete** evaluation week is **2026-10-25 00:00 → 2026-11-01 00:00 UTC** (7 days). 1 Nov is partial (00:00–05:18 UTC); **2–10 Nov are missing** because the collector was down; 11 Nov is live/partial.
- On that week (16.74 M rows, 1.01 M departure events, 6,726 parsed snapshots including a 70-min buffer):
  - **LightGBM MAE 67.51 s vs ZTM 90.03 s** → **22.51 s / 25.0 % better**.
  - RMSE 121.09 s vs 151.65 s.
  - 67 of 89 routes with ≥50 rows beat ZTM; 22 lose.
- The published May result is reproducible with the same pipeline: **May 1–7 = 62.57 s vs ZTM 119.15 s (47.5 %)**, essentially the published **62.47 s vs 119.23 s (47.6 %)**. The October absolute MAE is only **5.0 s worse** than the published 62.47 s (and **3.0 s worse** than the 64.49 s April holdout); the smaller relative gain is because **ZTM itself improved from 119.2 s to 90.0 s** in October.
- The `obs_total` train/serve skew is **small in the current feed regime** (67.51 → 68.27 s, +0.75 s) because the October feed exposes almost no >30 min leads. It is **large when long leads are present**: on May 1–7, the online definition gives **86.27 s** vs 62.57 s offline (the report’s “~86 s” caveat). Retraining with the online definition or dropping `obs_total` fixes it: May val **79.17 → 58.03 / 58.13 s**; October val **62.11 → 59.55 / 59.48 s**.
- The live service is alive and predictions look sane, but the collector now writes **every 5 min**, not the ~90 s cadence the model was trained on. The end-to-end live-regime simulation gives **81.09 s vs ZTM 112.78 s (28.1 % better)**, but ~10.8 s worse in absolute MAE than the 90 s simulation on the same 5-day window (70.31 s); part of that gap is row-mix, not pure cadence.
- **Recommendation:** keep the model in **shadow / limited hosting** now; it still beats ZTM by 25–28 %. Before promoting it as the primary estimate: (1) gate lead times <5 min and the worst routes to ZTM, (2) restore the 90 s collector cadence (or collect enough 5-min data and retrain), and (3) retrain on recent data with the online `obs_total` definition or without `obs_total`. The retrain is cheap and recovers the long-lead skew.

---

## 1. Data freshness and coverage

Snapshot at **2026-11-11 14:38 UTC**:

| Dataset | Files | Size | First file (UTC) | Latest file (UTC) | Current cadence |
|---|---:|---:|---|---|---|
| `estimations/` (`departures_*.json[.gz]`) | 214,201 | 49 GB | 2026-03-07 10:29 | 2026-11-11 14:36:44 | 5 min |
| `delays/` (`trip_updates_*.pb`) | 112,451 | 9.5 GB | 2026-03-07 09:38 | 2026-11-11 14:36:26 | 3 min |
| `alerts/` (`alerts_*.json`) | 210,988 | 837 MB | 2026-03-19 10:31 | 2026-11-11 14:36 | 5 min |
| `results/` | — | 262 MB | — | — | — |

- The historical Storage Box pull **finished during this analysis**. At 13:50 UTC the estimation directory had ~173 k files and was growing rapidly (~1.7–2.9 k files/min across the observed intervals); by 14:38 UTC the rsync process was gone and the directory had stabilized at **~214.2 k files / 49 GB** (apart from the live collector’s new snapshots). The pull filled the old Sep–Oct gap.
- Coverage is now **240 days with data**, from 2026-03-07 to 2026-11-11. The only missing dates are **2026-09-12** and **2026-11-02 … 2026-11-10**.
- The 2–10 Nov gap is a **collector outage**, not a pull artifact: the last pre-outage snapshot is 2026-11-01 05:18 UTC, and the collector resumed on 2026-11-11 12:51 UTC.
- **Newest complete week:** 2026-10-25 … 2026-10-31 (6,634 snapshots, ~946–950/day, ~90 s cadence). 24 Oct is also complete (949 snapshots), 1 Nov is partial (211), 11 Nov is live/partial (22 at the time of the count).
- The live collector was restarted at 12:51 UTC (13:51 local) on 11 Nov with the default **5-minute** interval (`scrape_estimations.py --interval 5`). Historical data is ~90 s cadence (950/day), so the current live history is **3.3× coarser** than training.

### Live service

`GET http://127.0.0.1:8091/healthz` at 14:38 UTC:

```json
{"ok": true, "events": 3267, "count": 2212, "last_snapshot": 1794407804.965}
```

- `last_snapshot` = 2026-11-11 14:36:44 UTC; `/predictions` generated 14:37:16 UTC.
- Counts observed during the analysis: 2,212–2,396 predictions, 3,267–3,479 events, 63 routes, 32–36 gated rows, lead times 0.0–24.4 min.
- The service polls every 60 s, but it only rebuilds when a new departures file appears. Because the collector writes every 5 min, **the served predictions refresh every ~5 min, not every 60 s**. At 14:21:55 the served snapshot was 5.0 min old; at 14:38 it was 0.9 min old; at 14:42 it was 5.2 min old again. `Cache-Control: max-age=60` can add up to another minute at the edge/client.
- No empty payloads, missing fields, or exact duplicate rows were found in the samples. `count == len(predictions)` in every sample.

---

## 2. Evaluation method

- **Window:** `2026-10-25T00:00:00Z` → `2026-11-01T00:00:00Z` (7.00 days).
- **Parsed:** 6,726 departure snapshots in the window plus a 70-min buffer on each side, so events departing near the boundaries have complete histories and a final observation.
- **Filtering (same as training):** `status == REALTIME`; route in the Gdańsk route set; normalized delay in `[-1200, 3600]` s; `0 ≤ theoreticalTime − snapshotTime ≤ 3600` s; event key = `(trip, stop_id, theoreticalTime)`; at least 2 observations per event.
- **Target:** final observed delay of the event (last observation before departure), exactly as in training.
- **Features:** the 20 features from `tree_delay_encoders.json` (`route_enc`, `stop_id_enc`, `vehicle_service_enc`, `headsign_enc`, lead time, hour/dow + cyclic, current/prev1/prev2 delay, deltas, rolling mean/std, `obs_index`, `obs_total`). Categorical values use the **saved encoders**; unseen values map to the saved `unk` index.
- **Baseline:** ZTM passthrough = `current_delay` at the same row.
- **No retraining** for the headline. The retrain experiments are clearly marked as supplementary.
- **Rows, not independent events:** 16.74 M rows come from 1.01 M events (~16.5 rows/event). MAE/RMSE are row-weighted, matching the training and published backtest method. Route tables count rows.
- **Pipeline sanity check:** the same script on **May 1–7** gives 62.57 s vs 119.15 s, reproducing the published 62.47 s vs 119.23 s. This confirms the October numbers are a data-regime difference, not an evaluation bug.

### Unknown-category rates (October window)

| Feature | Unknown rows | Share |
|---|---:|---:|
| route | 0 / 16,740,957 | 0.00 % |
| stop_id | 165,457 | 0.99 % |
| vehicle_service | 897,402 | 5.36 % |
| headsign | 365,163 | 2.18 % |

The 5.36 % unknown `vehicle_service` rate is the clearest sign that the saved encoders are stale; a retrain should refresh them.

---

## 3. Headline results

| Evaluation | Rows | LightGBM MAE | ZTM MAE | Gain vs ZTM | LightGBM RMSE | ZTM RMSE |
|---|---:|---:|---:|---:|---:|---:|
| **Oct 25–31, offline `obs_total`** | 16,740,957 | **67.51 s** | **90.03 s** | **+22.51 s (25.0 %)** | 121.09 s | 151.65 s |
| Oct 25–31, online `obs_total` | 16,740,957 | 68.27 s | 90.03 s | +21.76 s (24.2 %) | 121.72 s | 151.65 s |
| Oct 27–31, 90 s cadence | 12,534,600 | 70.31 s | 93.18 s | +22.87 s (24.5 %) | 126.28 s | 156.29 s |
| Oct 27–31, 5-min cadence + 60 s latency | 2,718,059 | 81.09 s | 112.78 s | +31.69 s (28.1 %) | 142.75 s | 181.10 s |
| **May 1–7 reproduction (pipeline check)** | 22,047,451 | **62.57 s** | **119.15 s** | **+56.58 s (47.5 %)** | 106.00 s | 181.61 s |
| May 1–7, online `obs_total` | 22,047,451 | 86.27 s | 119.15 s | +32.88 s (27.6 %) | 140.00 s | 181.61 s |
| *Published 21–29 Apr holdout* | — | *64.49 s* | *115.12 s* | *+50.63 s (44.0 %)* | — | — |
| *Published 1–7 May* | — | *62.47 s* | *119.23 s* | *+56.76 s (47.6 %)* | — | — |

**Interpretation.** The model’s absolute MAE on the newest week (67.51 s) is close to the published May result (62.47 s) — only 5.0 s worse — and 3.0 s worse than the 64.49 s April holdout. The relative gain is smaller because **ZTM’s own MAE fell from 119.15 s in May to 90.03 s in October**. In other words, the model did not collapse; the baseline got better. The model still wins clearly overall, but the value proposition is now “25 % better than ZTM”, not “45–48 % better”. Note that the exported model may have been trained through May, so the May row is a pipeline/artifact check; the April holdout and October are the cleaner out-of-time references.

Bias: the model under-predicts by 16.48 s on average; ZTM under-predicts by 46.00 s. The model’s negative bias is much smaller, which is consistent with it correcting part of ZTM’s systematic under-estimation.

*Footnote on the April holdout.* An additional 9-day run over 2026-04-21 … 2026-04-29 (30.78 M rows, 1.31 M events) gave **62.53 s vs ZTM 121.96 s**. That is close to, but not identical to, the published **64.49 s vs 115.12 s**. The exact April holdout boundaries/sampling are not documented in the artifact, and the 9-day window includes 29 April; the May 1–7 run matched the published number to 0.1 s, so the pipeline itself is validated. The April run is therefore reported as a sanity check, not as an exact reproduction.

---

## 4. Lead-time buckets

### October 25–31 (offline `obs_total`)

| Lead bucket | Rows | LightGBM MAE | ZTM MAE | Gain | Share of rows |
|---|---:|---:|---:|---:|---:|
| 0–5 min | 2,188,832 | 35.24 s | **32.82 s** | **−2.42 s (model loses)** | 13.1 % |
| 5–15 min | 6,160,165 | **57.45 s** | 71.73 s | +14.28 s (19.9 %) | 36.8 % |
| 15–30 min | 8,390,393 | **83.29 s** | 118.35 s | +35.05 s (29.6 %) | 50.1 % |
| 30–60 min | 1,567 | **234.12 s** | 316.90 s | +82.78 s | 0.009 % |

- The model **loses at 0–5 min** by 2.42 s. That is expected: ZTM is already very good near departure, and the model adds noise. A lead-time gate (use ZTM below ~5 min) would remove this loss.
- The model wins strongly at **5–30 min**, which is the useful planning horizon.
- The 30–60 min bucket is **statistically negligible in October** (1,567 rows, 0.009 %). The feed exposed almost no >30 min departures. Do not draw conclusions from this bucket; use the May data instead.

### May 1–7 (for comparison; same model)

| Lead bucket | Rows | LightGBM offline | LightGBM online | ZTM | Offline gain |
|---|---:|---:|---:|---:|---:|
| 0–5 min | 1,971,354 | 31.66 s | 32.02 s | 36.38 s | +4.72 s |
| 5–15 min | 5,578,761 | 50.55 s | 51.97 s | 78.81 s | +28.26 s |
| 15–30 min | 7,683,671 | 68.75 s | **84.29 s** | 130.85 s | +62.10 s |
| 30–60 min | 6,813,665 | 74.40 s | **132.27 s** | 162.94 s | +88.54 s |

May has **30.9 %** of rows in the 30–60 min bucket (vs 0.009 % in October). That is exactly where the online `obs_total` approximation hurts: 15–30 min goes 68.75 → 84.29 s, and 30–60 min goes 74.40 → 132.27 s. The October feed’s ~24 min maximum lead is why the October online skew is small.

---

## 5. Route-level wins and losses (October 25–31)

89 routes have ≥50 rows. **67 win, 22 lose** (75.3 % win rate).

### Worst losses (model vs ZTM)

| Route | Rows | Model MAE | ZTM MAE | Gain |
|---|---:|---:|---:|---:|
| 131 | 33,280 | 48.33 s | 18.37 s | **−29.96 s** |
| 307 | 44,879 | 96.10 s | 68.41 s | **−27.68 s** |
| 256 | 36,911 | 91.99 s | 77.78 s | −14.21 s |
| 179 | 97,204 | 77.70 s | 68.45 s | −9.24 s |
| 269 | 77,118 | 46.93 s | 38.19 s | −8.74 s |
| 176 | 41,846 | 40.13 s | 32.02 s | −8.12 s |
| 166 | 40,630 | 52.04 s | 44.00 s | −8.04 s |
| 213 | 108,565 | 49.56 s | 42.73 s | −6.83 s |
| 123 | 88,315 | 51.87 s | 45.42 s | −6.45 s |
| 911 | 147,627 | 54.75 s | 50.76 s | −4.00 s |

The remaining 12 losing routes are smaller losses: 118 (−3.19 s), 289 (−2.90 s), 154 (−2.54 s), T8 (−2.44 s), 255 (−2.31 s), 148 (−2.25 s), 108 (−2.02 s), 113 (−1.70 s), 295 (−1.27 s), 116 (−1.17 s), 155 (−1.11 s), 262 (−0.82 s). Full list in `oct25-31-routes.csv`.

### Best wins

| Route | Rows | Model MAE | ZTM MAE | Gain |
|---|---:|---:|---:|---:|
| N9 | 19,164 | 123.75 s | 212.95 s | +89.20 s |
| N3 | 61,366 | 96.91 s | 162.87 s | +65.96 s |
| 2 | 879,301 | 38.31 s | 97.62 s | +59.31 s |
| N1 | 65,501 | 84.26 s | 142.35 s | +58.09 s |
| 12 | 908,072 | 46.93 s | 103.57 s | +56.65 s |
| 7 | 240,059 | 46.49 s | 102.91 s | +56.42 s |
| 11 | 325,549 | 52.02 s | 105.96 s | +53.94 s |
| 6 | 684,509 | 42.14 s | 93.98 s | +51.85 s |
| 258 | 20,847 | 83.99 s | 134.29 s | +50.31 s |
| 9 | 338,827 | 62.38 s | 112.00 s | +49.61 s |

For reference, on May 1–7 the same model wins on **90 of 92** routes; only N16 (−1.29 s) and 131 (−0.62 s) lose, matching the published “91 of 92” result within rounding. The October regression is concentrated in a subset of routes, not uniform.

**Full route table:** `oct25-31-routes.csv` (and `may1-7-routes.csv`) in this directory.

---

## 6. `obs_total` train/serve skew

The model was trained with `obs_total = final number of observations for the event`. The live service only knows the **current** number (`len(hist)`, capped at 40), so it passes `obs_total = current count`. We evaluated both definitions on the same rows.

### October 25–31

| Definition | Overall MAE | 0–5 | 5–15 | 15–30 | 30–60 |
|---|---:|---:|---:|---:|---:|
| Offline final count | **67.51 s** | 35.24 | 57.45 | 83.29 | 234.12 |
| Online current count | **68.27 s** | 35.20 | 57.52 | 84.76 | 224.81 |
| Difference | **+0.75 s** | −0.04 | +0.07 | +1.47 | −9.32 |

In the current feed regime the skew is **small** (0.75 s overall). The current live feed max lead is ~24 min, so the model rarely sees the long histories where `obs_total` matters.

### May 1–7

| Definition | Overall MAE | 0–5 | 5–15 | 15–30 | 30–60 |
|---|---:|---:|---:|---:|---:|
| Offline final count | **62.57 s** | 31.66 | 50.55 | 68.75 | 74.40 |
| Online current count | **86.27 s** | 32.02 | 51.97 | 84.29 | 132.27 |
| Difference | **+23.69 s** | +0.37 | +1.42 | +15.54 | +57.87 |

This reproduces the published “live MAE rises to ~86 s” caveat. The skew is concentrated at **15–60 min leads**. If the ZTM feed returns to exposing 30–60 min departures, the current live approximation will degrade sharply.

### Retrain experiments (80/20 event split, same LightGBM params)

**October val** (Oct 30 14:24 → Nov 1 00:00 UTC; 3,069,516 rows; 1,637,880 train rows at 12 % event sampling):

| Model | Val MAE | Val ZTM MAE | Gain |
|---|---:|---:|---:|
| Existing, offline `obs_total` | 61.06 s | 83.07 s | +22.01 s |
| Existing, online `obs_total` | 62.11 s | 83.07 s | +20.96 s |
| Retrained, offline `obs_total` | **58.76 s** | 83.07 s | +24.31 s |
| Retrained, online `obs_total` | **59.55 s** | 83.07 s | +23.52 s |
| Retrained, **no `obs_total`** | **59.48 s** | 83.07 s | +23.59 s |

Retraining with the online definition recovers **2.56 s** vs the existing online model; dropping `obs_total` recovers **2.63 s**. The retrained offline model is only 0.79 s better than the retrained online model, so the online definition is nearly free once the model is trained on it.

**May val** (May 2 14:24 → May 3 00:00 UTC; 1,041,103 rows; 500,853 train rows at 12 % event sampling):

| Model | Val MAE | Val ZTM MAE | Gain |
|---|---:|---:|---:|
| Existing, offline `obs_total` | **53.37 s** | 105.33 s | +51.96 s |
| Existing, online `obs_total` | 79.17 s | 105.33 s | +26.16 s |
| Retrained, offline `obs_total` | 57.77 s | 105.33 s | +47.56 s |
| Retrained, online `obs_total` | **58.03 s** | 105.33 s | +47.30 s |
| Retrained, **no `obs_total`** | **58.13 s** | 105.33 s | +47.20 s |

Here the online fix is dramatic: **79.17 → 58.03 s** (21.14 s recovered) with the online definition, or **58.13 s** without `obs_total`. The existing offline model is better than the quick retrain (53.37 vs 57.77) because it was trained on the same May distribution; the point is that the **online** model can be brought back to the offline level with a retrain. This validates the report’s recommendation.

### 5-minute-cadence retrain (October)

A quick retrain on the **5-min-thinned** October data (246,524 train rows, 666,568 val rows) did **not** beat the existing model on the 5-min val: existing 70.72 s offline / 71.87 s online vs retrained 76.01 / 75.79 / 77.23 s. The 5-min dataset is only 4 days and the 12 % sample is small; this is inconclusive, not evidence that 5-min retraining cannot work. The cleaner fix is to **restore the 90 s collector cadence**.

---

## 7. Live predictor test

Samples at 14:01, 14:16, 14:21 and 14:37 UTC:

| Check | Result |
|---|---|
| `/healthz` | `ok: true`, 3,267–3,479 events, 2,212–2,396 predictions |
| `/predictions` fields | `route`, `headsign`, `stop_id`, `stop_name`, `lead_time_min`, `ztm_delay_s`, `model_final_s`, `divergence_s`, `gated` — all present |
| Count consistency | `count == len(predictions)` in every sample |
| Routes | 63 |
| Lead range | 0.0–24.4 min |
| Gated rows | 32–36 (1.4–1.6 %) |
| Missing / null fields | 0 |
| Exact duplicate rows | 0 |
| Model range | −149 … 3,423 s (extreme values are gated to ZTM) |
| ZTM range | −340 … 3,423 s |

Model-vs-ZTM absolute divergence (not accuracy):

| Lead bucket | n (14:16 sample) | Median | Mean | p90 |
|---|---:|---:|---:|---:|
| 0–5 min | 485 | 26 s | 31.7 s | 61 s |
| 5–15 min | 982 | 42 s | 50.0 s | 100 s |
| 15–30 min | 929 | 73 s | 89.6 s | 173 s |

The divergence grows with lead time, which is the expected behavior: near departure the model tracks ZTM; at longer horizons it deliberately disagrees. The predictions look sane, with no empty/stale-looking values, no duplicate rows, and no missing fields. The only operational issue is **refresh cadence**: because the collector writes every 5 min, the service’s snapshot can be up to ~5 min old even though it polls every 60 s. At 14:21:55 the served snapshot was 5.0 min old.

---

## 8. Caveats

1. **Out-of-time evaluation.** The exported model was trained on the April/May 2026 corpus (exact cutoff is not recorded in the artifact). October is 5+ months out of sample, so seasonal/network drift is included in the 67.51 s result. The May reproduction (62.57 s) confirms the pipeline and the model artifact, but it is **not a clean out-of-time result** if the exported model’s training window includes May; the 64.49 s April holdout and the October window are the cleaner out-of-time references.
2. **Newest complete week only.** 2–10 Nov are missing due to the collector outage. The evaluation window is 25–31 Oct; results could differ in another week. 1 Nov is partial and 11 Nov is only a few hours of live data, so neither is a complete window.
3. **Row-weighted metrics.** 16.74 M rows from 1.01 M events. Rows are highly correlated within an event; the effective sample size for event-level conclusions is ~1 M, not 16.7 M. Route tables are row-weighted, matching the published method.
4. **30–60 min bucket is tiny in October** (1,567 rows). The long-lead conclusions come from May, where 30.9 % of rows are in that bucket.
5. **The 5-min live simulation is approximate.** It thins each event history to 5-min spacing, adds 60 s of prediction latency, and drops observations at/after `now`. The row mix shifts toward longer leads (no 0–5 min rows), so the 81.09 s headline is an end-to-end live-regime estimate, not a pure cadence effect. At a given lead, the 5-min cadence costs roughly 1.5 s (15–30 min) to 4.5 s (5–15 min) in MAE.
6. **Retrain experiments are in-window 80/20 splits**, not future holdouts. They show the size of the fix, not a guaranteed production gain. The May retrain uses only 500 k rows (12 % of train events) and a 0.4-day validation slice.
7. **The 5-min retrain is inconclusive.** It used only 4 days of 5-min data and 246 k train rows; it did not beat the existing model. A larger 5-min dataset and a proper future holdout would be needed before recommending that path.
8. **Live service data is only ~2 hours old** after the 11 Nov restart. The live predictions are sane, but there is not yet enough live data to measure live accuracy directly.

---

## 9. Recommendation

**Keep the current model in shadow / limited hosting now; do not promote it as the primary estimate without gating and a retrain.** Binary answer: it is good enough to host in shadow/limited mode, but it should be retrained before being hosted as the primary predictor.

Why it is still usable:
- It beats ZTM by **25.0 %** on the newest complete week and by **28.1 %** in the live 5-min-cadence simulation.
- It wins at **5–30 min**, which is the useful planning horizon, and it wins on **67/89 routes**.
- The live predictions are structurally sound (fields, counts, ranges, no duplicates).

What must change before broad hosting:
1. **Gate short lead times.** Use ZTM below ~5 min; the model loses by 2.42 s there. This is a small, safe change.
2. **Gate the worst routes.** At minimum, route 131 (−29.96 s), 307 (−27.68 s), 256 (−14.21 s), 179 (−9.24 s), 269 (−8.74 s), 176 (−8.12 s), 166 (−8.04 s), 213 (−6.83 s), 123 (−6.45 s), 911 (−4.00 s) should fall back to ZTM until retrained. The full list is in `oct25-31-routes.csv`.
3. **Restore the 90 s collector cadence** (or 60 s) to match training. The current 5-min cadence makes the history features 3.3× coarser; the live-regime simulation is 81.09 s vs 70.31 s on the same 5-day window (partly row-mix). This is an operational fix, not a model fix.
4. **Retrain on recent data with the online `obs_total` definition, or drop `obs_total`.** The online fix is cheap and validated:
   - October val: existing online 62.11 s → retrained online 59.55 s / no `obs_total` 59.48 s.
   - May val: existing online 79.17 s → retrained online 58.03 s / no `obs_total` 58.13 s.
   Dropping `obs_total` is the simplest robust choice; it is within 0.1 s of the online definition in both experiments. Refresh the categorical encoders on the retrain (5.36 % unknown `vehicle_service`).
5. **Re-run this validation on the next complete week** once the collector has run continuously for 7 days. The current live data is too short to measure live accuracy directly.

If the requirement is “must be better than ZTM everywhere”, the current model is not there: it loses at 0–5 min and on 22/89 routes. With the gates above, the losses are contained and the model remains a clear net win. If the requirement is “best possible accuracy”, retrain first, then re-evaluate on a future week.

---

## Appendix: artifacts

| File | Description |
|---|---|
| `oct25-31-metrics.json` | Full metrics for the newest complete week (existing model, buckets, routes, retrain) |
| `oct25-31-routes.csv` | Per-route MAE/RMSE/gain for Oct 25–31 |
| `may1-7-metrics.json` | May 1–7 reproduction (62.57 s vs 119.15 s) |
| `may1-7-routes.csv` | Per-route May results |
| `apr21-29-metrics.json` | April 21–29 sanity check (62.53 s vs 121.96 s) |
| `apr21-29-routes.csv` | Per-route April results |
| `oct27-31-90s-metrics.json` | Oct 27–31 90 s-cadence comparison |
| `oct27-31-5min-metrics.json` | Oct 27–31 live 5-min-cadence simulation |
| `oct27-31-5min-retrain-metrics.json` | Quick 5-min retrain (inconclusive) |
| `may1-3-retrain-metrics.json` | May online-`obs_total` retrain validation |
| `live-predictions-1421.json`, `live-predictions-1437.json` | `/predictions` samples |
| `eval_recent.py`, `count_window.py` | Analysis scripts (also in `/tmp/delay-eval` on the homeserver) |

Remote outputs remain under `/tmp/delay-eval/out*` on the homeserver. The main bikerouter repo was not modified.
