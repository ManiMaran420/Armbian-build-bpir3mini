# R3 Mini controls for CasaOS

Two ARM64 apps for the BPI-R3 Mini running Armbian. Private interactive demo at https://r3-mini-controls.robedwallaby9.chatgpt.site uses simulated data only. This is a hardware-untested first release.

## Install

Copy this directory to the board. Use a trusted wired connection. Requires Python 3.9+, systemd, Docker, iproute2, NetworkManager, ModemManager and CasaOS. NetworkManager shared mode also needs dnsmasq-base and a working NAT backend. The existing r3mini-all-in-one image supplies the cellular profile. On other installations the app can still display routes, but cellular activation needs that same UUID.

Run from this directory on the board.

    sudo bash install.sh

This installs two local systemd services, runs status checks and prints separate keys. Only share the keys with board administrators. Re-read them with sudo cat /var/lib/r3-{fan,router}/key. Check any reported sensor or modem errors before using controls.

In CasaOS, open App Store → Custom Install → Import. Import fan/docker-compose.yml and router/docker-compose.yml separately. Check that the host paths, read-only mounts, user 65532 and host network are preserved. Alternatively use sudo bash install.sh --compose to launch both directly with Docker Compose v2 instead of importing. Do not use both methods. Internet access is needed to pull python:3.12-alpine.

From Windows PowerShell, replace USER and BOARD_IP with your SSH account and board address. Keep the tunnel open.

    ssh -N -L 8891:127.0.0.1:8891 -L 8892:127.0.0.1:8892 -L 8787:127.0.0.1:8787 USER@BOARD_IP

Open http://127.0.0.1:8891/ and http://127.0.0.1:8892/ in the browser on that PC. Use the direct URLs if CasaOS opens the board address. Port 8787 connects to the optional existing modem dashboard. Each app keeps its key in page memory until refresh. No public admin listener or Docker socket is required. Reserve GID 65532 for these apps, since group members can use the control sockets.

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
