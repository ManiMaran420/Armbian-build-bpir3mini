# Axion OS — Installation and testing

**Target: community-supported `bananapir3mini`.**

1. Prepare a supported Linux/WSL2 build host using [Armbian's original requirements](UPSTREAM.md).
2. Clone this fork and run `./compile.sh` to select board `bananapir3mini`, the desired supported kernel branch and Debian/Ubuntu distribution. Review the [board definition](config/boards/bananapir3mini.csc).
3. Confirm build success, exact board, kernel and bootloader combination; check the image checksum, independently trusted signature and source revision.
4. Preserve working SPI-NAND recovery and verified eMMC boot partition backups. Do not apply generic SD instructions to the R3 Mini's modified internal storage.
5. Use only a verified board-specific installation/recovery procedure; consult [Banana Pi documentation](https://docs.banana-pi.org/en/BPI-R3_Mini/) and [Armbian documentation](https://docs.armbian.com/Developer-Guide_Overview/).
6. Confirm console boot, root storage, networking, NVMe, modem, thermals and restoration before approval.

No independent Axion OS stable image has been established by the branding project. [Release policy](RELEASE-POLICY.md)
