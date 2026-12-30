#!/usr/bin/env bash
# Tests start.sh and its three roles with a pretend KoboldCpp and a tiny library. Asks nothing in your network.
HERE=$(cd "$(dirname "$0")" && pwd -P); T=$(mktemp -d) || exit 1; T=$(cd "$T" && pwd -P) || exit 1; trap 'rm -rf "$T"' EXIT; L="$T/a library"; AI="$L/5-software/ai"; mkdir -p "$L/1-emergency" "$AI/models" "$T/tmp" "$T/web"
case $(uname -s)-$(uname -m) in Darwin-arm64) SYS=mac-arm64;; Darwin-*) SYS=mac-x64;; *-aarch64|*-arm64) SYS=linux-arm64;; *) SYS=linux-x64;; esac
limit(){ perl -e 'alarm shift; exec @ARGV' "$@"; }        # macOS has no "timeout"
export FAKE_FREE=12000 FAKE_CORES=8         # the same choice on every computer
printf '# Burns\nCool the burn.\n' > "$L/1-emergency/burns.md"; echo '# Index' > "$L/INDEX.md"; cp "$HERE/start.sh" "$L/"; cp "$HERE/start-ai.sh" "$HERE/../ai/models.json" "$AI/"; cp -R "$HERE/../ai/tools" "$AI/"; cp -R "$HERE/../website" "$L/5-software/"
f="$AI/models/Qwen3.5-2B-abliterated.gguf"; printf GGUF > "$f"; truncate -s 1270809024 "$f"
cat > "$AI/koboldcpp-9-$SYS" <<'P'
#!/usr/bin/env python3
import sys,os,json,http.server
a=sys.argv
if '--version' in a: print(9); sys.exit()
open(os.environ['STUBLOG'],'a').write(' '.join(a[1:])+'\n')
for bad in os.environ.get('STUBFAIL','').split(','):
    if bad and bad in ' '.join(a): print('pretend failure:',bad); sys.exit(3)
class H(http.server.BaseHTTPRequestHandler):
    def r(s,o): b=json.dumps(o).encode(); s.send_response(200); s.send_header('Content-Length',str(len(b))); s.end_headers(); s.wfile.write(b)
    def do_GET(s): s.r({"result":"KoboldCpp","llm":True})
    def do_POST(s): s.rfile.read(int(s.headers['Content-Length'])); s.r({"results":[{"text":" wet"}]})
    def log_message(s,*a): pass
import socketserver; socketserver.TCPServer.allow_reuse_address=True      # not HTTPServer: it asks for the name of the computer, which takes half a minute on some Macs
socketserver.TCPServer((a[a.index('--host')+1],int(a[a.index('--port')+1])),H).serve_forever()
P
chmod +x "$AI/koboldcpp-9-$SYS"; ok=0 bad=0
export STUBLOG="$T/log" LIBRARY_SEARCH="$AI/models" TMPDIR="$T/tmp" LIBRARY_NO_TERMINAL=1 LIBRARY_KIWIX=127.0.0.1:9 NOBROWSER=1 LIBRARY_STATE="$T/state" LIBRARY_AI_PORT=5061 PYTHONDONTWRITEBYTECODE=1
c(){ if eval "$2"; then ok=$((ok+1)); echo "ok    $1"; else bad=$((bad+1)); echo "FAIL  $1"; echo "$out" | tail -40; cat "$T/log"; fi; }
run(){ : > "$T/log"; out=$(limit 120 bash "$L/start.sh" "$@" 2>&1); rc=$?; }
none(){ ! pgrep -f "$T/" >/dev/null; }
run < <(echo q); c 'asks what to do, can be left' '[[ $out == *"1) Everything here"*"2) The library for everyone"*"3) Lend its AI"* ]] && [ ! -e "$T/state/role" ]'
run --yes < <(printf '7\n1\n5\n'); c 'everything here: website first, then the AI' '[[ $out == *"Please type 1, 2 or 3"*"The library is at http://127.0.0.1:"*ready.*MENU*Stopping* ]] && none'
c 'website stays private' '[[ $out != *"0.0.0.0"* && $out != *"On a phone"* ]] && [ "$(cat "$T/state/role")" = all ]'
out=$(LIBRARY_NO_TERMINAL='' DISPLAY='' WAYLAND_DISPLAY='' limit 60 bash "$L/start.sh" < <(echo q) 2>&1); c 'without a screen it opens no window' '[[ $out == *"As last time"* || $out == *"What should this computer do"* ]]'
run --yes < <(printf '\n5\n'); c 'remembers it' '[[ $out == *"As last time: Everything here"*ready.* && $out != *"What should"* ]] && none'
run --ask < <(echo q); c '--ask asks again' '[[ $out == *"What should this computer do"* ]]'
run < <(printf 'c\nq\n'); c 'c = change' '[[ $out == *"As last time"*"What should this computer do"* ]]'
run website --no-ai < <(echo 5); c 'for everyone at home: shows the address, offers to connect an AI' '[[ $out == *"can lend its AI"*"The library is at"*phone* ]] && [ "$(cat "$T/state/role")" = website ] && none'
port=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])')
python3 "$L/5-software/website/server.py" --library "$L" --host 0.0.0.0 --allow-host 127.0.0.1 --port "$port" --state "$T/web" --ai-url http://127.0.0.1:9 > "$T/web.log" 2>&1 & w=$!; sleep 2
cat > "$T/ask.py" <<'P'
import re, sys, urllib.parse, urllib.request
u = f'http://127.0.0.1:{sys.argv[1]}/ai'
page = urllib.request.urlopen(u).read().decode()
if sys.argv[2] == 'code':
    r = urllib.request.urlopen(u + '/connect', urllib.parse.urlencode({'token': re.search(r'name="token" value="([^"]+)', page)[1]}).encode())
    page = re.search(r'class="code"[^>]*>([\d ]+)<', r.read().decode())[1].replace(' ', '')
print(page)
P
out=$(python3 "$L/5-software/website/lend.py" connect --url "127.0.0.1:$port" --code "$(python3 "$T/ask.py" "$port" code)" 2>&1 < /dev/null); c 'connects with the code' '[[ $out == *Connected.* ]]'
bash "$L/start.sh" lend --yes > "$T/o" 2>&1 < /dev/null & s=$!; for _ in $(seq 60); do grep -q 'Ready. Questions' "$T/o" && break; sleep 0.5; done; page=$(python3 "$T/ask.py" "$port" page); out=$(cat "$T/o" "$T/web.log")
c 'lends its AI: the website has it, no website or menu here' '[[ $out == *"Connected to the library"*ready.*"Ready. Questions"* && $out != *MENU* && $page == *"is connected since"* ]] && grep -q -- "--host 127.0.0.1" "$T/log"'
out=$(bash "$L/start.sh" lend --forget 2>&1); c 'ends the connection' '[[ $out == *"no longer lends"* ]] && [ ! -e "$T/state/lend.json" ] && [ ! -e "$T/web/ai-computer.json" ]'
for _ in $(seq 60); do kill -0 $s 2>/dev/null || break; sleep 0.5; done; wait $s; r=$?; out=$(cat "$T/o"); c 'stops when the website does not know it any more' '[ $r = 3 ] && [[ $out == *"does not know this computer"*Stopping* ]] && ! pgrep -f "$T/.*koboldcpp-9" >/dev/null'
kill $w; wait $w 2>/dev/null
mkdir "$T/x"; cp "$L/start.sh" "$T/x/"; out=$(bash "$T/x/start.sh" 2>&1); c 'outside a library: says so' '[[ $out == *"belongs in the top folder"* ]]'
python3 "$L/5-software/website/server.py" --library "$L" --host 0.0.0.0 --allow-host 127.0.0.1 --port "$port" --state "$T/web" --ai-url http://127.0.0.1:9 > "$T/web.log" 2>&1 & w=$!; sleep 2
python3 "$L/5-software/website/lend.py" connect --url "127.0.0.1:$port" --code "$(python3 "$T/ask.py" "$port" code)" >/dev/null 2>&1 < /dev/null
bash "$L/start.sh" lend --yes > "$T/o" 2>&1 < /dev/null & s=$!; for _ in $(seq 60); do grep -q 'Ready. Questions' "$T/o" && break; sleep 0.5; done; kill -TERM $s; wait $s; page=$(python3 "$T/ask.py" "$port" page); out=$(cat "$T/o")
c 'closing it: the AI stops and the website knows at once' '[[ $out == *Stopping* && $page == *"The AI is off"*"not connected now"* ]] && ! pgrep -f "$T/.*koboldcpp-9" >/dev/null'
kill $w; wait $w 2>/dev/null
echo "$ok passed, $bad failed"; [ $bad = 0 ]
