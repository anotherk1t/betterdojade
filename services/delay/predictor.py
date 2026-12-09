#!/usr/bin/env python3
"""Serving wrapper for the 38-feature LightGBM delay model.

The model expects the feature order in ``model/training_config.json`` and the
priors in ``model/priors.npz``.  History entries are ``(snapshot_ts, delay)``
tuples ordered oldest to newest.
"""
from __future__ import annotations

import json
import math
import os
from datetime import datetime, timezone

import numpy as np
import lightgbm as lgb

GATE_DELAY_S = 1200.0


class DelayPredictor:
    def __init__(self, model_dir: str):
        self.model_dir = model_dir
        with open(os.path.join(model_dir, 'training_config.json'), encoding='utf-8') as fh:
            self.meta = json.load(fh)
        self.feats = list(self.meta['features'])
        if int(self.meta.get('n_features', len(self.feats))) != len(self.feats):
            raise ValueError('training_config n_features does not match features list')

        self.booster = lgb.Booster(model_file=os.path.join(model_dir, 'delay_l1_model.txt'))
        if len(self.booster.feature_name()) != len(self.feats):
            raise ValueError(
                f'booster expects {len(self.booster.feature_name())} features, '
                f'training_config lists {len(self.feats)}'
            )

        with open(os.path.join(model_dir, 'vocab.json'), encoding='utf-8') as fh:
            vocab = json.load(fh)
        self.encoders = vocab['encoders']
        self.unk = vocab['unk_index']

        with np.load(os.path.join(model_dir, 'priors.npz')) as z:
            self.priors = {k: z[k] for k in z.files}

        with open(os.path.join(model_dir, 'gate_routes.json'), encoding='utf-8') as fh:
            gates = json.load(fh)
        self.gate_routes = {str(r) for r in gates.get('routes', [])}

    def _code(self, col: str, value) -> int:
        return int(self.encoders[col].get(str(value), self.unk[col]))

    @staticmethod
    def _clip(value: float, low: float, high: float) -> float:
        return max(low, min(high, value))

    def _feature_row(self, route, stop_id, vsvc, headsign, history, theo_ts, snapshot_ts):
        cur = float(history[-1][1])
        prev1 = float(history[-2][1]) if len(history) >= 2 else cur
        prev2 = float(history[-3][1]) if len(history) >= 3 else prev1
        last3 = [float(d) for _, d in history[-3:]]
        last5 = [float(d) for _, d in history[-5:]]

        lead = self._clip((theo_ts - snapshot_ts) / 60.0, 0.0, 60.0)
        lead_bucket = 0 if lead < 5.0 else 1 if lead < 15.0 else 2 if lead < 30.0 else 3
        obs_span = max(0.0, (snapshot_ts - float(history[0][0])) / 60.0)
        if obs_span > 0.5:
            trend = self._clip((cur - float(history[0][1])) / max(obs_span, 0.5), -30.0, 30.0)
        else:
            trend = 0.0

        dt = datetime.fromtimestamp(snapshot_ts, tz=timezone.utc)
        hour, dow = dt.hour, dt.weekday()
        route_code = self._code('route', route)
        stop_code = self._code('stop_id', stop_id)
        vsvc_code = self._code('vehicle_service', vsvc)
        headsign_code = self._code('headsign', headsign)

        route_i = min(route_code, len(self.priors['route_mean_target']) - 1)
        stop_i = min(stop_code, len(self.priors['stop_mean_target']) - 1)
        vsvc_i = min(vsvc_code, len(self.priors['vsvc_mean_corr']) - 1)

        route_mean_current = float(self.priors['route_mean_current'][route_i])
        route_mean_corr = float(self.priors['route_mean_corr'][route_i])
        stop_mean_corr = float(self.priors['stop_mean_corr'][stop_i])
        hist_mean3 = float(np.mean(last3))
        hist_mean5 = float(np.mean(last5))

        values = {
            'route': route_code,
            'stop': stop_code,
            'vsvc': vsvc_code,
            'headsign': headsign_code,
            'lead_min': lead,
            'hour': hour,
            'dow': dow,
            'hour_sin': math.sin(2 * math.pi * hour / 24),
            'hour_cos': math.cos(2 * math.pi * hour / 24),
            'dow_sin': math.sin(2 * math.pi * dow / 7),
            'dow_cos': math.cos(2 * math.pi * dow / 7),
            'current_delay': cur,
            'prev1': prev1,
            'prev2': prev2,
            'delta_prev1': cur - prev1,
            'delta_prev2': prev1 - prev2,
            'hist_mean3': hist_mean3,
            'hist_std3': float(np.std(last3)) if len(last3) > 1 else 0.0,
            'obs_index': len(history) - 1,
            'hist_mean5': hist_mean5,
            'hist_std5': float(np.std(last5)) if len(last5) > 1 else 0.0,
            'obs_span_min': obs_span,
            'trend_per_min': trend,
            'lead_bucket': lead_bucket,
            'route_mean_target': float(self.priors['route_mean_target'][route_i]),
            'route_mean_corr': route_mean_corr,
            'route_mean_current': route_mean_current,
            'stop_mean_target': float(self.priors['stop_mean_target'][stop_i]),
            'stop_mean_corr': stop_mean_corr,
            'stop_std_target': float(self.priors['stop_std_target'][stop_i]),
            'vsvc_mean_corr': float(self.priors['vsvc_mean_corr'][vsvc_i]),
            'route_bucket_corr': float(self.priors['route_bucket_corr'][route_i, lead_bucket]),
            'global_bucket_corr': float(self.priors['global_bucket_corr'][lead_bucket]),
            'current_minus_route_mean': cur - route_mean_current,
            'current_plus_trend': cur + trend * lead,
            'hist_mean3_plus_trend': hist_mean3 + trend * lead,
            'route_corr_lead': route_mean_corr * min(lead, 30.0) / 30.0,
            'stop_corr_lead': stop_mean_corr * min(lead, 30.0) / 30.0,
        }

        return np.array([[values[f] for f in self.feats]], dtype=np.float32), lead

    def predict(self, route, stop_id, vsvc, headsign, history, theo_ts, *, snapshot_ts=None, ztm_delay=None):
        """Predict final delay for one upcoming departure.

        ``history`` is ordered oldest→newest and contains (snapshot_ts, delay).
        """
        if len(history) < 2:
            raise ValueError('need at least two observations')
        snapshot_ts = float(snapshot_ts if snapshot_ts is not None else history[-1][0])
        x, lead = self._feature_row(route, stop_id, vsvc, headsign, history, theo_ts, snapshot_ts)
        model_final = float(self.booster.predict(x)[0])
        ztm = float(ztm_delay if ztm_delay is not None else history[-1][1])
        gated = str(route) in self.gate_routes or abs(ztm) > GATE_DELAY_S
        if gated:
            model_final = ztm
        return {
            'model_final_s': model_final,
            'ztm_delay_s': ztm,
            'divergence_s': model_final - ztm,
            'gated': gated,
            'lead_time_min': lead,
            'snapshot_ts': snapshot_ts,
        }
