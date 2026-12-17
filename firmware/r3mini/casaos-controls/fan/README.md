# Fan Control and CasaOS appearance

The R3 Mini image installs both services and patches the pinned CasaOS UI v0.4.25 at image creation. A key is generated on each board at first boot. The dashboard adds Appearance, Fan Control and Widget above the app area. The widget opens a compact page. The dashboard itself stays on port 80. The fan web service listens only on 127.0.0.1:8891 and uses a separate key.

## Existing installations

Use Armbian on a BPI-R3 Mini with CasaOS already installed. Select Auto and disable any old custom fan curve first. Remove only the previous r3-fan container if present and preserve /var/lib/r3-fan. Run in this folder on the board.

    sudo bash install.sh
    sudo cat /var/lib/r3-fan/key

Re-run the installer if a CasaOS UI update replaces index.html. The installer uses systemd for both the fan agent and local web page. The Compose file is an alternative web frontend for existing Docker deployments only. Do not start it alongside r3-fan-web.service.

From the client computer use one tunnel, replacing USER and BOARD_IP.

    ssh -N -L 8080:127.0.0.1:80 -L 8891:127.0.0.1:8891 USER@BOARD_IP

Open [CasaOS](http://127.0.0.1:8080/), [Fan Control](http://127.0.0.1:8891/) or the [widget](http://127.0.0.1:8891/#widget). Unlock the fan page with the board key. The key stays in page memory.

## Appearance

CasaOS defaults to Browser default. Choose Light or Dark to override the browser. Fan Control and the widget share three options. Choose Follow CasaOS (default), Light or Dark. An old fan browser preference falls back to Follow CasaOS. Browser default responds to system changes. A host-only cookie carries only the CasaOS theme across ports. Use the same hostname and browser profile for both pages. Different hostnames, blocked cookies or a separate browser profile prevent inheritance. The fan override uses local storage. Preferences are per browser, not account-wide. The CSS applies to the CasaOS home dashboard and common panels. Third-party app pages have their own styles.

## Hardware

The hottest available CPU, NVMe or RM520N-GL temperature controls the five-point curve. Optional modem readings use mbimcli and require Quectel AT+QTEMP support. History is saved locally every 15 seconds by default. Choose 24 hours or 365 days (default) under Fan curve → History. Up to 25 raw hourly chunks in /var/lib/r3-fan cover the last 24 hours at 15-second intervals. With yearly retention, older readings are summarized in hourly.sqlite3 as minimum, mean and maximum for each sensor and PWM. Missing readings are excluded. UTC hours without observations stay empty. The 7-day, 30-day and 1-year charts show hourly peaks by default. Change the statistic or export all three in Hourly CSV. The archive starts with existing saved samples, so earlier gaps cannot be reconstructed. Switching to 24 hours deletes the older archive. Disabling saving removes disk history.

Direct PWM defaults off. Verify raw PWM 0 gives full airflow and 255 stops the fan before enabling. The device tree must expose 255/96/0 and the single pwm-fan must have pwm1_enable=2. The app preserves observed stronger cooling and reports PWM command percentages. Test actual airflow on the board.

## Verification

    python3 -B -m unittest
    node test_curve.js
    node test_theme.js
    sudo systemctl status r3-control@fan r3-fan-web
