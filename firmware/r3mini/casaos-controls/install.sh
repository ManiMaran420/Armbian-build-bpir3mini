#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $EUID = 0 ]] || { echo "Use sudo bash install.sh"; exit 1; }
grep -aq 'bananapi,bpi-r3mini' /sys/firmware/devicetree/base/compatible || { echo "Board mismatch"; exit 1; }
for tool in systemctl python3 docker ip nmcli mmcli; do command -v "$tool" >/dev/null || { echo "Missing $tool"; exit 1; }; done
docker info >/dev/null
python3 -B -m unittest -v test_controls test_web test_fusion
install -d -m755 /opt/r3-controls/web
install -m644 agent.py /opt/r3-controls/
install -m644 web.py index.html /opt/r3-controls/web/
install -m644 r3-control@.service /etc/systemd/system/
systemctl daemon-reload
for app in fan router; do
    dir=/var/lib/r3-$app
    install -d -o root -g 65532 -m750 "$dir"
    if [[ ! -s $dir/key ]]; then
        (umask 077; python3 -c 'import secrets; print(secrets.token_urlsafe(24))' > "$dir/key")
    fi
    chown root:65532 "$dir/key"
    chmod 640 "$dir/key"
    systemctl enable "r3-control@$app.service"
    systemctl restart "r3-control@$app.service"
    for i in {1..30}; do [[ -S $dir/control ]] && break; sleep .1; done
    [[ -S $dir/control ]] || { echo "Check journalctl -u r3-control@$app"; exit 1; }
    python3 - "$dir/control" <<'CHECK'
import socket, sys, json
with socket.socket(socket.AF_UNIX) as s:
    s.settimeout(45)
    s.connect(sys.argv[1])
    s.sendall(b'{"action":"status"}\n')
    d=json.loads(s.makefile('rb').readline())
    print(d.get('error') or 'Live status check passed')
CHECK
    echo "$app key: $(cat "$dir/key")"
    if [[ ${1:-} = --compose ]]; then
        docker compose -f "$app/docker-compose.yml" up -d
    fi
done
bash ./install-modem.sh
for container in r3-fan r3-router; do
    if [[ $(docker inspect --format "{{.State.Running}}" "$container" 2>/dev/null || true) = true ]] && [[ $(docker inspect --format '{{range .Mounts}}{{.Source}} {{end}}' "$container") = *"/opt/r3-controls/web "* ]]; then docker restart "$container"; fi
done
echo "Host ready. Unless using --compose, import the two docker-compose.yml files separately in CasaOS."
