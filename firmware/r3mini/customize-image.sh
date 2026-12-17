#!/bin/bash
set -euo pipefail
[[ "$1" == noble && "$3" == bananapir3mini ]] || exit 1
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends network-manager modemmanager libqmi-utils libmbim-utils usbutils python3-flask python3-dbus python3-serial gunicorn nvme-cli pciutils mmc-utils curl ca-certificates smartmontools samba samba-common-bin cifs-utils net-tools udevil ntfs-3g parted exfatprogs rclone mergerfs fuse3 unzip
cp -a --no-preserve=ownership /tmp/overlay/r3mini-rootfs/. /
chmod 0755 /usr/local/sbin/r3mini-*
chmod 0600 /etc/NetworkManager/system-connections/r3mini-cellular.nmconnection
bash /tmp/overlay/r3mini-install-casaos.sh --install /tmp/overlay/r3mini-casaos
bash /tmp/overlay/r3mini-fan/install.sh --image
systemctl --root=/ enable NetworkManager.service ModemManager.service docker.service \
    r3mini-modem.service r3mini-modem-recovery.service r3mini-nvme-check.service
apt-get clean
