# R3 Mini all-in-one

Experimental Ubuntu 24.04 image for the MT7986A DDR4 Banana Pi R3 Mini.

- Kernel 6.18 with NVMe built in. Disable APST from the kernel command line.
- Use four-bit eMMC at up to 104 MHz in Linux and U-Boot.
- Include QMI, MBIM, Docker CE, ModemManager and NetworkManager.
- Preinstall CasaOS binaries, UI, local catalog, configuration and systemd services.
- Include an authenticated Quectel modem dashboard and one-shot USB recovery.

## Build

Run the BPI R3 Mini all-in-one workflow or build on an Armbian-supported Linux host:

```sh
bash firmware/r3mini/build.sh
```

Download the image, BL2, FIP and SHA256SUMS from the workflow. The eMMC image
cannot contain boot0. Keep the existing working BL2 and NAND recovery. Verify the
partition layout and bootloader compatibility before flashing anything. Back up
eMMC, boot0, boot1 and the NVMe drive. Do not write the eMMC image to NAND.
The firmware does not format or mount the NVMe drive automatically.

## First boot

Complete Armbian account setup. Connect Ethernet. Open the board IP in your browser.
Create a CasaOS account. The installed dashboard and default catalog do not require
an installer download. Individual container images and catalog updates require Internet.
CasaOS uses official, pinned component releases. See install-casaos.sh.
The build checks archive checksums, installed binaries, UI and service files.
Confirm service startup on the board:

```sh
systemctl --no-pager status casaos-gateway casaos-app-management casaos docker
```

## Modem dashboard

Read the unique password from the device:

```sh
sudo cat /var/lib/r3mini-modem/password
```

Open an SSH tunnel from your computer:

```sh
ssh -N -L 8787:127.0.0.1:8787 USER@BOARD_IP
```

Open http://127.0.0.1:8787 and log in as admin with the password above.
The image includes an autoconnect profile for ebouygtel.com with roaming disabled.
Ethernet remains preferred. Change the APN in the dashboard if needed.
Use the UI to inspect signal, change the RAT and bands, scan operators, register,
unlock the SIM, manage SMS and reset the modem.

## Advanced Quectel features

Use wired access. Explicitly confirm maintenance mode. ModemManager temporarily
releases only the selected modem. The app verifies the USB AT interface. Cellular
data disconnects during these operations. The modem returns to ModemManager when
the operation finishes.

- Separate LTE, 5G NSA and 5G SA band lists.
- Serving/neighbor cell, carrier aggregation, firmware and USB mode information.
- LTE EARFCN and PCI lock. Experimental 5G SA ARFCN/PCI/SCS/band lock.
- Lock readback and unlock. 5G NSA cell lock is not supported by this command.
- One raw AT command at a time. Commands can modify persistent modem settings.

The command behavior follows SuperKali's BananaWRT modemband source and Quectel
documentation. No closed BananaWRT packages are included.

References:
- https://github.com/SuperKali/luci-app-modemband/tree/55a0b06f1c84c48e2946122524ea2ed9137e3ce1
- https://github.com/SuperKali/BananaWRT
- https://forums.quectel.com/t/rm520n-gl-cell-lock/23916
- https://forums.quectel.com/t/rm520n-cell-tower-lock/32642
- https://github.com/4IceG/luci-app-qfirehose

## Modem firmware upgrade

Use wired access and secure stable power. Install the vendor-approved ARM64 Linux
QFirehose executable at /usr/local/sbin/QFirehose. The firmware and vendor utility
are not redistributed. The source notice restricts source use and distribution.

Create /var/lib/r3mini-modem/firmware owned by root, mode 0700. Copy the original
vendor RM520N-GL ZIP, without renaming its version prefix. Use the vendor-approved
upgrade path for the exact module revision. Supply a root-owned manifest.json:

```json
{
  "model": "RM520N-GL",
  "file": "REPLACE_WITH_EXACT_TARGET_VERSION.zip",
  "sha256": "REPLACE_WITH_64_LOWERCASE_HEX_DIGITS",
  "expected_current": "REPLACE_WITH_MMCLI_REVISION",
  "target": "REPLACE_WITH_VENDOR_TARGET_VERSION"
}
```

Check the firmware checksum against a trusted vendor reference. The app rejects
a mismatched source revision, different firmware family, wrong checksum and
non-ARM64 tool. It cannot certify the vendor package compatibility by itself.

Open the dashboard. Select Firmware status. Only start after checking the exact
target and stable power. Type FLASH RM520N-GL to authorize. The separate service
holds the modem lock until QFirehose exits, then checks the reported revision.
No automatic retry. Keep power connected. Do not run modem recovery manually
during flash. Check the service log if needed:

```sh
sudo journalctl -u r3mini-modem-flash
```

## Cold boot

The recovery service waits for ModemManager. It reauthorizes one Quectel X62 USB
device once per boot if the modem does not appear. It does not reboot the board.
If USB enumeration itself fails, collect USB and kernel logs. A hardware power
reset may be necessary. Do not assume APST caused a USB detection problem.

```sh
sudo journalctl -b -u r3mini-modem-recovery -u ModemManager
lsusb
mmcli -L
cat /sys/module/nvme_core/parameters/default_ps_max_latency_us
lsblk
sudo nvme list
```

## Validation

Test on hardware before daily use. Perform repeated cold boots after a long power
cut. Confirm eMMC boot, PCIe enumeration, modem detection, cellular routing, SMS,
CasaOS services and Docker. Check NVMe SMART data and read/write stability on a
disposable test file. Do not use valuable data for initial testing.
