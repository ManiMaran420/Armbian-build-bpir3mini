"""Local R3 Mini fan and temperature service."""
from collections import deque
from contextlib import closing
import sqlite3
import json, os, re, socketserver, struct, subprocess, time
from pathlib import Path as P

SYS = P('/sys')
expiry = 0
saved = None

def read(p):
    try:
        return p.read_text().strip()
    except OSError:
        return ''

def temps():
    result = {}
    for d in (SYS/'class/thermal').glob('thermal_zone*'):
        v = read(d/'temp')
        if v.isdigit() and 0 < int(v) < 160000 and re.search('cpu|soc',read(d/'type'),re.I):
            result['CPU'] = max(result.get('CPU',0),int(v)/1000)
    for d in (SYS/'class/hwmon').glob('hwmon*'):
        v = read(d/'temp1_input')
        if read(d/'name') == 'nvme' and v.isdigit() and 0<int(v)<150000:
            result['SSD'] = max(result.get('SSD',0),int(v)/1000)
    radio=modem_temp()
    if radio is not None:
        result['Modem']=radio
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

def parse_radio(data):
    readings = re.findall(r'\+QTEMP:\s*(?:"[^"]+"\s*,\s*)*"?(-?\d+(?:\.\d+)?)"?(?=\s|$|\')', data)
    return max((float(v) for v in readings if 0 < float(v) < 150), default=None)

radio_at = -100
radio_value = None
def modem_temp():
    global radio_at, radio_value
    if time.monotonic()-radio_at < 15:
        return radio_value
    radio_at, radio_value = time.monotonic(), None
    for node in (SYS/'class/usbmisc').glob('cdc-wdm*'):
        interface = (node/'device').resolve()
        usb = interface.parent
        if (read(usb/'idVendor'), read(usb/'idProduct'), (interface/'driver').resolve().name) != ('2c7c','0801','cdc_mbim'):
            continue
        try:
            r = subprocess.run(['mbimcli','-p','-d','/dev/'+node.name,'--quectel-set-command=AT+QTEMP'],
                               capture_output=True,text=True,timeout=3)
            if r.returncode==0:
                radio_value=parse_radio(r.stdout)
        except (OSError,ValueError,subprocess.TimeoutExpired):
            pass
        break
    return radio_value

samples=deque(maxlen=5761)
threshold=None
limit_file=P('/var/lib/r3-fan/threshold')
POINTS=[[35,255],[45,192],[55,128],[65,64],[75,0]]
policy=dict(enabled=False,points=POINTS,record=True,days=365)
last_write=None
stage=0
disk_error=''
baseline=None
written=None

def validate(cfg):
    if (type(cfg)!=dict or set(cfg)-{'days'}!={'enabled','points','record'} or
        type(cfg.get('days',365))!=int or cfg.get('days',365) not in (1,365) or
        any(type(cfg[k])!=bool for k in ('enabled','record')) or
        type(cfg['points'])!=list or len(cfg['points'])!=5):
        raise ValueError('Five points required')
    last_t,last_pwm=23,255
    for pair in cfg['points']:
        if (type(pair)!=list or len(pair)!=2 or any(type(n)!=int for n in pair)
            or not last_t+2<=pair[0]<=75 or not 0<=pair[1]<=last_pwm):
            raise ValueError('Use rising temperatures 25–75 °C, separated by 2 °C, and decreasing PWM 255–0.')
        last_t,last_pwm=pair
    if last_pwm!=0:
        raise ValueError('Last point must request full cooling')

def pwm_at(points,t):
    a,b=points[0]
    if t<=a:
        return b
    for x,y in points[1:]:
        if t<=x:
            return int(b+(y-b)*(t-a)/(x-a)+0.5)
        a,b=x,y
    return 0

def pwm_node(write=True):
    matches=[d for d in (SYS/'class/hwmon').glob('hwmon*')
             if read(d/'name') in ('pwmfan','pwm_fan','pwm-fan')
             and (d/'pwm1').exists()]
    if len(matches)!=1 or (write and read(matches[0]/'pwm1_enable')!='2'):
        raise ValueError('Direct control needs one pwm-fan with pwm1_enable=2. Check fan wiring and driver mode.')
    return matches[0]/'pwm1'

def direct_pwm(node,sensors,left):
    global baseline,written
    actual=int(node.read_text())
    if not 0<=actual<=255:
        raise ValueError('Invalid PWM readback')
    if actual!=written:
        baseline=written=None
    peak=max(sensors.values())
    target=pwm_at(policy['points'],peak) if policy['enabled'] else 255
    if left or peak>=75 or 'CPU' not in sensors:
        target=0
    # Retain stronger cooling observed before our write or from another controller.
    floor=actual if baseline is None else baseline
    target=min(floor,target)
    if target!=actual and int(node.read_text())==actual:
        node.write_text(str(target))
        baseline,written=(floor,target) if target!=floor else (None,None)
    return int(node.read_text())

def logs():
    return sorted(limit_file.parent.glob('thermal-[0-9]*.jsonl'))

YEAR=365*86400
def annual():
    return policy['record'] and policy.get('days',365)==365

def archive_path():
    return limit_file.with_name('hourly.sqlite3')

def summarize(path,hour):
    columns=[[] for _ in range(4)]
    for line in path.read_text().splitlines():
        try:
            row=json.loads(line)
        except ValueError:
            continue
        if not (isinstance(row,list) and len(row) in (5,6) and
                type(row[0])==int and row[0]//3600==hour):
            continue
        for i,value in enumerate(row[1:5]):
            if i==3 and len(row)==5:
                continue
            if type(value) in (int,float) and 0<=value<=(255 if i==3 else 160):
                columns[i].append(value)
    stats=[]
    for values in columns:
        stats.extend([max(values),round(sum(values)/len(values),3),min(values)] if values else [None]*3)
    return stats

def rotate(now):
    hour=now//3600
    expired=[(int(f.stem[8:]),f) for f in logs() if f.stem[8:].isdigit() and int(f.stem[8:])<=hour-25]
    if annual():
        with closing(sqlite3.connect(archive_path(),timeout=0.25)) as db,db:
            db.execute('CREATE TABLE IF NOT EXISTS hours (utc INTEGER PRIMARY KEY, stats TEXT NOT NULL)')
            db.execute('DELETE FROM hours WHERE utc < ?', (now-YEAR,))
            for h,path in expired:
                if h*3600>=now-YEAR:
                    db.execute('INSERT OR REPLACE INTO hours VALUES (?,?)',(h*3600,json.dumps(summarize(path,h))))
    else:
        archive_path().unlink(missing_ok=True)
    # Only remove the raw files after the database commit succeeds.
    for _,path in expired:
        path.unlink(missing_ok=True)

def archive_rows(now):
    if not annual():
        return []
    rows={}
    if archive_path().exists():
        with closing(sqlite3.connect(archive_path(),timeout=.25)) as db:
            for stamp,encoded in db.execute('SELECT utc,stats FROM hours WHERE utc BETWEEN ? AND ?', (now-YEAR,now)):
                rows[stamp]=json.loads(encoded)
    for path in logs():
        if not path.stem[8:].isdigit():
            continue
        hour=int(path.stem[8:])
        if now-YEAR<=hour*3600<=now:
            rows[hour*3600]=summarize(path,hour)
    return [[t,*rows[t]] for t in sorted(rows)[-8760:]]


def restore():
    global policy,threshold,disk_error
    try:
        raw=read(limit_file)
        if raw in ('60','65','70','75'):
            threshold=int(raw)
        elif raw and raw!='off':
            cfg=json.loads(raw)
            if 'medium' in cfg:
                # Do not silently enable raw PWM on upgrade.
                threshold=cfg['full'] if cfg.get('enabled') else None
                cfg=dict(enabled=False,points=POINTS,record=cfg.get('record',True))
            validate(cfg)
            policy=cfg
        if policy['record']:
            now=time.time()
            try:
                rotate(int(now))
            except (OSError,ValueError,sqlite3.Error):
                disk_error='Could not rotate archive. Existing readings retained.'
            for f in logs()[-25:]:
                for line in read(f).splitlines():
                    try:
                        row=json.loads(line)
                        if isinstance(row,list) and len(row)==5:
                            row[4]=None  # legacy cooling state was not raw PWM
                        elif isinstance(row,list) and len(row)==6:
                            row=row[:5]
                        if (isinstance(row,list) and len(row)==5 and type(row[0])==int and
                            now-86400<=row[0]<=now and all(x is None or type(x) in (float,int) for x in row)):
                            samples.append(row)
                    except ValueError:
                        continue
    except (ValueError,OSError):
        disk_error='Could not restore fan settings or history.'

def log_sample(row):
    global disk_error
    try:
        hour=row[0]//3600
        path=limit_file.with_name(f'thermal-{hour}.jsonl')
        rollover=not path.exists() or bool(disk_error)
        with path.open('a') as f:
            print(json.dumps([*row,"pwm"]),file=f)
        if rollover:
            rotate(row[0])
        disk_error=''
    except (ValueError,OSError,sqlite3.Error):
        disk_error='History write failed. Check free space and permissions.'

def fan_status(action,setting=None):
    global threshold,policy,stage,disk_error
    if action in ('curve','threshold'):
        legacy=setting if action=='threshold' else None
        if action=='threshold':
            if setting not in ('off','60','65','70','75'):
                raise ValueError('Invalid threshold')
            setting=dict(policy,enabled=False)
        validate(setting)
        if setting['enabled'] and not regulate()['ready']:
            raise ValueError('Fan unavailable')
        if setting['enabled']:
            pwm_node()
        temp=limit_file.with_suffix('.tmp')
        temp.write_text(legacy or json.dumps(setting))
        temp.replace(limit_file)
        if legacy:
            threshold=None if legacy=='off' else int(legacy)
        else:
            policy,threshold,stage=setting,None,0
        if not annual():
            archive_path().unlink(missing_ok=True)
        if not policy['record']:
            for f in logs():
                f.unlink()
            disk_error=''
    result=regulate(action)
    now=int(time.time())
    while samples and (samples[0][0]<now-86400 or samples[-1][0]>now):
        samples.popleft()
    if not samples or now-samples[-1][0]>=15:
        samples.append((now,result.get('CPU'),result.get('SSD'),result.get('Modem'),result.get('pwm')))
        if policy['record']:
            log_sample(samples[-1])
    result.update(history=list(samples),threshold=threshold,policy=policy,warning=disk_error)
    return result

def regulate(action='status'):
    global expiry,saved,last_write,stage
    sensors = temps()
    result = dict(**sensors,left=0,ready=False)
    try:
        p = device()
        current = int(p.read_text())
        try:
            node=pwm_node(policy["enabled"] or written is not None)
            result['pwm']=int(node.read_text())
        except (ValueError,OSError):
            if policy['enabled'] or written is not None:
                raise
        if 'CPU' not in sensors and policy['enabled']:
            result['pwm']=direct_pwm(node,sensors,0)
        if current not in (0,1,2) or 'CPU' not in sensors:
            raise ValueError('Missing CPU sensor or invalid state')
        if action in ('boost','long'):
            expiry = time.monotonic() + (300 if action=='boost' else 900)
        elif action=='auto':
            expiry = 0
        if policy['enabled'] or written is not None:
            left=max(0,round(expiry-time.monotonic()))
            actual=direct_pwm(node,sensors,left)
            result.update(ready=True,state=int(p.read_text()),left=left,pwm=actual,hot=actual==0)
            return result
        peak=max(sensors.values())
        stage=2 if threshold and sensors['CPU']>=threshold else 0
        left=max(0,round(expiry-time.monotonic()))
        demand=2 if left else stage
        if saved is not None and current!=last_write:
            saved=last_write=None
        if current<demand:
            if saved is None:
                saved=current
            p.write_text(str(demand))
            last_write=demand
        elif saved is not None and current>demand and peak<60 and sensors.get('SSD',0)<55:
            target=max(saved,demand)
            if int(p.read_text())==current:
                p.write_text(str(target))
                last_write=target
                if target==saved:
                    saved=last_write=None
        if 'pwm' in result:
            result['pwm']=int(node.read_text())
        result.update(ready=True,state=int(p.read_text()),left=left,hot=stage==2,stage=stage)
    except (OSError,ValueError) as e:
        result['error']=str(e)
    return result

class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            self.request.settimeout(3)
            req=json.loads(self.rfile.readline(512))
            a=req['action']
            if a=='archive':
                self.wfile.write(json.dumps({'hours':archive_rows(int(time.time()))}).encode()+b'\n')
                return
            if a not in ('status','auto','boost','long','curve'):
                raise ValueError('Unknown fan action')
            result=fan_status(a,req.get('uid'))
            if req.get('compact'):
                result['history']=result['history'][-61:]
        except Exception as e:
            result={'error':str(e)}
        self.wfile.write(json.dumps(result).encode()+b'\n')

if __name__=='__main__':
    restore()
    path='/var/lib/r3-fan/control'
    P(path).unlink(missing_ok=True)
    with socketserver.UnixStreamServer(path,Handler) as server:
        os.chown(path,0,65532)
        os.chmod(path,0o660)
        server.timeout=1
        while True:
            server.handle_request()
            if (expiry>time.monotonic() or saved is not None or not samples or abs(time.time()-samples[-1][0])>=15):
                fan_status('status')
