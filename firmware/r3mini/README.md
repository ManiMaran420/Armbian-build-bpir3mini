# R3 Mini all-in-one

Experimental Ubuntu 24.04 image for the MT7986A DDR4 Banana Pi R3 Mini.

- Kernel 6.18 with NVMe built in. Conservative PCIe/NVMe profile intended to
  address the P310 PCIe link errors and fatal MSI-X setup panic.
- Use four-bit eMMC at up to 104 MHz in Linux and U-Boot.
- Include QMI, MBIM, Docker CE, ModemManager and NetworkManager.
- Preinstall CasaOS binaries, UI, local catalog, configuration and systemd services.
- Include an authenticated Quectel modem dashboard and one-shot USB recovery.

## Appearance and built-in Fan Control

The dashboard includes a Browser default, Light and Dark selector. Fan Control and its compact widget can follow CasaOS or use their own choice. The firmware installs the local fan services at build time. See [setup, tunnel and hardware checks](casaos-controls/fan/README.md).

## Build

Run the BPI R3 Mini all-in-one workflow or build on an Armbian-supported Linux host:

```sh
bash firmware/r3mini/build.sh
```

Download the image, raw BL2 and FIP, and SHA256SUMS from the workflow
artifact `r3mini-noble-all-in-one`. The packaging step handles Armbian's
compressed bootloader outputs, checks the XZ stream, GPT and FIP headers,
and generates a manifest for the exact shipped files. Verify it with
`sha256sum -c SHA256SUMS`. The eMMC image
cannot contain boot0. Keep the existing working BL2 and NAND recovery. Verify the
partition layout and bootloader compatibility before flashing anything. Back up
eMMC, boot0, boot1 and the NVMe drive. Do not write the eMMC image to NAND.
The firmware does not format or mount the NVMe drive automatically.

## First boot

Complete Armbian account setup. Connect Ethernet. Open the board IP in your browser.
Create a CasaOS account. The installed dashboard and default catalog do not require
an installer download. Individual container images and catalog updates require Internet.
CasaOS uses official, pinned component releases. See install-casaos.sh.
The workflow first verifies all published SHA256 checksums, binaries, UI,
configuration templates, catalog and service files. The pinned AppStore ZIP
contains the catalog in `build/sysroot/var/lib/casaos/appstore/default.new`;
only that catalog is extracted. The same offline installation routine is
smoke-tested in a disposable host directory (including service enablement)
before Armbian compiles. ARM64 binaries are not executed in this check. The
prepared payload is then installed into the target image without another
CasaOS download. LocalStorage v0.4.5 is an upstream
prerelease selected because v0.4.4 ARM64 failed the published checksum. If any
verification fails, the build stops; no checksum exceptions are enabled.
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

## NVMe stability profile

The user's serial log identified controller c0a9:5426, subsystem c0a9:2b00.
It showed a receiver error, surprise down/completion timeout and synchronous
external abort in MSI-X setup, after initial single-vector NVMe initialization.
This is evidence of a PCIe transport failure, not proof that APST alone caused it.

- Cap the R3 Mini PCIe controller at Gen1 (2.5 GT/s). Correct the driver's
  reversed max-link-speed comparison so a lower supported speed is honored.
- On this board, hold reset for 250 ms, allow up to one second for link training,
  and retry once on a pre-enumeration timeout.
- Scope the NVMe single-vector and no-APST quirks to the exact P310 PCI and
  subsystem IDs on the R3 Mini; retain MSI/MSI-X support.
- Boot with `nvme_core.default_ps_max_latency_us=0 pcie_aspm=off nvme.max_host_mem_size_mb=0`.
  HMB is disabled as an additional precaution, not as an established root cause.
  The conservative profile can decrease NVMe speed and increase idle power.
- Boot diagnostic service reports the controller, negotiated link, MSI vector
  count, power parameters and kernel messages. It never writes to the SSD.
  No live PCIe reset/rescan, formatting, automatic filesystem mount or reboot.

```sh
sudo journalctl -b -u r3mini-nvme-check --no-pager
sudo lspci -nnvv
sudo nvme list
sudo nvme get-feature /dev/nvme0 -f 0x0c
```

With this P310, expect Gen1 link speed and one MSI/MSI-X vector if the device
initializes successfully. Test with eMMC as the root disk. If the link still
fails, retain NAND recovery and check SSD power/connector/PCIe signal integrity.
This profile is experimental until multiple cold boots and sustained I/O pass.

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
