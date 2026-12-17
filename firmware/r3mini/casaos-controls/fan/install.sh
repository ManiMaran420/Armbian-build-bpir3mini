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
