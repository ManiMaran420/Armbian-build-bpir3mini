#!/bin/bash
# Install official arm64 release archives inside the image chroot.
set -euo pipefail
[[ "$(dpkg --print-architecture)" == arm64 ]] || exit 1
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
fetch() {
    curl --fail --location --proto '=https' --proto-redir '=https' \
        --retry 3 --max-time 300 "$1" -o "$2"
}
record() { sha256sum "$1" >> releases.sha256; }
extract() {
    python3 - "$1" <<'PY'
import sys, tarfile
with tarfile.open(sys.argv[1], "r:gz") as archive:
    archive.extractall(".", filter="data")
PY
}
component() {
    local repo="$1" tag="$2" module="$3"
    local base="https://github.com/IceWhaleTech/$repo/releases/download/$tag"
    local file="linux-arm64-$module-$tag.tar.gz"
    fetch "$base/$file" "$file"
    fetch "$base/checksums.txt" "$repo-checksums.txt"
    awk -v file="$file" '$2 == file || $2 == "*"file {print}' "$repo-checksums.txt" > verify.sha256
    [[ $(wc -l < verify.sha256) -eq 1 ]]
    sha256sum -c verify.sha256
    record "$file"
    extract "$file"
}
component CasaOS-Gateway v0.4.4-1 casaos-gateway
component CasaOS-MessageBus v0.4.5 casaos-message-bus
component CasaOS-UserService v0.4.8 casaos-user-service
component CasaOS-LocalStorage v0.4.4 casaos-local-storage
component CasaOS-AppManagement v0.4.8 casaos-app-management
component CasaOS v0.4.15 casaos
component CasaOS-CLI v0.4.4 casaos-cli
ui=linux-all-casaos-v0.4.25.tar.gz
fetch "https://github.com/IceWhaleTech/CasaOS-UI/releases/download/v0.4.25/$ui" "$ui"
echo "390d399ba89aeba9ce2747ea58348acb0c86740fb55a6e617eb42a1d3f715bf5  $ui" | sha256sum -c -
record "$ui"
extract "$ui"

# Use the release sysroot, not the live installer (which starts Docker and services).
[[ -d build/sysroot && -s build/sysroot/var/lib/casaos/www/index.html ]]
install -d build/sysroot/var/lib/casaos
find build/sysroot -type f -printf '/%P\n' > build/sysroot/var/lib/casaos/manifest
cp -a build/sysroot/. /
install -d /var/lib/casaos/{db,apps,appstore,conf} /var/log/casaos /DATA
for sample in /etc/casaos/*.sample; do
    [[ -s "$sample" ]]
    target=${sample%.sample}
    [[ -e "$target" ]] || cp -a "$sample" "$target"
done
sed -i 's/^port=.*/port=80/' /etc/casaos/gateway.ini

# Seed the official default app catalog. Containers still download on demand.
fetch https://github.com/IceWhaleTech/CasaOS-AppStore/releases/download/v2.0.25/main.zip main.zip
echo "397fd76177faa6cfd0c6c9fdc71bd1876fb2ac27ed8f4d51ae57c94c6f9438ce  main.zip" | sha256sum -c -
record main.zip
mkdir catalog
unzip -q main.zip -d catalog
mapfile -t roots < <(find catalog -maxdepth 3 -type d -name Apps)
(( ${#roots[@]} == 1 ))
install -d /var/lib/casaos/appstore/default
cp -a "$(dirname "${roots[0]}")/." /var/lib/casaos/appstore/default/
install -m 0644 releases.sha256 /var/lib/casaos/r3mini-release-checksums.txt

services=(casaos-gateway casaos-message-bus casaos-user-service casaos-local-storage casaos-app-management casaos)
for svc in "${services[@]}"; do
    test -x "/usr/bin/$svc"
    test -s "/usr/lib/systemd/system/$svc.service"
    systemctl --root=/ enable "$svc.service"
done
test -x /usr/bin/casaos-cli
test -s /var/lib/casaos/www/index.html
systemctl --root=/ enable rclone.service
# Avoid enabling USB auto-mount or formatting any user drives.
echo 'CasaOS binaries, UI, default catalog, configuration and services installed.'
