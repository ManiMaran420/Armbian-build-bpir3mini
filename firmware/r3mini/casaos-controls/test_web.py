import io,os,runpy,unittest
from unittest.mock import patch,MagicMock
from pathlib import Path

class WebTests(unittest.TestCase):
    def test_auth(self):
        for mode,port in [('fan',8891),('router',8892)]:
            with patch.dict(os.environ,APP=mode),patch('http.server.ThreadingHTTPServer'),patch.object(Path,'read_text',side_effect=['example',Path('index.html').read_text()]):
                module=runpy.run_path('web.py')
            self.assertIn(("const app='"+mode+"'").encode(),module['page'])
            h=object.__new__(module['Web'])
            h.path='/api'
            h.reply=MagicMock()
            local='http://127.0.0.1:'+str(port)
            for key,origin,host in [('wrong',local,'127.0.0.1:'+str(port)),('example','https://bad.example','127.0.0.1:'+str(port)),('example',local,'bad.example'),('example',local,'127.0.0.1:'+str(port))]:
                h.headers={'Host':host,'Authorization':'Bearer '+key,'Origin':origin,'Content-Length':'19'}
                h.rfile=io.BytesIO(b'{"action":"status"}')
                with patch('socket.socket') as sock:
                    sock.return_value.__enter__.return_value.makefile.return_value.readline.return_value=b'{"ok":true}'
                    h.do_POST()
                    if key=='example' and origin==local and host=='127.0.0.1:'+str(port):
                        h.reply.assert_called_with(b'{"ok":true}')
                    else:
                        sock.assert_not_called()
                        h.reply.assert_called_with(b'{}',code=403)

            h.path='/'
            h.headers={'Host':'bad.example'}
            h.do_GET()
            h.reply.assert_called_with(b'{}',code=403)
            h.headers={'Host':'localhost:'+str(port)}
            h.do_GET()
            h.reply.assert_called_with(module['page'],'text/html; charset=utf-8')
