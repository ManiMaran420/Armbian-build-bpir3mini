"""Local modem API. ModemManager owns the modem; NetworkManager owns IP."""
import fcntl
import hmac
import json
import os
from pathlib import Path
import re
import subprocess
import advanced
import firmware_update
from flask import Flask, request, jsonify, send_from_directory

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8192
ROOT = Path(__file__).parent
PROFILE = "r3mini-cellular"
TOKEN_FILE = Path("/var/lib/r3mini-modem/password")
LOCK = "/run/r3mini-modem/control.lock"
MODEM = re.compile(r"/org/freedesktop/ModemManager1/Modem/(\d+)")
SMS = re.compile(r"/org/freedesktop/ModemManager1/SMS/(\d+)")
APN = re.compile(r"[A-Za-z0-9][A-Za-z0-9.-]{0,99}\Z")
NUMBER = re.compile(r"\+?[0-9]{3,15}\Z")
BAND = re.compile(r"(?:any|[a-z][a-z0-9-]{0,30})(?:\|[a-z][a-z0-9-]{0,30})*\Z")


class Error(Exception):
    pass


def run(*args, timeout=35):
    try:
        p = subprocess.run(args, text=True, capture_output=True, timeout=timeout,
                           env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Error(f"{args[0]} unavailable or timed out") from exc
    if p.returncode:
        # Arguments may contain secrets. Never return the command line.
        raise Error(f"{args[0]} rejected the operation (exit {p.returncode})")
    return p.stdout.strip()


def mm(*args, timeout=35):
    return run("mmcli", *args, timeout=timeout)


def kv(raw):
    result = {}
    for line in raw.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            result[key.strip()] = value.strip()
    return result


def discover():
    ids = MODEM.findall(mm("-L"))
    for index in ids:
        info = kv(mm("-m", index, "--output-keyvalue"))
        if "RM520" in info.get("modem.generic.model", "").upper():
            return index, info
    raise Error("RM520N not detected. Check the USB and ModemManager status.")


def modem(*args, timeout=35):
    index, _ = discover()
    return mm("-m", index, *args, timeout=timeout)


def state():
    index, info = discover()
    # Do not expose IMEI, IMSI or ICCID in the dashboard.
    keep = ("modem.generic.", "modem.3gpp.")
    deny = ("equipment-identifier", "device-identifier", "imei", "imsi", "iccid", "own-numbers")
    data = {k: v for k, v in info.items() if k.startswith(keep) and not any(x in k for x in deny)}
    try:
        signal = kv(mm("-m", index, "--signal-get", "--output-keyvalue"))
    except Error:
        signal = {}
    return {"modem": index, "info": data, "signal": signal}


def profile(apn, ip_type, roaming):
    if not isinstance(apn, str) or not APN.fullmatch(apn):
        raise Error("Enter a valid APN.")
    if ip_type not in {"ipv4", "ipv6", "ipv4v6"} or type(roaming) is not bool:
        raise Error("Invalid IP type or roaming setting.")
    index, info = discover()
    port = info.get("modem.generic.primary-port", "")
    if not re.fullmatch(r"[a-zA-Z0-9_.-]+", port):
        raise Error("No usable modem primary port.")
    names = run("nmcli", "-g", "NAME", "connection", "show").splitlines()
    if PROFILE not in names:
        run("nmcli", "connection", "add", "type", "gsm", "ifname", port,
            "con-name", PROFILE, "connection.autoconnect", "no", "gsm.apn", apn)
    run("nmcli", "connection", "modify", PROFILE, "connection.interface-name", port,
        "gsm.apn", apn, "gsm.home-only", "no" if roaming else "yes",
        "ipv4.method", "disabled" if ip_type == "ipv6" else "auto",
        "ipv6.method", "disabled" if ip_type == "ipv4" else "auto",
        "connection.autoconnect", "yes", "ipv4.route-metric", "650", "ipv6.route-metric", "650")
    return run("nmcli", "--wait", "90", "connection", "up", PROFILE, timeout=100)


def sms_objects(index):
    paths = SMS.findall(mm("-m", index, "--messaging-list-sms"))
    messages = []
    for path in paths:
        sms = json.loads(mm("-s", path, "--output-json"))["sms"]
        fields = {"sms." + group + "." + key: value
                  for group in ("content", "properties")
                  for key, value in sms.get(group, {}).items()
                  if key in ("number", "text", "timestamp", "state", "pdu-type")}
        messages.append((path, fields))
    return messages


def send_sms(index, number, message):
    if not isinstance(number, str) or not NUMBER.fullmatch(number):
        raise Error("Invalid recipient number.")
    if not isinstance(message, str) or not message.strip() or len(message) > 500:
        raise Error("Enter a message of 1–500 characters.")
    import dbus
    bus = dbus.SystemBus()
    service = "org.freedesktop.ModemManager1"
    obj = bus.get_object(service, f"/org/freedesktop/ModemManager1/Modem/{index}")
    messaging = dbus.Interface(obj, service + ".Modem.Messaging")
    path = messaging.Create(dbus.Dictionary({"number": number, "text": message}, signature="sv"), timeout=30)
    dbus.Interface(bus.get_object(service, path), service + ".Sms").Send(timeout=60)
    return "SMS submitted to modem."


def operation(action, d):
    if action == "flash-status":
        return firmware_update.status()
    index, info = discover()
    if action == "flash-start":
        return firmware_update.start(d, info)
    if action in {"at", "vendor-bands", "cell-lock", "cell-unlock", "cells"}:
        return advanced.perform(action, d, info)
    if action == "connect":
        return profile(d.get("apn"), d.get("ip"), d.get("roaming", False))
    if action == "disconnect":
        run("nmcli", "connection", "modify", PROFILE, "connection.autoconnect", "no")
        return run("nmcli", "connection", "down", PROFILE)
    if action in {"enable", "disable", "reset"}:
        return mm("-m", index, "--" + action)
    if action == "signal":
        return mm("-m", index, "--signal-setup=5")
    if action == "scan":
        return mm("-m", index, "--3gpp-scan", timeout=180)
    if action == "register":
        operator = d.get("operator", "")
        if operator == "":
            return mm("-m", index, "--3gpp-register-home", timeout=120)
        if not isinstance(operator, str) or not re.fullmatch(r"\d{5,6}", operator):
            raise Error("Enter a 5 or 6 digit operator code.")
        return mm("-m", index, "--3gpp-register-in-operator=" + operator, timeout=120)
    if action == "mode":
        value = d.get("mode")
        if value not in {"4g", "5g", "4g|5g", "any"}:
            raise Error("Unsupported mode request.")
        args = ["-m", index, "--set-allowed-modes=" + value]
        if value == "4g|5g":
            args.append("--set-preferred-mode=5g")
        return mm(*args)
    if action == "bands":
        value = d.get("bands")
        if not isinstance(value, str) or len(value) > 500 or not BAND.fullmatch(value):
            raise Error("Use ModemManager band names separated by |, or any.")
        return mm("-m", index, "--set-current-bands=" + value)
    if action in {"pin", "puk"}:
        sim = info.get("modem.generic.sim", "")
        if not re.fullmatch(r"/org/freedesktop/ModemManager1/SIM/\d+", sim):
            raise Error("SIM unavailable.")
        pin = d.get("pin", "")
        if not isinstance(pin, str) or not re.fullmatch(r"\d{4,8}", pin):
            raise Error("Invalid PIN.")
        # Use D-Bus to keep credentials out of process arguments.
        import dbus
        service = "org.freedesktop.ModemManager1"
        iface = dbus.Interface(dbus.SystemBus().get_object(service, sim), service + ".Sim")
        if action == "puk":
            puk = d.get("puk", "")
            if not isinstance(puk, str) or not re.fullmatch(r"\d{8}", puk):
                raise Error("Invalid PUK.")
            iface.SendPuk(puk, pin, timeout=30)
        else:
            iface.SendPin(pin, timeout=30)
        return "SIM request completed."
    if action == "ussd":
        code = d.get("code")
        if not isinstance(code, str) or not re.fullmatch(r"\*[0-9*]{1,30}#", code):
            raise Error("Enter a USSD code beginning with * and ending with #.")
        return mm("-m", index, "--3gpp-ussd-initiate=" + code, timeout=60)
    if action == "sms":
        return sms_objects(index)
    if action == "send-sms":
        return send_sms(index, d.get("number"), d.get("message"))
    if action == "delete-sms":
        sms = d.get("id")
        if not isinstance(sms, str) or not sms.isdigit() or sms not in [p for p, _ in sms_objects(index)]:
            raise Error("SMS not found on this modem.")
        return mm("-m", index, "--messaging-delete-sms=" + sms)
    raise Error("Unknown operation.")


@app.before_request
def authorize():
    # The service listens only on loopback. Use an SSH tunnel to reach it.
    if request.host not in ("127.0.0.1:8787", "localhost:8787", "[::1]:8787"):
        return jsonify(error="Invalid host."), 403
    auth = request.authorization
    if not auth or auth.type != "basic" or auth.username != "admin" or not hmac.compare_digest(
            auth.password or "", TOKEN_FILE.read_text().strip()):
        return "Authentication required", 401, {"WWW-Authenticate": 'Basic realm="R3 Mini modem"'}
    origin = request.headers.get("Origin")
    if origin is not None and origin != "http://" + request.host:
        return jsonify(error="Invalid origin."), 403
    if request.method == "POST" and (request.headers.get("X-R3Mini-Request") != "1" or not request.is_json):
        return jsonify(error="Invalid request."), 403


@app.after_request
def headers(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self'; script-src 'self'; frame-ancestors 'none'"
    return response


@app.get("/")
def index():
    return send_from_directory(ROOT, "index.html")


@app.get("/<any(app.js,style.css):asset>")
def static_asset(asset):
    return send_from_directory(ROOT, asset)


@app.get("/api/status")
def status():
    try:
        return jsonify(state())
    except Error as exc:
        return jsonify(error=str(exc)), 503


@app.post("/api/action")
def action():
    d = request.get_json()
    if not isinstance(d, dict) or not isinstance(d.get("action"), str):
        return jsonify(error="Invalid action."), 400
    try:
        with open(LOCK, "a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return jsonify(error="Another modem operation is running."), 409
            result = operation(d["action"], d)
        return jsonify(result=result)
    except (Error, advanced.AdvancedError, firmware_update.UpdateError) as exc:
        return jsonify(error=str(exc)), 400
    except Exception:
        return jsonify(error="Modem operation failed. Check ModemManager logs."), 400
