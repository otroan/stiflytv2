#!/usr/bin/env bash
# The read-only map viewer and API, on 127.0.0.1:8100 only.
#   deploy/viewer.sh start|stop|restart|status|watch|run
# Where the systemd unit stiflyt2-viewer is installed (deploy/systemd/install.sh), start, stop and restart go through
# systemd, which starts it again by itself when it falls over, and at boot; `run` is what the unit runs.
# `watch`, from cron every minute (* * * * * $HOME/stiflytv2/deploy/viewer.sh watch): starts the service again where it
# is not running or does not answer, says so in var/log/watch.log and with the feedback, and sends a heartbeat where
# one is set up (settings.heartbeat_url), so that a service outside tells somebody when the server itself is gone.
# Reach it from a laptop with:  ssh -N -L 8100:127.0.0.1:8100 <user>@<server>
# and open http://localhost:8100/
cd "$(dirname "$0")/.." || exit 1
mkdir -p var/log var/run
pidfile=var/run/viewer.pid

running() { [ -f "$pidfile" ] && kill -0 "$(cat "$pidfile")" 2>/dev/null; }
unit=stiflyt2-viewer
by_systemd() { systemctl is-enabled --quiet "$unit" 2>/dev/null; }

start() {
    if by_systemd; then sudo -n systemctl start "$unit" && echo "started by systemd"; return; fi
    if running; then echo "already running, pid $(cat "$pidfile")"; return; fi
    # What it says, with the time, into var/log/viewer.log (and what it was asked, viewer-access.log), each kept to a
    # size (deploy/logging.json); what is said before logging is set up, or by a crash, into viewer.out.
    nohup .venv/bin/uvicorn stiflyt2.api.app:app --host 127.0.0.1 --port 8100 --log-config deploy/logging.json \
        >> var/log/viewer.out 2>&1 < /dev/null &
    echo $! > "$pidfile"
    echo "started, pid $!"
}

stop() {
    if by_systemd; then sudo -n systemctl stop "$unit"; return; fi
    if running; then kill "$(cat "$pidfile")"; fi
    rm -f "$pidfile"
}

restart() {
    if by_systemd; then sudo -n systemctl restart "$unit" && echo "started again by systemd"; return; fi
    stop; sleep 1; start
}

status() {
    if by_systemd; then
        if systemctl is-active --quiet "$unit"; then echo "running, pid $(systemctl show -p MainPID --value "$unit") (systemd)"; return 0; fi
        echo "not running (systemd)"; return 1
    fi
    if running; then echo "running, pid $(cat "$pidfile")"; else echo "not running"; return 1; fi
}

# In the foreground, for the systemd unit: what it says goes to the log files (deploy/logging.json).
run() { exec .venv/bin/uvicorn stiflyt2.api.app:app --host 127.0.0.1 --port 8100 --log-config deploy/logging.json; }

# Whether it answers: 200 alive, 503 alive but the database is not, anything else (or nothing in 10 s) not at all.
answers() { curl -s -o /dev/null -m 10 -w '%{http_code}' http://127.0.0.1:8100/api/v1/alive; }

# Where none is set up there is nothing to send, and that is no failure of the watch.
beat() {
    if grep -q '^STIFLYT2_HEARTBEAT_URL=..' .env 2>/dev/null; then .venv/bin/stiflyt2 heartbeat viewer "$@" >/dev/null 2>&1; fi
}

watch() {
    local said
    said=$(answers)
    if [ "$said" = "200" ]; then beat; return; fi
    if [ "$said" = "503" ]; then          # the service is there and the database is not: starting it again is no help
        echo "$(date -u +%FT%TZ) the database does not answer" >> var/log/watch.log
        beat --failed
        return
    fi
    echo "$(date -u +%FT%TZ) not answering ($said): started again" >> var/log/watch.log
    restart >> var/log/watch.log 2>&1
    .venv/bin/stiflyt2 feedback failed "viewer" "it did not answer ($said), and was started again by the watch" >/dev/null 2>&1
    # The practice copy, where there is one, is started again with it.
    if [ -f var/practice/made ] && ! deploy/practice.sh status > /dev/null; then deploy/practice.sh start >> var/log/watch.log 2>&1; fi
}

case "${1:-}" in
    start) start ;;
    watch) watch ;;
    stop) stop ;;
    restart) restart ;;
    status) status ;;
    run) run ;;
    *) echo "usage: $0 start|stop|restart|status|watch|run"; exit 2 ;;
esac
