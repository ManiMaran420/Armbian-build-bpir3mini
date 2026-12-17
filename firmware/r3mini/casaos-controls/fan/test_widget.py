import json,io,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch,MagicMock
import agent

class Widget(unittest.TestCase):
    def test_widget_and_main_share_fan(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            state=root/'state'
            state.write_text('0')
            start=int(time.time())
            rows=agent.deque([(start-15*i,43,38,47,255) for i in reversed(range(100))])
            with patch.multiple(agent,saved=None,expiry=0,threshold=None,samples=rows,limit_file=root/'threshold'),patch('agent.device',return_value=state),patch('agent.temps',return_value={'CPU':43,'SSD':38,'Modem':47}),patch('agent.pwm_node',side_effect=ValueError('monitor')):
                def send(action,compact=True):
                    sock=MagicMock()
                    payload=json.dumps(dict(action=action,compact=compact)).encode()+b'\n'
                    sock.makefile.return_value=io.BytesIO(payload)
                    agent.Handler(sock,None,None)
                    return json.loads(sock.sendall.call_args.args[0])
                self.assertEqual(len(send('status')['history']),61)
                self.assertEqual(send('boost')['state'],2)
                full=send('status',False)
                self.assertEqual(len(full['history']),100)
                self.assertGreater(full['left'],295)
                self.assertEqual(send('auto')['state'],0)
                self.assertIn('error',send('unsupported'))
