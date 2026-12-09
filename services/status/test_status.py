#!/usr/bin/env python3
"""Unit tests for the status service.

Run from this directory with:

    python3 -m unittest test_status -v

No network access is required.
"""

import contextlib
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

import status_service as status

# Real GTFS-RT header captured from the ZTM trip-updates feed:
# protocol version "2.0", FULL_DATASET incrementality, timestamp below.
RT_FIXTURE = bytes.fromhex("0a0d0a03322e30100018f1b1e1d7061200")
RT_FIXTURE_TIMESTAMP = 1794660593


class AggregateStatusTests(unittest.TestCase):
    def test_empty_is_ok(self):
        self.assertEqual(status.aggregate_status({}), "ok")

    def test_all_ok(self):
        components = {
            "motis": {"status": "ok"},
            "gtfs": {"status": "ok"},
        }
        self.assertEqual(status.aggregate_status(components), "ok")

    def test_degraded_dominates_ok(self):
        components = {
            "motis": {"status": "ok"},
            "gtfs": {"status": "degraded"},
        }
        self.assertEqual(status.aggregate_status(components), "degraded")

    def test_down_dominates_everything(self):
        components = {
            "motis": {"status": "degraded"},
            "gtfs": {"status": "down"},
        }
        self.assertEqual(status.aggregate_status(components), "down")

    def test_unknown_status_is_down(self):
        self.assertEqual(
            status.aggregate_status({"motis": {"status": "unknown"}}), "down"
        )


class HttpHelperTests(unittest.TestCase):
    def test_request_uses_neutral_accept_header(self):
        class FakeResponse:
            status = 200
            headers = {}

            def read(self, limit):
                return b"ok"

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        with mock.patch.object(
            status.urllib.request, "urlopen", return_value=FakeResponse()
        ) as urlopen:
            code, body, _ = status._http_get("http://example.test")
        self.assertEqual((code, body), (200, b"ok"))
        request = urlopen.call_args.args[0]
        self.assertEqual(request.get_header("Accept"), "*/*")

    def test_connection_refused_detail(self):
        error = urllib.error.URLError(ConnectionRefusedError(61, "refused"))
        self.assertEqual(status._failure_detail(error), "connection refused")


class AgeThresholdTests(unittest.TestCase):
    def test_classify_age_boundaries(self):
        self.assertEqual(status.classify_age(0, 100, 200), "ok")
        self.assertEqual(status.classify_age(100, 100, 200), "ok")
        self.assertEqual(status.classify_age(101, 100, 200), "degraded")
        self.assertEqual(status.classify_age(200, 100, 200), "degraded")
        self.assertEqual(status.classify_age(201, 100, 200), "down")
        self.assertEqual(status.classify_age(None, 100, 200), "down")

    def test_gtfs_threshold_constants(self):
        self.assertEqual(status.GTFS_OK_SECONDS, 24 * 3600)
        self.assertEqual(status.GTFS_DEGRADED_SECONDS, 7 * 24 * 3600)

    def test_gtfs_rt_threshold_constants(self):
        self.assertEqual(status.GTFS_RT_OK_SECONDS, 3 * 60)
        self.assertEqual(status.GTFS_RT_DEGRADED_SECONDS, 15 * 60)


class GtfsTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)
        self.now = 1_800_000_000.0
        self.addCleanup(self.tempdir.cleanup)

    def _zip(self, name, age_seconds):
        path = self.root / name
        path.write_bytes(b"PK\x05\x06" + b"\x00" * 18)
        mtime = self.now - age_seconds
        os.utime(path, (mtime, mtime))
        return path

    def test_fresh_archive_is_ok(self):
        self._zip("gdansk.zip", 3 * 3600)
        result = status.check_gtfs(str(self.root), now=self.now)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["age_hours"], 3.0)
        self.assertEqual(
            result["last_modified"], status.iso_utc(self.now - 3 * 3600)
        )

    def test_uses_newest_zip(self):
        self._zip("old.zip", 3 * 86400)
        self._zip("new.zip", 2 * 3600)
        (self.root / "readme.txt").write_text("not a feed")
        result = status.check_gtfs(str(self.root), now=self.now)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["age_hours"], 2.0)

    def test_day_old_archive_is_ok(self):
        self._zip("gdansk.zip", 24 * 3600)
        result = status.check_gtfs(str(self.root), now=self.now)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["age_hours"], 24.0)

    def test_two_day_old_archive_is_degraded(self):
        self._zip("gdansk.zip", 48 * 3600)
        result = status.check_gtfs(str(self.root), now=self.now)
        self.assertEqual(result["status"], "degraded")

    def test_week_old_archive_is_down(self):
        self._zip("gdansk.zip", 8 * 86400)
        result = status.check_gtfs(str(self.root), now=self.now)
        self.assertEqual(result["status"], "down")

    def test_missing_directory_is_down(self):
        result = status.check_gtfs(str(self.root / "missing"), now=self.now)
        self.assertEqual(result["status"], "down")
        self.assertIsNone(result["last_modified"])
        self.assertIsNone(result["age_hours"])

    def test_empty_directory_is_down(self):
        result = status.check_gtfs(str(self.root), now=self.now)
        self.assertEqual(result["status"], "down")
        self.assertIsNone(result["age_hours"])


class GtfsRtTests(unittest.TestCase):
    def test_parses_header_timestamp(self):
        self.assertEqual(
            status.parse_feed_header_timestamp(RT_FIXTURE),
            RT_FIXTURE_TIMESTAMP,
        )

    def test_parser_skips_leading_entity(self):
        entity = b"\x12\x03\x0a\x01x"
        self.assertEqual(
            status.parse_feed_header_timestamp(entity + RT_FIXTURE),
            RT_FIXTURE_TIMESTAMP,
        )

    def test_parser_rejects_truncated_payload(self):
        self.assertIsNone(status.parse_feed_header_timestamp(b""))
        self.assertIsNone(status.parse_feed_header_timestamp(b"\x0a\x20\x00"))

    def test_fresh_feed_is_ok(self):
        now = RT_FIXTURE_TIMESTAMP + 42
        with mock.patch.object(
            status, "_http_get", return_value=(200, RT_FIXTURE, {})
        ):
            result = status.check_gtfs_rt("http://example.test/rt", now=now)
        self.assertEqual(result, {"status": "ok", "age_seconds": 42})

    def test_ten_minute_old_feed_is_degraded(self):
        now = RT_FIXTURE_TIMESTAMP + 600
        with mock.patch.object(
            status, "_http_get", return_value=(200, RT_FIXTURE, {})
        ):
            result = status.check_gtfs_rt("http://example.test/rt", now=now)
        self.assertEqual(result["status"], "degraded")
        self.assertEqual(result["age_seconds"], 600)

    def test_very_old_feed_is_down(self):
        now = RT_FIXTURE_TIMESTAMP + 3600
        with mock.patch.object(
            status, "_http_get", return_value=(200, RT_FIXTURE, {})
        ):
            result = status.check_gtfs_rt("http://example.test/rt", now=now)
        self.assertEqual(result["status"], "down")

    def test_invalid_payload_is_down(self):
        with mock.patch.object(
            status, "_http_get", return_value=(200, b"\x00\x01", {})
        ):
            result = status.check_gtfs_rt(
                "http://example.test/rt", now=RT_FIXTURE_TIMESTAMP
            )
        self.assertEqual(result, {"status": "down", "age_seconds": None})

    def test_network_error_is_down(self):
        with mock.patch.object(
            status, "_http_get", side_effect=urllib.error.URLError("refused")
        ):
            result = status.check_gtfs_rt(
                "http://example.test/rt", now=RT_FIXTURE_TIMESTAMP
            )
        self.assertEqual(result["status"], "down")
        self.assertIsNone(result["age_seconds"])


class MevoTests(unittest.TestCase):
    def setUp(self):
        self.now = 1_800_000_000.0

    def _payload(self, last_updated):
        return json.dumps({"last_updated": last_updated, "data": {}}).encode()

    def test_fresh_feed_is_ok(self):
        body = self._payload(self.now - 60)
        with mock.patch.object(
            status, "_http_get", return_value=(200, body, {})
        ) as get:
            result = status.check_mevo(
                "https://example.test/gbfs.json",
                now=self.now,
                client_identifier="test-client",
            )
        self.assertEqual(result["status"], "ok")
        self.assertIn("last update 60s ago", result["detail"])
        self.assertEqual(
            get.call_args.kwargs["headers"]["Client-Identifier"],
            "test-client",
        )

    def test_twenty_minute_old_feed_is_degraded(self):
        body = self._payload(self.now - 20 * 60)
        with mock.patch.object(
            status, "_http_get", return_value=(200, body, {})
        ):
            result = status.check_mevo(
                "https://example.test/gbfs.json", now=self.now
            )
        self.assertEqual(result["status"], "degraded")

    def test_very_old_feed_is_down(self):
        body = self._payload(self.now - 2 * 3600)
        with mock.patch.object(
            status, "_http_get", return_value=(200, body, {})
        ):
            result = status.check_mevo(
                "https://example.test/gbfs.json", now=self.now
            )
        self.assertEqual(result["status"], "down")

    def test_feed_without_timestamp_is_ok(self):
        with mock.patch.object(
            status, "_http_get", return_value=(200, b'{"data":{}}', {})
        ):
            result = status.check_mevo(
                "https://example.test/gbfs.json", now=self.now
            )
        self.assertEqual(result["status"], "ok")
        self.assertIn("no update timestamp", result["detail"])

    def test_invalid_json_is_down(self):
        with mock.patch.object(
            status, "_http_get", return_value=(200, b"not json", {})
        ):
            result = status.check_mevo(
                "https://example.test/gbfs.json", now=self.now
            )
        self.assertEqual(result["status"], "down")

    def test_network_error_is_down(self):
        with mock.patch.object(
            status, "_http_get", side_effect=urllib.error.URLError("refused")
        ):
            result = status.check_mevo(
                "https://example.test/gbfs.json", now=self.now
            )
        self.assertEqual(result["status"], "down")


class MotisTests(unittest.TestCase):
    def test_ready_is_ok(self):
        with mock.patch.object(
            status,
            "_http_get",
            return_value=(200, b'{"rt":true,"gbfs":true}', {}),
        ):
            result = status.check_motis("http://example.test")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["detail"], "ready (rt, gbfs)")
        self.assertIsInstance(result["latency_ms"], int)

    def test_feed_disabled_is_degraded(self):
        with mock.patch.object(
            status,
            "_http_get",
            return_value=(200, b'{"rt":true,"gbfs":false}', {}),
        ):
            result = status.check_motis("http://example.test")
        self.assertEqual(result["status"], "degraded")
        self.assertIn("gbfs unavailable", result["detail"])

    def test_warming_up_is_degraded(self):
        error = urllib.error.HTTPError(
            "http://example.test/api/v1/health", 400, "Bad Request", {}, None
        )
        with mock.patch.object(status, "_http_get", side_effect=error):
            result = status.check_motis("http://example.test")
        self.assertEqual(result["status"], "degraded")
        self.assertEqual(result["detail"], "HTTP 400")

    def test_server_error_is_down(self):
        error = urllib.error.HTTPError(
            "http://example.test/api/v1/health", 503, "Unavailable", {}, None
        )
        with mock.patch.object(status, "_http_get", side_effect=error):
            result = status.check_motis("http://example.test")
        self.assertEqual(result["status"], "down")

    def test_network_error_is_down(self):
        with mock.patch.object(
            status, "_http_get", side_effect=urllib.error.URLError("refused")
        ):
            result = status.check_motis("http://example.test")
        self.assertEqual(result["status"], "down")

    def test_slow_response_is_degraded(self):
        with mock.patch.object(
            status,
            "_http_get",
            return_value=(200, b'{"rt":true,"gbfs":true}', {}),
        ), mock.patch.object(
            status.time, "monotonic", side_effect=[100.0, 102.5]
        ):
            result = status.check_motis("http://example.test")
        self.assertEqual(result["status"], "degraded")
        self.assertEqual(result["latency_ms"], 2500)


class DelayTests(unittest.TestCase):
    def test_healthy_is_ok(self):
        with mock.patch.object(
            status,
            "_http_get",
            return_value=(200, b'{"ok":true,"count":7}', {}),
        ):
            result = status.check_delay("http://example.test")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["detail"], "healthy; 7 predictions")

    def test_not_ok_is_down(self):
        with mock.patch.object(
            status, "_http_get", return_value=(200, b'{"ok":false}', {})
        ):
            result = status.check_delay("http://example.test")
        self.assertEqual(result["status"], "down")

    def test_malformed_payload_is_degraded(self):
        with mock.patch.object(
            status, "_http_get", return_value=(200, b"not json", {})
        ):
            result = status.check_delay("http://example.test")
        self.assertEqual(result["status"], "degraded")

    def test_network_error_is_down(self):
        with mock.patch.object(
            status, "_http_get", side_effect=urllib.error.URLError("refused")
        ):
            result = status.check_delay("http://example.test")
        self.assertEqual(result["status"], "down")


class CollectStatusTests(unittest.TestCase):
    def _config(self):
        return status.Config(
            motis_url="http://motis.test",
            gtfs_dir="/tmp/gtfs",
            ztm_rt_url="http://rt.test",
            mevo_gbfs_url="https://mevo.test/gbfs.json",
            delay_url="http://delay.test",
        )

    def _patch_checks(self, stack, overrides=None):
        overrides = overrides or {}
        defaults = {
            "check_motis": mock.Mock(
                return_value={
                    "status": "ok",
                    "detail": "ready",
                    "latency_ms": 5,
                }
            ),
            "check_gtfs": mock.Mock(
                return_value={
                    "status": "ok",
                    "last_modified": "2026-11-14T10:00:00Z",
                    "age_hours": 3.0,
                }
            ),
            "check_gtfs_rt": mock.Mock(
                return_value={"status": "ok", "age_seconds": 42}
            ),
            "check_mevo": mock.Mock(
                return_value={"status": "ok", "detail": "feed reachable"}
            ),
            "check_delay": mock.Mock(
                return_value={"status": "ok", "detail": "healthy"}
            ),
        }
        defaults.update(overrides)
        for name, replacement in defaults.items():
            stack.enter_context(mock.patch.object(status, name, replacement))

    def test_collects_all_components_in_order(self):
        with contextlib.ExitStack() as stack:
            self._patch_checks(stack)
            result = status.collect_status(self._config(), now=1_800_000_000)
        self.assertEqual(result["checked_at"], 1_800_000_000)
        self.assertEqual(result["overall"], "ok")
        self.assertEqual(
            list(result["components"]),
            ["motis", "gtfs", "gtfs_rt", "mevo", "delay"],
        )

    def test_degraded_component_degrades_overall(self):
        with contextlib.ExitStack() as stack:
            self._patch_checks(
                stack,
                {
                    "check_gtfs": mock.Mock(
                        return_value={
                            "status": "degraded",
                            "last_modified": "2026-11-13T10:00:00Z",
                            "age_hours": 27.0,
                        }
                    )
                },
            )
            result = status.collect_status(self._config(), now=1_800_000_000)
        self.assertEqual(result["overall"], "degraded")
        self.assertEqual(result["components"]["gtfs"]["status"], "degraded")

    def test_checker_exception_is_isolated(self):
        with contextlib.ExitStack() as stack:
            self._patch_checks(
                stack,
                {"check_mevo": mock.Mock(side_effect=RuntimeError("boom"))},
            )
            result = status.collect_status(self._config(), now=1_800_000_000)
        self.assertEqual(result["overall"], "down")
        self.assertEqual(result["components"]["mevo"]["status"], "down")
        self.assertIn("detail", result["components"]["mevo"])
        self.assertEqual(result["components"]["motis"]["status"], "ok")

    def test_invalid_checker_result_is_isolated(self):
        with contextlib.ExitStack() as stack:
            self._patch_checks(
                stack, {"check_delay": mock.Mock(return_value={"status": "?"})}
            )
            result = status.collect_status(self._config(), now=1_800_000_000)
        self.assertEqual(result["overall"], "down")
        self.assertEqual(result["components"]["delay"]["status"], "down")


class CacheTests(unittest.TestCase):
    def test_cache_reuses_value_for_ttl(self):
        now = [100.0]
        cache = status.StatusCache(ttl_seconds=30, clock=lambda: now[0])
        calls = []

        def produce():
            calls.append(len(calls) + 1)
            return {"generation": calls[-1]}

        first = cache.get(produce)
        second = cache.get(produce)
        self.assertIs(first, second)
        self.assertEqual(first, {"generation": 1})
        self.assertEqual(len(calls), 1)

        now[0] += 29.9
        self.assertIs(cache.get(produce), first)
        self.assertEqual(len(calls), 1)

        now[0] += 0.2
        third = cache.get(produce)
        self.assertEqual(third, {"generation": 2})
        self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
