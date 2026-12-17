"""Install the local theme and app links after the CasaOS release is unpacked."""
from pathlib import Path
import re,sys
def install(web,source):
    index=web/'index.html'
    html=index.read_text()
    if 'data-r3-appearance' not in html:
        marker=re.search('</head>',html,re.I)
        if not marker:
            raise ValueError('Missing CasaOS document head')
        tags='<link data-r3-appearance rel="stylesheet" href="/r3-appearance.css"><script defer src="/r3-appearance.js"></script>'
        html=html[:marker.start()]+tags+html[marker.start():]
    for name,value in [('r3-appearance.js',(source/'theme.js').read_text()+';\n'+(source/'casa.js').read_text()),('r3-appearance.css',(source/'casa.css').read_text()),('index.html',html)]:
        path=web/name
        tmp=web/(name+'.r3-new')
        tmp.write_text(value)
        tmp.chmod(0o644)
        tmp.replace(path)
if __name__=='__main__':
    install(Path(sys.argv[1]),Path(__file__).resolve().parent)
