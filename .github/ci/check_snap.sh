#!/usr/bin/env bash
# Install the built snap and open its window as a person would. 1.10.0 shipped
# a snap that installed and then did nothing at all, silently, because the
# bundle's environment fixups took apart what the gnome extension had set up
# (issue #81).
#   .github/ci/check_snap.sh <zimi.snap>
set -exo pipefail

# A desktop session, not a bare display: a session bus with
# xdg-desktop-portal on it. The 1.10.1 snap passed this check on a
# bare Xvfb and showed a black window on Xubuntu and Mint, because
# there the portal refused WebKit's network check (issue #81).
sudo apt-get install -y -qq xvfb dbus-x11 xdg-desktop-portal xdg-desktop-portal-gtk >/dev/null
sudo snap install --dangerous "$1"
# A sideloaded snap gets no auto-connections: wire what the
# snapcraft.yaml asks for, and say so when one will not connect.
for plug in $(snap connections zimi | awk 'NR>1 && $3 == "-" {print $2}'); do
  sudo snap connect "$plug" || echo "could not connect $plug"
done
snap connections zimi
mkdir -p "$HOME/zimi-smoke"
# A real user session, not dbus-run-session: `snap run` asks the
# session bus's systemd for a scope, and a bare dbus-run-session
# bus has none, so snapd refused to start the app at all ("not a
# snap cgroup"). Lingering gives the runner user its own systemd
# and session bus, as a desktop login does.
sudo loginctl enable-linger "$(id -un)"
export XDG_RUNTIME_DIR="/run/user/$(id -u)"
for i in $(seq 1 30); do [ -S "$XDG_RUNTIME_DIR/bus" ] && break; sleep 1; done
export DBUS_SESSION_BUS_ADDRESS="unix:path=$XDG_RUNTIME_DIR/bus"
# The display first, so the portal's GTK backend can start on it.
Xvfb :99 -screen 0 1280x800x24 >/tmp/xvfb.log 2>&1 &
export DISPLAY=:99
export XDG_CURRENT_DESKTOP=GNOME
sleep 2
# A desktop login hands its display to the services the session
# bus starts; without this the portal's GTK backend could not open
# one, and each portal call waited 25 s for it (six of them held
# WebKit's first page past the time limit).
dbus-update-activation-environment --systemd DISPLAY XDG_CURRENT_DESKTOP
/usr/libexec/xdg-desktop-portal >/tmp/portal.log 2>&1 &
sleep 3
ZIMI_DESKTOP_SMOKE=app ZIMI_DESKTOP_SMOKE_DWELL=2 ZIM_DIR="$HOME/zimi-smoke" \
  timeout 180 snap run zimi 2>&1 | tee /tmp/snap-smoke.log || true
grep -i "portal" /tmp/snap-smoke.log /tmp/portal.log || true
if ! grep -q "SMOKE: app rendered" /tmp/snap-smoke.log; then
  echo "::error::The snap did not open its window; a release would ship without it."
  exit 1
fi
