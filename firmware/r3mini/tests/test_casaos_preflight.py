import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "install-casaos.sh"


class CasaOSPreflightTests(unittest.TestCase):
    def test_bad_release_checksum_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mock = root / "curl"
            mock.write_text("""#!/bin/bash
set -eu
out="${@: -1}"
case "$out" in
*-checksums.txt)
    printf '%064d  %s\\n' 0 linux-arm64-casaos-gateway-v0.4.4-1.tar.gz > "$out"
    ;;
*) printf 'invalid archive' > "$out" ;;
esac
""")
            mock.chmod(0o755)
            payload = root / "payload"
            result = subprocess.run(
                ["bash", str(SCRIPT), "--prepare", str(payload)],
                env={**os.environ, "PATH": f"{root}:{os.environ['PATH']}"},
                text=True, capture_output=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("FAILED", result.stdout + result.stderr)
            self.assertFalse(payload.exists())
            self.assertFalse(list(root.glob(".casaos-preflight.*")))

    def test_existing_payload_is_not_reused(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(
                ["bash", str(SCRIPT), "--prepare", tmp],
                text=True, capture_output=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("must not already exist", result.stderr)


if __name__ == "__main__":
    unittest.main()
