#!/bin/bash
set -euo pipefail
[[ "$1" == noble && "$3" == bananapir3mini ]] || exit 1
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends network-manager modemmanager libqmi-utils libmbim-utils usbutils python3-flask python3-dbus gunicorn nvme-cli mmc-utils curl ca-certificates smartmontools
cp -a /tmp/overlay/r3mini-rootfs/. /
chmod 0755 /usr/local/sbin/r3mini-*
install -d -m 0755 /opt/r3mini-casaos
# Fetch the official installer during image generation. It needs a live Docker daemon.
curl --fail --location --proto '=https' --proto-redir '=https' --retry 3 --max-time 120 \
    https://get.casaos.io -o /opt/r3mini-casaos/installer.sh
bash -n /opt/r3mini-casaos/installer.sh
(cd /opt/r3mini-casaos && sha256sum installer.sh > installer.sha256)
systemctl enable NetworkManager.service ModemManager.service docker.service \
    r3mini-modem.service r3mini-modem-recovery.service r3mini-casaos-setup.timer
apt-get clean
