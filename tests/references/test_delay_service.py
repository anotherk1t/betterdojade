import gzip
import json
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock, patch

from delay_service import Store, make_handler, normalize_delay
from predictor import DelayPredictor


NOW = 1_800_000_000


def departure(delay=0, minutes=10, **fields):
    when = datetime.fromtimestamp(NOW + minutes * 60, timezone.utc)
    return {
        'status': 'REALTIME', 'trip': 7, 'routeShortName': '132',
        'theoreticalTime': when.isoformat(), 'headsign': 'Station',
        'delayInSeconds': delay, **fields,
    }


class DelayServiceTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)
        self.store = Store(directory.name, Mock())
        self.enterContext(patch('delay_service.time.time', return_value=NOW))
        self.stops = self.enterContext(patch('delay_service.urllib.request.urlopen', side_effect=TimeoutError))

    def snapshot(self, timestamp, *rows, compressed=False):
        data = json.dumps({'12': {'departures': rows}}).encode()
        path = self.path / f'departures_{timestamp * 1000}.json'
        if compressed:
            path = path.with_suffix('.json.gz')
            data = gzip.compress(data)
        path.write_bytes(data)
        return path

    def test_midnight_and_invalid_offsets(self):
        for raw, expected in [('86430', 30), (-86430, -30), (86390, -10),
                              (0, 0), (99999, None), (None, None), ('late', None)]:
            with self.subTest(raw=raw):
                self.assertEqual(normalize_delay(raw), expected)

    def test_ingestion_filters_unusable_departures_before_inference(self):
        self.snapshot(NOW, departure(status='SCHEDULED'), departure(routeShortName='unknown'),
                      departure(None), departure('late'), departure(-1201), departure(3601),
                      departure(trip=None), departure(theoreticalTime='bad'),
                      departure(minutes=-1), departure(minutes=61), departure(-1200))
        self.store.update_once()
        self.assertEqual(len(self.store.events), 1)
        self.assertEqual(next(iter(self.store.events.values()))['hist'], [(NOW, -1200)])
        self.store.pred.predict.assert_not_called()
        self.assertEqual(self.store.get()['predictions'], [])

    def test_missing_corrupt_and_repeated_snapshots_preserve_last_good_result(self):
        self.store.update_once()
        self.assertEqual(self.store.last_file_ts, 0)
        self.snapshot(NOW - 60, departure(10))
        self.store.update_once()
        previous = self.store.get()
        self.store.update_once()
        self.snapshot(NOW).write_text('{')
        self.store.update_once()
        self.assertIs(self.store.get(), previous)
        self.assertEqual(self.store.last_file_ts, NOW - 60)
        self.store.pred.predict.assert_not_called()
        self.snapshot(NOW, departure(0))
        self.store.pred.predict.return_value = {
            'lead_time_min': 10, 'ztm_delay_s': 0, 'model_final_s': -70,
            'divergence_s': -70, 'gated': False,
        }
        self.store.update_once()
        self.store.pred.predict.assert_called_once_with(
            '132', '12', '', 'Station', [(NOW - 60, 10), (NOW, 0)], NOW + 600,
            snapshot_ts=NOW, ztm_delay=0,
        )
        self.assertEqual(self.store.get()['count'], 1)

    def test_stop_names_are_cached_and_reused_after_a_failure(self):
        self.stops.side_effect = None
        response = self.stops.return_value.__enter__.return_value
        response.read.return_value = b'{"stops":[{"stopId":12,"stopName":"Port","stopCode":"04"}]}'
        self.store.load_stops()
        self.store.load_stops()
        self.stops.assert_called_once()
        self.store.stops_date = None
        response.read.return_value = b'{'
        self.store.load_stops()
        self.assertEqual(self.store.stop_names, {'12': 'Port 04'})

    def test_warm_start_and_http_contract_during_stop_feed_outage(self):
        self.snapshot(NOW - 900, departure(minutes=-6))
        self.snapshot(NOW - 120).write_text('{')
        for timestamp in (NOW, NOW - 60):
            self.snapshot(timestamp, departure(0), departure(-90, 2, routeShortName='N16'),
                          compressed=timestamp == NOW)
        self.store.pred = DelayPredictor(str(Path(__file__).parent / 'model'))
        with patch.object(self.store.pred.booster, 'predict', return_value=[80.4]):
            self.store.prime()
        self.stops.assert_called_once()
        server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(self.store))
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)

        def get(path, status, cache):
            connection = HTTPConnection(*server.server_address, timeout=3)
            self.addCleanup(connection.close)
            connection.request('GET', path)
            response = connection.getresponse()
            self.assertEqual(response.status, status)
            self.assertEqual(response.getheader('Content-Type'), 'application/json')
            self.assertEqual(response.getheader('Access-Control-Allow-Origin'), '*')
            self.assertEqual(response.getheader('Cache-Control'), cache)
            return json.loads(response.read())

        self.assertEqual(get('/healthz', 200, 'public, max-age=10'),
                         {'ok': True, 'events': 2, 'count': 2, 'last_snapshot': NOW})
        result = get('/predictions', 200, 'public, max-age=60')
        self.assertEqual((result['generated'], result['count']), (NOW, 2))
        early, late = result['predictions']
        self.assertEqual(early, {
            'route': 'N16', 'stop_id': '12', 'stop_name': '12', 'headsign': 'Station',
            'lead_time_min': 2, 'ztm_delay_s': -90, 'model_final_s': -90,
            'divergence_s': 0, 'gated': True,
        })
        self.assertFalse(late['gated'])
        self.assertEqual((late['ztm_delay_s'], late['model_final_s'], late['divergence_s']), (0, 80, 80))
        self.assertEqual(get('/unknown', 404, 'no-store'), {'error': 'not found'})

    def test_short_history_and_gate_boundaries(self):
        predictor = DelayPredictor(str(Path(__file__).parent / 'model'))
        with patch.object(predictor.booster, 'predict', return_value=[42]):
            for delay in (-1201, -1200, 1200, 1201):
                with self.subTest(delay=delay):
                    result = predictor.predict('132', '12', '', 'Station',
                                               [(NOW - 10, 0), (NOW, delay)], NOW + 60)
                    gated = abs(delay) > 1200
                    self.assertEqual(result['gated'], gated)
                    self.assertEqual(result['model_final_s'], delay if gated else 42)
                    self.assertEqual(result['divergence_s'], result['model_final_s'] - delay)
