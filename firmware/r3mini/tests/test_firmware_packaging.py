import hashlib
import lzma
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "extract-casaos-catalog.py"
PACKAGE = ROOT / "package-firmware.py"
INSTALL = ROOT / "install-casaos.sh"
PREFIX = "build/sysroot/var/lib/casaos/appstore/default.new/"
APPS = ("category-list.json", "featured-apps.json", "recommend-list.json")
SERVICES = ("casaos-gateway", "casaos-message-bus", "casaos-user-service",
            "casaos-local-storage", "casaos-app-management", "casaos")
CONFIGS = ("gateway.ini", "message-bus.conf", "user-service.conf",
           "local-storage.conf", "app-management.conf", "casaos.conf")


class PackagingTests(unittest.TestCase):
    def run_script(self, *args, success=True):
        result = subprocess.run([str(x) for x in args], capture_output=True, text=True)
        if success:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def write_catalog(self, root, nested=True):
        archive = root / "main.zip"
        prefix = PREFIX if nested else ""
        with zipfile.ZipFile(archive, "w") as out:
            for name in APPS:
                out.writestr(prefix + name, "[]")
            out.writestr(prefix + "Apps/test/docker-compose.yml", "services: {}\n")
            out.writestr("build/scripts/setup/script.d/99-setup-appstore.sh", "not copied")
        return archive

    def test_upstream_nested_catalog(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "catalog"
            self.run_script(sys.executable, CATALOG, self.write_catalog(root), target)
            self.assertTrue((target / "Apps/test/docker-compose.yml").is_file())
            self.assertFalse((target / "build").exists())

    def test_wrong_catalog_layout_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "catalog"
            result = self.run_script(sys.executable, CATALOG, self.write_catalog(root, False),
                                     target, success=False)
            self.assertIn("Missing AppStore metadata", result.stderr)
            self.assertFalse(target.exists())

    def test_traversal_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = self.write_catalog(root)
            with zipfile.ZipFile(archive, "a") as out:
                out.writestr(PREFIX + "../../../../../escaped", "bad")
            target = root / "catalog"
            self.run_script(sys.executable, CATALOG, archive, target, success=False)
            self.assertFalse(target.exists())

    def test_offline_install_smoke_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            payload = root / "payload"
            sysroot = payload / "sysroot"
            (sysroot / "usr/bin").mkdir(parents=True)
            units = sysroot / "usr/lib/systemd/system"
            units.mkdir(parents=True)
            config = sysroot / "etc/casaos"
            config.mkdir(parents=True)
            www = sysroot / "var/lib/casaos/www"
            www.mkdir(parents=True)
            (www / "index.html").write_text("<html>test fixture</html>")
            for binary in (*SERVICES, "casaos-cli"):
                path = sysroot / "usr/bin" / binary
                path.write_bytes(b"fixture")
                path.chmod(0o755)
            for service in (*SERVICES, "rclone"):
                (units / f"{service}.service").write_text(
                    "[Unit]\nDescription=Test\n[Service]\nExecStart=/bin/true\n"
                    "[Install]\nWantedBy=multi-user.target\n")
            for name in CONFIGS:
                (config / (name + ".sample")).write_text("port=\n" if name == "gateway.ini" else "[common]\n")
            (payload / "releases.sha256").write_text("fixture\n")
            self.run_script(sys.executable, CATALOG, self.write_catalog(root), payload / "catalog")
            result = self.run_script("bash", INSTALL, "--smoke-test", payload)
            self.assertIn("installed (offline)", result.stdout)
            self.assertFalse((sysroot / "etc/casaos/gateway.ini").exists())
            (units / "casaos.service").unlink()
            result = self.run_script("bash", INSTALL, "--validate", payload, success=False)
            self.assertIn("casaos.service", result.stderr)

    def fake_images(self, root, compress_boot=True):
        root.mkdir()
        image = b"\x00" * 512 + b"EFI PART" + b"\x00" * 504
        (root / "board.img.xz").write_bytes(lzma.compress(image))
        bl2 = b"test BL2"
        fip = bytes.fromhex("010064aa") + b"test FIP"
        for name, data in (("board.bl2.img", bl2), ("board.fip.bin", fip)):
            if compress_boot:
                (root / (name + ".xz")).write_bytes(lzma.compress(data))
            else:
                (root / name).write_bytes(data)
        return bl2, fip

    def test_packaging_normalizes_compressed_and_raw_boot_files(self):
        for compressed in (True, False):
            with self.subTest(compressed=compressed), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                source = root / "images"
                release = root / "release"
                bl2, fip = self.fake_images(source, compressed)
                self.run_script(sys.executable, PACKAGE, source, release)
                self.assertEqual((release / "board.bl2.img").read_bytes(), bl2)
                self.assertEqual((release / "board.fip.bin").read_bytes(), fip)
                for line in (release / "SHA256SUMS").read_text().splitlines():
                    digest, name = line.split("  ", 1)
                    self.assertEqual(hashlib.sha256((release / name).read_bytes()).hexdigest(), digest)
                self.assertEqual(len(list(release.iterdir())), 4)

    def test_packaging_refuses_missing_fip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "images"
            self.fake_images(source)
            (source / "board.fip.bin.xz").unlink()
            release = root / "release"
            self.run_script(sys.executable, PACKAGE, source, release, success=False)
            self.assertFalse(release.exists())


if __name__ == "__main__":
    unittest.main()
