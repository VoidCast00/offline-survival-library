#!/usr/bin/env python3
"""Checks that need no download: country files, page templates, lists, links, private data."""
import http.server, json, os, re, shutil, signal, subprocess, sys, tempfile, threading, time, tokenize, unittest
from unittest import mock
from pathlib import Path
sys.dont_write_bytecode = True
R = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(R / 'build'))
import build, choose, pages  # noqa: E402
CODES = sorted(f.stem for f in (R / 'countries').glob('*.json')); C = {k: pages.load(R / 'countries', k) for k in CODES}
rows = lambda n: [l.split('\t') for l in (R / 'lists' / n).read_text(encoding='utf-8').splitlines() if l and not l.startswith('#')]
DOCS = {a[0] for a in rows('documents.tsv')}


class Repo(unittest.TestCase):
    def test_countries_are_complete(self):
        self.assertGreaterEqual(len(CODES), 9)
        for k, c in C.items():
            self.assertEqual((k, pages.problems(c)), (c['code'], []))
            self.assertLessEqual(set(c['neighbours']), set(CODES), k)

    def test_every_page_in_every_country(self):
        for k, c in C.items():
            with tempfile.TemporaryDirectory() as d:
                pages.render(R / 'content', Path(d), c); names = {p.name for p in Path(d, '1-emergency').iterdir()}
                docs = DOCS | {f"4-global/{pages.slug(c)}/{x['path']}" for x in c['documents']}
                for p in Path(d, '1-emergency').iterdir():
                    t = p.read_text(encoding='utf-8'); self.assertNotIn('{{', t, (k, p.name)); self.assertTrue(t.startswith('# '))
                    for f in re.findall(r'`(2-survival/[^`]+\.\w+|4-global/[^`]+\.\w+)`', t): self.assertIn(f, docs, (k, p.name))
                    for f in re.findall(r'`([\w-]+\.md)`', t): self.assertIn(f, names, (k, p.name))
                    if '## Source files' in t:
                        body, _, tail = t.partition('## Source files'); have = {int(x) for x in re.findall(r'^(\d+)\. ', tail, re.M)}
                        used = {int(x) for m in re.findall(r'\[(\d[^\]]*)\]', body) for x in re.findall(r'(?:^|; )(\d+)(?=:|;|$)', m)}
                        self.assertLessEqual(used, have, (k, p.name))

    def test_numbers_reach_the_pages(self):
        for k, c in C.items():
            with tempfile.TemporaryDirectory() as d:
                pages.render(R / 'content', Path(d), c); e = Path(d, '1-emergency')
                self.assertIn(f"Call {c['call']['ambulance']}", (e / 'severe-bleeding.md').read_text()); self.assertIn(f"call {c['call']['gas']}", (e / 'blackout.md').read_text())
                for n in c['numbers']: self.assertIn(f"**{n['number']}**", (e / 'numbers-and-sirens.md').read_text())

    def test_no_phone_numbers_in_templates(self):
        for p in (R / 'content/emergency').glob('*.md'):
            self.assertNotRegex(p.read_text(encoding='utf-8'), r'(?i)\bcall (\*\*)?\d{3}\b', p.name)

    def test_lists(self):
        for n, col, width in (('documents.tsv', 0, 4), ('archives.tsv', 2, 5), ('software.tsv', 4, 7)):
            r = rows(n); self.assertEqual({len(a) for a in r}, {width}, n); self.assertEqual(len({a[col] for a in r}), len(r), n)
            for a in r:
                self.assertTrue(all(u.startswith('https://') for u in a[-1].split()), a); self.assertNotRegex(a[col], r'(^/|\.\.)')
        for a in rows('software.tsv'): self.assertRegex(a[3], r'^[0-9a-f]{64}$')
        self.assertEqual({a[0] for a in rows('descriptions.tsv')}, DOCS)

    def test_plans(self):
        r = subprocess.run([sys.executable, str(R / 'build/build.py'), '--country', 'Slovakia', '--size', 'pocket', '--dry-run', '--yes'], capture_output=True, text=True); self.assertEqual(r.returncode, 0, r.stderr); self.assertIn('4-global/slovakia/', r.stdout); self.assertNotIn('.gguf', r.stdout); self.assertNotIn('.zim', r.stdout)

    def cat(self, k, extra=()):
        with mock.patch.object(build, 'map_size', lambda m: 20_000_000_000 if 'united-states' in m or 'usa' in m else 500_000_000): return build.catalogue(C[k], C, extra)

    def test_every_file_belongs_to_a_part(self):
        for k in CODES:
            for j in self.cat(k): self.assertIn(j['part'], set(build.PARTS) | {'', 'readers', 'ai'}, j['path'])
        used = {j['part'] for k in CODES for j in self.cat(k)}; self.assertEqual(set(build.PARTS) - used, set())

    def test_all_of_wikipedia_only_in_the_biggest_choice(self):
        self.assertEqual(build.ORDER, ['pocket', 'small', 'medium', 'max', 'xmax']); small, medium, big, all_ = map(build.preset, build.ORDER[1:])
        self.assertLess(small, medium); self.assertLess(medium, big); self.assertEqual(big - medium, {'wiki-intro', 'neighbours'}); self.assertEqual((all_ - big, big - all_), ({'wiki-all'}, {'wiki-intro'}))
        self.assertFalse([k for k in all_ if k.startswith('ai-')])                              # an AI is always a choice of its own

    def test_only_the_own_country(self):
        """An official guide of another country must never come along, and its map only from max up."""
        for k in CODES:
            got = {j['path'] for j in build.plan(self.cat(k), build.preset('xmax'), 'none')}; maps = lambda s: {Path(j['path']).stem for j in build.plan(self.cat(k), build.preset(s), 'none') if '/maps/' in j['path']}
            self.assertEqual(maps('medium'), set(C[k]['maps']), k); self.assertEqual(maps('max'), {m for x in (k, *C[k]['neighbours']) if x in C for m in C[x]['maps']}, k)
            self.assertEqual({p.split('/')[1] for p in got if p.startswith('4-global/') and '/maps/' not in p} - {pages.slug(C[k])}, set(), k)

    def test_nothing_ticked_still_has_every_source(self):
        have = {j['path'] for j in build.plan(self.cat('PL'), set(), 'none')}
        for p in (R / 'content/emergency').glob('*.md'):
            for f in re.findall(r'`(2-survival/[^`]+\.\w+)`', p.read_text(encoding='utf-8')): self.assertIn(f, have, p.name)

    def test_helpers_come_with_what_needs_them(self):
        f = lambda parts, ai='none': ' '.join(j['path'] for j in build.plan(self.cat('PL'), parts, ai))
        self.assertNotIn('kiwix', f({'book-food'})); self.assertIn('kiwix-tools_linux', f({'repair'})); self.assertNotIn('koboldcpp', f({'repair'}))
        self.assertIn('koboldcpp', f({'ai-small'}, 'standard')); self.assertIn('abliterated', f({'ai-small'}, 'uncensored')); self.assertNotIn('abliterated', f({'ai-small'}, 'standard')); self.assertNotIn('4B', f({'ai-small'}, 'standard'))

    def tick(self, *typed, chosen=None, free=10**12, skip=(), full=False):
        with mock.patch('builtins.input', side_effect=typed), mock.patch('builtins.print') as out:
            both = choose.tick(build.PARTS, self.cat('PL'), chosen or build.preset('pocket'), skip, build.preset, build.ORDER, build.plan, build.key, build.must, [], free, 'always', 'x')
        got = both if full or both is None else both[0]
        return got, '\n'.join(' '.join(map(str, c.args)) for c in out.call_args_list)

    def test_the_list_to_tick(self):
        ids = list(build.PARTS); n = ids.index('repair') + 1
        self.assertEqual(self.tick('')[0], build.preset('pocket')); self.assertEqual(self.tick(str(n), '')[0], build.preset('pocket') | {'repair'}); self.assertEqual(self.tick(str(n), str(n), '')[0], build.preset('pocket'))
        self.assertEqual(self.tick('medium', '')[0], build.preset('medium')); self.assertIsNone(self.tick('q')[0]); self.assertEqual(self.tick('1-3, 5', '')[0], build.preset('pocket') - set(ids[:3]) - {ids[4]})
        got, text = self.tick('99', '0', 'abc', '3-1', ''); self.assertEqual((got, text.count('I did not understand')), (build.preset('pocket'), 4))
        got, text = self.tick('xmax', '', 'pocket', '', free=5 * 10**9); self.assertEqual(got, build.preset('pocket')); self.assertIn('NOT ENOUGH SPACE', text); self.assertIn('does not fit', text)
        self.assertIn('Total: 34', self.tick('medium', '')[1])

    def test_single_files(self):
        ids = list(build.PARTS); n = str(ids.index('qa-home') + 1); diy = 'diy.stackexchange.com_en_all'; pocket = build.preset('pocket')
        got, text = self.tick(n, f'c {n}', '1', '', '', full=True)                       # tick the part, open it, the biggest file is number 1
        self.assertEqual(got, (pocket | {'qa-home'}, {diy})); self.assertIn('[-]', text); self.assertIn('2 of 3 files', text)
        files = [j['path'] for j in build.plan(self.cat('PL'), *(got[0], 'none', got[1]))]; self.assertFalse([p for p in files if 'diy.' in p]); self.assertTrue([p for p in files if 'mechanics.' in p])
        self.assertEqual(self.tick(f'c {n}', '1', '', '', full=True)[0], (pocket | {'qa-home'}, {'mechanics.stackexchange.com_en_all', 'woodworking.stackexchange.com_en_all'}))      # one file of a part that is not ticked
        self.assertEqual(self.tick(n, f'c {n}', '1-3', '', '', full=True)[0], (pocket, set()))                    # all files off: the part is off
        self.assertEqual(self.tick(n, f'c {n}', '1-3', '1-3', '', '', full=True)[0], (pocket | {'qa-home'}, set()))    # and they can be ticked again
        self.assertEqual(self.tick(n, '', chosen=pocket | {'qa-home'}, skip={diy}, full=True)[0], (pocket | {'qa-home'}, set()))         # half ticked becomes fully ticked
        self.assertEqual(self.tick('', chosen=pocket | {'qa-home'}, skip={diy}, full=True)[0][1], {diy}); self.assertIn('I did not understand', self.tick('c 99', '')[1])
        got, text = self.tick('c', '', '', full=True); self.assertIn('TICK SINGLE FILES', text); self.assertEqual(got, (pocket, set()))

    def test_the_ai_is_uncensored_unless_asked_otherwise(self):
        def files(*more):
            with tempfile.TemporaryDirectory() as d:
                r = subprocess.run([sys.executable, '-B', str(R / 'build/build.py'), '--country', 'CZ', '--size', 'pocket', '--out', d + '/x', '--yes', '--dry-run', *more], capture_output=True, text=True, timeout=90); self.assertEqual(r.returncode, 0, r.stderr); return r.stdout
        own, normal, none = files('--add', 'ai-small'), files('--ai', 'standard'), files()
        self.assertIn('abliterated', own); self.assertIn('AI: uncensored', own); self.assertNotIn('Qwen3.5-2B-Q4', own)
        self.assertIn('Qwen3.5-2B-Q4', normal); self.assertNotIn('abliterated', normal); self.assertNotIn('.gguf', none)
        ai = [k for k in build.PARTS if any(j['part'] == k for j in self.cat('PL'))].index('ai-small') + 1
        self.assertIn('no refusals', self.tick(f'c {ai}', '', '', chosen=build.preset('pocket') | {'ai-small'})[1])

    def test_programs_that_are_needed_cannot_be_left_out(self):
        cat = self.cat('PL'); every = {build.key(j) for j in cat}; got = [j['path'] for j in build.plan(cat, {'repair', 'ai-small'}, 'standard', every - {'ifixit_en_all', 'Qwen3.5-2B-Q4_K_M.gguf'})]
        for x in ('kiwix-tools_', 'koboldcpp', 'ifixit', '2B', *build.named()): self.assertTrue([p for p in got if x in p], x)
        self.assertFalse([p for p in got if 'windows' in p])
        self.assertFalse([p for p in (j['path'] for j in build.plan(cat, {'repair'}, 'none', {'ifixit_en_all'})) if 'kiwix' in p])        # no archive left: no readers

    def test_choices_are_remembered(self):
        with tempfile.TemporaryDirectory() as d:
            lib = Path(d); self.assertEqual(build.recall(lib), {}); build.remember(lib, C['PL'], {'repair', 'ai-small'}, 'uncensored', ['CZ'], {'kiwix-android-4.1.0.apk'})
            self.assertEqual(build.recall(lib), {'country': 'PL', 'parts': ['ai-small', 'repair'], 'ai': 'uncensored', 'maps': ['CZ'], 'without': ['kiwix-android-4.1.0.apk']})
            r = subprocess.run([sys.executable, str(R / 'build/build.py'), '--country', 'CZ', '--size', 'pocket', '--out', d, '--yes'], capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0); self.assertIn('is for Poland', r.stdout); self.assertIn('Nothing was changed', r.stderr); self.assertEqual(os.listdir(d), ['.build'])

    def test_update_keeps_what_belongs_to_the_owner(self):
        with tempfile.TemporaryDirectory() as d:
            lib = Path(d) / 'my library'; run = lambda: subprocess.run([sys.executable, str(R / 'build/build.py'), '--update', '--out', str(lib)], capture_output=True, text=True)
            r = run(); self.assertNotEqual(r.returncode, 0); self.assertIn('no library', r.stderr); self.assertFalse(lib.exists())
            book = lib / '2-survival/food/x/mine.txt'; book.parent.mkdir(parents=True); book.write_text('=== page 1 ===\nmy own turnip book\n'); (lib / '1-emergency').mkdir(); (lib / '1-emergency/burns.md').write_text('old'); (lib / '.index').mkdir()
            (book.parent / 'goats.html').write_text('<p>' + 'A goat eats hay. ' * 40 + '</p>')          # an own book that has no text yet
            (lib / '.index/country.json').write_text('{"code": "SK", "ai": ["http://192.168.1.10:5001"]}'); (lib / 'start-ai.sh').write_text('old'); notes = '# My notes\n\n## The second copy\n\nIn the **red** box.\n'; (lib / 'MY-NOTES.md').write_text(notes)
            zim = lib / '3-knowledge/repair/ifixit_en_all_2020-01.zim'; ifixit = next(j['path'] for j in self.cat('SK') if 'ifixit' in j['path']); zim = lib / Path(ifixit).parent / 'ifixit_en_all_2020-01.zim'; zim.parent.mkdir(parents=True, exist_ok=True); zim.write_text('z')
            for _ in range(2):
                r = run(); self.assertEqual(r.returncode, 0, r.stderr); start = (lib / 'START-HERE.md').read_text()
                self.assertIn('## Notes for this copy\n\n### The second copy\n\nIn the **red** box.\n\n## Blackout', start); self.assertNotIn('{{', start)
            self.assertEqual(((lib / 'MY-NOTES.md').read_text(), book.read_text()[-5:], (lib / 'start-ai.sh').read_text(), zim.read_text()), (notes, 'book\n', 'old', 'z')); self.assertIn('Cool', (lib / '1-emergency/burns.md').read_text())
            self.assertIn('192.168.1.10', (lib / 'settings.json').read_text()); self.assertEqual(build.recall(lib)['parts'], ['repair']); self.assertTrue((lib / '5-software/website/server.py').is_file())
            sums = (lib / 'CHECKSUMS.sha256').read_text(); self.assertNotIn('MY-NOTES', sums); self.assertNotIn('settings.json', sums); self.assertIn('  START-HERE.md\n', sums); self.assertFalse(list(lib.rglob('*.pdf')))
            self.assertIn('eats hay', (book.parent / 'goats.txt').read_text()); self.assertIn('goats', (lib / '2-survival/food/x/INDEX.md').read_text())
        for k, c in C.items(): self.assertIn('`air-raid-and-shelling.md`', pages.numbers_page(c), k)

    def test_own_documents(self):
        """What docs/add-documents.md promises: own files in own folders are listed, described and found, and nothing is passed over without a word."""
        with tempfile.TemporaryDirectory() as d:
            lib = Path(d) / 'my library'; bees = lib / '2-survival/bees'; bees.mkdir(parents=True); (lib / '1-emergency').mkdir(); build.remember(lib, C['PL'], set(), 'none', [])
            (bees / 'hive.md').write_text('# Hive book\n\n' + 'The zorblat frame keeps the honey dry in winter. ' * 9); (bees / 'plain.txt').write_text('Bees like clover. ' * 20)
            for n in ('SCAN.PDF', 'old.htm', 'letter.docx'): (bees / n).write_text('x')
            mine = '\ufeff# My books\n\n## `2-survival/bees/hive.md`\n**Title:** Hive book (Bee Club, 2020)\n- About: How to build a hive,\n  board by board.\nCaution: Only for cold countries.\n\nNot part of it.\n\n## ./2-survival/bees/\nAbout: Keeping bees.\n\n## 2-survival/bees/gone.pdf\nTitle: Gone\n'; (lib / 'MY-BOOKS.md').write_text(mine, encoding='utf-8')
            r = subprocess.run([sys.executable, str(R / 'build/build.py'), '--update', '--out', str(lib)], capture_output=True, text=True); self.assertEqual(r.returncode, 0, r.stderr)
            for n, do in (('SCAN.PDF', '.pdf, in small letters'), ('old.htm', '.html'), ('letter.docx', 'as a PDF'), ('plain.txt', '.md')): self.assertRegex(r.stdout, re.escape(f'2-survival/bees/{n} cannot be searched: ') + '.*' + re.escape(do))
            self.assertIn('there is no 2-survival/bees/gone.pdf', r.stdout); self.assertRegex(r.stdout, r'nobody has said what is in them: .*plain\.txt'); self.assertNotIn('hive.md cannot', r.stdout)
            index = (bees / 'INDEX.md').read_text(); self.assertIn('Keeping bees.', index); self.assertRegex(index, r'hive\.md` \(1 KB\): Hive book \(Bee Club, 2020\)\. How to build a hive, board by board\.\n'); self.assertNotIn('Not part', index)
            for f in ('INDEX.md', '2-survival/INDEX.md'): self.assertIn('`2-survival/bees`: Keeping bees.', (lib / f).read_text())
            self.assertEqual((lib / 'MY-BOOKS.md').read_text(encoding='utf-8'), mine); self.assertNotIn('MY-BOOKS', (lib / 'CHECKSUMS.sha256').read_text())
            guide = (lib / '5-software/builder/docs/add-documents.md').read_text(); proof = re.search(r'^LIBRARY_DIR=.+$', guide, re.M)[0]; self.assertIn("'sand filter family'", proof)
            see = lambda c: subprocess.run(['bash', '-c', c], cwd=lib, capture_output=True, text=True).stdout
            self.assertIn('path="2-survival/bees/hive.md"', see(proof.replace('sand filter family', 'zorblat'))); self.assertIn('CAUTION ABOUT THIS SOURCE: Only for cold countries.', see(proof.replace("search_documents('sand filter family')", "read_document('2-survival/bees/hive.md')")))

    def test_the_library_has_its_own_builder(self):
        with tempfile.TemporaryDirectory() as d:
            lib = Path(d) / 'my library'; (lib / '1-emergency').mkdir(parents=True); build.remember(lib, C['PL'], {'repair'}, 'none', []); (lib / 'MY-NOTES.md').write_text('Red box.\n')
            r = subprocess.run([sys.executable, str(R / 'build/build.py'), '--update', '--out', str(lib)], capture_output=True, text=True); self.assertEqual(r.returncode, 0, r.stderr)
            (lib / 'START-HERE.md').unlink(); (lib / '1-emergency/burns.md').unlink(); own = lib / '5-software/builder'
            r = subprocess.run(['bash', '5-software/builder/build.sh', '--update'], cwd=lib, capture_output=True, text=True); self.assertEqual(r.returncode, 0, r.stderr); self.assertIn('no passwords', r.stdout)
            self.assertIn('Red box.', (lib / 'START-HERE.md').read_text()); self.assertTrue((lib / '1-emergency/burns.md').is_file()); self.assertFalse((own / '5-software').exists())
            files = (lib / 'FILES.md').read_text(); self.assertIn('`5-software/website/server.py`', files); self.assertNotIn('builder/build', files); self.assertNotIn('Every file\n', (lib / 'START-HERE.md').read_text()); self.assertIn('builder', (lib / '5-software/INDEX.md').read_text())
            have = {p['title']: p for p in json.loads((lib / '.index/parts.json').read_text())}; self.assertTrue(have['Repair guides']['search'] and 'phones' in have['Repair guides']['about']); self.assertFalse(have['Map of your country']['search'] or have['Linux on a USB stick']['search'])
            r = subprocess.run(['bash', '5-software/builder/build.sh', '--dry-run', '--yes'], cwd=lib, capture_output=True, text=True); self.assertEqual(r.returncode, 0, r.stderr); self.assertIn(f'Folder: {lib.resolve()} (', r.stdout); self.assertIn('ifixit', r.stdout)

    def test_questions_accept_names_and_ask_again(self):
        o = [('PL', 'Poland'), ('GB', 'United Kingdom'), ('US', 'United States')]
        for typed, want in ((['poland'], 'PL'), (['gb'], 'GB'), (['united', 'united s'], 'US'), (['x', '2'], 'GB'), ([''], 'PL')):
            with mock.patch('builtins.input', side_effect=typed), mock.patch('builtins.print'): self.assertEqual(build.ask('?', o, 'PL'), want)

    def test_stopping_is_immediate_and_goes_on_later(self):
        body = b'%PDF' + bytes(3_000_000)

        class Slow(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                a = int((self.headers.get('Range') or 'bytes=0-')[6:-1]); self.send_response(206 if a else 200); self.send_header('Content-Length', str(len(body) - a)); a and self.send_header('Content-Range', f'bytes {a}-{len(body) - 1}/{len(body)}'); self.end_headers()
                try:
                    self.wfile.write(body[a:a + 600_000]); self.wfile.flush()
                    if not a: time.sleep(30)
                    self.wfile.write(body[a + 600_000:])
                except OSError: pass
            def log_message(self, *a): pass
        s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Slow); s.daemon_threads = True; threading.Thread(target=s.serve_forever, daemon=True).start()
        code = f'''import os, signal, sys; signal.signal(signal.SIGINT, signal.default_int_handler)   # a shell turns Ctrl+C off for what it starts with &
from pathlib import Path; sys.path.insert(0, {str(R / 'build')!r}); import build
j = {{'kind': 'doc', 'path': 'a.pdf', 'bytes': {len(body)}, 'sha': '-', 'urls': ['http://127.0.0.1:{s.server_port}/a.pdf']}}; lib = Path(sys.argv[1]); print(build.still(lib, j), flush=True)
try: build.run([j], lib, 2)
except KeyboardInterrupt: print('stopped', flush=True); os._exit(130)'''
        with tempfile.TemporaryDirectory() as d:
            p = subprocess.Popen([sys.executable, '-B', '-c', code, d], stdout=subprocess.PIPE, text=True); part = Path(d, 'a.pdf.part'); end = time.monotonic() + 15
            while (not part.exists() or part.stat().st_size < 500_000) and time.monotonic() < end: time.sleep(0.05)
            t = time.monotonic(); p.send_signal(signal.SIGINT); out = p.communicate(timeout=10)[0]; self.assertLess(time.monotonic() - t, 3); self.assertIn('Stopping...', out); self.assertEqual(p.returncode, 130)
            r = subprocess.run([sys.executable, '-B', '-c', code, d], capture_output=True, text=True, timeout=20); self.assertLess(int(r.stdout.split()[0]), len(body)); self.assertEqual(Path(d, 'a.pdf').read_bytes(), body)
        s.shutdown(); s.server_close()

    def test_damaged_files_are_fetched_again(self):
        """A dying disk or a power cut: the next run finds it. Without a new copy the old one stays."""
        import build, hashlib
        with tempfile.TemporaryDirectory() as d:
            lib = Path(d); good = {n: b'%PDF ' + n.encode() * 50 for n in 'abc'}; jobs = [{'kind': 'doc', 'path': f'2/{n}.pdf'} for n in 'abc'] + [{'kind': 'zim', 'path': f'3/{n}_2026-01.zim'} for n in 'xy']
            (lib / '2').mkdir(); (lib / '3').mkdir(); zim = bytearray(b'ZIM\x04' + bytes(996)); zim[72:80] = (1000 - 16).to_bytes(8, 'little')
            for n, b in good.items(): (lib / f'2/{n}.pdf').write_bytes(b); (lib / f'2/{n}.txt').write_text('text')
            (lib / 'CHECKSUMS.sha256').write_text(''.join(f'{hashlib.sha256(b).hexdigest()}  2/{n}.pdf\n' for n, b in good.items()))
            (lib / '3/x_2026-01.zim').write_bytes(zim); (lib / '3/y_2026-01.zim').write_bytes(zim[:700]); (lib / '2/a.pdf').write_bytes(good['a'][:20]); (lib / '2/b.pdf').write_bytes(b'x' * 99)
            aside = build.damaged(lib, jobs); self.assertEqual({p.name for p in aside}, {'a.pdf', 'b.pdf', 'y_2026-01.zim'})
            (lib / '2/a.pdf').write_bytes(good['a']); (lib / '3/y_2026-02.zim').write_bytes(zim); build.repaired(lib, aside)        # a comes back, b does not, y comes in a newer edition
            self.assertEqual({p.name for p in lib.rglob('*.*')}, {'a.pdf', 'b.pdf', 'b.txt', 'c.pdf', 'c.txt', 'CHECKSUMS.sha256', 'x_2026-01.zim', 'y_2026-02.zim'})
            aside = build.damaged(lib, jobs[:3]); self.assertEqual({p.name for p in aside}, {'b.pdf'})
            self.assertEqual({p.name for p in build.damaged(lib, jobs[:3])}, {'b.pdf'}); self.assertFalse((lib / '2/b.pdf').exists())                # stopped in the middle: nothing is lost

    def test_a_strange_certificate_needs_the_right_checksum(self):
        """Some old computers do not know the certificate of a site. The checksum then decides alone, and without one nothing is taken."""
        if not shutil.which('openssl'): self.skipTest('no openssl')
        import hashlib, ssl; from fetch import Failed, fetch
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); data = b'%PDF the book'
            subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '2', '-subj', '/CN=localhost', '-keyout', d / 'k', '-out', d / 'c'], check=True, capture_output=True)
            class Site(http.server.BaseHTTPRequestHandler):
                def log_message(self, *a): pass
                def do_GET(self): self.send_response(200); self.send_header('Content-Length', str(len(data))); self.end_headers(); self.wfile.write(data)
            s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Site); s.handle_error = lambda *a: None
            c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); c.load_cert_chain(d / 'c', d / 'k'); s.socket = c.wrap_socket(s.socket, server_side=True)
            threading.Thread(target=s.serve_forever, daemon=True).start(); url = f'https://localhost:{s.server_port}/a.pdf'
            self.assertEqual(fetch(url, d / 'a.pdf', hashlib.sha256(data).hexdigest(), tries=2), 'ok')
            for sha in ('0' * 64, '', '-'):
                with self.assertRaises(Failed): fetch(url, d / 'b.pdf', sha, strict=False, tries=1 if not sha.strip('-') else 2)
                self.assertFalse((d / 'b.pdf').exists())
            s.shutdown()

    def test_ai_tools_read_the_owners_settings(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, 'INDEX.md').write_text('# x'); Path(d, '1-emergency').mkdir(); code = 'import sys; sys.path[:0] = sys.argv[1:]; import libtools; print(libtools.own_servers())'; t = R / 'ai/tools'
            for text, want in (('{"kiwix": ["http://192.168.1.10:8090/"]}', "['http://192.168.1.10:8090']"), ('{"kiwix": "http://a:1"}', "['http://a:1']"), ('{"kiwix": 5}', '[]'), ('{"kiwix": ["file:///etc"]}', '[]'), ('[1]', '[]'), ('{broken', '[]'), (None, '[]')):
                f = Path(d, 'settings.json'); f.unlink(missing_ok=True); text and f.write_text(text)
                r = subprocess.run([sys.executable, '-B', '-c', code, str(t), str(t / 'vendor')], capture_output=True, text=True, env=os.environ | {'LIBRARY_DIR': d}); self.assertEqual(r.stdout.strip(), want, (text, r.stderr))

    def test_ai_tools_find_their_own_library(self):
        """Started alone from inside a library. The folder 5-software/ai has an INDEX.md too, but is not the library."""
        with tempfile.TemporaryDirectory() as d:
            t = Path(d, 'my lib/5-software/ai/tools'); shutil.copytree(R / 'ai/tools', t, ignore=shutil.ignore_patterns('__pycache__')); lib = Path(d, 'my lib'); (lib / '1-emergency').mkdir()
            for x in (lib, lib / '5-software', lib / '5-software/ai'): (x / 'INDEX.md').write_text('# x')
            r = subprocess.run([sys.executable, '-B', '-c', 'import sys; sys.path[:0] = sys.argv[1:]; import libtools; print(libtools.root())', str(t), str(t / 'vendor')], capture_output=True, text=True, env={k: v for k, v in os.environ.items() if k != 'LIBRARY_DIR'}); self.assertEqual(r.stdout.strip(), str(lib.resolve()), r.stderr)

    def test_the_front_page_has_all_its_links_and_pictures(self):
        """Here, and in the copy inside every library."""
        with tempfile.TemporaryDirectory() as d:
            lib = Path(d); [(lib / x).mkdir(parents=True) for x in ('5-software/ai', '2-survival')]; build.copy_tools(lib)
            for top in (R, lib / '5-software/builder'):
                for p in [top / 'README.md', *(top / 'docs').glob('*.md')]:
                    links = re.findall(r'\]\(([^)\s]+)\)|(?:src|srcset|href)="([^"]+)"', p.read_text(encoding='utf-8')); self.assertTrue(links, p)
                    for x in (a or b for a, b in links):
                        if not x.startswith(('https://', '#')): self.assertTrue((p.parent / x.split('#')[0]).exists(), f'{p}: {x}')
        self.assertLess(sum(f.stat().st_size for f in (R / 'docs/pictures').iterdir()), 1.5e6)        # many people have slow internet

    def test_nothing_private(self):
        """No home folders, e-mail addresses, private network addresses or machine names."""
        bad = re.compile(r'/home/(?!me\b)\w+|/mnt/\w+|[\w.+-]+@(?:gmail|outlook|proton|yahoo)[\w.]*|\b192\.168\.(?!1\.10\b)\d+\.\d+|\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.(?!0\.9\b)\d+\.\d+|\w+\.ts\.net', re.I)
        for p in R.rglob('*'):
            if p.is_file() and '.git' not in p.relative_to(R).parts and not {'vendor', '__pycache__'} & {*p.parts} and not any(x.startswith('library-') for x in p.relative_to(R).parts) and p != Path(__file__).resolve():
                self.assertEqual(bad.findall(p.read_text(encoding='utf-8', errors='replace')), [], p)

    def test_an_update_leaves_no_old_libraries_behind(self):
        with tempfile.TemporaryDirectory() as d:
            lib = Path(d); (lib / '2-survival').mkdir(); old = [lib / x / 'ai/tools/vendor/gone.py' for x in ('5-software', '5-software/builder')]; mine = lib / '5-software/ai/tools/mine.py'
            for f in (*old, mine): f.parent.mkdir(parents=True, exist_ok=True); f.write_text('x')
            build.copy_tools(lib); self.assertEqual([f.exists() for f in (*old, mine)], [False, False, True]); self.assertTrue((old[0].parent / 'bs4').is_dir())

    def test_the_included_libraries_run_on_python_3_10(self):
        got = {p.parent.name: re.search(r'^Requires-Python: >=3\.(\d+)', p.read_text(encoding='utf-8'), re.M) for p in (R / 'ai/tools/vendor').glob('*/METADATA')}; self.assertTrue(got)
        for name, m in got.items(): self.assertLessEqual(int(m[1]), 10, name)

    @unittest.skipIf(sys.version_info < (3, 12), 'this Python would not start such a file anyway')
    def test_python_3_10_can_read_it(self):
        """Before Python 3.12 an f-string could not use its own quotes, or a backslash, inside its brackets."""
        for f in [x for d in ('website', 'ai/tools', 'build') for x in (R / d).glob('*.py')]:
            open_ = []
            with open(f, encoding='utf-8') as src:
                for t in tokenize.generate_tokens(src.readline):
                    n, q = tokenize.tok_name[t.type], t.string.lstrip('rRfFbBuU')
                    if n in ('FSTRING_START', 'STRING') and open_: self.assertFalse(any(q[0] == o[0] and (len(o) == 1 or q[:3] == o) for o in open_) or n == 'STRING' and '\\' in t.string, f'{f.name}, line {t.start[0]}')
                    if n == 'FSTRING_START': open_.append(q)
                    elif n == 'FSTRING_END': open_.pop()


if __name__ == '__main__': unittest.main()
