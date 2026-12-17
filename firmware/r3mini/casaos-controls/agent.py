"""One local, restricted control socket per CasaOS app."""
from collections import deque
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

samples=deque(maxlen=5761)
threshold=None
limit_file=P('/var/lib/r3-fan/threshold')

def fan_status(action,setting=None):
    global threshold
    if action=='threshold':
        if setting not in ('off','60','65','70','75'):
            raise ValueError('Invalid boost threshold')
        if setting!='off' and not regulate()['ready']:
            raise ValueError('Fan unavailable')
        temp=limit_file.with_suffix('.tmp')
        temp.write_text(setting)
        temp.replace(limit_file)
        threshold=None if setting=='off' else int(setting)
    result=regulate(action)
    now=int(time.time())
    if not samples or now-samples[-1][0]>=15 or now<samples[-1][0]:
        samples.append((now,result.get('CPU'),result.get('SSD')))
    result.update(history=list(samples),threshold=threshold)
    return result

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
        hot=threshold is not None and sensors['CPU']>=threshold
        if hot and saved is None:
            saved=current
        result['hot']=hot
        if saved is not None:
            if time.monotonic()<expiry or hot:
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

# The UI sends only section identifiers, never a command or command arguments.
PROBES = {
 'interfaces': [('Devices','nmcli device status'),('Addresses','ip -brief address'),('Counters','ip -s link')],
 'switch': [('Bridge ports','bridge link show'),('VLANs','bridge vlan show')],
 'wireless': [('Wireless interfaces','iw dev'),('Radios','nmcli radio'),('Wi-Fi region','iw reg get')],
 'routing': [('IPv4 routes','ip -4 route show table all'),('IPv6 routes','ip -6 route show table all'),('IPv4 rules','ip -4 rule show'),('IPv6 rules','ip -6 rule show')],
 'dns': [('Resolvers','resolvectl dns'),('Search domains','resolvectl domain'),('NetworkManager DNS','nmcli -f GENERAL.DEVICE,IP4.DNS,IP6.DNS device show'),('Cache statistics','resolvectl statistics')],
 'dhcp': [('IPv4 assignments','nmcli -f GENERAL.DEVICE,IP4.ADDRESS,IP4.GATEWAY device show'),('Neighbors','ip neigh show')],
 'diagnostics': [('NetworkManager','nmcli general status'),('Connectivity state','nmcli networking connectivity'),('Modems','mmcli -L'),('Link errors','ip -s link')],
 'wireguard': [('Interfaces','ip -brief link show type wireguard'),('Listening ports','wg show all listen-port'),('Latest handshake · Unix seconds','wg show all latest-handshakes'),('Peer counters · bytes','wg show all transfer')],
 'openvpn': [('OpenVPN units','systemctl list-units --all --no-pager --no-legend openvpn*.service'),('TUN and TAP','ip tuntap show')],
 'traffic': [('Device counters','ip -s link'),('Daily history','vnstat -d')],
 'monitor': [('NetworkManager state','nmcli general status'),('Default routes','ip route show default'),('Cellular devices','mmcli -L')]
}
FIRE = {'zones','forwards','rules','snats','ipsets','custom'}

def nft_view(section):
    records=json.loads(run('nft','-j','list','ruleset'))['nftables']
    out=[]
    for item in records:
        if 'chain' in item and section=='zones':
            c=item['chain']
            if 'hook' in c:
                out.append(' · '.join(str(c.get(k,'—')) for k in ('family','table','name','hook','policy')))
        if 'set' in item and section=='ipsets':
            c=item['set']
            out.append(' · '.join(str(c.get(k,'—')) for k in ('family','table','name','type')))
        if 'rule' not in item: continue
        r=item['rule']
        ops={k for expr in r.get('expr',[]) if isinstance(expr,dict) for k in expr}
        kind='forwards' if ops & {'dnat','redirect'} else 'snats' if ops & {'snat','masquerade'} else 'rules'
        if section in (kind,'custom'):
            out.append(' / '.join(r[k] for k in ('family','table','chain'))+'   '+json.dumps(r['expr'],ensure_ascii=False))
    return '\n'.join(out) or 'No matching nftables entries.'

def vpn_profiles():
    profiles=[]
    for row in run('nmcli','-t','-f','UUID,TYPE,DEVICE','connection','show').splitlines():
        bits=row.split(':',2)
        if len(bits)!=3: continue
        uid,kind,dev=bits
        if not re.fullmatch('[a-f0-9-]{36}',uid):continue
        if kind=='vpn' and optional('nmcli','-g','vpn.service-type','con','show','uuid',uid)=='org.freedesktop.NetworkManager.openvpn':
            kind='openvpn'
        if kind in ('openvpn','wireguard'):
            profiles.append(dict(uid=uid,kind=kind,device=dev,name=optional('nmcli','-g','connection.id','con','show','uuid',uid)))
    return profiles

def network(section,action,uid):
    if section not in FIRE and section not in PROBES: raise ValueError('Unknown network page')
    panels=[]
    result={'section':section,'panels':panels}
    if action!='inspect':
        if action not in ('vpn-up','vpn-down') or section not in ('wireguard','openvpn'):
            raise ValueError('Unknown network operation')
        if not any(p['kind']==section and p['uid']==uid for p in vpn_profiles()):
            raise ValueError('Only existing VPN profiles can be controlled')
        run('nmcli','-w','12','con',action.split('-')[1],'uuid',uid)
    def panel(title,func):
        try: text=func() or 'No entries.'
        except (ValueError,OSError,KeyError,subprocess.TimeoutExpired) as e:
            text='Unavailable · '+str(e)[:250]
        panels.append([title,text[:40000]+('… truncated' if len(text)>40000 else '')])
    if section in FIRE:
        panel('nftables · read only',lambda:nft_view(section))
        if section=='zones':
            panel('IPv4 forwarding',lambda:read(P('/proc/sys/net/ipv4/ip_forward')))
            panel('IPv6 forwarding',lambda:read(P('/proc/sys/net/ipv6/conf/all/forwarding')))
    for name,args in PROBES.get(section,[]):
        panel(name,lambda:run(*args.split()))
    if section in ('wireguard','openvpn'):
        result['profiles']=[p for p in vpn_profiles() if p['kind']==section]
    if section=='dhcp':
        leases=[]
        for path in P('/var/lib/NetworkManager').glob('dnsmasq-*.leases'):
            for line in read(path).splitlines():
                fields=line.split()
                if len(fields)>=4: leases.append(' · '.join(fields[1:4]))
        panel('Shared LAN leases · MAC / address / host',lambda:'\n'.join(leases))
    return result

class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            self.request.settimeout(3)
            req=json.loads(self.rfile.readline(512))
            a=req['action']
            if mode=='fan':
                result=fan_status(a,req.get("uid"))
            elif a in ('inspect','vpn-up','vpn-down'):
                result=network(req.get('section'),a,req.get('uid'))
            else:
                result=router(a,req.get('port',''))
        except Exception as e:
            result={'error':str(e)}
        self.wfile.write(json.dumps(result).encode()+b'\n')

if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='fan' and read(limit_file) in ('60','65','70','75'):
        threshold=int(read(limit_file))
    path='/var/lib/r3-'+mode+'/control'
    P(path).unlink(missing_ok=True)
    with socketserver.UnixStreamServer(path,Handler) as server:
        os.chown(path,0,65532)
        os.chmod(path,0o660)
        server.timeout=1
        while True:
            server.handle_request()
            if mode=='fan' and (saved is not None or not samples or abs(time.time()-samples[-1][0])>=15):
                fan_status('status')
