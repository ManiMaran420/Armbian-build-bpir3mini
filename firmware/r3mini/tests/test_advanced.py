from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rootfs/opt/r3mini-modem"))
import advanced
import firmware_update


class AdvancedTests(unittest.TestCase):
    def test_band_families(self):
        self.assertEqual(advanced.band_command("lte", "28:3:7:3"), 'AT+QNWPREFCFG="lte_band",3:7:28')
        self.assertEqual(advanced.band_command("nsa", ""), 'AT+QNWPREFCFG="nsa_nr5g_band"')
        self.assertEqual(advanced.band_command("sa", "78"), 'AT+QNWPREFCFG="nr5g_band",78')

    def test_4g_lock(self):
        self.assertEqual(advanced.cell_command("lte", {"freq":"1300", "pci":"50"}),
                         'AT+QNWLOCK="common/4g",1,1300,50')

    def test_5g_lock(self):
        self.assertEqual(advanced.cell_command("sa", {"freq":"632628", "pci":"450", "scs":"30", "nrband":"78"}),
                         'AT+QNWLOCK="common/5g",450,632628,30,78')

    def test_reject_invalid(self):
        for command in ["AT\rAT+CFUN=1", "AT;AT", "ls", "AT\n"]:
            with self.assertRaises(advanced.AdvancedError):
                advanced.at_command(command)
        with self.assertRaises(advanced.AdvancedError):
            advanced.cell_command("lte", {"freq":"1", "pci":"504"})
        with self.assertRaises(advanced.AdvancedError):
            advanced.band_command("nsa", "3;4")

    def test_maintenance_required(self):
        with self.assertRaises(advanced.AdvancedError):
            advanced.perform("at", {"at":"AT"}, {})

    def test_family(self):
        self.assertEqual(firmware_update.FAMILY.match("RM520NGLAAR03A03M4G_01.201.01.201").group(1), "RM520NGLAAR03")


if __name__ == "__main__":
    unittest.main()
