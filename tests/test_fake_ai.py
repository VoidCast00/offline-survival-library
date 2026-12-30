#!/usr/bin/env python3
"""Tests ask.py against a scripted fake KoboldCpp. Never contacts the real AI. usage: LIBRARY_DIR=/path/to/library python3 test_fake_ai.py"""
import json, os, sys, threading, types
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
T = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ai', 'tools'); sys.path[:0] = [T, os.path.join(T, 'vendor')]
EPA = '2-survival/water/treatment/epa-emergency-disinfection-of-drinking-water-2017.pdf'
seen, script, final, plans = [], [], [], []
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        if self.path == '/v1/embeddings': return self.send_error(404)              # this AI has no model for the search by meaning
        plan = 'searches' in json.dumps(b.get('response_format', ''))
        if not plan: seen.append(b)
        self.send_response(200); self.end_headers()
        if plan: self.wfile.write(json.dumps({'choices': [{'message': {'content': plans.pop(0) if plans else json.dumps({'need': 'search', 'question': 'how do I disinfect water', 'searches': ['disinfect water'], 'topic': 'practical'})}}]}).encode()); return
        if b['stream']:
            r, a, why = final.pop(0)
            for k, v in (('reasoning_content', r), ('content', a)):
                if v: self.wfile.write(f'data: {json.dumps({"choices": [{"delta": {k: v}, "finish_reason": None}]})}\n\n'.encode())
            self.wfile.write(f'data: {json.dumps({"choices": [{"delta": {}, "finish_reason": why}]})}\n\ndata: [DONE]\n\n'.encode())
        else: self.wfile.write(json.dumps({'choices': [{'message': script.pop(0) if script else {'content': 'DONE'}, 'finish_reason': 'stop'}]}).encode())
s = ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=s.serve_forever, daemon=True).start()
import ask; ask.L._server = 'http://127.0.0.1:9'; ask.API = f'http://127.0.0.1:{s.server_port}'
tc = lambda n, a: {'content': '', 'tool_calls': [{'id': 'x', 'type': 'function', 'function': {'name': n, 'arguments': a if isinstance(a, str) else json.dumps(a)}}]}
js = lambda act, **k: {'content': json.dumps({'action': act, 'target': '', 'query': '', 'topic': 'medical', 'page': 1, **k})}
opt = lambda **k: types.SimpleNamespace(**{'think': 'high', 'mode': 'auto', 'style': 'strict', 'hide': False, 'steps': False, **k})
GOOD = 'Boil it [1]. "boiling or disinfection will not destroy other contaminants" [1]'
def run(name, scr, fin, cond, q='how do I disinfect water', plan=(), history=(), **o):
    seen.clear(); script[:] = scr; final[:] = fin; plans[:] = plan; r = ask.ask(q, list(history), opt(**o)); ok = bool(cond(r))
    print(('PASS ' if ok else 'FAIL ') + name, '' if ok else r, file=sys.stderr); return ok
R = [
 run('native tools', [tc('read_document', {'path': EPA})], [('hm', GOOD, 'stop')], lambda r: r['mode'] == 'tools' and not r['problems'] and r['sources'][0] == '1-emergency/no-clean-water.md' and len(r['sources']) == 2 and seen[-1]['reasoning_effort'] == 'high' and seen[0]['reasoning_effort'] == 'low'),
 run('bad calls switch to json', [tc('read_document', '{bad'), tc('nope', {}), js('read_document', target=EPA), js('done')], [('', GOOD, 'stop')], lambda r: r['mode'] == 'json' and 'response_format' in seen[2] and seen[2]['chat_template_kwargs'] == {'enable_thinking': False} and r['sources']),
 run('no calls, then plain search', [{'content': 'I know this'}]*2 + [{'content': 'x'}]*2, [('', GOOD, 'stop')], lambda r: r['mode'] == 'plain' and r['sources']),
 run('loop is stopped', [tc('read_index', {'path': ''})]*20, [('', 'Not found in the library.', 'stop')], lambda r: r['steps'].count('repeat') >= 5 and len(seen) <= 10),
 run('invented quote and number flagged', [tc('read_document', {'path': EPA})], [('', '"add forty seven spoons of bleach to it" [7] and wait 9973 minutes', 'stop')], lambda r: len(r['problems']) == 3 and len(seen) == 3),
 run('thinking used all space', [tc('read_document', {'path': EPA})], [('long', '', 'length'), ('ok', GOOD, 'stop')], lambda r: r['think'] == 'low' and not r['problems']),
 run('off sends consistent settings', [tc('read_document', {'path': EPA})], [('', GOOD, 'stop')], lambda r: seen[-1]['reasoning_effort'] == 'off' and seen[-1]['chat_template_kwargs'] == {'enable_thinking': False}, think='off'),
 run('invented dose is written again', [tc('read_document', {'path': EPA})], [('', 'Take 77 drops of bleach.', 'stop'), ('', GOOD, 'stop')], lambda r: 'call for help now. Numbers here: ' in seen[-1]['messages'][0]['content'] and not r['problems'] and '77' not in r['answer'] and '77 drops' in seen[-1]['messages'][-1]['content'], style='helper'),
 run('plain AI: no instructions, no library, no check', [], [('', 'Take 77 drops of bleach.', 'stop')], lambda r: seen[0]['messages'] == [{'role': 'user', 'content': 'tell me a joke'}] and len(seen) == 1 and not r['problems'] and not r['sources'], q='tell me a joke', style='plain'),
 run('plain AI: the chat goes on', [], [('', 'ok', 'stop')], lambda r: [m['content'] for m in seen[0]['messages']] == ['a', 'b', 'c'], q='c', history=[('a', 'b')], style='plain'),
 run('invented dose twice: warning', [tc('read_document', {'path': EPA})], [('', 'Take 77 drops of bleach.', 'stop')]*2, lambda r: r['problems'][0].startswith(ask.DO_NOT_USE) and not final, style='helper'),
 run('hello needs no search', [], [('', 'Hello!', 'stop')], lambda r: r['mode'] == 'talk' and not r['sources'] and len(seen) == 1, q='hello', plan=[json.dumps({'need': 'talk', 'question': 'hello', 'searches': ['hello'], 'topic': 'medical'})]),
 run('a real question is always searched', [tc('read_document', {'path': EPA})], [('', GOOD, 'stop')], lambda r: r['sources'], plan=[json.dumps({'need': 'talk', 'question': 'x', 'searches': ['x'], 'topic': 'medical'})]),
 run('broken plan', [tc('read_document', {'path': EPA})], [('', GOOD, 'stop')], lambda r: r['sources'] and 'noplan' in r['steps'], plan=['{"need": 5']),
 run('chat is used', [tc('read_document', {'path': EPA})], [('', GOOD, 'stop')], lambda r: [m['role'] for m in seen[-1]['messages']] == ['system', 'user', 'assistant', 'user'] and r['plan'][0] == 'Bleach for a child?' and '[3]' not in seen[-1]['messages'][2]['content'], q='and for a child?', history=[('bleach?', 'Yes [3].', True)], plan=[json.dumps({'need': 'search', 'question': 'Bleach for a child?', 'searches': ['bleach child'], 'topic': 'medical'})]),
]
S = [{'text': 'Give 15 mg/kg every 6 hours. Add two drops (0.1 mL) of 5-6% bleach per litre. Paracetamol | mg | 250 | 500. Maximum 4 g. 1/8 teaspoon per gallon. 1,000 mg'}]
for a, bad in (('2 drops', 0), ('8 drops', 1), ('1000 mg', 0), ('0,5 g', 0), ('500 mg', 0), ('⅛ teaspoon', 0), ('1 ½ teaspoons', 1), ('5-6 %', 0), ('5 to 9 %', 1), ('300 mg', 1), ('walk 5 km', 0), ('4000 mg', 0), ('two tablets', 1), ('8.25% bleach', 1)):
    ok = bool(ask.invented(a, S)) == bool(bad); R.append(ok)
    if not ok: print('FAIL amount', a, file=sys.stderr)
W, B = {'where': 'http://x/content/mdwiki_en_all_maxi_2025-11/Lymphangitis', 'text': 'cephalexin at a dose of 0.5 mg for 7 days'}, {'where': '2-survival/medical/medicines/msf-essential-drugs.pdf, page 40', 'text': 'cefalexin 25 mg/kg'}
N = {'where': 'http://x/content/nhs.uk_en_medicines_2025-12/cefalexin', 'text': 'The usual dose is 250 mg.'}
for a, src, bad in (('Take 0.5 mg.', [W, B], 1), ('Take 0.5 mg.', [W], 1), ('Take 25 mg per kilo.', [W, B], 0), ('Take 250 mg.', [W, N], 0), ('Add 0.5 mg.', [B], 0), ('Give it for 7 days.', [W], 0)):
    ok = bool(ask.only_encyclopedia(a, src)) == bool(bad) and any(x.startswith('Only an encyclopedia') for x in ask.check(a, src)) == bool(bad); R.append(ok)
    if not ok: print('FAIL encyclopedia', a, file=sys.stderr)
S = [{'text': 'Add 10 litres of 1% solution per m³. Use 2 drops per litre, or 0.5 g per 10 litres. Give 10 mg/kg.', 'where': 'x'}]; Q = 'My well holds 3000 litres, the can 20 litres. He weighs 8 kg.'
for a, bad in (('10 litres per m³ × 3 m³ = **30 litres**', 0), ('2 drops per litre × 20 litres = 40 drops', 0), ('0.5 g per 10 litres × 3000 litres = 150 g', 0), ('0.5 g per 10 litres × 3000 = 1500 g', 1),
               ('2 drops × 20 = 400 drops', 1), ('5 drops × 20 litres = 100 drops', 1), ('Add 40 drops.', 1), ('10 mg/kg × 8 kg = 80 mg', 1),
               ('Dajte 0,5 g na 10 litrov.', 0), ('Dajte 0,7 g na 10 litrov.', 1)):          # a comma is a decimal point in many languages
    ok = bool(ask.check(a, S, Q, 'helper')) == bool(bad); R.append(ok)
    if not ok: print('FAIL calculation', a, ask.check(a, S, Q, 'helper'), file=sys.stderr)
P = [{'where': '1-emergency/w.md', 'text': '| Water | 6% | 5% |\n|---|---|---|\n| 1 litre | 2 drops | 3 drops |\n| 10 litres | 2.2 ml (44 drops) | 2.6 ml (52 drops) |\n| 20 litres | 4.4 ml (88 drops) | 5.2 ml (104 drops) |\nDoses: see [2: p. 5]. Rest. [2: p. 6]\n\n## Source files\n\n2. `2-survival/x/good-book.pdf`\n'}]
for a, bad in (('| 10 litres | 2.2 ml (44 drops) | 2.6 ml (52 drops) |', 0), ('| 10 litres | 2.2 ml (44 drops) | 5.2 ml |', 1), ('| 10 litres | 44 drops | 52 drops |', 0), ('| Rest | 1 | 2 |', 0)):
    ok = bool(ask.invented(a, P)) == bool(bad); R.append(ok)
    if not ok: print('FAIL table', a, ask.invented(a, P), file=sys.stderr)
R.append('see good-book page 5. Rest.' in ask.for_ai(P[0]) and '[' not in ask.for_ai(P[0]))
M = ' 6 to < 10 kg   4 ml x 3\n 10 to < 15 kg   6 ml x 3\n 15 to < 20 kg   8 ml x 3\n12 to 24 kg: ½ tablet\n≥ 50 kg   2 tab x 3\nchild: 15 mg/kg'
for said, want in (('my kid is 12 kg', ['10 to < 15', '12 to 24']), ('15 kg', ['15 to < 20', '12 to 24']), ('he has 9,5 kilos', ['6 to < 10']), ('I weigh 80kg', ['≥ 50']), ('one is 12 kg, one 20 kg', []), ('fever', [])):
    ok = [l.strip().split(' kg')[0] for l in ask.row_for(M, said).split('\n') if '<==' in l] == want; R.append(ok)
    if not ok: print('FAIL weight row', said, ask.row_for(M, said), file=sys.stderr)
print(f'{sum(R)}/{len(R)} passed', file=sys.stderr); sys.exit(0 if all(R) else 1)
