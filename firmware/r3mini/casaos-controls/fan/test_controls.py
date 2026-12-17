import tempfile,unittest,struct
from pathlib import Path
from unittest.mock import patch
import agent as a

class Controls(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        old=a.SYS
        self.addCleanup(setattr,a,'SYS',old)
        a.SYS=Path(tmp.name)
        a.saved=None
        a.expiry=0
        self.dt=a.SYS/'firmware/devicetree/base'
        self.zone=a.SYS/'class/thermal/thermal_zone0'
        self.fan=a.SYS/'class/thermal/cooling_device0'
        for d in [self.dt/'pwm-fan',self.zone,self.fan]:
            d.mkdir(parents=True)
        (self.dt/'compatible').write_bytes(b'bananapi,bpi-r3mini\0')
        (self.dt/'pwm-fan/cooling-levels').write_bytes(struct.pack('>III',255,96,0))
        (self.zone/'type').write_text('cpu-thermal')
        (self.zone/'temp').write_text('49000')
        (self.fan/'type').write_text('pwm-fan')
        (self.fan/'max_state').write_text('2')
        (self.fan/'cur_state').write_text('0')

    def test_auto(self):
        self.assertEqual(a.regulate('boost')['state'],2)
        self.assertEqual(a.regulate('auto')['state'],0)

    def test_timer(self):
        with patch('time.monotonic',return_value=100):
            self.assertEqual(a.regulate('long')['left'],900)
        with patch('time.monotonic',return_value=1001):
            self.assertEqual(a.regulate()['state'],0)

    def test_hot(self):
        a.regulate('boost')
        (self.zone/'temp').write_text('91000')
        self.assertEqual(a.regulate('auto')['state'],2)

    def test_unknown(self):
        (self.dt/'pwm-fan/cooling-levels').write_bytes(struct.pack('>III',0,96,255))
        self.assertFalse(a.regulate('boost')['ready'])
        self.assertEqual((self.fan/'cur_state').read_text(),'0')

    def test_missing_sensor(self):
        (self.zone/'temp').unlink()
        self.assertFalse(a.regulate('boost')['ready'])

