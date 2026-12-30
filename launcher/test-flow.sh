#!/usr/bin/env bash
# Tests starting, falling back, port handling and stopping, with a pretend KoboldCpp. No real AI is loaded.
HERE=$(cd "$(dirname "$0")" && pwd -P); T=$(mktemp -d) || exit 1; T=$(cd "$T" && pwd -P) || exit 1; trap 'rm -rf "$T"' EXIT; L="$T/a library"; AI="$L/5-software/ai"; mkdir -p "$L/1-emergency" "$AI/models" "$T/tmp"
case $(uname -s)-$(uname -m) in Darwin-arm64) SYS=mac-arm64;; Darwin-*) SYS=mac-x64;; *-aarch64|*-arm64) SYS=linux-arm64;; *) SYS=linux-x64;; esac
limit(){ perl -e 'alarm shift; exec @ARGV' "$@"; }        # macOS has no "timeout"
export FAKE_FREE=12000 FAKE_CORES=8         # the same choice on every computer
printf '# Burns\nCool the burn.\n' > "$L/1-emergency/burns.md"; cp "$HERE/start-ai.sh" "$AI/"; cp "$HERE/../ai/models.json" "$AI/"; cp -R "$HERE/../ai/tools" "$AI/"
for m in 4B:2707514688 2B:1270809024; do f="$AI/models/Qwen3.5-${m%:*}-abliterated.gguf"; printf GGUF > "$f"; truncate -s "${m#*:}" "$f"; done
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
chmod +x "$AI/koboldcpp-9-$SYS"; ok=0 bad=0; export STUBLOG="$T/log" LIBRARY_SEARCH="$AI/models" TMPDIR="$T/tmp" LIBRARY_NO_TERMINAL=1 LIBRARY_KIWIX=127.0.0.1:9
c(){ if eval "$2"; then ok=$((ok+1)); echo "ok    $1"; else bad=$((bad+1)); echo "FAIL  $1"; echo "$out" | tail -25; cat "$T/log"; fi; }
run(){ : > "$T/log"; out=$(export "$@"; limit 120 bash "$AI/start-ai.sh" --yes 2>&1); }
none(){ ! pgrep -f "$T/" >/dev/null; }
run LIBRARY_AI_PORT=5021 < <(printf '6\n1\n\n5\n'); c 'starts, shows a page, stops' '[[ $out == *ready.*MENU*"Cool the burn"*Stopping* ]] && none'
c 'only listens on 127.0.0.1' 'grep -q -- "--host 127.0.0.1 --port 5021" "$T/log"'
c 'no extra model, no search by meaning' '! grep -q embeddingsmodel "$T/log"'
mkdir -p "$L/.index"; : > "$L/.index/meaning.db"; e="$AI/models/bge-small-en-v1.5-q8_0.gguf"; printf GGUF > "$e"; truncate -s 36806944 "$e"
run LIBRARY_AI_PORT=5021 < <(echo 5); c 'the extra model for the search by meaning is loaded too' '[[ $out == *ready.* ]] && grep -q -- "--embeddingsmodel $e" "$T/log" && grep -q -- "--model [^ ]* *[^ ]*Qwen3.5-4B" "$T/log" && none'
run LIBRARY_AI_PORT=5021 STUBFAIL=--embeddingsmodel < <(echo 5); c 'the extra model does not work: the AI starts without it' '[[ $out == *failed.*ready.* ]] && none'; rm "$e"
run LIBRARY_AI_PORT=5021 STUBFAIL=4B < <(echo 5); c 'falls back to the smaller model' '[[ $out == *failed.*"Trying a safer setup"*"Qwen3.5 2B"*ready.* ]] && none'
run LIBRARY_AI_PORT=5021 STUBFAIL=--model < <(printf '1\n1\n\n5\n'); c 'everything fails: no AI, pages still work' '[[ $out == *"No AI: no setup worked"*"Cool the burn"* ]] && none'
python3 -c 'import http.server,socketserver; socketserver.TCPServer.allow_reuse_address=True; socketserver.TCPServer(("127.0.0.1",5021),http.server.SimpleHTTPRequestHandler).serve_forever()' >/dev/null 2>&1 & w=$!; sleep 1; run LIBRARY_AI_PORT=5021 < <(echo 5); c 'port taken by another program: uses the next, leaves it alone' '[[ $out == *"used by another program"*:5022* ]] && kill -0 $w'; kill $w; wait $w 2>/dev/null
STUBLOG=/dev/null "$AI/koboldcpp-9-$SYS" --host 127.0.0.1 --port 5021 & w=$!; sleep 1; run LIBRARY_AI_PORT=5021 < <(echo 5); c 'AI already running: reuses it, does not stop it' '[[ $out == *"already running"*:5021* ]] && [ ! -s "$T/log" ] && kill -0 $w'; kill $w; wait $w 2>/dev/null
python3 -c 'import socket,time; s=socket.create_server(("127.0.0.1",5021)); time.sleep(40)' & w=$!; sleep 1; s=$SECONDS; run LIBRARY_AI_PORT=5021 < <(echo 5); c 'silent program on the port does not hang us' '[[ $out == *:5022* ]] && [ $((SECONDS-s)) -lt 30 ]'; kill $w; wait $w 2>/dev/null
chmod -x "$AI/koboldcpp-9-$SYS"; chmod -R a-w "$L"; run LIBRARY_AI_PORT=5021 < <(echo 5); c 'read-only disk, program not executable: copied to temp' '[[ $out == *Copying*ready.* ]] && none'; chmod -R u+w "$L"
: > "$T/log"; LIBRARY_AI_PORT=5021 bash "$AI/start-ai.sh" --yes < <(sleep 60) > "$T/o" 2>&1 & w=$!; for _ in $(seq 40); do grep -q MENU "$T/o" && break; sleep 0.5; done; up=$(pgrep -f 'koboldcpp-9.*5021' | wc -l); kill -TERM $w; wait $w; out=$(cat "$T/o"); c 'closing it stops the AI' '[ $up -gt 0 ] && ! pgrep -f "koboldcpp-9.*5021" >/dev/null'
echo "$ok passed, $bad failed"; [ $bad = 0 ]
