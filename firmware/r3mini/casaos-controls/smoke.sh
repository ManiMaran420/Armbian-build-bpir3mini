#!/bin/bash
# Disposable GitHub runner only. No real modem or network operations.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} = true && ${RUNNER_ENVIRONMENT:-} = github-hosted ]]
tmp=$(mktemp -d)
trap 'docker rm -f r3-ci-fan r3-ci-router >/dev/null 2>&1 || true; if [[ -n ${server:-} ]]; then kill "$server" || true; fi; rm -rf "$tmp"' EXIT
cat > "$tmp/mock.py" <<'PY'
import json,socketserver,os,threading,sys
class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        request=json.loads(self.rfile.readline(512))
        assert request=={'action':'status'}
        self.wfile.write(b'{"ready":true}\n')
servers=[]
for role in ('fan','router'):
    path=sys.argv[1]+'/'+role+'/control'
    srv=socketserver.UnixStreamServer(path,Handler)
    os.chmod(path,0o666)
    servers.append(srv)
    threading.Thread(target=srv.serve_forever,daemon=True).start()
threading.Event().wait()
PY
for role in fan router; do
    mkdir "$tmp/$role"
    openssl rand -hex 32 > "$tmp/$role/key"
    chmod 755 "$tmp/$role"
    chmod 644 "$tmp/$role/key"
done
python3 "$tmp/mock.py" "$tmp" &
server=$!
docker pull python:3.12-alpine
for role in fan router; do
    port=8891
    if [[ $role == router ]]; then port=8892; fi
    url="http://127.0.0.1:$port"
    docker run -d --name "r3-ci-$role" --network host --user 65532:65532 --cap-drop ALL --read-only -e APP="$role" -v "$PWD:/app:ro" -v "$tmp/$role:/control:ro" python:3.12-alpine python -I -B /app/web.py
    curl -fsS --retry 8 --retry-connrefused "$url/" -o "$tmp/page"
    grep -q "const app='$role'" "$tmp/page"
    [[ $(curl -s -o /dev/null -w '%{http_code}' -d '{}' "$url/api") == 403 ]]
    curl -fsS -H "Origin: $url" -H "Authorization: Bearer $(cat "$tmp/$role/key")" -d '{"action":"status"}' "$url/api" | grep -q '"ready":true'
done
