#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p userpatches/overlay/r3mini-rootfs
# CI performs this step before build dependencies/kernel compilation; local
# builds prepare fresh payloads by default. Only reuse within the same CI job.
prepare_casaos() {
    rm -rf userpatches/overlay/r3mini-casaos
    bash firmware/r3mini/install-casaos.sh --prepare userpatches/overlay/r3mini-casaos
}
case "${1:-}" in
    --prepare-only) prepare_casaos; exit 0 ;;
    --build-prepared)
        shift
        [[ "${GITHUB_ACTIONS:-}" == true ]] || { echo "Use a fresh local build instead." >&2; exit 1; }
        bash firmware/r3mini/install-casaos.sh --validate userpatches/overlay/r3mini-casaos
        ;;
    *) prepare_casaos ;;
esac
rm -f userpatches/overlay/r3mini-rootfs/etc/systemd/system/r3mini-casaos-setup.{service,timer} userpatches/overlay/r3mini-rootfs/usr/local/sbin/r3mini-casaos-setup
cp -a firmware/r3mini/rootfs/. userpatches/overlay/r3mini-rootfs/
find userpatches/overlay/r3mini-rootfs -type d -name __pycache__ -prune -exec rm -rf {} +
cp firmware/r3mini/customize-image.sh userpatches/customize-image.sh
cp firmware/r3mini/install-casaos.sh userpatches/overlay/r3mini-install-casaos.sh
mkdir -p userpatches/overlay/r3mini-fan
cp firmware/r3mini/casaos-controls/fan/{agent.py,setup-key.py,index.html,web.py,theme.js,casa.js,casa.css,install-ui.py,install.sh,r3-control@fan.service,r3-fan-web.service} userpatches/overlay/r3mini-fan/
chmod +x userpatches/customize-image.sh
./compile.sh build BOARD=bananapir3mini BRANCH=current RELEASE=noble \
    BUILD_MINIMAL=no BUILD_DESKTOP=no KERNEL_CONFIGURE=no EXPERT=yes \
    ENABLE_EXTENSIONS=docker-ce COMPRESS_OUTPUTIMAGE=sha,img,xz \
    "$@"
