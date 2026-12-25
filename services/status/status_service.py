#!/usr/bin/env python3
"""Dependency status API for the betterdojade route planner.

Checks MOTIS, the GTFS timetable archive, the ZTM GTFS-RT feed, the MEVO
GBFS station_status feed, and the delay-prediction service. Returns a compact
JSON document for the public status page.

Standard library only. Run with:

    python3 services/status/status_service.py

Configuration is read from the environment (see README.md).
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple
from urllib.parse import urljoin, urlparse


def _resolve_repo_root(script_path: Optional[Path] = None) -> Path:
    resolved = (script_path or Path(__file__)).resolve()
    parents = resolved.parents
    if len(parents) >= 3 and resolved.parent.name == "status" and parents[1].name == "services":
        return parents[2]
    return resolved.parent


def _default_gtfs_dir(script_path: Optional[Path] = None) -> str:
    resolved = (script_path or Path(__file__)).resolve()
    parents = resolved.parents
    if len(parents) >= 3 and resolved.parent.name == "status" and parents[1].name == "services":
        return str(parents[2] / "services" / "motis" / "data" / "gtfs")
    return str(resolved.parent / "data" / "gtfs")


REPO_ROOT = _resolve_repo_root()

DEFAULT_MOTIS_URL = "http://127.0.0.1:8080"
DEFAULT_GTFS_DIR = _default_gtfs_dir()
DEFAULT_ZTM_RT_URL = "https://ckan2.multimediagdansk.pl/gtfs-rt?feed=tripUpdates"
DEFAULT_MEVO_GBFS_URL = "https://gbfs.urbansharing.com/rowermevo.pl/gbfs.json"
DEFAULT_DELAY_URL = "http://127.0.0.1:8091"
DEFAULT_PORT = 8092
DEFAULT_HOST = "0.0.0.0"
DEFAULT_MEVO_CLIENT_IDENTIFIER = "bikerouter-status"

REQUEST_TIMEOUT = 4.0
MAX_RESPONSE_BYTES = 8 * 1024 * 1024
CACHE_SECONDS = 30

# MOTIS responses above this latency are still healthy, but noticeably slow.
MOTIS_DEGRADED_LATENCY_MS = 1500

# A timetable archive refreshed at least daily is healthy. A week-old archive
# is stale; anything older is treated as unavailable.
GTFS_OK_SECONDS = 24 * 60 * 60
GTFS_DEGRADED_SECONDS = 7 * 24 * 60 * 60

# The ZTM trip-update feed normally refreshes every minute or two.
GTFS_RT_OK_SECONDS = 3 * 60
GTFS_RT_DEGRADED_SECONDS = 15 * 60

# The GBFS discovery document advertises a 15 s TTL. Allow a much wider
# margin for upstream publication delays.
MEVO_OK_SECONDS = 5 * 60
MEVO_DEGRADED_SECONDS = 30 * 60

USER_AGENT = "bikerouter-status/1.0"

STATUSES = ("ok", "degraded", "down")


def _env(name: str, default: str) -> str:
    value = os.environ.get(name)
    if value and value.strip():
        return value.strip()
    return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, ""))
    except (TypeError, ValueError):
        return default


def _short(text: Any, limit: int = 180) -> str:
    cleaned = " ".join(str(text).split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 3] + "..."


def _failure_detail(exc: BaseException) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        return "HTTP %s" % exc.code
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return "request timed out"
    reason = getattr(exc, "reason", None)
    if isinstance(reason, (TimeoutError, socket.timeout)):
        return "request timed out"
    if isinstance(reason, ConnectionRefusedError):
        return "connection refused"
    if isinstance(reason, socket.gaierror):
        return "name resolution failed"
    if reason:
        return _short(reason)
    text = str(exc)
    return _short(text) if text else exc.__class__.__name__


def _elapsed_ms(started: float) -> int:
    return int(round((time.monotonic() - started) * 1000))


def _http_get(
    url: str,
    *,
    headers: Optional[Dict[str, str]] = None,
    timeout: float = REQUEST_TIMEOUT,
) -> Tuple[int, bytes, Dict[str, str]]:
    request_headers = {
        "User-Agent": USER_AGENT,
        "Accept": "*/*",
    }
    if headers:
        request_headers.update(headers)
    request = urllib.request.Request(url, headers=request_headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = response.read(MAX_RESPONSE_BYTES)
        return response.status, body, dict(response.headers)


def classify_age(
    age_seconds: Optional[float],
    ok_seconds: float,
    degraded_seconds: float,
) -> str:
    """Map an age to a status using inclusive upper bounds."""
    if age_seconds is None:
        return "down"
    if age_seconds <= ok_seconds:
        return "ok"
    if age_seconds <= degraded_seconds:
        return "degraded"
    return "down"


def aggregate_status(components: Dict[str, Dict[str, Any]]) -> str:
    values = [component.get("status") for component in components.values()]
    if not values:
        return "ok"
    if "down" in values:
        return "down"
    if "degraded" in values:
        return "degraded"
    if all(value == "ok" for value in values):
        return "ok"
    return "down"


def iso_utc(timestamp: float) -> str:
    return (
        datetime.fromtimestamp(timestamp, timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def format_age(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    if seconds < 90:
        return "%ds" % int(seconds)
    if seconds < 90 * 60:
        return "%d min" % int(seconds // 60)
    if seconds < 48 * 60 * 60:
        return "%.1f h" % (seconds / 3600.0)
    return "%.1f d" % (seconds / 86400.0)


def _read_varint(data: bytes, position: int) -> Tuple[int, int]:
    value = 0
    shift = 0
    while position < len(data) and shift < 64:
        byte = data[position]
        position += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, position
        shift += 7
    raise ValueError("truncated varint")


def _parse_header_timestamp(data: bytes) -> Optional[int]:
    position = 0
    while position < len(data):
        key, position = _read_varint(data, position)
        field, wire_type = key >> 3, key & 0x07
        if field == 0:
            return None
        if wire_type == 0:
            value, position = _read_varint(data, position)
            if field == 3:
                return int(value)
        elif wire_type == 1:
            position += 8
        elif wire_type == 2:
            length, position = _read_varint(data, position)
            position += length
        elif wire_type == 5:
            position += 4
        else:
            return None
        if position > len(data):
            return None
    return None


def parse_feed_header_timestamp(data: bytes) -> Optional[int]:
    """Read FeedMessage.header.timestamp from a GTFS-RT protobuf payload.

    Only the header is inspected, so no protobuf package is required. The
    full feed body is skipped using its length prefix.
    """
    try:
        position = 0
        while position < len(data):
            key, position = _read_varint(data, position)
            field, wire_type = key >> 3, key & 0x07
            if field == 0:
                return None
            if wire_type == 0:
                _, position = _read_varint(data, position)
            elif wire_type == 1:
                position += 8
            elif wire_type == 2:
                length, position = _read_varint(data, position)
                end = position + length
                if end > len(data):
                    return None
                if field == 1:
                    return _parse_header_timestamp(data[position:end])
                position = end
            elif wire_type == 5:
                position += 4
            else:
                return None
            if position > len(data):
                return None
        return None
    except (IndexError, ValueError):
        return None


def check_motis(base_url: str, *, timeout: float = REQUEST_TIMEOUT) -> Dict[str, Any]:
    started = time.monotonic()
    url = base_url.rstrip("/") + "/api/v1/health"
    try:
        status, body, _ = _http_get(url, timeout=timeout)
    except urllib.error.HTTPError as exc:
        state = "degraded" if 400 <= exc.code < 500 else "down"
        return {
            "status": state,
            "detail": _failure_detail(exc),
            "latency_ms": _elapsed_ms(started),
        }
    except Exception as exc:  # noqa: BLE001 - a status check must never raise
        return {
            "status": "down",
            "detail": _failure_detail(exc),
            "latency_ms": _elapsed_ms(started),
        }

    latency_ms = _elapsed_ms(started)
    if status != 200:
        state = "degraded" if 400 <= status < 500 else "down"
        return {
            "status": state,
            "detail": "HTTP %s" % status,
            "latency_ms": latency_ms,
        }

    try:
        payload = json.loads(body)
    except (TypeError, ValueError):
        return {
            "status": "down",
            "detail": "invalid JSON health response",
            "latency_ms": latency_ms,
        }
    if not isinstance(payload, dict):
        return {
            "status": "down",
            "detail": "unexpected health response",
            "latency_ms": latency_ms,
        }
    if any(
        key in payload and not isinstance(payload[key], bool)
        for key in ("rt", "gbfs")
    ):
        return {
            "status": "down",
            "detail": "unexpected health response",
            "latency_ms": latency_ms,
        }
    flags = {
        key: payload[key]
        for key in ("rt", "gbfs")
        if isinstance(payload.get(key), bool)
    }
    if not flags:
        return {
            "status": "down",
            "detail": "unexpected health response",
            "latency_ms": latency_ms,
        }
    unavailable = [name for name, ready in flags.items() if not ready]
    if unavailable:
        detail = "not ready: " + ", ".join(
            "%s unavailable" % name for name in unavailable
        )
        return {
            "status": "degraded",
            "detail": detail,
            "latency_ms": latency_ms,
        }
    detail = "ready (%s)" % ", ".join(flags)

    if latency_ms > MOTIS_DEGRADED_LATENCY_MS:
        return {
            "status": "degraded",
            "detail": "%s; response took %d ms" % (detail, latency_ms),
            "latency_ms": latency_ms,
        }
    return {"status": "ok", "detail": detail, "latency_ms": latency_ms}


def check_gtfs(gtfs_dir: str, *, now: Optional[float] = None) -> Dict[str, Any]:
    current = time.time() if now is None else float(now)
    try:
        root = Path(gtfs_dir).expanduser()
        if not root.is_dir():
            raise FileNotFoundError("GTFS directory not found")
        newest_mtime = None
        for entry in root.iterdir():
            if not entry.is_file() or entry.suffix.lower() != ".zip":
                continue
            try:
                mtime = entry.stat().st_mtime
            except OSError:
                continue
            if newest_mtime is None or mtime > newest_mtime:
                newest_mtime = mtime
        if newest_mtime is None:
            raise FileNotFoundError("no GTFS zip files found")
    except (OSError, ValueError):
        return {"status": "down", "last_modified": None, "age_hours": None}

    age_seconds = max(0.0, current - newest_mtime)
    return {
        "status": classify_age(
            age_seconds, GTFS_OK_SECONDS, GTFS_DEGRADED_SECONDS
        ),
        "last_modified": iso_utc(newest_mtime),
        "age_hours": round(age_seconds / 3600.0, 1),
    }


def check_gtfs_rt(
    url: str,
    *,
    now: Optional[float] = None,
    timeout: float = REQUEST_TIMEOUT,
) -> Dict[str, Any]:
    current = time.time() if now is None else float(now)
    try:
        status, body, _ = _http_get(url, timeout=timeout)
    except Exception:  # noqa: BLE001 - a status check must never raise
        return {"status": "down", "age_seconds": None}
    if status != 200:
        return {"status": "down", "age_seconds": None}

    timestamp = parse_feed_header_timestamp(body)
    if timestamp is None:
        return {"status": "down", "age_seconds": None}

    age_seconds = max(0, int(current - timestamp))
    return {
        "status": classify_age(
            age_seconds, GTFS_RT_OK_SECONDS, GTFS_RT_DEGRADED_SECONDS
        ),
        "age_seconds": age_seconds,
    }


def _same_origin(base_url: str, candidate_url: str) -> bool:
    base = urlparse(base_url)
    candidate = urlparse(candidate_url)
    return (
        bool(base.scheme)
        and bool(base.netloc)
        and base.scheme.lower() == candidate.scheme.lower()
        and base.netloc.lower() == candidate.netloc.lower()
    )


def _extract_station_status_url(discovery_payload: Dict[str, Any]) -> Optional[str]:
    data = discovery_payload.get("data")
    if not isinstance(data, dict):
        return None
    candidates = []
    if isinstance(data.get("feeds"), list):
        candidates.append(data["feeds"])
    for key in ("pl", "en"):
        lang = data.get(key)
        if isinstance(lang, dict) and isinstance(lang.get("feeds"), list):
            candidates.append(lang["feeds"])
    for value in data.values():
        if isinstance(value, dict) and isinstance(value.get("feeds"), list):
            candidates.append(value["feeds"])
    for feeds in candidates:
        for entry in feeds:
            if (
                isinstance(entry, dict)
                and entry.get("name") == "station_status"
                and isinstance(entry.get("url"), str)
                and entry["url"].strip()
            ):
                return entry["url"].strip()
    return None


def check_mevo(
    url: str,
    *,
    now: Optional[float] = None,
    timeout: float = REQUEST_TIMEOUT,
    client_identifier: str = DEFAULT_MEVO_CLIENT_IDENTIFIER,
) -> Dict[str, Any]:
    current = time.time() if now is None else float(now)
    headers = {"Client-Identifier": client_identifier}
    try:
        status, body, _ = _http_get(url, headers=headers, timeout=timeout)
    except Exception as exc:  # noqa: BLE001 - a status check must never raise
        return {"status": "down", "detail": _failure_detail(exc)}
    if status != 200:
        return {"status": "down", "detail": "HTTP %s" % status}

    try:
        payload = json.loads(body)
    except (TypeError, ValueError):
        return {"status": "down", "detail": "invalid JSON response"}
    if not isinstance(payload, dict):
        return {"status": "down", "detail": "unexpected response"}

    data = payload.get("data")
    if isinstance(data, dict) and isinstance(data.get("stations"), list):
        station_payload = payload
    else:
        station_url = _extract_station_status_url(payload)
        if not station_url:
            return {
                "status": "down",
                "detail": "station_status feed missing from discovery",
            }
        resolved_url = urljoin(url, station_url)
        if not _same_origin(url, resolved_url):
            return {
                "status": "down",
                "detail": "unexpected station_status feed origin",
            }
        try:
            st_status, st_body, _ = _http_get(
                resolved_url, headers=headers, timeout=timeout
            )
        except Exception as exc:  # noqa: BLE001 - a status check must never raise
            return {
                "status": "down",
                "detail": "station_status: " + _failure_detail(exc),
            }
        if st_status != 200:
            return {
                "status": "down",
                "detail": "station_status: HTTP %s" % st_status,
            }
        try:
            station_payload = json.loads(st_body)
        except (TypeError, ValueError):
            return {
                "status": "down",
                "detail": "station_status: invalid JSON response",
            }
        if not isinstance(station_payload, dict):
            return {
                "status": "down",
                "detail": "station_status: unexpected response",
            }

    station_data = station_payload.get("data")
    stations = (
        station_data.get("stations") if isinstance(station_data, dict) else None
    )
    if not isinstance(stations, list):
        return {
            "status": "down",
            "detail": "station_status: missing stations list",
        }
    if len(stations) == 0:
        return {
            "status": "degraded",
            "detail": "station_status: no stations reported",
        }

    last_updated = station_payload.get("last_updated")
    if isinstance(last_updated, bool) or not isinstance(last_updated, (int, float)):
        return {
            "status": "degraded",
            "detail": "station_status reachable (%d stations); no update timestamp"
            % len(stations),
        }

    age_seconds = max(0, int(current - float(last_updated)))
    state = classify_age(age_seconds, MEVO_OK_SECONDS, MEVO_DEGRADED_SECONDS)
    if state == "ok":
        detail = "station_status reachable (%d stations); last update %s ago" % (
            len(stations),
            format_age(age_seconds),
        )
    elif state == "degraded":
        detail = "station_status stale (%d stations; last update %s ago)" % (
            len(stations),
            format_age(age_seconds),
        )
    else:
        detail = "station_status outdated (%d stations; last update %s ago)" % (
            len(stations),
            format_age(age_seconds),
        )
    return {"status": state, "detail": detail}


def check_delay(base_url: str, *, timeout: float = REQUEST_TIMEOUT) -> Dict[str, Any]:
    url = base_url.rstrip("/") + "/healthz"
    try:
        status, body, _ = _http_get(url, timeout=timeout)
    except Exception as exc:  # noqa: BLE001 - a status check must never raise
        return {"status": "down", "detail": _failure_detail(exc)}
    if status != 200:
        return {"status": "down", "detail": "HTTP %s" % status}

    try:
        payload = json.loads(body)
    except (TypeError, ValueError):
        return {"status": "degraded", "detail": "invalid JSON response"}
    if not isinstance(payload, dict):
        return {"status": "degraded", "detail": "unexpected response"}
    if payload.get("ok") is not True:
        return {"status": "down", "detail": "health check reported not ok"}

    detail = "healthy"
    count = payload.get("count")
    if isinstance(count, int) and not isinstance(count, bool) and count >= 0:
        detail = "healthy; %d predictions" % count
    return {"status": "ok", "detail": detail}


@dataclass(frozen=True)
class Config:
    motis_url: str = DEFAULT_MOTIS_URL
    gtfs_dir: str = DEFAULT_GTFS_DIR
    ztm_rt_url: str = DEFAULT_ZTM_RT_URL
    mevo_gbfs_url: str = DEFAULT_MEVO_GBFS_URL
    delay_url: str = DEFAULT_DELAY_URL
    mevo_client_identifier: str = DEFAULT_MEVO_CLIENT_IDENTIFIER
    timeout: float = REQUEST_TIMEOUT

    @classmethod
    def from_env(cls) -> "Config":
        return cls(
            motis_url=_env("MOTIS_URL", DEFAULT_MOTIS_URL),
            gtfs_dir=_env("GTFS_DIR", DEFAULT_GTFS_DIR),
            ztm_rt_url=_env("ZTM_RT_URL", DEFAULT_ZTM_RT_URL),
            mevo_gbfs_url=_env("MEVO_GBFS_URL", DEFAULT_MEVO_GBFS_URL),
            delay_url=_env("DELAY_URL", DEFAULT_DELAY_URL),
            mevo_client_identifier=_env(
                "MEVO_CLIENT_IDENTIFIER", DEFAULT_MEVO_CLIENT_IDENTIFIER
            ),
        )


_FAILURE_FIELDS: Dict[str, Dict[str, Any]] = {
    "motis": {"detail": "check failed", "latency_ms": None},
    "gtfs": {"last_modified": None, "age_hours": None},
    "gtfs_rt": {"age_seconds": None},
    "mevo": {"detail": "check failed"},
    "delay": {"detail": "check failed"},
}


def _failed_component(name: str) -> Dict[str, Any]:
    component: Dict[str, Any] = {"status": "down"}
    component.update(_FAILURE_FIELDS.get(name, {"detail": "check failed"}))
    return component


def collect_status(config: Config, *, now: Optional[float] = None) -> Dict[str, Any]:
    current = time.time() if now is None else float(now)
    checks: Dict[str, Callable[[], Dict[str, Any]]] = {
        "motis": lambda: check_motis(config.motis_url, timeout=config.timeout),
        "gtfs": lambda: check_gtfs(config.gtfs_dir, now=current),
        "gtfs_rt": lambda: check_gtfs_rt(
            config.ztm_rt_url, now=current, timeout=config.timeout
        ),
        "mevo": lambda: check_mevo(
            config.mevo_gbfs_url,
            now=current,
            timeout=config.timeout,
            client_identifier=config.mevo_client_identifier,
        ),
        "delay": lambda: check_delay(config.delay_url, timeout=config.timeout),
    }

    components: Dict[str, Dict[str, Any]] = {}
    with ThreadPoolExecutor(
        max_workers=len(checks), thread_name_prefix="status-check"
    ) as pool:
        futures = {name: pool.submit(check) for name, check in checks.items()}
        for name, future in futures.items():
            try:
                result = future.result()
            except Exception:  # noqa: BLE001 - isolate one bad checker
                result = _failed_component(name)
            if not isinstance(result, dict) or result.get("status") not in STATUSES:
                result = _failed_component(name)
            components[name] = result

    return {
        "checked_at": int(current),
        "overall": aggregate_status(components),
        "components": components,
    }


class StatusCache:
    """Small single-flight cache so checks run at most once per TTL."""

    def __init__(
        self,
        ttl_seconds: float = CACHE_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.ttl_seconds = ttl_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._value: Optional[Dict[str, Any]] = None
        self._expires_at = 0.0

    def get(
        self, producer: Callable[[], Dict[str, Any]]
    ) -> Dict[str, Any]:
        now = self._clock()
        with self._lock:
            if self._value is not None and now < self._expires_at:
                return self._value
            value = producer()
            self._value = value
            self._expires_at = self._clock() + self.ttl_seconds
            return value


def make_handler(config: Config, cache: StatusCache) -> type:
    class StatusHandler(BaseHTTPRequestHandler):
        server_version = "bikerouter-status/1.0"
        sys_version = ""
        protocol_version = "HTTP/1.1"

        def version_string(self) -> str:
            return self.server_version

        def do_OPTIONS(self) -> None:  # noqa: N802 - stdlib hook
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Max-Age", "86400")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self) -> None:  # noqa: N802 - stdlib hook
            path = urlparse(self.path).path
            if path in ("/api/status", "/api/status/", "/status", "/status/"):
                try:
                    payload = cache.get(lambda: collect_status(config))
                except Exception:  # noqa: BLE001 - keep serving a valid response
                    self._send(500, {"error": "status check failed"}, cache_s=0)
                    return
                self._send(200, payload, cache_s=CACHE_SECONDS)
            elif path in ("/healthz", "/healthz/"):
                self._send(200, {"ok": True}, cache_s=CACHE_SECONDS)
            else:
                self._send(404, {"error": "not found"}, cache_s=0)

        def _send(
            self, code: int, payload: Dict[str, Any], *, cache_s: int
        ) -> None:
            body = json.dumps(
                payload, ensure_ascii=False, separators=(",", ":")
            ).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("X-Content-Type-Options", "nosniff")
            if cache_s:
                self.send_header("Cache-Control", "public, max-age=%d" % cache_s)
            else:
                self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: Any) -> None:
            sys.stderr.write(
                "%s - %s\n" % (self.address_string(), format % args)
            )

    return StatusHandler


class StatusHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description="betterdojade status API")
    parser.add_argument(
        "--host", default=_env("HOST", DEFAULT_HOST), help="bind address"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=_env_int("PORT", DEFAULT_PORT),
        help="listen port (default: %d)" % DEFAULT_PORT,
    )
    args = parser.parse_args(argv)

    config = Config.from_env()
    server = StatusHTTPServer(
        (args.host, args.port), make_handler(config, StatusCache())
    )
    shown_host = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    print(
        "status API listening on http://%s:%d (/api/status, /status, /healthz)"
        % (shown_host, args.port),
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("stopping", flush=True)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
