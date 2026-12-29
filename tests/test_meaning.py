#!/usr/bin/env python3
"""Tests the search by meaning with a pretend model on a tiny library. usage: python3 test_meaning.py"""
import hashlib, http.server, json, sqlite3, subprocess, sys, tempfile, threading, unittest
from pathlib import Path
sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(REPO / x) for x in ('build', 'ai/tools', 'ai/tools/vendor')]
import libtools as L, meaning as M, meaning_index as I  # noqa: E402,E401
SAME = {'kid': 'child', 'ate': 'swallowed', 'cleaning': 'bleach', 'stuff': 'poison'}          # what the pretend model "understands"


def vector(text):
    v = [0.0] * 600
    for w in text.lower().replace('.', ' ').split():
        h = hashlib.md5(SAME.get(w, w).encode()).digest(); v[int.from_bytes(h[:2], 'big') % 300] += 1.0
    return v


class H(http.server.BaseHTTPRequestHandler):
    name, asked = 'bge-small-en-v1.5-q8_0.gguf', []
    def do_POST(self):
        t = json.loads(self.rfile.read(int(self.headers['Content-Length'])))['input']; H.asked += t
        b = json.dumps({'model': H.name, 'data': [{'embedding': vector(x)} for x in t]}).encode(); self.send_response(200); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
    def log_message(self, *a): pass


class Meaning(unittest.TestCase):
    def setUp(self):
        self.s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=self.s.serve_forever, daemon=True).start(); self.url = f'http://127.0.0.1:{self.s.server_port}'; H.asked.clear(); H.name = 'bge-small-en-v1.5-q8_0.gguf'
        self.tmp = tempfile.TemporaryDirectory(); self.lib = Path(self.tmp.name); put = self.put
        put('INDEX.md', 'x'); put('1-emergency/poisoning.md', '# Poisoning\n\n## What to do\n\nThe child swallowed bleach or another poison. Rinse the mouth, give nothing else to drink and call the poison centre at once [1: p. 3].\n\n## Source files\n\nsecret list')
        put('2-survival/medical/toxic.txt', 'Title: Toxic\n=== page 7 ===\nChild swallowed bleach or another poison: wipe the lips, sit upright, bring the bottle along to the hospital and tell them the time.\n')
        put('2-survival/food/geese.txt', 'Title: Geese\n=== page 1 ===\nThe kid keeps geese. Geese ate grass and stuff all day long, and slept near the old barn by the river every night of the year.\n=== page 2 ===\nPlucking takes an hour. Clean feathers fill a pillow, and the fat keeps leather soft in the cold and wet winter months.\n')
        self.index(); L.ROOTS = [str(self.lib)]; L._meaning, L._no_embed = None, 0.0; L.EMBED = lambda texts: I.ask(self.url, texts)
    def tearDown(self): self.s.shutdown(); self.s.server_close(); self.tmp.cleanup(); L.EMBED = None
    def put(self, name, text): p = self.lib / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text, encoding='utf-8')
    def index(self): (self.lib / '.index').mkdir(exist_ok=True); subprocess.run([sys.executable, str(REPO / 'build/search_index.py'), str(self.lib)], check=True, capture_output=True)
    def make(self): return I.make(self.lib, self.url, lambda s: None)
    def first(self, q='kid ate cleaning stuff'): return L.find_documents([q])[0][0]

    def test_finds_other_words(self):
        page = '2-survival/medical/toxic.txt'; found = lambda: {h[0]: h[3] for h in L.find_documents(['kid ate cleaning stuff'])}; self.assertNotIn(page, found())      # words only
        n = self.make(); self.assertGreaterEqual(n, 3); self.assertIn('wipe the lips', found()[page]); m = L._meaning; self.assertIn((page, 7), [h[1:3] for h in m.search(vector('kid ate cleaning stuff'))[:2]])
        self.assertNotIn('secret list', ' '.join(H.asked)); self.assertTrue(any(x.startswith(M.MODELS['bge-small-en-v1.5']['ask']) for x in H.asked))

    def test_only_new_pieces_are_made(self):
        self.make(); H.asked.clear(); self.make(); self.assertEqual(H.asked, [M.PROBE])
        self.put('2-survival/food/geese.txt', (self.lib / '2-survival/food/geese.txt').read_text().replace('an hour', 'two hours')); H.asked.clear()
        self.assertEqual(I.keep_what_fits(self.lib), 1); m = M.Meaning(self.lib); m.load(); self.assertNotIn(('2-survival/food/geese.txt', 2), {r[:2] for r in m.rows})      # old text is never found
        self.make(); self.assertEqual(len(H.asked), 2); self.assertEqual(I.keep_what_fits(self.lib), 0)

    def test_ready_pieces_are_used(self):
        self.make(); real, I.READY = I.READY, self.lib / 'ready.bin'
        try:
            n = I.write_ready(self.lib); self.assertNotIn(b'geese', I.READY.read_bytes()); (self.lib / M.FILE).unlink(); H.asked.clear(); self.assertEqual(self.make(), n); self.assertEqual(H.asked, [M.PROBE])
            I.READY.write_bytes(I.READY.read_bytes()[:-5]); (self.lib / M.FILE).unlink(); H.asked.clear(); self.make(); self.assertGreater(len(H.asked), n)            # damaged: made anew
        finally: I.READY = real

    def test_stopped_and_going_on(self):
        self.put('2-survival/long.txt', 'Title: Long\n' + ''.join(f'=== page {i} ===\nPage {i} tells about rope number {i} and how strong it is when wet, dry, old, new, knotted or cut in half.\n' for i in range(1, 41)))
        real, n = I.ask, []
        def once(url, t): n.append(1); return real(url, t) if len(n) < 4 else (_ for _ in ()).throw(OSError('off'))
        I.ask = once
        try: self.assertRaises(OSError, self.make)
        finally: I.ask = real
        self.assertFalse((self.lib / M.FILE).exists()); H.asked.clear(); total = self.make(); self.assertLess(len(H.asked), total - 25)

    def test_wrong_model_is_not_used(self):
        self.make(); H.name = 'qwen3-embedding-0.6b-q8_0.gguf'; self.assertEqual(self.first(), '2-survival/food/geese.txt')
        n = len(H.asked); self.first(); self.assertEqual(len(H.asked), n)                  # it does not ask again for a while
        H.name = 'something-else.gguf'; self.assertRaises(ValueError, self.make)

    def test_damage(self):
        self.make(); (self.lib / M.FILE).write_bytes(b'x' * 5000); self.assertEqual(self.first(), '2-survival/food/geese.txt')
        L.EMBED = lambda t: (_ for _ in ()).throw(OSError('off')); self.assertTrue(L.search_documents('geese')[0].startswith('- path="2-survival/food/geese.txt"'))

    def test_pieces(self):
        table = '\n'.join(f'Drug {i}   |  {i * 10} mg   |  every {i} hours' for i in range(1, 40)); long = 'This is a sentence about water. ' * 200
        got = M.pieces('Book', {3: 'DOSES\n\n' + table, 4: long}); self.assertEqual({n for n, _ in got}, {3, 4})
        self.assertEqual(sum('Drug 1 ' in x and 'Drug 39 ' in x for _, x in got), 1); self.assertTrue(all(x.startswith('Book') and len(x) < M.MOST + 400 for _, x in got)); self.assertIn('Book > DOSES', got[0][1])
        self.assertEqual(M.pieces('Book', {9: 'Index\n' + '\n'.join(f'water, storage of {i}, {i + 3}' for i in range(40))}), [])
        v = M.shorten([3.0, 4.0, 9.0], 2); self.assertEqual([round(x, 3) for x in v], [0.6, 0.8]); self.assertEqual(memoryview(M.pack([1.0, -1.0, 0.5])).cast('b').tolist(), [127, -127, 64])


if __name__ == '__main__': unittest.main()
