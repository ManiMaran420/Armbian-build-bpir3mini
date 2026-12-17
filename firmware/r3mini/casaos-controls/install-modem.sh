#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $EUID = 0 ]] || { echo "Use sudo bash install-modem.sh"; exit 1; }
grep -aq 'bananapi,bpi-r3mini' /sys/firmware/devicetree/base/compatible || { echo "Board mismatch"; exit 1; }
modem=modem
service=r3mini-modem.service
init=r3mini-modem-init
profile=r3mini-cellular.nmconnection
if [[ ! -f modem/modem.py ]]; then
    modem=../rootfs/opt/r3mini-modem
    service=../rootfs/etc/systemd/system/r3mini-modem.service
    init=../rootfs/usr/local/sbin/r3mini-modem-init
    profile=../rootfs/etc/NetworkManager/system-connections/r3mini-cellular.nmconnection
fi
[[ -s $modem/app.js && -s $modem/modem.py ]] || { echo "Use the full ZIP or keep the sibling rootfs directory."; exit 1; }
dest=/opt/r3mini-modem
backup=/var/backups/r3mini-ui-$(date +%Y%m%d-%H%M%S)
if [[ -f $dest/modem.py ]]; then
    for op in send-sms delete-sms vendor-bands; do
        grep -q "$op" "$dest/modem.py" || { echo "Existing modem backend lacks $op. Stopped."; exit 1; }
    done
    install -d -m700 "$backup"
    cp -a "$dest"/{app.js,index.html,style.css} "$backup/"
    echo "Original modem UI saved in $backup"
    current=$(python3 -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read().strip()).hexdigest())' "$dest/modem.py")
    if [[ $current = 0ea4906f7541c960f262f54a7aa174dca0cf65dce271361efaeaab8e623c3a70 ]]; then
        cp -a "$dest/modem.py" "$backup/"
        install -m644 "$modem/modem.py" "$dest/"
        systemctl reload-or-restart r3mini-modem.service
    elif ! cmp -s "$modem/modem.py" "$dest/modem.py"; then
        echo "Custom modem backend preserved. USSD and multiline SMS may be unavailable."
    fi
else
    for tool in /usr/bin/gunicorn nmcli mmcli; do command -v "$tool" >/dev/null || { echo "Missing $tool. See README."; exit 1; }; done
    /usr/bin/python3 -c 'import flask, serial, dbus'
    [[ ! -e /etc/systemd/system/r3mini-modem.service && ! -e /usr/local/sbin/r3mini-modem-init ]] || { echo "Partial modem installation found. Check existing service first."; exit 1; }
    install -d -m755 "$dest"
    install -m644 "$modem"/{modem,advanced,firmware_update}.py "$dest/"
    install -m755 "$init" /usr/local/sbin/
    install -m644 "$service" /etc/systemd/system/
    if ! nmcli con show r3mini-cellular >/dev/null 2>&1 && [[ ! -e /etc/NetworkManager/system-connections/r3mini-cellular.nmconnection ]]; then
        sed 's/^autoconnect=true$/autoconnect=false/' "$profile" | install -m600 /dev/stdin /etc/NetworkManager/system-connections/r3mini-cellular.nmconnection
        nmcli connection load /etc/NetworkManager/system-connections/r3mini-cellular.nmconnection
    fi
    systemctl daemon-reload
fi
install -m644 "$modem"/{app.js,index.html,style.css} Apache-2.0.txt "$dest/"
systemctl enable --now r3mini-modem.service
echo 'Modem login: admin. Read password with sudo cat /var/lib/r3mini-modem/password'
