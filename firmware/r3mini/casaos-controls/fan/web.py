import os,json,socket,secrets
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
port=8891
home=Path(__file__).resolve().parent
control=Path('/control') if home==Path('/app') else Path('/var/lib/r3-fan')
key=(control/'key').read_text().strip()
page=(home/'index.html').read_text().encode()
allowed_hosts={'127.0.0.1:'+str(port),'localhost:'+str(port)}
class Web(BaseHTTPRequestHandler):
    def reply(self,b,typ='application/json',code=200):
        self.send_response(code)
        self.send_header('Content-Type',typ)
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        self.send_header('Content-Length',str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    def do_GET(self):
        if self.headers.get('Host') not in allowed_hosts: return self.reply(b'{}',code=403)
        if self.path=='/widget':
            self.send_response(302)
            self.send_header('Location','/#widget')
            self.end_headers()
            return
        if self.path!='/': return self.send_error(404)
        self.reply(page,'text/html; charset=utf-8')
    def do_POST(self):
        if (self.headers.get('Host') not in allowed_hosts or self.path!='/api' or not secrets.compare_digest(self.headers.get('Authorization','').encode(),('Bearer '+key).encode())
            or self.headers.get('Origin') not in ('http://127.0.0.1:'+str(port),'http://localhost:'+str(port))):
            return self.reply(b'{}',code=403)
        try:
            n=int(self.headers['Content-Length'])
            if not 0<n<400: raise ValueError()
            with socket.socket(socket.AF_UNIX) as s:
                s.settimeout(50)
                s.connect(str(control/'control'))
                s.sendall(json.dumps(json.loads(self.rfile.read(n))).encode()+b'\n')
                self.reply(s.makefile('rb').readline())
        except Exception:
            self.reply(b'{"error":"Control service unavailable"}',code=503)
ThreadingHTTPServer(('127.0.0.1',port),Web).serve_forever()
