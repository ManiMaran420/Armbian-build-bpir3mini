#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p userpatches/overlay/r3mini-rootfs
# Preflight before invoking the expensive Armbian build. Never reuse stale assets.
rm -rf userpatches/overlay/r3mini-casaos
bash firmware/r3mini/install-casaos.sh --prepare userpatches/overlay/r3mini-casaos
rm -f userpatches/overlay/r3mini-rootfs/etc/systemd/system/r3mini-casaos-setup.{service,timer} userpatches/overlay/r3mini-rootfs/usr/local/sbin/r3mini-casaos-setup
cp -a firmware/r3mini/rootfs/. userpatches/overlay/r3mini-rootfs/
find userpatches/overlay/r3mini-rootfs -type d -name __pycache__ -prune -exec rm -rf {} +
cp firmware/r3mini/customize-image.sh userpatches/customize-image.sh
cp firmware/r3mini/install-casaos.sh userpatches/overlay/r3mini-install-casaos.sh
chmod +x userpatches/customize-image.sh
./compile.sh build BOARD=bananapir3mini BRANCH=current RELEASE=noble \
    BUILD_MINIMAL=no BUILD_DESKTOP=no KERNEL_CONFIGURE=no EXPERT=yes \
    ENABLE_EXTENSIONS=docker-ce COMPRESS_OUTPUTIMAGE=sha,img,xz \
    "$@"
