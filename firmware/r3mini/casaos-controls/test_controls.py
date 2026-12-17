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

    def test_ports(self):
        with patch('agent.ip',return_value=[dict(ifname='eth0',addr_info=[{}]),dict(ifname='eth1',master='br0')]),patch('agent.run') as cmd:
            for n in ('eth0','eth1','eth2','eth0;reboot'):
                with self.assertRaises(ValueError):
                    a.router('share',n)
            cmd.assert_not_called()

    def test_rollback(self):
        with patch('agent.free_ports',return_value=['eth1']), patch('agent.optional',return_value='') as opt, patch('agent.run',side_effect=['added',ValueError('failed')]):
            with self.assertRaises(ValueError):
                a.router('share','eth1')
            self.assertEqual(opt.call_args.args[-2:],('delete',a.LEASE))

    def test_status(self):
        def fake(*args):
            if '-L' in args: return '/Modem/3'
            if '-K' in args: return 'RM520N-GL\nmodem.generic.signal-quality.value : 73\nmodem.generic.state : connected'
            return ''
        with patch('agent.ip',side_effect=[[{'dev':'eth0','metric':650},{'dev':'wwan0','metric':50}],[],[]]),patch('agent.optional',fake):
            d=a.router('status','')
            self.assertEqual((d['wan'],d['signal'],d['state']),('wwan0','73','connected'))
