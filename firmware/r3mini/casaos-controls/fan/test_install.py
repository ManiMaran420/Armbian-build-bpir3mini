import tempfile,unittest,subprocess,sys
from pathlib import Path
class Install(unittest.TestCase):
    def test_patch(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'index.html'
            p.write_text('<html><head></head><body><div id="app"></div></body></html>')
            for _ in range(2):
                subprocess.run([sys.executable,'install-ui.py',tmp],check=True)
            self.assertEqual(p.read_text().count('data-r3-appearance'),1)
            self.assertTrue((p.parent/'r3-appearance.css').exists())
            self.assertIn('r3FanLink',(p.parent/'r3-appearance.js').read_text())
