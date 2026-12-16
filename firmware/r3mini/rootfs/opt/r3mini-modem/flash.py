"""Dedicated systemd job. Avoid HTTP worker timeouts during a modem flash."""
import fcntl
import os
import subprocess
import time
from pathlib import Path
import advanced
import firmware_update as fw
import modem


def main():
    os.umask(0o077)
    with open(modem.LOCK, "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            _, info = modem.discover()
            data, package = fw.manifest(info, verify=True)
            # QFirehose discovers devices itself. Refuse ambiguous Quectel/EDL targets.
            usb_devices = []
            for device in Path("/sys/bus/usb/devices").iterdir():
                vid, pid = device / "idVendor", device / "idProduct"
                if not vid.is_file() or not pid.is_file():
                    continue
                ids = vid.read_text().strip(), pid.read_text().strip()
                if ids[0] == "2c7c" or ids == ("05c6", "9008"):
                    usb_devices.append(ids)
            if usb_devices != [("2c7c", "0801")]:
                raise fw.UpdateError("Disconnect other Quectel or EDL devices before flashing.")
            # Verify the USB port and model before releasing ModemManager control.
            node = advanced.at_port(info)
            import serial
            with advanced.inhibited(info):
                with serial.Serial(node, 115200, timeout=0.5, write_timeout=3, exclusive=True) as port:
                    if "RM520N" not in advanced.exchange(port, "AT+CGMM").upper():
                        raise fw.UpdateError("Modem identity failed.")
                fw.write_state("flashing", "Do not disconnect USB or power.")
                with fw.LOG.open("w") as log:
                    p = subprocess.run([str(fw.TOOL), "-f", str(package)], stdout=log, stderr=subprocess.STDOUT)
                if p.returncode != 0:
                    raise fw.UpdateError(f"QFirehose returned {p.returncode}. No automatic retry.")
            fw.write_state("verifying", "Flash tool exited successfully. Checking modem revision.")
            for _ in range(24):
                try:
                    _, current = modem.discover()
                    revision = current.get("modem.generic.revision", "")
                    if revision == data["target"] or revision.split("_")[0] == data["target"].split("_")[0]:
                        fw.write_state("completed", f"Target modem revision detected: {revision}")
                        return
                except modem.Error:
                    pass
                time.sleep(5)
            fw.write_state("verification-required", "Tool exited successfully but target revision not confirmed.")
        except Exception as exc:
            fw.write_state("failed", str(exc)[:500])
            raise


if __name__ == "__main__":
    main()
