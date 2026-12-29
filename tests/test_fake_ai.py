#!/usr/bin/env python3
"""Tests ask.py against a scripted fake KoboldCpp. Never contacts the real AI. usage: LIBRARY_DIR=/path/to/library python3 test_fake_ai.py"""
import json, os, sys, threading, types
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
T = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ai', 'tools'); sys.path[:0] = [T, os.path.join(T, 'vendor')]
EPA = '2-survival/water/treatment/epa-emergency-disinfection-of-drinking-water-2017.pdf'
seen, script, final = [], [], []
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers['Content-Length']))); seen.append(b); self.send_response(200); self.end_headers()
        if b['stream']:
            r, a, why = final.pop(0)
            for k, v in (('reasoning_content', r), ('content', a)):
                if v: self.wfile.write(f'data: {json.dumps({"choices": [{"delta": {k: v}, "finish_reason": None}]})}\n\n'.encode())
            self.wfile.write(f'data: {json.dumps({"choices": [{"delta": {}, "finish_reason": why}]})}\n\ndata: [DONE]\n\n'.encode())
        else: self.wfile.write(json.dumps({'choices': [{'message': script.pop(0) if script else {'content': 'DONE'}, 'finish_reason': 'stop'}]}).encode())
s = ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=s.serve_forever, daemon=True).start()
import ask; ask.API = f'http://127.0.0.1:{s.server_port}'
tc = lambda n, a: {'content': '', 'tool_calls': [{'id': 'x', 'type': 'function', 'function': {'name': n, 'arguments': a if isinstance(a, str) else json.dumps(a)}}]}
js = lambda act, **k: {'content': json.dumps({'action': act, 'target': '', 'query': '', 'topic': 'medical', 'page': 1, **k})}
opt = lambda **k: types.SimpleNamespace(**{'think': 'high', 'mode': 'auto', 'hide': False, 'steps': False, **k})
GOOD = 'Boil it [1]. "boiling or disinfection will not destroy other contaminants" [1]'
def run(name, scr, fin, cond, **o):
    seen.clear(); script[:] = scr; final[:] = fin; r = ask.ask('how do I disinfect water', [], opt(**o)); ok = bool(cond(r))
    print(('PASS ' if ok else 'FAIL ') + name, '' if ok else r, file=sys.stderr); return ok
R = [
 run('native tools', [tc('read_document', {'path': EPA})], [('hm', GOOD, 'stop')], lambda r: r['mode'] == 'tools' and not r['problems'] and len(r['sources']) == 1 and seen[-1]['reasoning_effort'] == 'high' and seen[0]['reasoning_effort'] == 'low'),
 run('bad calls switch to json', [tc('read_document', '{bad'), tc('nope', {}), js('read_document', target=EPA), js('done')], [('', GOOD, 'stop')], lambda r: r['mode'] == 'json' and 'response_format' in seen[2] and seen[2]['chat_template_kwargs'] == {'enable_thinking': False} and r['sources']),
 run('no calls, then plain search', [{'content': 'I know this'}]*2 + [{'content': 'x'}]*2, [('', GOOD, 'stop')], lambda r: r['mode'] == 'plain' and r['sources']),
 run('loop is stopped', [tc('read_index', {'path': ''})]*20, [('', 'Not found in the library.', 'stop')], lambda r: r['steps'].count('repeat') >= 5 and len(seen) <= 10),
 run('invented quote and number flagged', [tc('read_document', {'path': EPA})], [('', '"add forty seven spoons of bleach to it" [7] and wait 9973 minutes', 'stop')], lambda r: len(r['problems']) == 3),
 run('thinking used all space', [tc('read_document', {'path': EPA})], [('long', '', 'length'), ('ok', GOOD, 'stop')], lambda r: r['think'] == 'low' and not r['problems']),
 run('off sends consistent settings', [tc('read_document', {'path': EPA})], [('', GOOD, 'stop')], lambda r: seen[-1]['reasoning_effort'] == 'off' and seen[-1]['chat_template_kwargs'] == {'enable_thinking': False}, think='off'),
]
print(f'{sum(R)}/{len(R)} passed', file=sys.stderr); sys.exit(0 if all(R) else 1)
