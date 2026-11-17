#!/usr/bin/env bash
# SSH tunnel from the local machine to the delay service on the homeserver.
#
# Usage:
#   scripts/tunnel.sh start
#   scripts/tunnel.sh stop
#   scripts/tunnel.sh status
#
# Environment:
#   HOMESERVER   SSH target (default: yan@192.168.0.129)
#   DELAY_PORT   local and remote port (default: 8091)

set -u

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_DIR="${DEMO_RUN_DIR:-$ROOT/.demo}"
PID_DIR="$RUN_DIR/pids"
LOG_DIR="$RUN_DIR/logs"
mkdir -p "$PID_DIR" "$LOG_DIR"

HOMESERVER="${HOMESERVER:-yan@192.168.0.129}"
DELAY_PORT="${DELAY_PORT:-8091}"
PIDFILE="$PID_DIR/tunnel.pid"
LOGFILE="$LOG_DIR/tunnel.log"

say() { printf '%s\n' "$*"; }
fail() { printf 'error: %s\n' "$*" >&2; }

alive() {
    [ -f "$PIDFILE" ] || return 1
    kill -0 "$(cat "$PIDFILE")" 2>/dev/null
}

healthy() {
    curl -fsS --max-time 3 "http://127.0.0.1:$DELAY_PORT/healthz" >/dev/null 2>&1
}

start_tunnel() {
    if alive; then
        say "tunnel already running (pid $(cat "$PIDFILE"))"
        return 0
    fi
    if healthy; then
        say "port $DELAY_PORT already answers; not starting another tunnel"
        return 0
    fi
    : >"$LOGFILE"
    ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 \
        -L "$DELAY_PORT:127.0.0.1:$DELAY_PORT" "$HOMESERVER" >>"$LOGFILE" 2>&1 &
    echo $! >"$PIDFILE"
    say "tunnel starting to $HOMESERVER (pid $(cat "$PIDFILE"))"

    local i=0
    while [ "$i" -lt 15 ]; do
        if healthy; then
            say "delay API available at http://127.0.0.1:$DELAY_PORT"
            return 0
        fi
        if ! alive; then
            fail "tunnel exited; see $LOGFILE"
            return 1
        fi
        sleep 1
        i=$((i + 1))
    done
    fail "tunnel did not become healthy; see $LOGFILE"
    return 1
}

stop_tunnel() {
    if ! alive; then
        rm -f "$PIDFILE"
        say "tunnel is not running"
        return 0
    fi
    local pid
    pid="$(cat "$PIDFILE")"
    kill "$pid" 2>/dev/null || true
    rm -f "$PIDFILE"
    say "tunnel stopped"
}

status_tunnel() {
    if alive; then
        printf 'tunnel  running (pid %s) ' "$(cat "$PIDFILE")"
        if healthy; then
            printf 'ok\n'
        else
            printf 'not healthy\n'
        fi
    else
        printf 'tunnel  stopped\n'
    fi
}

case "${1:-start}" in
    start) start_tunnel ;;
    stop) stop_tunnel ;;
    status) status_tunnel ;;
    *) fail "unknown command: ${1:-}"; exit 2 ;;
esac
