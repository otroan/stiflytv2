#!/usr/bin/env bash
# Nightly copy of everything that is yours (core and history), and of who uses
# the tool and the feedback kept. Run from cron:
#   50 3 * * * $HOME/stiflytv2/deploy/backup-nightly.sh
# Copies go to var/backup; the newest 14 of each kind are kept. Appends to
# var/log/backup.log. A failure is kept with the feedback, and the page says so.
#
# Off the server, the copies go to the bucket (`stiflyt2 files nightly`): the newest 14 of each kind, with the photos
# and tracks people have added. (Until 2026-12-12 they were also pushed to a git repository on GitHub, which stopped
# taking them when the copy of what is yours grew past its 100 MB a file.)
#
# Last, what the page would warn of is sent, where a way to send is set up: so a
# nightly check that has stopped is told by the copy, and a copy that has stopped
# by the check three hours later.
cd "$(dirname "$0")/.." || exit 1
mkdir -p var/log var/backup
exec >> var/log/backup.log 2>&1
echo "== $(date -u +%FT%TZ)"
# Last, whatever happened: what the page would warn of is sent, and a heartbeat (failed where the copy did).
trap 'done=$?; .venv/bin/stiflyt2 health --alert; .venv/bin/stiflyt2 heartbeat nightly-copy $([ $done -ne 0 ] && echo --failed)' EXIT
out=$(.venv/bin/stiflyt2 overlay backup --to var/backup --keep 14 2>&1)
status=$?
echo "$out"
echo "exit $status"
if [ $status -ne 0 ]; then
    .venv/bin/stiflyt2 feedback failed "nightly copy" "$(echo "$out" | tail -3 | tr '\n' ' ')"
    exit $status
fi

# To the bucket too, where one is set up (the settings s3_*): the photos and tracks it lacks, the newest copy of each
# kind, and a check that every photo and track that is kept is there. With no bucket this says so and does nothing.
files=$(.venv/bin/stiflyt2 files nightly 2>&1)
fstatus=$?
echo "$files"
echo "files exit $fstatus"
if [ $fstatus -ne 0 ]; then
    .venv/bin/stiflyt2 feedback failed "nightly copy to the bucket" "$(echo "$files" | tail -3 | tr '\n' ' ')"
fi
exit $fstatus
