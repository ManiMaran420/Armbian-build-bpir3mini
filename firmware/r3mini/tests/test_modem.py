import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rootfs/opt/r3mini-modem"))
import modem


class Tests(unittest.TestCase):
    def test_kv(self):
        self.assertEqual(modem.kv("modem.generic.model : RM520N-GL\nstate: connected"),
                         {"modem.generic.model": "RM520N-GL", "state": "connected"})

    @patch.object(modem, "mm")
    def test_discovery_only_rm520(self, mm):
        mm.side_effect = ["/org/freedesktop/ModemManager1/Modem/2\n/org/freedesktop/ModemManager1/Modem/9",
                          "modem.generic.model: other", "modem.generic.model: RM520N-GL"]
        self.assertEqual(modem.discover()[0], "9")

    def test_bad_apn(self):
        with self.assertRaises(modem.Error):
            modem.profile("foo; ls", "ipv4", False)

    @patch.object(modem, "discover", return_value=("1", {}))
    def test_bad_band(self, _):
        with self.assertRaises(modem.Error):
            modem.operation("bands", {"bands": "anything; ls"})

    def test_auth_and_csrf(self):
        with tempfile.TemporaryDirectory() as d:
            token = Path(d) / "password"
            token.write_text("test-password")
            with patch.object(modem, "TOKEN_FILE", token):
                client = modem.app.test_client()
                base = "http://127.0.0.1:8787"
                self.assertEqual(client.get("/", base_url=base).status_code, 401)
                self.assertEqual(client.get("/", base_url=base, auth=("admin", "test-password")).status_code, 200)
                self.assertEqual(client.post("/api/action", base_url=base, auth=("admin", "test-password"), json={}).status_code, 403)
                self.assertEqual(client.get("/", base_url="http://bad.example").status_code, 403)
                self.assertEqual(client.post("/api/action", base_url=base, auth=("admin", "test-password"),
                    headers={"Origin":"http://bad.example","X-R3Mini-Request":"1"}, json={}).status_code, 403)


if __name__ == "__main__":
    unittest.main()
