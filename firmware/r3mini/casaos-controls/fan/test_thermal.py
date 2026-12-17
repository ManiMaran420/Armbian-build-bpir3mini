import unittest, tempfile, time
from pathlib import Path
from unittest.mock import patch
import agent as a

class Thermal(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        self.state=root/'state'
        self.state.write_text('0')
        self.values={'CPU':35,'SSD':40,'Modem':67}
        self.raw=root/'pwm1'
        self.raw.write_text('255')
        self.cfg=dict(enabled=True,points=a.POINTS,record=True)
        for obj in [patch.multiple(a,baseline=None,written=None,threshold=None,stage=0,saved=None,last_write=None,
                     expiry=0,limit_file=root/'threshold',policy=dict(self.cfg),
                     samples=a.deque(maxlen=5761),disk_error=''),
                    patch('agent.temps',return_value=self.values),
                    patch('agent.pwm_node',return_value=self.raw),patch('agent.device',return_value=self.state)]:
            obj.start()
            self.addCleanup(obj.stop)

    def test_hot_source(self):
        self.assertEqual(a.regulate()['pwm'],51)
        del self.values['Modem']
        self.values['SSD']=50
        self.assertEqual(a.regulate()['pwm'],160)
        self.values['CPU']=90
        self.assertEqual(a.regulate()['pwm'],0)

    def test_curve(self):
        for t,y in a.POINTS:
            self.assertEqual(a.pwm_at(a.POINTS,t),y)
        self.assertEqual(a.pwm_at(a.POINTS,22),255)
        self.assertEqual(a.pwm_at(a.POINTS,82),0)

    def test_kernel_floor(self):
        self.raw.write_text('96')
        a.regulate()
        self.values['Modem']=31
        self.assertEqual(a.regulate()['pwm'],96)
        self.raw.write_text('0')
        self.assertEqual(a.regulate()['pwm'],0)

    def test_boost(self):
        self.assertEqual(a.regulate('boost')['pwm'],0)
        self.assertEqual(a.regulate('auto')['pwm'],51)
        del self.values['CPU']
        self.assertEqual(a.regulate()['pwm'],0)

    def test_disk(self):
        a.fan_status('curve',self.cfg)
        a.samples.clear()
        a.restore()
        self.assertEqual(a.samples[-1][1:],[35,40,67,51])
        a.fan_status('curve',dict(self.cfg,record=False))
        self.assertFalse(a.logs())
        self.assertTrue(a.samples)
        a.samples.clear()
        a.restore()
        self.assertFalse(a.samples)

    def test_invalid(self):
        for pair in [[46,128],[52,201],[55,256],[55.2,100],[55,-1]]:
            with self.assertRaises(ValueError):
                a.fan_status('curve',dict(self.cfg,points=[*a.POINTS[:2],pair,*a.POINTS[3:]]))

    def test_temperature(self):
        self.assertEqual(a.parse_radio('+QTEMP: "cpu","53"\r\n+QTEMP: "modem",61\r\n+QTEMP: "invalid",-273'),61)
        self.assertIsNone(a.parse_radio('ERROR'))
        self.assertIsNone(a.parse_radio('+QTEMP: "invalid",255'))
