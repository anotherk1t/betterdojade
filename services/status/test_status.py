#!/usr/bin/env python3
"""Unit tests for the status service.

Run from this directory with:

    python3 -m unittest test_status -v

No network access is required.
"""

import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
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


class PathResolutionTests(unittest.TestCase):
    def test_default_gtfs_dir_points_to_motis_data(self):
        self.assertEqual(
            Path(status.DEFAULT_GTFS_DIR).parts[-4:],
            ("services", "motis", "data", "gtfs"),
        )

    def test_shallow_script_paths_do_not_raise(self):
        self.assertEqual(
            status._default_gtfs_dir(Path("/app/status_service.py")),
            "/app/data/gtfs",
        )
        self.assertEqual(
            status._default_gtfs_dir(Path("/status_service.py")),
            "/data/gtfs",
        )
        self.assertEqual(
            status._resolve_repo_root(Path("/app/status_service.py")),
            Path("/app"),
        )

    def test_import_succeeds_from_shallow_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            copied = Path(tmp) / "status_service.py"
            shutil.copyfile(Path(status.__file__), copied)
            result = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    "import status_service; print(status_service.DEFAULT_GTFS_DIR)",
                ],
                cwd=tmp,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(result.stdout.strip().endswith("data/gtfs"))


class MevoTests(unittest.TestCase):
    def setUp(self):
        self.now = 1_800_000_000.0
        self.discovery_url = "https://example.test/gbfs.json"
        self.station_url = "https://example.test/station_status.json"

    def _discovery(self, station_url=None, *, v3=False):
        target = self.station_url if station_url is None else station_url
        feeds = [
            {
                "name": "station_information",
                "url": "https://example.test/station_information.json",
            }
        ]
        if target:
            feeds.append({"name": "station_status", "url": target})
        if v3:
            return json.dumps({"last_updated": self.now, "data": {"feeds": feeds}}).encode()
        return json.dumps(
            {"last_updated": self.now, "data": {"pl": {"feeds": feeds}}}
        ).encode()

    def _stations(self, last_updated, count=2, *, omit_timestamp=False):
        payload = {
            "data": {"stations": [{"station_id": str(i)} for i in range(count)]}
        }
        if not omit_timestamp:
            payload["last_updated"] = last_updated
        return json.dumps(payload).encode()

    def test_fresh_station_status_is_ok(self):
        discovery_body = self._discovery()
        stations_body = self._stations(self.now - 60, count=3)
        with mock.patch.object(
            status,
            "_http_get",
            side_effect=[
                (200, discovery_body, {}),
                (200, stations_body, {}),
            ],
        ) as get:
            result = status.check_mevo(
                self.discovery_url,
                now=self.now,
                client_identifier="test-client",
            )
        self.assertEqual(result["status"], "ok")
        self.assertIn("station_status reachable (3 stations)", result["detail"])
        self.assertIn("last update 60s ago", result["detail"])
        self.assertEqual(get.call_count, 2)
        self.assertEqual(get.call_args_list[0].args[0], self.discovery_url)
        self.assertEqual(get.call_args_list[1].args[0], self.station_url)
        for call in get.call_args_list:
            self.assertEqual(
                call.kwargs["headers"]["Client-Identifier"],
                "test-client",
            )

    def test_fresh_discovery_with_unavailable_station_status_is_down(self):
        with mock.patch.object(
            status,
            "_http_get",
            side_effect=[
                (200, self._discovery(), {}),
                (503, b"unavailable", {}),
            ],
        ):
            result = status.check_mevo(self.discovery_url, now=self.now)
        self.assertEqual(result["status"], "down")
        self.assertIn("station_status: HTTP 503", result["detail"])

    def test_fresh_discovery_with_station_status_network_error_is_down(self):
        with mock.patch.object(
            status,
            "_http_get",
            side_effect=[
                (200, self._discovery(), {}),
                urllib.error.URLError("refused"),
            ],
        ):
            result = status.check_mevo(self.discovery_url, now=self.now)
        self.assertEqual(result["status"], "down")
        self.assertIn("station_status:", result["detail"])

    def test_twenty_minute_old_station_status_is_degraded(self):
        with mock.patch.object(
            status,
            "_http_get",
            side_effect=[
                (200, self._discovery(v3=True), {}),
                (200, self._stations(self.now - 20 * 60), {}),
            ],
        ):
            result = status.check_mevo(self.discovery_url, now=self.now)
        self.assertEqual(result["status"], "degraded")
        self.assertIn("stale", result["detail"])

    def test_very_old_station_status_is_down(self):
        with mock.patch.object(
            status,
            "_http_get",
            side_effect=[
                (200, self._discovery(), {}),
                (200, self._stations(self.now - 2 * 3600), {}),
            ],
        ):
            result = status.check_mevo(self.discovery_url, now=self.now)
        self.assertEqual(result["status"], "down")
        self.assertIn("outdated", result["detail"])

    def test_missing_station_status_in_discovery_is_down(self):
        with mock.patch.object(
            status, "_http_get", return_value=(200, self._discovery(""), {})
        ):
            result = status.check_mevo(self.discovery_url, now=self.now)
        self.assertEqual(result["status"], "down")
        self.assertIn("missing from discovery", result["detail"])

    def test_foreign_station_status_origin_is_rejected(self):
        with mock.patch.object(
            status,
            "_http_get",
            return_value=(
                200,
                self._discovery("https://evil.example/station_status.json"),
                {},
            ),
        ) as get:
            result = status.check_mevo(self.discovery_url, now=self.now)
        self.assertEqual(result["status"], "down")
        self.assertIn("unexpected station_status feed origin", result["detail"])
        self.assertEqual(get.call_count, 1)

    def test_station_status_without_timestamp_is_degraded(self):
        with mock.patch.object(
            status,
            "_http_get",
            side_effect=[
                (200, self._discovery(), {}),
                (200, self._stations(None, count=2, omit_timestamp=True), {}),
            ],
        ):
            result = status.check_mevo(self.discovery_url, now=self.now)
        self.assertEqual(result["status"], "degraded")
        self.assertIn("no update timestamp", result["detail"])

    def test_station_status_with_empty_stations_is_degraded(self):
        with mock.patch.object(
            status,
            "_http_get",
            side_effect=[
                (200, self._discovery(), {}),
                (200, self._stations(self.now - 30, count=0), {}),
            ],
        ):
            result = status.check_mevo(self.discovery_url, now=self.now)
        self.assertEqual(result["status"], "degraded")
        self.assertIn("no stations reported", result["detail"])

    def test_station_status_invalid_json_is_down(self):
        with mock.patch.object(
            status,
            "_http_get",
            side_effect=[
                (200, self._discovery(), {}),
                (200, b"not json", {}),
            ],
        ):
            result = status.check_mevo(self.discovery_url, now=self.now)
        self.assertEqual(result["status"], "down")
        self.assertIn("invalid JSON", result["detail"])

    def test_direct_station_status_payload_is_supported(self):
        with mock.patch.object(
            status,
            "_http_get",
            return_value=(200, self._stations(self.now - 30, count=4), {}),
        ):
            result = status.check_mevo(self.station_url, now=self.now)
        self.assertEqual(result["status"], "ok")
        self.assertIn("4 stations", result["detail"])

    def test_invalid_json_is_down(self):
        with mock.patch.object(
            status, "_http_get", return_value=(200, b"not json", {})
        ):
            result = status.check_mevo(self.discovery_url, now=self.now)
        self.assertEqual(result["status"], "down")

    def test_network_error_is_down(self):
        with mock.patch.object(
            status, "_http_get", side_effect=urllib.error.URLError("refused")
        ):
            result = status.check_mevo(self.discovery_url, now=self.now)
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

    def test_non_json_200_is_down(self):
        for body in (b"<html>ok</html>", b""):
            with mock.patch.object(
                status, "_http_get", return_value=(200, body, {})
            ):
                result = status.check_motis("http://example.test")
            self.assertEqual(result["status"], "down")
            self.assertEqual(result["detail"], "invalid JSON health response")

    def test_invalid_json_shape_200_is_down(self):
        for body in (b"{}", b"[]", b'{"rt":"yes","gbfs":true}'):
            with mock.patch.object(
                status, "_http_get", return_value=(200, body, {})
            ):
                result = status.check_motis("http://example.test")
            self.assertEqual(result["status"], "down")
            self.assertEqual(result["detail"], "unexpected health response")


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


class HttpHandlerTests(unittest.TestCase):
    def setUp(self):
        self.payload = {
            "checked_at": 1_800_000_000,
            "overall": "ok",
            "components": {
                "motis": {"status": "ok", "detail": "ready (rt, gbfs)", "latency_ms": 12},
            },
        }
        self.patcher = mock.patch.object(
            status, "collect_status", return_value=self.payload
        )
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

        config = status.Config(
            motis_url="http://motis.test",
            gtfs_dir="/tmp/gtfs",
            ztm_rt_url="https://rt.test",
            mevo_gbfs_url="https://mevo.test/gbfs.json",
            delay_url="http://delay.test",
        )
        self.server = status.StatusHTTPServer(
            ("127.0.0.1", 0),
            status.make_handler(config, status.StatusCache()),
        )
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(
            target=self.server.serve_forever, daemon=True
        )
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def _get(self, path):
        url = "http://127.0.0.1:%d%s" % (self.port, path)
        with urllib.request.urlopen(url, timeout=3) as resp:
            return resp.status, dict(resp.headers), json.loads(resp.read())

    def test_api_status_returns_json_with_cors(self):
        code, headers, body = self._get("/api/status")
        self.assertEqual(code, 200)
        self.assertEqual(headers["Access-Control-Allow-Origin"], "*")
        self.assertEqual(
            headers["Content-Type"], "application/json; charset=utf-8"
        )
        self.assertEqual(body, self.payload)

    def test_legacy_status_alias_returns_json(self):
        code, _, body = self._get("/status")
        self.assertEqual(code, 200)
        self.assertEqual(body, self.payload)

    def test_healthz_returns_ok(self):
        code, _, body = self._get("/healthz")
        self.assertEqual(code, 200)
        self.assertEqual(body, {"ok": True})

    def test_unknown_path_returns_404(self):
        url = "http://127.0.0.1:%d/unknown" % self.port
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(url, timeout=3)
        self.assertEqual(ctx.exception.code, 404)
        ctx.exception.close()

    def test_options_returns_204_with_cors(self):
        req = urllib.request.Request(
            "http://127.0.0.1:%d/api/status" % self.port, method="OPTIONS"
        )
        with urllib.request.urlopen(req, timeout=3) as resp:
            self.assertEqual(resp.status, 204)
            self.assertEqual(resp.headers["Access-Control-Allow-Origin"], "*")
            self.assertIn("GET", resp.headers["Access-Control-Allow-Methods"])


if __name__ == "__main__":
    unittest.main()
