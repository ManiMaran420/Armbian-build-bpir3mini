"""One local, restricted control socket per CasaOS app."""
import json, os, re, socketserver, struct, subprocess, sys, time
from pathlib import Path as P

SYS = P('/sys')
PROFILE = '29d9713f-7e3a-4a05-a20c-da0f0b970f09'
LEASE = '2b2348c1-f084-4da5-8a8b-207dc228889a'
expiry = 0
saved = None

def read(p):
    try:
        return p.read_text().strip()
    except OSError:
        return ''

def run(*args):
    r = subprocess.run(args, capture_output=True, text=True, timeout=16)
    if r.returncode:
        raise ValueError((r.stderr.strip() or args[0]+' failed')[:240])
    return r.stdout.strip()

def optional(*args):
    try:
        return run(*args)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return ''

def temps():
    result = {}
    for d in (SYS/'class/thermal').glob('thermal_zone*'):
        v = read(d/'temp')
        if v.isdigit() and 0 < int(v) < 160000 and re.search('cpu|soc',read(d/'type'),re.I):
            result['CPU'] = max(result.get('CPU',0),int(v)/1000)
    for d in (SYS/'class/hwmon').glob('hwmon*'):
        v = read(d/'temp1_input')
        if read(d/'name') == 'nvme' and v.isdigit() and int(v)<150000:
            result['SSD'] = int(v)/1000
    return result

def device():
    dt = SYS/'firmware/devicetree/base'
    if b'bananapi,bpi-r3mini' not in (dt/'compatible').read_bytes().split(b'\0'):
        raise ValueError('Board identity unavailable')
    levels = (dt/'pwm-fan/cooling-levels').read_bytes()
    if levels != struct.pack('>III',255,96,0):
        raise ValueError('Unverified fan levels. Monitoring only.')
    devices = [d for d in (SYS/'class/thermal').glob('cooling_device*')
               if read(d/'type') in ('pwm-fan','pwmfan') and read(d/'max_state')=='2']
    if len(devices)!=1:
        raise ValueError('Need one three-state pwm-fan cooling device')
    return devices[0]/'cur_state'

def regulate(action='status'):
    global expiry,saved
    sensors = temps()
    left = max(0,round(expiry-time.monotonic()))
    result = dict(**sensors,left=left,ready=False)
    try:
        p = device()
        current = int(p.read_text())
        if current not in (0,1,2) or 'CPU' not in sensors:
            raise ValueError('Missing CPU sensor or invalid state')
        if action in ('boost','long'):
            if saved is None:
                saved = current
            expiry = time.monotonic() + (300 if action=='boost' else 900)
        elif action=='auto':
            expiry = 0
        if saved is not None:
            if time.monotonic()<expiry:
                if current != 2:
                    p.write_text('2')
            else:
                # Never lower cooling while warm. Kernel thermal policy remains active.
                if current==2 and sensors['CPU']<60 and sensors.get('SSD',0)<55:
                    p.write_text(str(saved))
                saved = None
        result.update(ready=True,state=int(p.read_text()),left=max(0,round(expiry-time.monotonic())))
    except (OSError,ValueError) as e:
        result['error']=str(e)
    return result

def ip(*args):
    return json.loads(run('ip','-j',*args) or '[]')

def free_ports():
    free=[]
    for dev in ip('addr'):
        n=dev['ifname']
        if (re.fullmatch(r'(eth|en|lan)[a-z0-9]+',n) and not dev.get('master')
            and not dev.get('addr_info') and (SYS/'class/net'/n/'device').exists()
            and optional('nmcli','-g','GENERAL.STATE','dev','show',n).startswith('30 ')):
            free.append(n)
    return free

def router(action,port):
    nm=('nmcli','-w','12','connection')
    if action=='connect':
        run(*nm,'up','uuid',PROFILE)
    elif action=='share':
        if port not in free_ports():
            raise ValueError('Only a spare disconnected Ethernet port is allowed')
        if optional(*nm,'show',LEASE):
            raise ValueError('LAN profile already exists')
        run(*nm,'add','type','ethernet','ifname',port,'con-name','r3mini-lan','connection.uuid',LEASE,
            'connection.autoconnect','no','ipv4.method','shared','ipv6.method','disabled')
        try:
            run(*nm,'up',LEASE)
        except Exception:
            optional(*nm,'delete',LEASE)
            raise
    elif action=='stop':
        if run('nmcli','-g','ipv4.method','con','show',LEASE)!='shared':
            raise ValueError('Unexpected profile')
        run(*nm,'delete',LEASE)
    elif action!='status':
        raise ValueError('Unknown action')
    routes=ip('route','show','default')
    wan=min(routes,key=lambda r:r.get('metric',0)).get('dev','') if routes else ''
    data=SYS/'class/net'/wan/'statistics'
    raw=optional('mmcli','-L')
    modem=''
    for num in re.findall(r'/Modem/(\d+)',raw)[:4]:
        info=optional('mmcli','-m',num,'-K')
        if 'RM520N' in info.upper():
            modem=info
            break
    def field(key):
        m=re.search(r'^modem\.'+re.escape(key)+r'\s*:\s*(.+)$',modem,re.M)
        return m[1].strip() if m else '—'
    lan=optional('nmcli','-g','connection.interface-name','con','show',LEASE)
    clients=[x['dst']+' · '+x['dev'] for x in ip('-4','neigh') if x.get('lladdr') and
             re.fullmatch(r'(eth|lan|en|br|wl)[\w.-]*',x['dev']) and x['dev']!=wan]
    return dict(wan=wan,rx=read(data/'rx_bytes'),tx=read(data/'tx_bytes'),
        routes=[x.get('dev','?')+' · '+x.get('gateway','direct') for x in routes],
        clients=clients,ports=free_ports(),lan=lan,signal=field('generic.signal-quality.value'),
        carrier=field('3gpp.operator-name'),state=field('generic.state'),
        apn=optional('nmcli','-g','gsm.apn','con','show','uuid',PROFILE),
        driver=', '.join(sorted({p.resolve().name for p in (SYS/'bus/usb/devices').glob('*/driver')
                         if p.resolve().name in ('qmi_wwan','qmi_wwan_q','cdc_mbim')})) or '—')

class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            self.request.settimeout(3)
            req=json.loads(self.rfile.readline(512))
            a=req['action']
            result=regulate(a) if mode=='fan' else router(a,req.get('port',''))
        except Exception as e:
            result={'error':str(e)}
        self.wfile.write(json.dumps(result).encode()+b'\n')

if __name__=='__main__':
    mode=sys.argv[1]
    path='/var/lib/r3-'+mode+'/control'
    P(path).unlink(missing_ok=True)
    with socketserver.UnixStreamServer(path,Handler) as server:
        os.chown(path,0,65532)
        os.chmod(path,0o660)
        server.timeout=1
        while True:
            server.handle_request()
            if mode=='fan' and saved is not None:
                regulate()
