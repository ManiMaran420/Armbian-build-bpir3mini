"""Quectel maintenance transactions. Never share a serial port with ModemManager."""
from contextlib import contextmanager
from pathlib import Path
import re
import time

SERVICE = "org.freedesktop.ModemManager1"


class AdvancedError(Exception):
    pass


def number(value, low, high, label):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,8}", value):
        raise AdvancedError(f"Invalid {label}.")
    value = int(value)
    if not low <= value <= high:
        raise AdvancedError(f"Invalid {label} range.")
    return value


def band_command(kind, bands):
    options = {"lte": "lte_band", "nsa": "nsa_nr5g_band", "sa": "nr5g_band"}
    if kind not in options:
        raise AdvancedError("Select LTE, 5G NSA or 5G SA.")
    if not isinstance(bands, str) or len(bands) > 400:
        raise AdvancedError("Invalid band list.")
    # Blank means read existing config, not reset.
    if not bands.strip():
        return f'AT+QNWPREFCFG="{options[kind]}"'
    if not re.fullmatch(r"[0-9]+(?:[ :]+[0-9]+)*", bands.strip()):
        raise AdvancedError("Use band numbers separated by spaces or colons.")
    parsed = [number(v, 1, 1024, "band") for v in re.split(r"[ :]+", bands.strip())]
    return f'AT+QNWPREFCFG="{options[kind]}",' + ":".join(map(str, sorted(set(parsed))))


def cell_command(kind, d):
    if kind == "lte":
        freq = number(d.get("freq"), 0, 262143, "EARFCN")
        pci = number(d.get("pci"), 0, 503, "LTE PCI")
        return f'AT+QNWLOCK="common/4g",1,{freq},{pci}'
    if kind == "sa":
        freq = number(d.get("freq"), 0, 3279165, "NR-ARFCN")
        pci = number(d.get("pci"), 0, 1007, "NR PCI")
        scs = number(d.get("scs"), 15, 240, "subcarrier spacing")
        if scs not in {15, 30, 60, 120, 240}:
            raise AdvancedError("Invalid subcarrier spacing.")
        band = number(d.get("nrband"), 1, 1024, "NR band")
        return f'AT+QNWLOCK="common/5g",{pci},{freq},{scs},{band}'
    raise AdvancedError("5G NSA cell locking is not supported. Lock LTE anchor or use NSA bands.")


def at_command(value):
    # A single printable command. Do not accept control characters, chaining or shell input.
    if not isinstance(value, str) or not 2 <= len(value) <= 500:
        raise AdvancedError("Enter one AT command.")
    if not re.fullmatch(r"AT[ -~]*", value, re.I) or ";" in value:
        raise AdvancedError("Invalid AT command or command chaining.")
    return value


def at_port(info):
    physical = info.get("modem.generic.device", "")
    if not physical.startswith("/sys/"):
        raise AdvancedError("Cannot verify the modem USB device path.")
    root = Path(physical).resolve()
    candidates = []
    for key, value in info.items():
        if not key.startswith("modem.generic.ports.value"):
            continue
        match = re.fullmatch(r"(ttyUSB[0-9]+)\s+\(at\)", value, re.I)
        if not match:
            continue
        node = match.group(1)
        device = (Path("/sys/class/tty") / node / "device").resolve()
        for parent in (device, *device.parents):
            vid, pid = parent / "idVendor", parent / "idProduct"
            if not vid.is_file() or not pid.is_file():
                continue
            if (vid.read_text().strip(), pid.read_text().strip()) != ("2c7c", "0801"):
                break
            if parent != root and root not in parent.parents:
                break
            # Standard RM520N USB AT function. Do not guess ttyUSB numbering.
            interfaces = [p for p in (device, *device.parents) if (p / "bInterfaceNumber").is_file()]
            if interfaces and (interfaces[0] / "bInterfaceNumber").read_text().strip() == "02":
                candidates.append("/dev/" + node)
            break
    if len(candidates) != 1:
        raise AdvancedError("Could not verify the standard Quectel AT port.")
    return candidates[0]


@contextmanager
def inhibited(info):
    import dbus
    uid = info.get("modem.generic.device", "")
    if not uid:
        raise AdvancedError("Modem UID unavailable.")
    bus = dbus.SystemBus(private=True)
    manager = dbus.Interface(bus.get_object(SERVICE, "/org/freedesktop/ModemManager1"), SERVICE)
    active = False
    try:
        manager.InhibitDevice(uid, True, timeout=70)
        active = True
        yield
    finally:
        try:
            if active:
                manager.InhibitDevice(uid, False, timeout=30)
        finally:
            bus.close()


def exchange(port, command, timeout=12):
    command = at_command(command)
    port.reset_input_buffer()
    port.write(command.encode("ascii") + b"\r")
    port.flush()
    until = time.monotonic() + timeout
    output = []
    size = 0
    while time.monotonic() < until:
        line = port.read_until(b"\n", 4096).decode("ascii", "replace").strip()
        if not line or line == command:
            continue
        output.append(line)
        size += len(line)
        if size > 60000:
            raise AdvancedError("AT response too large.")
        if line == "OK":
            return "\n".join(output)
        if line == "ERROR" or line.startswith(("+CME ERROR", "+CMS ERROR")):
            raise AdvancedError("\n".join(output))
    raise AdvancedError("AT timeout. Check modem state before retrying.")


def session(info, commands, timeout=12):
    import serial
    node = at_port(info)
    with inhibited(info):
        # The modem stays connected to USB, but cellular data is interrupted.
        with serial.Serial(node, 115200, timeout=0.5, write_timeout=3, exclusive=True) as port:
            model = exchange(port, "AT+CGMM")
            if "RM520N" not in model.upper():
                raise AdvancedError("AT port did not identify an RM520N.")
            result = []
            for command in commands:
                try:
                    result.append({"command": command, "response": exchange(port, command, timeout)})
                except AdvancedError as err:
                    result.append({"command": command, "error": str(err)})
                    if len(commands) == 1:
                        raise
            return result


def perform(action, d, info):
    if d.get("maintenance") is not True:
        raise AdvancedError("Confirm Ethernet access and temporary cellular disconnection.")
    if action == "at":
        commands = [at_command(d.get("at"))]
    elif action == "vendor-bands":
        commands = [band_command(d.get("bandkind"), d.get("vendorbands"))]
    elif action == "cell-lock":
        commands = [cell_command(d.get("cellkind"), d)]
    elif action == "cell-unlock":
        kind = d.get("cellkind")
        if kind not in {"lte", "sa"}:
            raise AdvancedError("Invalid cell mode.")
        commands = ['AT+QNWLOCK="common/4g",0' if kind == "lte" else 'AT+QNWLOCK="common/5g",0']
    elif action == "cells":
        commands = ['AT+QENG="servingcell"', 'AT+QENG="neighbourcell"', "AT+QCAINFO",
                    'AT+QNWLOCK="common/4g"', 'AT+QNWLOCK="common/5g"',
                    'AT+QNWPREFCFG="lte_band"', 'AT+QNWPREFCFG="nsa_nr5g_band"',
                    'AT+QNWPREFCFG="nr5g_band"', "AT+QGMR", 'AT+QCFG="usbnet"']
    else:
        raise AdvancedError("Unknown maintenance action.")
    # Arbitrary AT commands can be slow; the user's command is never passed through a shell.
    return session(info, commands, timeout=30 if action == "at" else 8)
