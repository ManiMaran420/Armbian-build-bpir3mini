"""Generate this board's access key at first boot, never in the image."""
import os,secrets
from pathlib import Path
folder=Path('/var/lib/r3-fan')
folder.mkdir(exist_ok=True,mode=0o750)
os.chown(folder,0,65532)
folder.chmod(0o750)
key=folder/'key'
if not key.exists() or not key.stat().st_size:
    tmp=folder/'key.new'
    tmp.write_text(secrets.token_urlsafe(32)+'\n')
    tmp.replace(key)
os.chown(key,0,65532)
key.chmod(0o640)
