#!/usr/bin/env python3
"""Smoke tests for the serving wrapper. Run with:
    python3 -m unittest services.delay.test_predictor
or:
    python3 services/delay/test_predictor.py
"""
import os
import unittest

from predictor import DelayPredictor


class DelayPredictorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        model_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'model')
        cls.predictor = DelayPredictor(model_dir)
        cls.now = 1_794_000_000.0
        cls.history = [
            (cls.now - 600, 120.0),
            (cls.now - 300, 180.0),
            (cls.now, 240.0),
        ]

    def test_predicts_finite_value(self):
        result = self.predictor.predict(
            '132', '1234', '132-01', 'Dworzec Główny',
            self.history, self.now + 900, ztm_delay=240.0,
        )
        self.assertTrue(abs(result['model_final_s']) < 3600)
        self.assertAlmostEqual(result['lead_time_min'], 15.0, places=1)
        self.assertEqual(result['ztm_delay_s'], 240.0)

    def test_route_gate(self):
        result = self.predictor.predict(
            '131', '1234', '131-01', 'Dworzec Główny',
            self.history, self.now + 900, ztm_delay=240.0,
        )
        self.assertTrue(result['gated'])
        self.assertEqual(result['model_final_s'], 240.0)

    def test_extreme_delay_gate(self):
        result = self.predictor.predict(
            '132', '1234', '132-01', 'Dworzec Główny',
            self.history, self.now + 900, ztm_delay=1500.0,
        )
        self.assertTrue(result['gated'])
        self.assertEqual(result['model_final_s'], 1500.0)

    def test_requires_history(self):
        with self.assertRaises(ValueError):
            self.predictor.predict(
                '132', '1234', '132-01', 'Dworzec Główny',
                [(self.now, 120.0)], self.now + 900,
            )


if __name__ == '__main__':
    unittest.main()
