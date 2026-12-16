"""Explicit, local-admin-only RM520N-GL firmware update launcher."""
import hashlib
import json
from pathlib import Path
import re
import stat
import subprocess

STAGE = Path("/var/lib/r3mini-modem/firmware")
STATE = Path("/var/lib/r3mini-modem/flash-state.json")
LOG = Path("/var/lib/r3mini-modem/flash.log")
TOOL = Path("/usr/local/sbin/QFirehose")
FAMILY = re.compile(r"^(RM520NGL[A-Z]+R\d{2})")
CONFIRM = "FLASH RM520N-GL"


class UpdateError(Exception):
    pass


def private(path, directory=False):
    if path.is_symlink():
        raise UpdateError("Firmware staging must not use symlinks.")
    try:
        s = path.stat()
    except OSError as err:
        raise UpdateError(f"Missing {path.name}.") from err
    if s.st_uid != 0 or s.st_mode & 0o022:
        raise UpdateError("Firmware files must be owned by root and not writable by other users.")
    if not (stat.S_ISDIR(s.st_mode) if directory else stat.S_ISREG(s.st_mode)):
        raise UpdateError("Invalid staging file type.")


def tool_check():
    private(TOOL)
    if not TOOL.stat().st_mode & 0o100:
        raise UpdateError("QFirehose is not executable.")
    with TOOL.open("rb") as f:
        header = f.read(20)
    if len(header) != 20 or header[:6] != b"\x7fELF\x02\x01" or int.from_bytes(header[18:20], "little") != 183:
        raise UpdateError("Supply the vendor-approved Linux ARM64 QFirehose binary.")


def manifest(info=None, verify=False):
    private(STAGE, directory=True)
    file = STAGE / "manifest.json"
    private(file)
    if file.stat().st_size > 8192:
        raise UpdateError("Manifest is too large.")
    try:
        data = json.loads(file.read_text())
    except (ValueError, OSError) as exc:
        raise UpdateError("Invalid firmware manifest.") from exc
    if not isinstance(data, dict):
        raise UpdateError("Invalid firmware manifest.")
    for key in ("model", "file", "sha256", "expected_current", "target"):
        if not isinstance(data.get(key), str):
            raise UpdateError(f"Manifest requires {key}.")
    if data["model"] != "RM520N-GL" or not re.fullmatch(r"[A-Za-z0-9._-]+\.zip", data["file"]):
        raise UpdateError("Use a vendor RM520N-GL ZIP file.")
    if not re.fullmatch(r"[0-9a-f]{64}", data["sha256"]):
        raise UpdateError("Manifest requires the exact SHA-256.")
    old, new = FAMILY.match(data["expected_current"]), FAMILY.match(data["target"])
    if not old or not new or old.group(1) != new.group(1):
        raise UpdateError("Cross-family firmware upgrades are blocked.")
    if not data["file"].startswith(data["target"].split("_")[0]):
        raise UpdateError("ZIP filename must identify the target firmware.")
    package = STAGE / data["file"]
    private(package)
    if info is not None:
        revision = info.get("modem.generic.revision", "")
        if revision != data["expected_current"] and revision.split("_")[0] != data["expected_current"]:
            raise UpdateError("Live modem revision does not match the approved source revision.")
        if "RM520N" not in info.get("modem.generic.model", "").upper():
            raise UpdateError("Incorrect modem model.")
    tool_check()
    if verify:
        with package.open("rb") as f:
            actual = hashlib.file_digest(f, "sha256").hexdigest()
        if actual != data["sha256"]:
            raise UpdateError("Firmware SHA-256 mismatch.")
    return data, package


def write_state(state, message):
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"state": state, "message": message}) + "\n")
    tmp.chmod(0o600)
    tmp.replace(STATE)


def status():
    try:
        result = json.loads(STATE.read_text())
    except (OSError, ValueError):
        result = {"state": "idle", "message": "No flash has been requested."}
    try:
        data, _ = manifest()
        result.update(ready=True, target=data["target"], expected_current=data["expected_current"])
    except UpdateError as err:
        result.update(ready=False, setup=str(err))
    if LOG.is_file():
        with LOG.open("rb") as f:
            f.seek(max(0, LOG.stat().st_size - 10000))
            result["log"] = f.read().decode("utf-8", "replace")
    return result


def start(d, info):
    if d.get("maintenance") is not True or d.get("flashconfirm") != CONFIRM or d.get("stablepower") is not True:
        raise UpdateError("Confirm Ethernet access, stable power and exact flash confirmation.")
    manifest(info, verify=True)
    state = subprocess.run(["systemctl", "is-active", "r3mini-modem-flash.service"],
                           capture_output=True, text=True, timeout=5)
    if state.stdout.strip() in {"active", "activating", "reloading"}:
        raise UpdateError("Firmware flash is already running.")
    p = subprocess.run(["systemctl", "start", "--no-block", "r3mini-modem-flash.service"],
                       capture_output=True, text=True, timeout=10)
    if p.returncode:
        raise UpdateError("Could not start firmware flash service.")
    write_state("queued", "Flash requested. Check status and the service log.")
    return "Flash queued. Keep the board powered. Use Firmware status to monitor."
