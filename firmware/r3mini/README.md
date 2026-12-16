# R3 Mini all-in-one

Experimental Ubuntu 24.04 image for the MT7986A DDR4 Banana Pi R3 Mini.

- Kernel 6.18 with NVMe built in. Disable APST from the kernel command line.
- Use four-bit eMMC at up to 104 MHz in Linux and U-Boot.
- Include QMI, MBIM, Docker CE, ModemManager and NetworkManager.
- Include the modem dashboard, USB recovery service and the CasaOS installer.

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

Complete Armbian account setup. Connect Ethernet. CasaOS installs automatically
when Docker, Internet and storage are available. The included installer downloads
CasaOS packages on the device; it is not an offline CasaOS installation.
Open the board IP in your browser when setup completes. Create a CasaOS account.
Check setup progress:

```sh
sudo journalctl -u r3mini-casaos-setup -f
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
The default APN is ebouygtel.com. Click Connect to enable the managed data profile.
Use the UI to inspect signal, change the RAT and bands, scan operators, register,
unlock the SIM, manage SMS and reset the modem. ModemManager determines
supported modes and bands. The app does not directly write AT ports.
Vendor-specific cell lock, USB mode changes, and modem firmware updates are not implemented.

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
CasaOS setup and Docker. Check NVMe SMART data and read/write stability on a
disposable test file. Do not use valuable data for initial testing.
