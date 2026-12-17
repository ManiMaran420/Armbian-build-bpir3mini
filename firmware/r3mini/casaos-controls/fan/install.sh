#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $EUID = 0 ]] || { echo 'Run with sudo'; exit 1; }
image=false
case "${1:-}" in
  --image) image=true ;;
  '') grep -aq 'bananapi,bpi-r3mini' /sys/firmware/devicetree/base/compatible || exit 1
      if command -v docker >/dev/null && docker inspect r3-fan >/dev/null 2>&1; then
          echo 'Remove the old r3-fan container first. Keep /var/lib/r3-fan.' >&2; exit 1
      fi ;;
  *) exit 2 ;;
esac
test -s /var/lib/casaos/www/index.html || { echo 'Install CasaOS first'; exit 1; }
# Numeric credentials alone can fail systemd's user lookup on Armbian.
# Keep the existing private key/socket group and use a named, non-login user.
ensure_fan_user() {
    local group_record
    group_record=$(getent group 65532 || true)
    if [[ -n "$group_record" && ${group_record%%:*} != r3-fan-web ]]; then
        echo 'Group 65532 belongs to another account. No permissions changed.' >&2
        return 1
    fi
    if ! getent passwd r3-fan-web >/dev/null; then
        systemd-sysusers - <<'SYSUSERS'
g r3-fan-web 65532
u r3-fan-web -:r3-fan-web "R3 Fan Control" /nonexistent /usr/sbin/nologin
SYSUSERS
    fi
    if [[ $(id -u r3-fan-web) == 0 || $(id -g r3-fan-web) != 65532 || $(getent group r3-fan-web | cut -d: -f3) != 65532 || $(getent passwd r3-fan-web | cut -d: -f7) != /usr/sbin/nologin ]]; then
        echo 'Unexpected r3-fan-web account. Refusing to start the service.' >&2
        return 1
    fi
}
ensure_fan_user
install -d -m755 /opt/r3-fan/web
install -m644 agent.py setup-key.py /opt/r3-fan/
install -m644 index.html web.py /opt/r3-fan/web/
install -m644 r3-control@fan.service r3-fan-web.service /etc/systemd/system/
python3 -I -B install-ui.py /var/lib/casaos/www
if $image; then
    systemctl --root=/ enable r3-control@fan.service r3-fan-web.service
else
    systemctl daemon-reload
    systemctl enable r3-control@fan.service r3-fan-web.service
    systemctl restart r3-control@fan.service r3-fan-web.service
    echo 'Read the board key using sudo cat /var/lib/r3-fan/key'
fi
