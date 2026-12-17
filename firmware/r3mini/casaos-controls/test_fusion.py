import ast,json,re,tempfile,unittest
from unittest.mock import patch,Mock
from pathlib import Path
import agent as a

class Fusion(unittest.TestCase):
    def test_network_allowlist(self):
        with patch('agent.run') as cmd:
            for name in ['delete','nft flush ruleset','dns; reboot','wireguard/../']:
                with self.assertRaises(ValueError): a.network(name,'inspect','')
            cmd.assert_not_called()

    def test_firewall_classes(self):
        records=[dict(rule=dict(family='ip',table='test',chain='chain',expr=[{op:None}])) for op in ('dnat','masquerade','accept')]
        with patch('agent.run',return_value=json.dumps({'nftables':records})) as cmd:
            for section,op in [('forwards','dnat'),('snats','masquerade'),('rules','accept')]:
                self.assertIn(op,a.nft_view(section))
                self.assertEqual(len(a.nft_view(section).splitlines()),1)
            cmd.assert_called_with('nft','-j','list','ruleset')

    def test_vpn_rejects_nonvpn(self):
        with patch('agent.vpn_profiles',return_value=[]),patch('agent.run') as cmd:
            with self.assertRaises(ValueError):
                a.network('wireguard','vpn-down',a.PROFILE)
            cmd.assert_not_called()

    def test_vpn_uses_verified_uuid(self):
        uid='11111111-2222-3333-4444-555555555555'
        with patch('agent.vpn_profiles',return_value=[dict(kind='wireguard',uid=uid)]),patch('agent.run',return_value='') as cmd:
            a.network('wireguard','vpn-up',uid)
            cmd.assert_any_call('nmcli','-w','12','con','up','uuid',uid)
            with self.assertRaises(ValueError):a.network('openvpn','vpn-up',uid)

    def test_no_vpn_secrets(self):
        for args in a.PROBES.values():
            for _,cmd in args:
                self.assertNotRegex(cmd,'dump|private-key|showconf|show-secrets')

    def test_threshold(self):
        with tempfile.TemporaryDirectory() as td,patch('agent.threshold',None),patch('agent.limit_file',Path(td)/'limit'),patch('agent.saved',None),patch('agent.expiry',0),patch('agent.temps',return_value={'CPU':73}),patch('agent.device',return_value=Path(td)/'state'):
            a.device().write_text('0')
            self.assertEqual(a.fan_status('threshold','70')['state'],2)
            self.assertEqual(a.limit_file.read_text(),'70')
            with self.assertRaises(ValueError):a.fan_status('threshold','110')
            self.assertEqual(a.fan_status('threshold','off')['state'],2)

    def test_sms_multiline_and_ussd(self):
        path=Path('modem/modem.py')
        if not path.exists():path=Path('../rootfs/opt/r3mini-modem/modem.py')
        tree=ast.parse(path.read_text())
        tree.body=[x for x in tree.body if getattr(x,'name','') in ('operation','sms_objects')]
        d=dict(discover=lambda:('0',{}),Error=ValueError,re=re,json=json,mm=Mock(),SMS=re.compile(r'/SMS/(\d+)'))
        exec(compile(tree,str(path),'exec'),d)
        d['mm'].side_effect=['/SMS/5',json.dumps({'sms':{'content':{'text':'one\ntwo'},'properties':{'state':'received'}}})]
        self.assertEqual(d['operation']('sms',{})[0][1]['sms.content.text'],'one\ntwo')
        with self.assertRaises(ValueError): d['operation']('ussd',{'code':'invalid'})
        d['mm'].side_effect=None
        d['operation']('ussd',{'code':'*123#'})
        d['mm'].assert_called_with('-m','0','--3gpp-ussd-initiate=*123#',timeout=60)
