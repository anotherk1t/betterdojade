#!/usr/bin/env bash
# Local demo runner for betterdojade.
#
# Usage:
#   scripts/demo.sh start [--open]
#   scripts/demo.sh stop
#   scripts/demo.sh status
#   scripts/demo.sh check
#
# Starts the components that are present in the checkout and skips the rest
# with a clear message. No component is required for the frontend to start.

set -u

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_DIR="${DEMO_RUN_DIR:-$ROOT/.demo}"
LOG_DIR="$RUN_DIR/logs"
PID_DIR="$RUN_DIR/pids"
mkdir -p "$LOG_DIR" "$PID_DIR"

FRONTEND_PORT="${FRONTEND_PORT:-5173}"
DELAY_PORT="${DELAY_PORT:-8091}"
STATUS_PORT="${STATUS_PORT:-8092}"
MOTIS_PORT="${MOTIS_PORT:-8080}"

if [ -z "${DELAY_ESTIMATIONS:-}" ]; then
    if [ -d "$ROOT/data/estimations_demo" ]; then
        DELAY_ESTIMATIONS="$ROOT/data/estimations_demo"
    else
        DELAY_ESTIMATIONS="$ROOT/data/estimations"
    fi
fi
if [ -z "${GTFS_DIR:-}" ]; then
    if [ -d "$ROOT/services/motis/data/gtfs" ]; then
        GTFS_DIR="$ROOT/services/motis/data/gtfs"
    elif [ -d "$ROOT/data/gtfs" ]; then
        GTFS_DIR="$ROOT/data/gtfs"
    else
        GTFS_DIR="$ROOT/data"
    fi
fi
if [ -z "${MOTIS_DATA:-}" ]; then
    if [ -d "$ROOT/services/motis/data/motis-data" ]; then
        MOTIS_DATA="$ROOT/services/motis/data/motis-data"
    else
        MOTIS_DATA="$ROOT/data/motis-data"
    fi
fi
if [ -z "${MOTIS_BIN:-}" ]; then
    MOTIS_BIN="$(command -v motis 2>/dev/null || true)"
fi

say() { printf '%s\n' "$*"; }
warn() { printf 'warning: %s\n' "$*" >&2; }
fail() { printf 'error: %s\n' "$*" >&2; }

alive() {
    [ -f "$1" ] || return 1
    kill -0 "$(cat "$1")" 2>/dev/null
}

start_cmd() {
    local name="$1"
    shift
    local pidfile="$PID_DIR/$name.pid"
    local logfile="$LOG_DIR/$name.log"

    if alive "$pidfile"; then
        say "  $name already running (pid $(cat "$pidfile"))"
        return 0
    fi

    : >"$logfile"
    "$@" >>"$logfile" 2>&1 &
    echo $! >"$pidfile"
    say "  $name started (pid $(cat "$pidfile"))"
}

wait_url() {
    local name="$1" url="$2" timeout="${3:-30}" i=0
    while [ "$i" -lt "$timeout" ]; do
        if curl -fsS --max-time 2 "$url" >/dev/null 2>&1; then
            return 0
        fi
        if ! alive "$PID_DIR/$name.pid"; then
            return 1
        fi
        sleep 1
        i=$((i + 1))
    done
    return 1
}

stop_one() {
    local name="$1"
    local pidfile="$PID_DIR/$name.pid"
    if ! alive "$pidfile"; then
        rm -f "$pidfile"
        return 0
    fi
    local pid
    pid="$(cat "$pidfile")"
    kill "$pid" 2>/dev/null || true
    local i=0
    while kill -0 "$pid" 2>/dev/null && [ "$i" -lt 5 ]; do
        sleep 1
        i=$((i + 1))
    done
    if kill -0 "$pid" 2>/dev/null; then
        kill -9 "$pid" 2>/dev/null || true
    fi
    rm -f "$pidfile"
    say "  $name stopped"
}

python_bin() {
    if [ -n "${PYTHON_BIN:-}" ]; then
        printf '%s' "$PYTHON_BIN"
    elif [ -x "$ROOT/.venv-demo/bin/python" ]; then
        printf '%s' "$ROOT/.venv-demo/bin/python"
    else
        command -v python3 || true
    fi
}

python_has_delay_deps() {
    local py="$1"
    "$py" -c 'import numpy, lightgbm' >/dev/null 2>&1
}

component_status() {
    local name="$1" url="$2" pidfile="$PID_DIR/$1.pid"
    if ! alive "$pidfile"; then
        printf '  %-9s stopped\n' "$name"
        return 0
    fi
    if curl -fsS --max-time 3 "$url" >/dev/null 2>&1; then
        printf '  %-9s ok      %s\n' "$name" "$url"
    else
        printf '  %-9s starting or unhealthy (log: %s)\n' "$name" "$LOG_DIR/$name.log"
    fi
}

start_demo() {
    local open="${1:-}"
    say "betterdojade demo"
    say "  repo: $ROOT"
    say "  logs: $LOG_DIR"
    say ""

    if ! command -v npm >/dev/null 2>&1; then
        fail "npm is not installed"
        return 1
    fi
    if [ ! -d "$ROOT/node_modules" ]; then
        say "installing frontend dependencies..."
        (cd "$ROOT" && npm ci) || { fail "npm ci failed"; return 1; }
    fi

    if [ -n "$MOTIS_BIN" ] && [ -x "$MOTIS_BIN" ] && [ -d "$MOTIS_DATA" ]; then
        if [ -f "$PID_DIR/motis.pid" ] && alive "$PID_DIR/motis.pid"; then
            say "  motis already running (pid $(cat "$PID_DIR/motis.pid"))"
        else
            start_cmd motis "$MOTIS_BIN" server -d "$MOTIS_DATA"
        fi
    else
        say "  motis skipped (set MOTIS_BIN and MOTIS_DATA to start it)"
    fi

    local py=""
    py="$(python_bin)"
    if [ "${DELAY_REMOTE:-0}" = "1" ]; then
        if curl -fsS --max-time 3 "http://127.0.0.1:$DELAY_PORT/healthz" >/dev/null 2>&1; then
            say "  delay service remote at http://127.0.0.1:$DELAY_PORT"
        else
            warn "delay service is marked remote but http://127.0.0.1:$DELAY_PORT is not healthy; run scripts/tunnel.sh start"
        fi
    elif curl -fsS --max-time 3 "http://127.0.0.1:$DELAY_PORT/healthz" >/dev/null 2>&1; then
        say "  delay service already responding at http://127.0.0.1:$DELAY_PORT"
    elif [ -d "$ROOT/services/delay" ] && [ -n "$py" ] && python_has_delay_deps "$py"; then
        if [ -d "$DELAY_ESTIMATIONS" ] && [ -n "$(ls -A "$DELAY_ESTIMATIONS" 2>/dev/null)" ]; then
            start_cmd delay "$py" "$ROOT/services/delay/delay_service.py" \
                --models "$ROOT/services/delay/model" \
                --estimations "$DELAY_ESTIMATIONS" \
                --port "$DELAY_PORT" \
                --poll 60
        else
            warn "delay service skipped: no snapshots in $DELAY_ESTIMATIONS"
        fi
    else
        say "  delay service skipped (missing services/delay, python, numpy, or lightgbm)"
    fi

    if [ -d "$ROOT/services/status" ] && command -v python3 >/dev/null 2>&1; then
        (
            export MOTIS_URL="http://127.0.0.1:$MOTIS_PORT"
            export GTFS_DIR="$GTFS_DIR"
            export DELAY_URL="http://127.0.0.1:$DELAY_PORT"
            export PORT="$STATUS_PORT"
            start_cmd status python3 "$ROOT/services/status/status_service.py"
        )
    else
        say "  status service skipped (services/status not present)"
    fi

    if [ -x "$ROOT/node_modules/.bin/vite" ]; then
        start_cmd frontend "$ROOT/node_modules/.bin/vite" \
            --host 127.0.0.1 --port "$FRONTEND_PORT" --strictPort
    else
        start_cmd frontend npm --prefix "$ROOT" run dev -- \
            --host 127.0.0.1 --port "$FRONTEND_PORT" --strictPort
    fi

    say ""
    say "waiting for services..."
    local failed=0

    if alive "$PID_DIR/frontend.pid"; then
        if wait_url frontend "http://127.0.0.1:$FRONTEND_PORT/" 45; then
            say "  frontend  http://127.0.0.1:$FRONTEND_PORT/"
        else
            warn "frontend did not respond; see $LOG_DIR/frontend.log"
            failed=1
        fi
    fi

    if alive "$PID_DIR/delay.pid"; then
        if wait_url delay "http://127.0.0.1:$DELAY_PORT/healthz" 90; then
            say "  delay     http://127.0.0.1:$DELAY_PORT/predictions"
        else
            warn "delay service did not respond; see $LOG_DIR/delay.log"
        fi
    fi

    if alive "$PID_DIR/status.pid"; then
        if wait_url status "http://127.0.0.1:$STATUS_PORT/healthz" 20; then
            say "  status    http://127.0.0.1:$STATUS_PORT/status"
        else
            warn "status service did not respond; see $LOG_DIR/status.log"
        fi
    fi

    if alive "$PID_DIR/motis.pid"; then
        if wait_url motis "http://127.0.0.1:$MOTIS_PORT/api/v1/health" 60; then
            say "  motis     http://127.0.0.1:$MOTIS_PORT/api/v1/health"
        else
            warn "MOTIS did not respond; see $LOG_DIR/motis.log"
        fi
    fi

    say ""
    say "demo pages:"
    say "  app       http://127.0.0.1:$FRONTEND_PORT/"
    say "  delays    http://127.0.0.1:$FRONTEND_PORT/delays.html"
    if [ -d "$ROOT/services/status" ]; then
        if [ "$STATUS_PORT" = "8092" ]; then
            say "  status    http://127.0.0.1:$FRONTEND_PORT/status.html"
        else
            say "  status    http://127.0.0.1:$FRONTEND_PORT/status.html?api=http://127.0.0.1:$STATUS_PORT"
        fi
    fi
    say ""
    say "stop with: scripts/demo.sh stop"

    if [ "$open" = "--open" ] && command -v open >/dev/null 2>&1; then
        open "http://127.0.0.1:$FRONTEND_PORT/"
    fi

    return "$failed"
}

stop_demo() {
    say "stopping demo"
    for name in frontend status delay motis; do
        stop_one "$name"
    done
}

status_demo() {
    say "demo status"
    component_status frontend "http://127.0.0.1:$FRONTEND_PORT/"
    component_status status "http://127.0.0.1:$STATUS_PORT/healthz"
    if ! alive "$PID_DIR/delay.pid" && curl -fsS --max-time 3 "http://127.0.0.1:$DELAY_PORT/healthz" >/dev/null 2>&1; then
        printf '  %-9s remote  %s\n' "delay" "http://127.0.0.1:$DELAY_PORT"
    else
        component_status delay "http://127.0.0.1:$DELAY_PORT/healthz"
    fi
    component_status motis "http://127.0.0.1:$MOTIS_PORT/api/v1/health"
    say ""
    say "logs: $LOG_DIR"
}

check_demo() {
    local failed=0
    say "demo checks"

    if curl -fsS --max-time 3 "http://127.0.0.1:$FRONTEND_PORT/" >/dev/null 2>&1; then
        say "  frontend responds"
    else
        fail "frontend is not responding"
        failed=1
    fi

    for page in delays.html status.html; do
        if [ ! -f "$ROOT/public/$page" ]; then
            say "  $page not in this checkout"
        elif curl -fsS --max-time 3 "http://127.0.0.1:$FRONTEND_PORT/$page" >/dev/null 2>&1; then
            say "  $page responds"
        else
            fail "$page is not served"
            failed=1
        fi
    done

    if curl -fsS --max-time 3 "http://127.0.0.1:$DELAY_PORT/healthz" >/dev/null 2>&1; then
        local count last age
        count="$(curl -fsS --max-time 5 "http://127.0.0.1:$DELAY_PORT/predictions" \
            | python3 -c 'import json,sys; print(len(json.load(sys.stdin).get("predictions", [])))' 2>/dev/null || echo 0)"
        last="$(curl -fsS --max-time 5 "http://127.0.0.1:$DELAY_PORT/healthz" \
            | python3 -c 'import json,sys; print(int(json.load(sys.stdin).get("last_snapshot", 0)))' 2>/dev/null || echo 0)"
        say "  delay responds ($count predictions)"
        if [ "$last" -gt 0 ] 2>/dev/null; then
            age=$(( $(date +%s) - last ))
            if [ "$age" -le 600 ]; then
                say "  departure snapshots fresh (${age}s old)"
            else
                warn "departure snapshots are ${age}s old; check the collector"
            fi
        fi
    else
        warn "delay service is not responding"
    fi

    if curl -fsS --max-time 3 "http://127.0.0.1:$STATUS_PORT/status" >/dev/null 2>&1; then
        say "  status responds"
    else
        warn "status service is not responding"
    fi

    return "$failed"
}

command="${1:-start}"
case "$command" in
    start) shift || true; start_demo "${1:-}" ;;
    stop) stop_demo ;;
    status) status_demo ;;
    check) check_demo ;;
    *) fail "unknown command: $command"; exit 2 ;;
esac
