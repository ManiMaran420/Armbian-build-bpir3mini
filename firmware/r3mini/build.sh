#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p userpatches/overlay/r3mini-rootfs
cp -a firmware/r3mini/rootfs/. userpatches/overlay/r3mini-rootfs/
cp firmware/r3mini/customize-image.sh userpatches/customize-image.sh
chmod +x userpatches/customize-image.sh
./compile.sh build BOARD=bananapir3mini BRANCH=current RELEASE=noble \
    BUILD_MINIMAL=no BUILD_DESKTOP=no KERNEL_CONFIGURE=no EXPERT=yes \
    ENABLE_EXTENSIONS=docker-ce COMPRESS_OUTPUTIMAGE=sha,img,xz \
    "$@"
