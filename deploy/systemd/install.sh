#!/usr/bin/env bash
# Put the service and the practice copy in systemd's hands, and the check every minute. Run once, as root, from the
# checkout of the user the service runs as:
#   sudo deploy/systemd/install.sh
# It stops the two as they run now (started by hand or at boot from cron), installs and starts the units, lets the
# user start them again without a password (deploy/viewer.sh restart goes on working), and takes the start at boot
# out of the user's crontab. `systemctl status stiflyt2-viewer` says how it stands.
set -eu
[ "$(id -u)" = 0 ] || { echo "run it with sudo"; exit 1; }
user=${SUDO_USER:?run it with sudo, as the user the service runs as}
dir=$(cd "$(dirname "$0")/../.." && pwd)
here="$dir/deploy/systemd"
fill() { sed "s|@USER@|$user|g; s|@DIR@|$dir|g" "$here/$1"; }

sudoers=$(mktemp)
fill sudoers > "$sudoers"
visudo -cf "$sudoers" > /dev/null
install -m 0440 "$sudoers" /etc/sudoers.d/stiflyt2
rm -f "$sudoers"
for unit in stiflyt2-viewer.service stiflyt2-practice.service stiflyt2-watch.service stiflyt2-watch.timer; do
    fill "$unit" > "/etc/systemd/system/$unit"
done
systemctl daemon-reload

# As they run now: stopped, so that the units can take the ports.
sudo -u "$user" "$dir/deploy/viewer.sh" stop || true
sudo -u "$user" "$dir/deploy/practice.sh" stop || true
systemctl enable --now stiflyt2-viewer.service
[ -f "$dir/var/practice/made" ] && systemctl enable --now stiflyt2-practice.service
systemctl enable --now stiflyt2-watch.timer

# The start at boot from cron is systemd's now.
crontab -u "$user" -l 2>/dev/null | grep -v 'deploy/viewer.sh start' | crontab -u "$user" -
systemctl --no-pager --lines=0 status stiflyt2-viewer.service stiflyt2-practice.service stiflyt2-watch.timer || true
