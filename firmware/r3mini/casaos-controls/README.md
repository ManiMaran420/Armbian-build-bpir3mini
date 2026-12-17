# R3 Mini controls for CasaOS

Two ARM64 apps for the BPI-R3 Mini running Armbian. This version includes the modem and SMS pages on port 8787. The earlier hosted demo shows the previous design only. This is a hardware-untested first release.

## Firmware mapping

Built against the read-only BananaWRT 25.12.2 stable image 371bc8c, ImmortalWrt r38135. The two apps and the modem service adapt selected LuCI views to Armbian. These are separate from the original firmware package scripts.

- Fan Control has status and configuration tabs. Temperature history is held in memory for up to 24 hours. An optional 60–75 °C boost threshold is saved across boots. First test airflow manually. The threshold is disabled by default.
- Interfaces, bridges, Wi-Fi, routing, DHCP, DNS and nftables pages report live state. The six Firewall tabs are read-only and do not replace Docker rules. Port forwards include redirects. NAT control is via LAN sharing. No firewall or DNS editor is included.
- NetworkManager can activate existing WireGuard and OpenVPN profiles. Use a separate wired management route. A VPN can change DNS, routes or your SSH connection. No keys are imported.
- Optional system tools include nftables, iw, wireguard-tools, vnstat, network-manager-openvpn and resolvectl. Missing probes report unavailable. Do not start a system-wide firewall service just to display existing nftables rules.
- ModemManager manages MBIM and QMI. This package does not solve USB cold-boot enumeration or change kernel APST.

## Install

Copy the full apps directory from the ZIP to the board. In a Git checkout keep firmware/r3mini/rootfs beside casaos-controls. Use a trusted wired connection. Requires Python 3.9+, systemd, Docker, iproute2, NetworkManager, ModemManager and CasaOS. NetworkManager shared mode also needs dnsmasq-base and a working NAT backend. The existing r3mini-all-in-one image supplies the cellular profile. On other installations the app can still display routes, but cellular activation needs that same UUID.

For a stock board without the modem service, install dependencies first.

    sudo apt-get update
    sudo apt-get install gunicorn python3-flask python3-dbus python3-serial dnsmasq-base

Run from the apps directory on the board. If you already imported the previous CasaOS containers, this refreshes both dashboards and restarts the running R3 containers. You do not need to import them again.

    sudo bash install.sh

This installs two local systemd services, runs status checks and prints separate keys. Only share the keys with board administrators. Re-read them with sudo cat /var/lib/r3-{fan,router}/key. Check any reported sensor or modem errors before using controls.

In CasaOS, open App Store → Custom Install → Import. Import fan/docker-compose.yml and router/docker-compose.yml separately. Check that the host paths, read-only mounts, user 65532 and host network are preserved. Alternatively use sudo bash install.sh --compose to launch both directly with Docker Compose v2 instead of importing. Do not use both methods. Internet access is needed to pull python:3.12-alpine.

From Windows PowerShell, replace USER and BOARD_IP with your SSH account and board address. Keep the tunnel open.

    ssh -N -L 8891:127.0.0.1:8891 -L 8892:127.0.0.1:8892 -L 8787:127.0.0.1:8787 USER@BOARD_IP

Open http://127.0.0.1:8891/ and http://127.0.0.1:8892/ in the browser on that PC. Use the direct URLs if CasaOS opens the board address. Use http://127.0.0.1:8787/#inbox for SMS or http://127.0.0.1:8787/#lte for preferred bands. Sign in as admin with the password from sudo cat /var/lib/r3mini-modem/password. The browser may cache HTTP Basic credentials until closed. The sidebar links use all three forwarded ports.

## BananaWRT-style pages

- Adapted the LuCI OpenWrt 2020 header and sidebar from https://github.com/openwrt/luci/tree/openwrt-24.10/themes/luci-theme-openwrt-2020 (Apache-2.0, see Apache-2.0.txt). System fonts replace the theme font. The Armbian controls use custom forms. The fan page is an adaptation. It does not import LuCI fan scripts.
- Menu references are https://github.com/SuperKali/luci-app-modemband and https://github.com/4IceG/luci-app-sms-tool-js. This is a separate Armbian interface. No BananaWRT image or proprietary packages are installed.
- SMS Messages lists received texts stored on the modem. Search, reply, send and delete use the authenticated modem service. Verify recipient, message, SIM plan and charges before sending. Deletion is permanent. The bundled backend reads JSON to preserve multiline messages. USSD supports one carrier request. Export individual texts manually. No automatic deletion or forwarding.
- Use Ethernet and confirm maintenance mode for vendor band queries or changes. Even reading vendor bands can disconnect data. Blank reads the selection. Only enter bands supported by your modem and network. Firmware flashing requires separate verified firmware, tools and the all-in-one flash service. This package does not install that service.
- For modem UI only run sudo bash install-modem.sh. The installer backs up the old web files. It also backs up and upgrades the modem backend when it matches the previous bundled version, restarting the service. Custom backends are retained. To restore, copy the backed-up files to /opt/r3mini-modem/ and restart r3mini-modem. Avoid installing during modem maintenance. On a fresh install it creates the service and, if missing, a Bouygues profile with autoconnect initially disabled. Disable a newly installed service with sudo systemctl disable --now r3mini-modem. Do not remove a preexisting service.
- Run node test_ui.js from this directory to exercise simulated UI actions without contacting a modem.

## Access controls

 Each app keeps its key in page memory until refresh. No public admin listener or Docker socket is required. Reserve GID 65532 for these apps, since group members can use the control sockets.

## First hardware check

- Compare CPU temperature with /sys/class/thermal/thermal_zone*/temp. Check the NVMe composite sensor if available. No partitions or SSD settings are changed.
- Fan control requires the expected R3 Mini compatible string, DT levels 255/96/0, one three-state pwm-fan and a CPU sensor. On a cool board request 5 min, verify airflow physically and select Auto. State is a driver request, not measured RPM. If the fan slows down, select Auto immediately and stop testing. Thermal policy stays enabled and may override writes. The agent reapplies state 2 during boost. After expiry it restores the prior state only when cool and still at 2. Otherwise the kernel retains control. A service interruption can leave state 2 until the kernel changes it.
- Compare WAN with ip route and modem with mmcli -L. Signal quality is ModemManager's percentage. USB drivers reflect all bound USB network drivers in the supported list. Neighbors are cached IPv4 peers. Traffic totals cover the current default interface. Cellular activation uses profile 29d9713f-7e3a-4a05-a20c-da0f0b970f09 and respects the existing route metrics. Ethernet may remain preferred.
- For sharing, use a spare managed Ethernet port with a trusted isolated client and carrier, no assigned addresses, no bridge and NetworkManager state 30. Never attach an existing LAN with a DHCP server. Start sharing, renew the client's DHCP lease and verify connectivity. Sharing can expose host services to that client. Stop sharing in the app before uninstalling. Autoconnect is off. After a reboot remove any inactive profile with Stop sharing before recreating it. Docker forwarding policy may block traffic. Inspect the firewall before changing anything.
- ImmortalWrt references include the uploaded 6.12.63 xhci-mtk-hcd and qmi_wwan_q module packages and BananaWRT's separation of cellular and LAN management. The apps use native Armbian drivers, NetworkManager and ModemManager. They do not install APKs or replace the firmware.

## Diagnostics and removal

    python3 -B -m unittest -v
    sudo journalctl -u r3-control@fan -u r3-control@router -b
    docker logs r3-fan
    docker logs r3-router

Select Auto and stop sharing first. Remove both apps in CasaOS or use docker compose -f fan/docker-compose.yml down and repeat for router. Disable the agents with sudo systemctl disable --now r3-control@fan r3-control@router. The keys remain under /var/lib/r3-fan and /var/lib/r3-router. Application files live under /opt/r3-controls and /etc/systemd/system/r3-control@.service.
