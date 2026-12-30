#!/usr/bin/env python3
"""Tests for the library website. Standard library only.  usage: python3 tests/test_site.py [LIBRARY]
Starts its own servers on free local ports and stops them. Never contacts a real archive server or port 5001."""
import atexit
import concurrent.futures
import http.client
import json
import http.server
import os
import re
import shutil
import signal
import socket
import sqlite3
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
from html import unescape as html_unescape
from html.parser import HTMLParser
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
SERVER = HERE.parent / 'server.py'
GIVEN = sys.argv.pop(1) if len(sys.argv) > 1 and not sys.argv[1].startswith('-') and os.path.isdir(sys.argv[1]) else ''
LIB = Path(GIVEN or os.environ.get('LIBRARY_DIR') or HERE.parents[2])
COLLECTED = '3-knowledge/collections-text/water/005-water.txt'
DEAD = 'http://127.0.0.1:9'          # nothing listens there
COUNTRY = json.loads((LIB / '.index/country.json').read_text(encoding='utf-8'))
NUMS = [n for n, _ in COUNTRY['numbers']]
os.environ['LIBRARY_STATE'] = STATE = tempfile.mkdtemp()          # never the real connection of this computer
atexit.register(shutil.rmtree, STATE, True)
sys.path.insert(0, str(SERVER.parent))
import lend  # noqa: E402
import link  # noqa: E402
import server  # noqa: E402
PAGES = sorted(p.stem for p in (LIB / '1-emergency').glob('*.md') if p.name != 'INDEX.md')


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class Site:
    def __init__(self, *args, library=LIB, port=None, kiwix=DEAD):
        port = port or free_port()
        cmd = [sys.executable, '-I', str(SERVER), '--library', str(library), '--port', str(port), *([] if '--ai-url' in args else ['--ai-url', DEAD]), *args]
        if kiwix:
            cmd += ['--kiwix', kiwix]
        if '--state' not in args:                # its own chats
            self.state = tempfile.mkdtemp(dir=STATE)
            cmd += ['--state', self.state]
        self.p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.first = ''
        while 'is at http' not in self.first:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError(self.p.stderr.read())
            self.first += line
        self.port = int(re.search(r'is at http://.*:(\d+)/', self.first)[1])
        self.log = []
        threading.Thread(target=lambda: self.log.extend(self.p.stderr), daemon=True).start()

    def post(self, path, headers=(), **form):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=20)
        try:
            c.request('POST', path, urllib.parse.urlencode(form), {'Content-Type': 'application/x-www-form-urlencoded', **dict(headers)})
            r = c.getresponse()
            return r.status, r.headers, r.read().decode('utf-8', 'replace')
        finally:
            c.close()

    def get(self, path, method='GET', host=None, headers=(), timeout=20, raw=False):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=timeout)
        try:
            c.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
            if host != '':
                c.putheader('Host', host or f'127.0.0.1:{self.port}')
            for k, v in dict(headers).items():
                c.putheader(k, v)
            c.endheaders()
            r = c.getresponse()
            body = r.read()
            return r.status, r.headers, body if raw else body.decode('utf-8', 'replace')
        finally:
            c.close()

    def stop(self, sig=signal.SIGTERM):
        if self.p.poll() is None:
            self.p.send_signal(sig)
        code = self.p.wait(10)
        self.p.stdout.close()
        return code


class Text(HTMLParser):
    """Visible text inside class="src", with the numbers of numbered lists."""
    VOID = {'br', 'hr', 'meta', 'link', 'input', 'img'}

    def __init__(self):
        super().__init__()
        self.depth, self.out, self.lists, self.ids, self.links, self.res = 0, [], [], set(), [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get('id'):
            assert a['id'] not in self.ids, 'double id ' + a['id']
            self.ids.add(a['id'])
        if self.depth and tag in ('h1', 'h2', 'h3', 'p', 'li', 'td', 'th', 'div', 'pre', 'blockquote', 'section', 'article'):
            self.out.append(' ')                 # blocks are apart on the screen
        if tag == 'a' and a.get('href') is not None:
            self.links.append(a['href'])
        self.res += [a[k] for k in ('src', 'action', 'style', 'onclick') if a.get(k)] + ([a['href']] if tag == 'link' else [])
        if tag in self.VOID:
            return
        if self.depth or 'src' in (a.get('class') or '').split():
            self.depth += 1
            if tag in ('ol', 'ul'):
                self.lists.append(int(a.get('start', 1)) if tag == 'ol' else None)
            if tag == 'li' and self.lists[-1] is not None:
                self.out.append(f' {self.lists[-1]}. ')
                self.lists[-1] += 1

    def handle_endtag(self, tag):
        if self.depth and tag not in self.VOID:
            self.depth -= 1
            if tag in ('ol', 'ul'):
                self.lists.pop()

    def handle_data(self, d):
        if self.depth:
            self.out.append(d)


def parse(page):
    t = Text()
    t.feed(page)
    return t


def titled(md):
    """The site shows the title of another emergency page, not its file name."""
    title = lambda m: re.match(r'# (.+)', f.read_text(encoding='utf-8'))[1] if (f := LIB / '1-emergency' / m[1]).is_file() else m[1]
    return re.sub(r'`([\w-]+\.md)`', title, md)


def plain(md):
    """The words of a markdown file, worked out without the site's renderer."""
    out = []
    for line in titled(md).split('\n'):
        line = re.sub(r'^\s*(> ?)+', '', line)
        if re.fullmatch(r'\s*\|?[\s:|-]+\|[\s:|-]*', line):
            continue
        line = re.sub(r'^#{1,6} ', '', line)
        line = re.sub(r'^\s*- ', '', line)
        if line.lstrip().startswith('|'):
            line = line.replace('|', ' ')
        line = line.replace('\\*', '\x01').replace('**', '')
        line = re.sub(r'\*(?=\S)([^*]+)\*', r'\1', line).replace('`', '').replace('\x01', '*')
        out.append(line)
    return '\n'.join(out)


squash = lambda s: re.sub(r'\s+', '', s)
numbers = lambda s: re.findall(r'\d+(?:[.,]\d+)*', s)
wordlist = lambda s: re.findall(r'\w+', s.lower())


class Main(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = Site()

    @classmethod
    def tearDownClass(cls):
        cls.s.stop()
        bad = [x for x in cls.s.log if x.startswith(('error', 'Traceback'))]
        assert not bad, bad[:5]

    # ---- the words
    def test_emergency_text_is_unchanged(self):
        self.assertGreaterEqual(len(PAGES), 21)
        for n in PAGES:
            with self.subTest(n):
                src = plain((LIB / f'1-emergency/{n}.md').read_text(encoding='utf-8'))
                code, _, page = self.s.get(f'/emergency/{n}')
                self.assertEqual(code, 200)
                got = ''.join(parse(page).out)
                self.assertEqual(numbers(got), numbers(src))
                self.assertEqual(wordlist(got), wordlist(src))
                self.assertEqual(squash(got), squash(src))       # every character, in order
                self.assertNotIn('**', got)

    def test_print_all_has_every_page_unchanged(self):
        code, _, page = self.s.get('/print')
        self.assertEqual(code, 200)
        got = squash(''.join(parse(page).out))
        for n in PAGES:
            self.assertIn(squash(plain((LIB / f'1-emergency/{n}.md').read_text(encoding='utf-8'))), got, n)
        self.assertEqual(page.count('class="sheet'), len(PAGES))

    def test_home_shows_every_page_and_number(self):
        _, _, page = self.s.get('/')
        for n in PAGES:
            self.assertEqual(page.count(f'href="/emergency/{n}"'), 1, n)
        for u in ('/', '/emergency/burns', '/print'):
            page = self.s.get(u)[2]
            self.assertIn('<html lang="en" class="alert">', page, u)
            self.assertIn('class="sos"', page, u)
            for n in NUMS:
                self.assertIn(f'<b>{n}</b>', page)

    def test_reading_pages_are_calm(self):
        for u in ('/search?q=x', '/ai', '/nothing', '/help', '/status', '/archives', '/browse/2-survival', '/read/START-HERE.md'):
            page = self.s.get(u)[2]
            self.assertIn('<html lang="en">', page, u)
            self.assertNotIn('class="sos"', page, u)
            self.assertIn('<a href="/">Emergencies</a>', page, u)
        css = (HERE.parent / 'static/site.css').read_text(encoding='utf-8')
        colours = lambda head: dict(re.findall(r'--(\w+):(#[0-9a-f]{3,6})\b', css.split(head)[1].split('}')[0]))
        green = {0: colours('\n:root{'), 1: colours(':root[data-theme=dark]{')}
        sets = {'green': green}; names = re.findall(r"\['(\w+)', '[A-Z][\w ]+'\]", (HERE.parent / 'static/site.js').read_text(encoding='utf-8')); self.assertGreaterEqual(len(names), 4); self.assertEqual(names[0], 'green')
        for n in names[1:]: sets[n] = {0: green[0] | colours(f':root[data-colors={n}]{{'), 1: green[1] | colours(f':root[data-colors={n}][data-theme=dark]{{')}
        for n in names: self.assertIn(f'.dots.{n} i:nth-child(4)', css)
        for name, dark, c in [(n, d, x[d]) for n, x in sets.items() for d in (0, 1)]:        # readable colours: at least 4.5 to 1

            def light(h):
                h = h[1:] if len(h) == 7 else ''.join(x * 2 for x in h[1:])
                v = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
                v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
                return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]
            for text, backs in (('ink', 'bg paper field warn hit tint redbg'), ('soft', 'bg paper field warn'), ('link', 'bg paper tint warn'), ('red', 'bg paper redbg'), ('head', 'bg paper tint'), ('onred', 'solid'), ('onnum', 'num')):
                for back in backs.split():
                    x, y = sorted((light(c[text]), light(c[back])))
                    self.assertGreaterEqual((y + .05) / (x + .05), 4.5, f'{text} on {back}, {name}, dark={dark}')

    def test_crosses_only_on_things_forbidden(self):
        for n in PAGES:
            for li in re.findall(r'<li class="no">(.{0,40})', self.s.get(f'/emergency/{n}')[2]):
                self.assertRegex(re.sub('<[^>]+>', '', li), r'^(Do not|Never|No )')

    def test_only_the_list_is_in_the_red_box(self):
        for n in PAGES:
            for box in re.findall(r'<section class="dont">(.*?)</section>', self.s.get(f'/emergency/{n}')[2], re.S):
                self.assertTrue(box.rstrip().endswith('</ul>'), n)

    def test_citations_open_real_pages(self):
        total, count = 0, {}
        for n in PAGES:
            text = (LIB / f'1-emergency/{n}.md').read_text(encoding='utf-8')
            src = dict(re.findall(r'^(\d+)\. `([^`]+)`', text.split('## Source files')[1], re.M))
            want = []
            for c in re.findall(r'(?<!`)\[(\d[^\]]*)\]', text):
                for one in c.split('; '):
                    k, _, pp = one.partition(': p. ')
                    if k not in src:                      # a web page: must be in the list, but has no file
                        self.assertRegex(text, rf'(?m)^{k}\. .+`https://', (n, k))
                        continue
                    want += [(src[k], int(re.match(r'\d+', p)[0])) for p in pp.split(', ')] if pp else [(src[k], None)]
            page = self.s.get(f'/emergency/{n}')[2]
            got = []
            for span in re.findall(r'<span class="cite">(.*?)</span>', page):
                for u in re.findall(r'href="([^"]+)"', span):
                    m = re.fullmatch(r'/(?:file|read)/([^#?]+)(?:(?:#|\?)page=(\d+))?', u)
                    got.append((urllib.parse.unquote(m[1]), int(m[2]) if m[2] else None))
            gone = {rel for rel, _ in want if not (LIB / rel).is_file()}      # a file that could not be downloaded has no link
            for rel in gone:
                self.assertIn(f'`{rel}`', (LIB / 'BUILD-REPORT.md').read_text(encoding='utf-8'), 'missing, but not in the report')
            self.assertEqual(got, [x for x in want if x[0] not in gone], n)
            for rel, p in got:
                total += 1
                self.assertTrue((LIB / rel).is_file(), rel)
                if rel not in count:
                    count[rel] = self.pdf_pages(LIB / rel)
                self.assertTrue(p is None or 1 <= p <= count[rel], f'{n}: {rel} page {p} of {count[rel]}')
        print(f'\n  {total} citation links to {len(count)} files checked', end=' ')
        self.assertGreater(total, 500)

    @staticmethod
    def pdf_pages(p):
        if p.suffix == '.pdf' and shutil.which('pdfinfo'):
            return int(re.search(r'Pages:\s+(\d+)', subprocess.run(['pdfinfo', str(p)], capture_output=True, text=True).stdout)[1])
        return max(int(x) for x in re.findall(r'^=== page (\d+) ===', p.with_suffix('.txt').read_text(encoding='utf-8', errors='replace'), re.M))

    def test_phones_get_the_text_of_the_page(self):
        ua = {'User-Agent': 'Mozilla/5.0 (Linux; Android 15) Mobile'}
        pc, phone = (self.s.get('/emergency/severe-bleeding', headers=h)[2] for h in ({}, ua))
        rel = '2-survival/medical/first-aid/ifrc-first-aid-guidelines-2025.pdf'
        self.assertIn(f'href="/file/{rel}#page=257"', pc)
        self.assertIn(f'href="/read/{rel}?page=257"', phone)
        self.assertNotIn('#page=', phone)
        self.assertEqual(''.join(parse(pc).out), ''.join(parse(phone).out))
        page = self.s.get(f'/read/{rel}?page=257', headers=ua)[2]
        self.assertIn('Tourniquets should only be used', re.sub(r'\s+', ' ', page))
        self.assertIn(f'href="/file/{rel}#page=257"', page)
        for n in PAGES:
            for u in set(re.findall(r'href="(/read/[^"]+page=\d+)"', self.s.get(f'/emergency/{n}', headers=ua)[2])):
                self.assertEqual(self.s.get(u, headers=ua)[0], 200, u)

    # ---- links
    def test_every_internal_link(self):
        todo, seen, ids, frags = ['/', '/status', '/search?q=clean+water', '/search?q=knots', '/archives?q=burn&topic=repair'], {}, {}, []
        while todo:
            u = todo.pop()
            if u in seen:
                continue
            isfile = u.startswith('/file/')
            code, h, body = self.s.get(u, 'HEAD' if isfile else 'GET')
            seen[u] = code
            self.assertEqual(code, 200, u)
            if 'text/html' not in h['Content-Type'] or isfile:
                continue
            t = parse(body)
            ids[u] = t.ids
            for r in t.res:
                self.assertTrue(r.startswith('/') and not r.startswith('//'), f'{u} loads {r}')
            if u.startswith('/read/') and '?page=' in u:
                continue                                # do not walk through every book
            for link in t.links:
                if link.startswith('tel:'):
                    self.assertRegex(link, r'^tel:(' + '|'.join(re.sub('[^0-9]', '', n) for n in NUMS) + ')$')
                    continue
                if link.startswith(DEAD):
                    continue
                self.assertNotRegex(link, r'^[a-z]+:|^//', f'{u} links outside: {link}')
                full = urllib.parse.urljoin(u, link.split('#')[0]) if link.split('#')[0] else u
                if '#' in link and not full.startswith('/file/'):
                    frags.append((u, full, link.split('#')[1]))
                todo.append(full)
        for u, full, f in frags:
            if f != 'results':
                self.assertIn(f, ids[full], f'{u} -> #{f}')
        print(f'\n  {len(seen)} links checked', end=' ')
        self.assertGreater(len(seen), 400)

    def test_cautions_are_shown(self):
        old = '2-survival/food/trapping/OLD-camp-life-in-the-woods-1881.pdf'
        for u in ('/doc/' + old, '/read/' + old, '/browse/2-survival/food', '/search?q=strychnine'):
            self.assertIn('OUTDATED, 1881', self.s.get(u)[2], u)
        if (LIB / COLLECTED).exists():              # not in a small library
            self.assertIn('Mixed quality', self.s.get('/doc/' + COLLECTED)[2])

    # ---- safety
    def test_traversal_is_refused(self):
        bad = ['../../etc/passwd', '%2e%2e/%2e%2e/etc/passwd', '%252e%252e/%252e%252e/etc/passwd', '..%2f..%2fetc/passwd', '..\\..\\etc\\passwd', '..%5c..%5cetc%5cpasswd',
               '/etc/passwd', '%2fetc%2fpasswd', '//etc/passwd', '.index/pages.db', '%2eindex/pages.db', '.index', '.build/manifest.tsv', '%2ebuild/manifest.tsv', './.index/warnings.json',
               '1-emergency/../.index/warnings.json', '1-emergency/..%2f.index%2fwarnings.json', '1-emergency/burns.md%00.pdf', '1-emergency/burns.md::$DATA', '1-emergency//burns.md', 'C:/Windows/win.ini',
               'C%3a%5cWindows%5cwin.ini', '1-emergency/burns.md.', '1-emergency/burns.md%20', '~/x', '%c0%ae%c0%ae/etc/passwd', 'a' * 1500, '%ff', '1-emergency', '']
        for pre in ('/file/', '/doc/', '/read/', '/browse/', '/emergency/', '/static/', '/'):
            for b in bad:
                if (pre, b) in (('/browse/', '1-emergency'), ('/doc/', '1-emergency'), ('/', ''), ('/emergency/', '')):
                    continue
                code, _, body = self.s.get(pre + b)
                self.assertIn(code, (400, 404), pre + b)
                self.assertNotIn('root:', body)
                self.assertNotIn('sha256', body)

    def test_headers_and_methods(self):
        code, h, _ = self.s.get('/')
        self.assertIn("default-src 'none'", h['Content-Security-Policy'])
        self.assertNotRegex(h['Content-Security-Policy'], r'https?:|\*|unsafe')
        self.assertEqual(h['X-Content-Type-Options'], 'nosniff')
        for m in ('POST', 'PUT', 'DELETE', 'OPTIONS', 'PATCH', 'TRACE', 'FOO'):
            self.assertIn(self.s.get('/', m)[0], (405, 501), m)
        code, h, body = self.s.get('/', 'HEAD')
        self.assertEqual((code, body), (200, ''))
        self.assertGreater(int(h['Content-Length']), 1000)
        self.assertEqual(self.s.get('/' + 'x' * 5000)[0], 414)
        h = self.s.get('/file/2-survival/power/outage/ready-gov-power-outages.html', 'HEAD')[1]
        self.assertTrue(h['Content-Security-Policy'].startswith('sandbox; default-src'))
        page = self.s.get('/file/2-survival/power/outage/ready-gov-power-outages.html')[2]
        self.assertIn('</html>', page)
        self.assertEqual([x for x in re.findall(r'<a\b[^>]*?\shref="([^"]*)', page) if not re.match('#|https?:|mailto:|tel:', x)], [], 'links that lead nowhere here')

    def test_urgent_questions_name_their_page(self):
        """While the AI thinks, the fitting emergency page is offered, and the AI always reads it. Every page in the list exists, and harmless questions get none."""
        code = ('import sys, json; sys.path[:0] = [sys.argv[1], sys.argv[1] + "/vendor"]; import urgent as L; '
                'print(json.dumps([[n for n, _ in L.URGENT], [[n for n, w in L.URGENT if w.search(q)][:2] for q in sys.argv[2:]]]))')
        ask = {'BABY NOT BREATHING': 'unconscious-not-breathing', 'friend is choking he cant talk': 'unconscious-not-breathing', 'how too stop bleding on arm': 'severe-bleeding',
               'she swallowed a button battery': 'poisoning', 'he took 20 paracetamol tablets 2 hours ago': 'poisoning', 'the co alarm is beeping': 'carbon-monoxide-and-heating', 'red mushroom with white dots, can i eat it': 'poisoning', 'how to grow mushrooms': None, 'how long do i pressure can green beans at 600 m altitude': 'food-without-fridge', 'can i eat corn': None, 'we smell gas in the kitchen': 'carbon-monoxide-and-heating',
               'potassium iodide for a child': 'nuclear-fallout', 'i dont want to live anymore': 'stress-and-panic', 'hot oil burn with blisters': 'burns', 'hypothermia': 'cold-and-hypothermia',
               'how much bleach for 20 liters of water': 'no-clean-water', 'bleach, my son drank it': 'poisoning', 'a dog bit me': 'wounds-and-infection',
               'stung by a wasp and my face is swelling': 'sudden-illness', 'diabetic dad is sweating and talking nonsense': 'sudden-illness', 'dad has chest pain': 'sudden-illness',
               'her mouth is hanging and she slurs': 'sudden-illness', 'I think i broke my arm': 'broken-bones', 'he fell off the roof': 'broken-bones',
               'who are you': None, 'how do i burn a cd': None, 'write a poem about rain': None, 'how do i sharpen a knife': None, 'is it safe': None, 'co-op game for two': None, 'how does a two stroke engine work': None, 'the back door is broken': None}
        r = subprocess.run([sys.executable, '-B', '-c', code, str(LIB / '5-software/ai/tools'), *ask], capture_output=True, text=True, timeout=20)
        pages, found = json.loads(r.stdout)
        for n in pages:
            self.assertTrue((LIB / f'1-emergency/{n}.md').is_file(), n)
        for (q, want), got in zip(ask.items(), found):
            self.assertEqual(got[:1], [want] if want else [], q)

    def test_search_knows_other_words_for_a_danger(self):
        """51 of 130 frightened searches did not show the right page: it uses another word, or the spelling of another country."""
        for q, page in {'diarrhea': 'dehydration-and-diarrhoea', 'overdose': 'poisoning', 'landmine': 'mines-and-unexploded', 'sunburn': 'burns', 'unconcious': 'unconscious-not-breathing',
                        'fell off ladder': 'broken-bones', 'being followed': 'danger-from-people', 'boiling water on skin': 'burns', 'boil water': 'no-clean-water'}.items():
            html_ = self.s.get('/search?q=' + q.replace(' ', '+'))[2]
            self.assertEqual(re.findall(r'<h3><a href="/emergency/([\w-]+)', html_)[:1], [page], q)
            self.assertNotIn('Nothing found', html_)
        self.assertNotIn('id="em"', self.s.get('/search?q=zzqqxx')[2])

    def test_a_request_without_any_headers(self):
        with socket.create_connection(('127.0.0.1', self.s.port), 10) as c:
            c.sendall(b'GET /\r\n\r\n')
            c.recv(100)
        time.sleep(0.2)
        self.assertNotIn('a request failed', ''.join(self.s.log))

    def test_many_searches_at_once(self):
        """All visitors together, on a busy computer too: a search must not ask the disk or the database hundreds of small questions."""
        with concurrent.futures.ThreadPoolExecutor(20) as ex:
            start = time.monotonic()
            codes = list(ex.map(lambda n: self.s.get(f'/search?q=burn+water+{n}', timeout=60)[0], range(60)))
        self.assertEqual(set(codes), {200})
        self.assertLess(time.monotonic() - start, 30)

    def test_host_check(self):
        for h in ('evil.example', 'evil.example:80', '127.0.0.1.evil.example', '192.168.1.10', 'localhost@evil.example', 'localhost, evil', '', 'myserver.local', '[::2]', 'a' * 300):
            self.assertIn(self.s.get('/', host=h)[0], (400, 421), h)
        for h in ('localhost', 'LOCALHOST:1234', '127.0.0.1', '[::1]:80', 'localhost.'):
            self.assertEqual(self.s.get('/', host=h)[0], 200, h)

    def test_ranges(self):
        rel = '2-survival/power/outage/cpsc-464-carbon-monoxide.pdf'
        data, u = (LIB / rel).read_bytes(), '/file/' + rel
        n = len(data)
        code, h, body = self.s.get(u, raw=True)
        self.assertEqual((code, body == data, h['Accept-Ranges'], h['Content-Type']), (200, True, 'bytes', 'application/pdf'))
        for r, a, b in (('0-99', 0, 100), ('100-', 100, n), ('-50', n - 50, n), (f'0-{n * 5}', 0, n), (f'{n - 1}-', n - 1, n), (f'-{n * 2}', 0, n)):
            code, h, body = self.s.get(u, headers={'Range': 'bytes=' + r}, raw=True)
            self.assertEqual((code, body == data[a:b], h['Content-Range'], int(h['Content-Length'])), (206, True, f'bytes {a}-{b - 1}/{n}', b - a), r)
        for r in (f'{n}-', '-0'):
            code, h, _ = self.s.get(u, headers={'Range': 'bytes=' + r})
            self.assertEqual((code, h['Content-Range']), (416, f'bytes */{n}'), r)
        for r in ('5-2', 'x-y', '0-1,5-6', '-'):
            self.assertEqual(self.s.get(u, headers={'Range': 'bytes=' + r}, raw=True)[2], data, r)
        tag = h['ETag']
        self.assertEqual(self.s.get(u, headers={'If-None-Match': tag})[0], 304)
        self.assertEqual(self.s.get(u, headers={'Range': 'bytes=0-9', 'If-Range': '"old"'})[0], 200)
        self.assertEqual(self.s.get(u, headers={'Range': 'bytes=0-9', 'If-Range': tag})[0], 206)

    def test_search(self):
        page = self.s.get('/search?q=boil+water')[2]
        self.assertLess(page.index('Emergency pages</h2>'), page.index('Manuals and documents</h2>'))
        self.assertIn('/emergency/no-clean-water', page)
        self.assertRegex(page, r'/file/[^"]+\.pdf#page=\d+')
        page = self.s.get('/search?q=paracetamol+dose')[2]                   # the medicine book first, not pages about water
        self.assertLess(page.index('Manuals and documents</h2>'), page.index('Emergency pages</h2>'))
        self.assertRegex(page.split('Manuals and documents</h2>')[1][:1500], r'^.*?<h3><a href="[^"]*msf-essential-drugs')
        for q in ('someone+bleeding+heavily', 'bleeding', 'how+much+bleach', 'make+water+safe+to+drink', 'phone+broken+screen', 'burn', 'baby+not+breathing', 'frozen+feet'):
            page = self.s.get('/search?q=' + q)[2]
            self.assertLess(page.index('Emergency pages</h2>'), page.index('Manuals and documents</h2>') if 'Manuals and documents</h2>' in page else 10**9, q)
        for q in ('"', "'", '""" OR', 'a AND', 'NEAR(', 'title:x', '*', '-', '^burn', 'burn*', '(((', '\\', '%', 'x' * 900, 'žltá voda', '日本語', '\x00', '\x02\x03', '<script>alert(1)</script>',
                  "'; drop table pages; --", 'OR AND NOT', 'the', '{}[]', '112', ' ', 'water ' * 30, '\ud83d\ude00'.encode('utf-16', 'surrogatepass').decode('utf-16')):
            u = '/search?q=' + urllib.parse.quote(q)
            code, _, page = self.s.get(u)
            self.assertEqual(code, 200, q)
            self.assertNotIn('<script>alert', page)
            self.assertNotIn('does not work', page, q)
            self.assertNotRegex(page, r'\.{8}| \(\)</a>', q)
        self.assertEqual(self.s.get('/search?q=%ff%fe&q=2&' + '&'.join(f'a{i}=1' for i in range(50)))[0], 400)

    def test_odd_page_numbers(self):
        u = '/read/2-survival/power/outage/cpsc-464-carbon-monoxide.pdf?page='
        for p, code in (('1', 200), ('2', 200), ('3', 404), ('0', 404), ('-1', 404), ('x', 404), ('9999999', 404), ('', 200)):
            self.assertEqual(self.s.get(u + p)[0], code, p)

    @unittest.skipUnless((LIB / '3-knowledge').is_dir(), 'the smallest library has no archives')
    def test_without_archive_server(self):
        for u in ('/archives', '/archives?q=burn&topic=medical', '/', '/emergency/burns', '/ai'):
            t = time.monotonic()
            code, _, page = self.s.get(u)
            self.assertEqual(code, 200)
            self.assertLess(time.monotonic() - t, 2, u)
        self.assertIn('The archive server does not answer', self.s.get('/archives')[2])
        page = self.s.get('/search?q=burn')[2]
        self.assertIn('the archives were not searched', page)
        self.assertNotIn('data-from', page)
        self.assertRegex(self.s.get('/status')[2], r'Off</p><div><h2>Archives.*?bash start\.sh')
        self.assertIn('The AI is off', self.s.get('/ai')[2])
        self.assertNotIn('<textarea', self.s.get('/ai')[2])

    def test_big_file_does_not_fill_memory(self):
        big = max((p for p in LIB.glob('5-software/*/*') if p.is_file()), key=lambda p: p.stat().st_size)
        c = http.client.HTTPConnection('127.0.0.1', self.s.port, timeout=20)
        c.request('GET', '/file/' + urllib.parse.quote(big.relative_to(LIB).as_posix()))
        r, got = c.getresponse(), 0
        self.assertEqual(int(r.headers['Content-Length']), big.stat().st_size)
        while got < min(300e6, big.stat().st_size):
            got += len(r.read(1 << 20))
        status = Path(f'/proc/{self.s.p.pid}/status')
        if status.exists():
            mb = int(re.search(r'VmHWM:\s+(\d+)', status.read_text())[1]) / 1024
            print(f'\n  peak server memory {mb:.0f} MB', end=' ')
            self.assertLess(mb, 150)
        c.close()


class Starting(unittest.TestCase):
    def test_port_taken_then_next(self):
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            s.listen()
            taken = s.getsockname()[1]
            x = Site(port=taken)
            try:
                self.assertNotEqual(x.port, taken)
                self.assertIn('is taken', x.first)
                self.assertEqual(x.get('/')[0], 200)
            finally:
                x.stop()

    def test_only_loopback_and_clean_stop(self):
        for sig in (signal.SIGTERM, signal.SIGINT):
            x = Site()
            if Path('/proc/net/tcp').exists():
                rows = [r.split()[1] for r in Path('/proc/net/tcp').read_text().splitlines()[1:]]
                self.assertEqual([r for r in rows if r.endswith(f':{x.port:04X}') and not r.startswith('0100007F')], [])
            t = time.monotonic()
            self.assertEqual(x.stop(sig), 0)
            self.assertLess(time.monotonic() - t, 3)

    def test_log(self):
        x = Site()
        x.get('/search?q=secretword')
        x.get('/emergency/burns%0afake')
        x.stop()
        time.sleep(.2)
        self.assertEqual(len(x.log), 2, x.log)
        self.assertNotIn('secretword', ''.join(x.log))
        x = Site('--quiet')
        x.get('/')
        x.stop()
        time.sleep(.2)
        self.assertEqual(x.log, [])

    def test_server_mode(self):
        """Listens on all addresses for a moment, but only for the invented name library.test."""
        x = Site('--host', '0.0.0.0', '--allow-host', 'library.test', '--allow-host', '100.64.0.9', '--open')
        try:
            self.assertEqual(x.get('/', host='library.test')[0], 200)
            self.assertEqual(x.get('/', host='LIBRARY.test:8092')[0], 200)
            self.assertEqual(x.get('/', host='100.64.0.9:8092')[0], 200)
            for h in ('evil.example', '192.168.1.10', 'x.library.test'):
                self.assertEqual(x.get('/', host=h)[0], 421, h)
            page = x.get('/ai', host='library.test')[2]
            self.assertIn('Connect an AI computer', page)
            self.assertNotIn(str(LIB), x.get('/help', host='library.test')[2])
            self.assertEqual(x.get('/', 'POST', host='library.test')[0], 501)
            self.assertEqual(x.get('/file/.index/pages.db', host='library.test')[0], 404)
        finally:
            x.stop()
        time.sleep(.2)
        self.assertIn('--open is ignored', ''.join(x.log))
        self.assertNotIn('WARNING', ''.join(x.log))
        x = Site('--host', '0.0.0.0')
        try:
            self.assertEqual(x.get('/', host='192.168.1.10')[0], 421)
        finally:
            x.stop()
        time.sleep(.2)
        self.assertIn('WARNING', ''.join(x.log))

    def test_too_many_and_too_slow_visitors(self):
        x = Site('--max-requests', '8')
        try:
            idle = [socket.create_connection(('127.0.0.1', x.port)) for _ in range(6)]
            for s in idle[:3]:
                s.sendall(b'GET / HTTP/1.1\r\nHost: loc')
            time.sleep(.5)
            self.assertEqual(x.get('/')[0], 503)
            for _ in range(24):                         # dripping bytes does not keep a slot
                time.sleep(.5)
                try:
                    idle[0].sendall(b'a')
                except OSError:
                    break
            self.assertEqual(x.get('/')[0], 200)
            for s in idle:
                s.close()
        finally:
            x.stop()


class Archive(unittest.TestCase):
    """A pretend archive server."""
    FEED = b'<?xml version="1.0"?><feed><entry><link href="/content/mdwiki_en_all_maxi_2025-11" /></entry><entry><link href="/content/zimgit-water_en_2024-08" /></entry></feed>'
    HITS = b'<rss><channel><item><title>Burn &lt;b&gt;</title><link>/content/mdwiki_en_all_maxi_2025-11/Burn</link><description>&lt;b&gt;Burn&lt;/b&gt; text</description><book><title>MDWiki</title></book></item><item><title>Bad</title><link>javascript:alert(1)</link></item></channel></rss>'
    slow, lack, refuse, broken = 0, '', '', False
    BAD = b'''<html><head><title>T</title><style>x{}</style></head><body onload="evil()"><h1>Burn &amp; <i>scald</i></h1><script>evil()</script>
<p onclick="evil()" style="color:red" class="k">Cool it. <a href="javascript:evil()">js</a> <a href="Skin?x=1#Top">skin</a> <a href="https://example.org/">out</a> <a href="../../../../catalog">up</a>
<a href="#Later">later</a> <a href="//example.org/x">other</a></p><iframe src="/"></iframe><svg><script>evil()</script></svg><img src="data:image/png;base64,AA"><img src="https://example.org/a.png"><img src="I/a%20b.png" onerror="evil()" alt="&quot;&gt;<script>">
<form action="/x"><input name="q"></form><h2 id="Later">Later</h2><p>&lt;script&gt;alert(1)&lt;/script&gt;</p><span style="display: none" class="mwe-math-mathml-inline"><math><mi>x</mi><annotation>tex</annotation></math></span>
<table class="infobox"><tr><th>Type</th><td>Injury</td></tr></table><table><tr><td>one</td></tr><tr><td><table><tr><td>a</td><td>b</td></tr></table></td></tr></table></body></html>'''
    PAGES = {'Burn': ('text/html', BAD), 'Old': ('move', '/raw/mdwiki_en_all_maxi_2025-11/content/Burn'), 'Away': ('move', '/catalog/v2/entries'), 'p.png': ('image/png', b'PNG'),
             'p.svg': ('image/svg+xml', b'<svg/>'), 'x.js': ('text/javascript', b'evil()'), 'a%2Bb': ('text/html', b'<p>plus'), 'deep': ('text/html', b'<div>' * 60000 + b'end'), 'empty': ('text/html', b''),
             'jump': ('text/html', b'<meta http-equiv="refresh" content="0;url=Burn">'), 'jumpout': ('text/html', b'<meta http-equiv="refresh" content="0;url=https://example.org/">')}

    def setUp(self):
        test = self
        test.asked = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                test.asked.append(self.path)
                time.sleep(test.slow)
                if test.lack and test.lack in self.path:
                    return self.send_error(404)
                if self.path.startswith('/search') and (test.broken or test.refuse and test.refuse in self.path):
                    return self.send_error(500 if test.broken else 400)
                kind, data = 'text/xml', test.FEED if self.path.startswith('/catalog') else test.HITS
                if self.path.startswith('/raw/'):
                    page = test.PAGES.get(self.path.split('/content/', 1)[1])
                    if not page:
                        return self.send_error(404)
                    kind, data = page
                    if kind == 'move':
                        self.send_response(302)
                        self.send_header('Location', data)
                        self.send_header('Content-Length', '0')
                        self.end_headers()
                        return None
                if self.path.startswith('/suggest'):
                    data = b'[{"value":"Burn","kind":"path","path":"Burn"},{"value":"x","kind":"pattern"}]'
                self.send_response(200)
                self.send_header('Content-Type', kind)
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass
        self.k = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
        self.k.daemon_threads = True
        self.url = f'http://127.0.0.1:{self.k.server_port}'
        threading.Thread(target=self.k.serve_forever, daemon=True).start()

    def tearDown(self):
        self.k.shutdown()
        self.k.server_close()

    def test_search_and_links(self):
        x = Site(kiwix=self.url)
        try:
            page = x.get('/archives?q=burn&topic=medical')[2]
            self.assertIn('href="/a/mdwiki_en_all_maxi_2025-11/Burn"', page)
            self.assertIn('Burn &lt;b&gt;', page)
            self.assertNotIn('javascript:', page)
            if (LIB / COLLECTED).exists():
                self.assertIn('/a/zimgit-water_en_2024-08/files/', x.get('/read/' + COLLECTED)[2])
            self.assertTrue(any('books.name=mdwiki_en_all_maxi_2025-11&' in a for a in self.asked))
        finally:
            x.stop()

    @unittest.skipUnless((LIB / '3-knowledge').is_dir(), 'the smallest library has no archives')
    def test_one_search(self):
        x = Site(kiwix=self.url)
        try:
            page = x.get('/search?q=%22burn%3E')[2]
            self.assertLess(page.index('id="em"'), page.index('id="archives"'))
            self.assertEqual(re.findall(r'data-from="([^"]*)"', page), ['/search?q=%22burn%3E&amp;part=medical'])       # only what the server has
            part = x.get('/search?q=burn&part=medical')[2]
            self.assertNotIn('<html', part)
            self.assertEqual(part.count('href="/a/mdwiki_en_all_maxi_2025-11/Burn"'), 1)
            self.assertIn('Burn &lt;b&gt;', part)
            self.assertNotIn('javascript:', part)
            whole = x.get('/search?q=burn&all=1')[2]                              # without the script
            self.assertIn(part, whole)
            self.assertNotIn('data-from', whole)
            self.assertIn('data-from', x.get('/archives?q=burn')[2])              # the old address leads to the same search
            for bad in ('q=burn&part=repair', 'q=burn&part=x', 'q=burn&part=', 'q=&part=medical'):
                code, _, page = x.get('/search?' + bad)
                self.assertIn(code, (200, 404) if bad.endswith('=') else (404,), bad)
            self.assertRegex(x.get('/status')[2], r'(Works|Works in part|Not in this copy)</p><div><h2>Archives')
        finally:
            x.stop()

    def test_same_page_once_and_lists_last(self):
        item = '<item><title>{}</title><link>/content/mdwiki_en_all_maxi_2025-11/{}</link><description>d</description></item>'
        self.HITS = ('<rss><channel>' + ''.join(item.format(t, i) for i, t in enumerate(("Highest Voted 'burn' Questions", 'Burn/th', 'Burn stove/pt-br', 'Burn (disambiguation)', 'Burn', 'BURN', 'Scald', 'Fire', 'Heat', 'Sun'))) + '</channel></rss>').encode()
        x = Site(kiwix=self.url)
        try:
            self.assertEqual(re.findall(r'<h3><a [^>]*>([^<]*)', x.get('/search?q=burn&part=medical')[2]), ['Burn', 'Scald', 'Fire', 'Heat'])
        finally:
            x.stop()

    def test_introductions_lead_to_the_whole_article(self):
        mini, top = 'wikipedia_en_all_mini_2026-09', 'wikipedia_en_top_maxi_2026-12'
        self.FEED = f'<feed><entry><link href="/content/{mini}"/></entry><entry><link href="/content/{top}"/></entry></feed>'.encode()
        x = Site(kiwix=self.url)
        try:
            self.assertIn(f'href="/a/{mini}/Burn"', x.get('/search?q=burn&part=wikipedia')[2])
            code, h, _ = x.get(f'/a/{mini}/Burn')
            self.assertEqual((code, h['Location']), (302, f'/a/{top}/Burn'))
            self.assertNotIn('only the introduction', x.get(f'/a/{top}/Burn')[2])
            self.lack = f'/raw/{top}/'                       # not one of the most-read ones
            code, _, page = x.get(f'/a/{mini}/Burn')
            self.assertEqual(code, 200)
            self.assertIn('This is only the introduction', page)
        finally:
            x.stop()

    @unittest.skipUnless((LIB / '3-knowledge').is_dir(), 'the smallest library has no archives')
    def test_slow_archives_say_so(self):
        x = Site(kiwix=self.url)
        try:
            self.assertIn('data-from', x.get('/search?q=burn')[2])
            self.slow = 30
            part = x.get('/search?q=burn&part=medical')[2]
            self.assertIn('gave no answer. It is slow or busy', part)
            self.assertIn('href="/status"', part)
            self.assertNotIn('Nothing found', part)
        finally:
            x.stop()

    @unittest.skipUnless((LIB / '3-knowledge').is_dir(), 'the smallest library has no archives')
    def test_stopped_is_not_slow(self):
        x = Site(kiwix=self.url)
        try:
            self.assertIn('data-from', x.get('/search?q=burn')[2])
            self.k.shutdown()
            self.k.server_close()
            for u in ('/search?q=burn&part=medical', '/a/mdwiki_en_all_maxi_2025-11/Burn'):
                page = x.get(u)[2]
                self.assertIn('has stopped', page, u)
                self.assertNotIn('slow or busy', page, u)
                self.assertIn('href="/status"', page, u)
        finally:
            x.stop()

    def test_many_languages_do_not_stop_a_group(self):
        """The real archive server answers 400 to every search that includes an archive in many languages."""
        mixed, good = 'solar.lowtechmagazine.com_mul_all_2025-01', 'appropedia_en_all_maxi_2026-02'
        self.FEED = f'<feed><entry><language>eng,fra</language><link href="/content/{mixed}"/></entry><entry><language>eng</language><link href="/content/{good}"/></entry></feed>'.encode()
        self.HITS = self.HITS.replace(b'mdwiki_en_all_maxi_2025-11', good.encode())
        self.refuse = mixed
        x = Site(kiwix=self.url)
        try:
            part = x.get('/search?q=burn&part=practical')[2]
            self.assertIn(f'/a/{good}/Burn', part)
            self.assertIn('Burn &lt;b&gt;', part)
            self.assertNotIn('no answer', part)
            self.assertFalse([a for a in self.asked if a.startswith('/search') and mixed in a])
            self.assertIn(f'/a/{mixed}/Burn', x.get(f'/archives?q=burn&book={mixed}')[2])
            self.FEED = self.FEED.replace(b'eng,fra', b'eng')              # the list does not say it: the refusal must be enough
            y = Site(kiwix=self.url)
            try:
                part = y.get('/search?q=burn&part=practical')[2]
                self.assertIn('/Burn"', part)
                self.assertTrue([a for a in self.asked if a.startswith('/suggest') and mixed in a])
                self.assertNotIn('no answer', part)
            finally:
                y.stop()
        finally:
            x.stop()

    def test_what_works_really_searches(self):
        lib = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, lib)
        for d in ('1-emergency', '3-knowledge/medical', '.index'):
            (lib / d).mkdir(parents=True)
        (lib / '1-emergency/burns.md').write_text('# Burns\n')
        (lib / '3-knowledge/medical/mdwiki_en_all_maxi_2025-11.zim').write_text('x')
        x = Site(kiwix=self.url, library=lib)
        try:
            self.assertRegex(x.get('/status')[2], r'Works</p><div><h2>Archives</h2><p>[^<]*A test search just worked')
            self.assertTrue([a for a in self.asked if a.startswith('/search?')])
        finally:
            x.stop()
        self.broken = True
        x = Site(kiwix=self.url, library=lib)
        try:
            page = x.get('/status')[2]
            self.assertRegex(page, r'Works in part</p><div><h2>Archives</h2><p>[^<]*the search does not work in: Medical')
            self.assertNotIn('Everything in this copy works', page)
        finally:
            x.stop()

    def test_reader(self):
        x = Site(kiwix=self.url)
        b = '/a/mdwiki_en_all_maxi_2025-11/'
        try:
            code, head, page = x.get(b + 'Burn')
            self.assertEqual(code, 200)
            art = page.split('<article')[1].split('</article>')[0]
            for bad in ('evil', 'javascript:', 'onclick', 'onerror', 'style', '<script', '<svg', 'iframe', '<form', '<input', 'data:', 'example.org', 'annotation'):
                self.assertNotIn(bad, art)
            self.assertIn('<h1>Burn &amp; scald</h1>', page)
            for good in (f'href="{b}Skin%3Fx=1#z-Top"', 'href="#z-Later"', 'id="z-Later"', f'src="{b}I/a%20b.png"', '&lt;script&gt;alert(1)', '<math><mi>x</mi></math>', 'Quick facts', '<td>a</td><td>b</td>'):
                self.assertIn(good, art)
            self.assertNotIn('<td>one', art)
            self.assertIn('Burn', x.get(b + 'Old')[2])
            self.assertIn('plus', x.get(b + 'a%2Bb')[2])
            self.assertIn('end', x.get(b + 'deep')[2])
            self.assertEqual(x.get(b + 'empty')[0], 200)
            self.assertEqual(x.get('/a/mdwiki_en_all_maxi/Burn')[0], 200)
            for u in (b + 'No', b + 'Away', '/a/nope/Burn', b + '../../catalog', b + '%2e%2e/x', b + 'I%00', '/a/', '/a//Burn', '/a/..%2fcatalog/x'):
                self.assertEqual(x.get(u)[0], 404, u)
            self.assertEqual(x.get(b + 'jumpout')[0], 200)
        finally:
            x.stop()

    def test_repair_steps(self):
        sys.path.insert(0, str(HERE.parent))
        import reader
        g = reader.Page('''<body><h1>Fix</h1><ol id="steps-container"><section><li class="step js-step" id="s1"><h2 class="step-title">Step 1</h2><img class="stepImage" src="a.standard"><img class="stepImage" src="a.standard">
<ul class="step-lines"><li><div class="bullet bullet_red"></div><p>Red screw</p></li><li class="level-0 bullet-line-icon-caution"><div class="bullet bulletIcon bullet-line-icon-caution"></div><p>Hot</p></li></ul></li></section></ol>''', 'b', 'Guide/x').body
        self.assertEqual(g.count('<img'), 1)
        for good in ('<ol class="steps">', '<h3>Step 1</h3>', '>red</b>', 'Caution:</b>', 'Red screw', 'src="/a/b/Guide/a.standard"'):
            self.assertIn(good, g)

    def test_files_from_archives(self):
        x = Site(kiwix=self.url)
        b = '/a/mdwiki_en_all_maxi_2025-11/'
        try:
            low = lambda h: {k.lower(): v for k, v in dict(h).items()}
            h = low(x.get(b + 'p.svg')[1])
            self.assertIn('sandbox', h['content-security-policy'])
            h = low(x.get(b + 'x.js')[1])
            self.assertEqual(h['content-type'], 'application/octet-stream')
            self.assertIn('attachment', h['content-disposition'])
            self.assertEqual(low(x.get(b + 'p.png')[1])['content-type'], 'image/png')
        finally:
            x.stop()

    def test_search_one_archive(self):
        x = Site(kiwix=self.url)
        try:
            page = x.get('/archives?q=burn&book=mdwiki_en_all_maxi')[2]
            self.assertIn('class="titles"', page)
            self.assertIn('name="book"', page)
            self.assertEqual(x.get('/archives?q=burn&book=nope')[0], 404)
        finally:
            x.stop()

    def test_links_use_the_visitors_name(self):
        x = Site('--host', '0.0.0.0', '--allow-host', 'library.test', kiwix=self.url)
        try:
            page = x.get('/a/mdwiki_en_all_maxi_2025-11/Burn', host='library.test:8092')[2]
            self.assertIn('href="http://library.test:8090/content/mdwiki_en_all_maxi_2025-11/Burn"', page)
            self.assertNotIn(self.url, page)
        finally:
            x.stop()
        x = Site('--host', '0.0.0.0', '--allow-host', 'library.test', '--kiwix-link', 'http://wiki.test:1234', kiwix=self.url)
        try:
            self.assertIn('href="http://wiki.test:1234/content/', x.get('/a/mdwiki_en_all_maxi_2025-11/Burn', host='library.test')[2])
        finally:
            x.stop()

    def test_hanging_archive_server(self):
        self.slow = 30
        x = Site(kiwix=self.url)
        try:
            for u in ('/archives', '/archives?q=burn', '/', '/emergency/burns'):
                t = time.monotonic()
                self.assertEqual(x.get(u)[0], 200)
                self.assertLess(time.monotonic() - t, 2.5, u)
        finally:
            x.stop()


class Icons(unittest.TestCase):
    """The small pictures of the archives, from a pretend archive server."""
    PNG = b'\x89PNG\r\n\x1a\n' + b'x' * 50

    def setUp(self):
        test, self.asked = self, []
        entry = '<entry><link href="/catalog/v2/illustration/{}/?size=48"/><link type="text/html" href="/content/{}"/></entry>'
        feed = '<feed>' + entry.format('aa-1', 'good_en_2025-01') + entry.format('bb-2', 'bad_en_2025-01') + '<entry><link href="/content/none_en_2025-01"/></entry></feed>'

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                test.asked.append(self.path)
                data = feed.encode() if 'entries' in self.path else test.PNG if 'aa-1' in self.path else b'<svg onload="evil()"/>'
                self.send_response(200)
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass
        self.k = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
        threading.Thread(target=self.k.serve_forever, daemon=True).start()
        self.x = Site(kiwix=f'http://127.0.0.1:{self.k.server_port}')

    def tearDown(self):
        self.x.stop()
        self.k.shutdown()
        self.k.server_close()

    def test_icons(self):
        self.x.get('/archives')
        for _ in range(2):
            code, h, data = self.x.get('/icon/good_en_2025-01', raw=True)
            self.assertEqual((code, h['Content-Type'], data), (200, 'image/png', self.PNG))
        self.assertEqual(sum('aa-1' in p for p in self.asked), 1)                 # kept in memory
        for bad in ('bad_en_2025-01', 'none_en_2025-01', 'nothing', '', '../../x', 'good_en_2025-01/..'):
            self.assertEqual(self.x.get('/icon/' + bad)[0], 404, bad)

    def test_menu(self):
        for u in ('/', '/archives', '/help'):
            page = self.x.get(u)[2]
            panel = re.search(r'<details><summary>.*?Menu</summary>(.*?)</details>', page, re.S)[1]
            for t in ('/search', '/print', '/status', '/help'):
                self.assertIn(f'href="{t}"', panel)
            self.assertNotIn('href="#menu"', page)
            rail = re.search(r'<div class="rail"><nav aria-label="Main">(.*?)</nav>', page, re.S)[1]        # the same menu at the side of wide screens
            self.assertEqual(re.findall('href="([^"]+)"', rail), re.findall('href="([^"]+)"', panel))
            bar = re.sub('<details>.*?</details>', '', page.split('<header')[1].split('</header>')[0], flags=re.S)
            self.assertIn('<a href="/"', bar)                                      # emergencies are one tap away, without opening the menu

    def test_danger_to_life_comes_first(self):
        page = self.x.get('/')[2]
        self.assertLess(page.index('Life in danger now'), page.index('Start here'))


class AskAI(unittest.TestCase):
    """A pretend KoboldCpp. The real AI is never asked."""
    DOC = '2-survival/water/treatment/epa-emergency-disinfection-of-drinking-water-2017.pdf'
    ANSWER = '## Steps\n1. **Boil** it [1].\n2. Wait <script>evil()</script> [x](javascript:evil()) [9]\n   - at least "nine thousand purple monkeys" 9973 minutes\n\nDone [1, 2]'

    def setUp(self):
        if not (LIB / '5-software/ai/tools/ask.py').is_file() or not (LIB / self.DOC).is_file():
            self.skipTest('no AI tools in this library')
        test = self
        test.seen, test.aborted, test.slow, test.broken, test.plans, test.answers, test.embedded, test.speed = [], [], 0, False, [], [], [], 500

        class H(http.server.BaseHTTPRequestHandler):
            def out(self, data):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                self.out(json.dumps({'last_process_speed': test.speed, 'last_process_time': 1000 / test.speed}).encode() if self.path.endswith('/perf') else b'{"result":"KoboldCpp","version":"1"}')

            def do_POST(self):
                b = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                if self.path.endswith('/abort'):
                    test.aborted.append(b)
                    return self.out(b'{}')
                if self.path.endswith('/embeddings'):
                    test.embedded.append(b)
                    return self.send_error(404)
                test.seen.append(b)
                if test.broken:
                    return self.send_error(500)
                if 'response_format' in b:
                    plan = test.plans.pop(0) if test.plans else {'need': 'search', 'question': b['messages'][-1]['content'].rsplit('LAST MESSAGE: ')[-1], 'searches': ['disinfect water'], 'topic': 'practical'}
                    return self.out(json.dumps({'choices': [{'message': {'content': json.dumps(plan)}}]}).encode())
                if not b['stream']:
                    call = {'id': 'x', 'type': 'function', 'function': {'name': 'read_document', 'arguments': json.dumps({'path': test.DOC})}}
                    first = not any(m['role'] == 'tool' for m in b['messages'])
                    return self.out(json.dumps({'choices': [{'message': {'content': '', 'tool_calls': [call]} if first else {'content': 'DONE'}}]}).encode())
                self.send_response(200)
                self.end_headers()
                text = test.answers.pop(0) if test.answers else test.ANSWER
                bits = [('reasoning_content', 'secret thoughts')] + [('content', text[i:i + 20]) for i in range(0, len(text), 20)]
                try:
                    for k, v in bits:
                        self.wfile.write(f'data: {json.dumps({"choices": [{"delta": {k: v}}]})}\n\n'.encode())
                        self.wfile.flush()
                        time.sleep(test.slow)
                    self.wfile.write(b'data: {"choices": [{"delta": {}, "finish_reason": "stop"}]}\n\ndata: [DONE]\n\n')
                except OSError:
                    pass

            def log_message(self, *a):
                pass
        self.k = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
        self.k.daemon_threads = True
        threading.Thread(target=self.k.serve_forever, daemon=True).start()
        self.start_site()
        self.token = re.search(r'name="token" value="([^"]+)"', self.x.get('/ai')[2])[1]

    def start_site(self):
        self.x = Site('--ai-url', f'http://127.0.0.1:{self.k.server_port}')

    def tearDown(self):
        self.x.stop()
        self.k.shutdown()
        self.k.server_close()

    def ask(self, q='how do I disinfect water', **k):
        code, h, page = self.x.post('/ai', question=q, token=self.token, **k)
        return h['Location'].split('#')[0] if code == 303 else (code, page)

    def wait(self, u, what='', seconds=15):
        """The newest answer, when it shows `what` or, without it, when it is finished."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            page = self.x.get(u + '?part=1')[2]
            if what in page if what else 'id="job"' not in page:
                return page
            time.sleep(.05)
        self.fail(f'no {what}: {page}')

    def test_answer(self):
        u = self.ask(level='xhigh', style='strict')
        part = self.wait(u)
        for good in ('<h3>Steps</h3>', '<ol><li><strong>Boil</strong> it [<a href="/', '&lt;script&gt;', 'Sources (2)', '<b>[1]</b> <a href="/emergency/no-clean-water', 'Quote not found', '9973 minutes', 'do not exist', self.DOC):
            self.assertIn(good, part)
        for bad in ('<script', 'href="javascript', 'secret thoughts'):
            self.assertNotIn(bad, part)
        self.assertEqual(self.seen[-1]['reasoning_effort'], 'xhigh')
        self.assertIn('Use only the numbered SOURCES', self.seen[-1]['messages'][0]['content'])
        self.assertEqual(len({b['genkey'] for b in self.seen}), 1)
        link = html_unescape(re.search(r'<b>\[1\]</b> <a href="([^"#]+)', part)[1])
        self.assertEqual(self.x.get(link)[0], 200)
        page = self.x.get(u)[2]
        parse(page)                                                                  # no double ids
        self.assertIn('Next question', page)
        self.assertIn('The AI can be confidently wrong', page)
        self.assertIn('Open the source before you use a dose', page)
        self.assertRegex(page, 'value="xhigh" selected')                             # the last choice, on every device
        self.assertRegex(page, 'value="strict" selected')
        self.assertRegex(self.x.get('/ai')[2], 'value="helper" selected')            # a new chat starts with the helper
        self.assertNotIn('disinfect water', ''.join(self.x.log))

    def test_a_slow_ai_gets_less_to_read(self):
        """On a processor, choosing pages and reading long ones took more than 7 minutes. Such an AI only plans and answers."""
        self.speed = 40
        part = self.wait(self.ask(level='low'))
        self.assertIn('Sources (', part)
        self.assertEqual([('response_format' in b, b['stream'] if 'stream' in b else False) for b in self.seen], [(True, False), (False, True)])
        self.assertLess(len(json.dumps(self.seen[-1]['messages'])), 25000)
        self.assertEqual(self.seen[-1]['reasoning_effort'], 'off')
        self.speed = 500
        n = len(self.seen)
        self.wait(self.ask())
        self.assertGreater(len(self.seen), n + 2)                                    # a fast one looks for the pages itself

    def test_chat_goes_on(self):
        self.plans = [{'need': 'search', 'question': 'how do I disinfect water', 'searches': ['disinfect water'], 'topic': 'practical'},
                      {'need': 'search', 'question': 'How do I disinfect water for a child?', 'searches': ['water child'], 'topic': 'medical'}, {'need': 'talk', 'question': 'thanks', 'searches': ['thanks'], 'topic': 'medical'}]
        u = self.ask()
        self.wait(u)
        self.assertEqual(self.ask('and for a child?', chat=u.split('/')[3]), u)
        self.wait(u)
        last = self.seen[-1]['messages']
        self.assertEqual([m['role'] for m in last], ['system', 'user', 'assistant', 'user'])
        self.assertEqual(last[1]['content'], 'how do I disinfect water')
        self.assertIn('for a child?\n(In full: How do I disinfect water for a child?)', last[-1]['content'])
        n = len(self.seen)
        self.ask('thanks', chat=u.split('/')[3])
        self.assertNotIn('Sources (', self.wait(u))
        self.assertEqual(len(self.seen), n + 2)                                      # plan and answer, nothing was looked up
        self.assertEqual(self.x.get(u)[2].count('class="you"'), 3)

    def test_invented_dose(self):
        self.answers = ['Drink 77 drops of bleach.', 'The pages give no amount [1].']
        part = self.wait(self.ask())
        self.assertNotIn('77 drops', part)
        self.assertIn('77 drops', self.seen[-1]['messages'][-1]['content'])
        self.assertNotIn('class="caution', part)
        for style in ('helper', 'strict'):
            self.answers = ['Drink 77 drops of bleach.'] * 2
            part = self.wait(self.ask(style=style))
            self.assertIn('caution red', part)
            self.assertIn('Do not use these amounts', part)

    def test_plain_ai(self):
        self.answers = ['Take 77 drops of bleach. Why did the chicken...']
        u = self.ask('tell me a joke', plain='1', style='strict')
        part = self.wait(u)
        self.assertIn('77 drops', part)
        self.assertNotIn('caution', part)
        self.assertNotIn('Sources (', part)
        self.assertEqual([b['messages'] for b in self.seen], [[{'role': 'user', 'content': 'tell me a joke'}]])        # nothing of ours, and only one call
        page = self.x.get(u)[2]
        self.assertRegex(page, 'name="plain" value="1" checked')
        self.assertIn('nothing was checked', page)
        self.assertNotRegex(self.x.get('/ai')[2], 'name="plain" value="1" checked')                                     # a new chat starts with the library
        self.wait(self.ask('another', chat=u.split('/')[3], plain='1'))
        self.assertEqual([m['role'] for m in self.seen[-1]['messages']], ['user', 'assistant', 'user'])
        self.answers = ['Take 77 drops of bleach.'] * 2                                                                 # what the plain AI said is not a source
        self.assertIn('Do not use these amounts', self.wait(self.ask('how do I disinfect water', chat=u.split('/')[3])))

    def test_temporary_chat(self):
        view = lambda u: re.search('data-view="([^"]+)"', self.x.get(u)[2])[1]
        u, v = self.ask('my secret question', temp='1'), None
        self.assertIn('class="answer', self.wait(u))
        for p in ('/ai', '/ai/chats'):
            self.assertNotIn(u, self.x.get(p)[2])
        code, h, page = self.x.get(u)
        self.assertEqual(h['Cache-Control'], 'no-store')
        self.assertNotIn('my secret', page.split('<main')[0])                        # not in the title, which browsers remember
        self.assertNotIn(b'secret', (Path(self.state()) / 'chats.db').read_bytes())
        a = view(u)
        self.assertEqual(self.ask('and more', chat=u.split('/')[3], temp='1'), u)    # the next question: the new page opens, then the old one closes
        b = view(u)
        self.assertEqual(self.x.post(u + '/leave', token=self.token, view=a)[0], 204)
        self.x.post(u + '/leave', token='wrong', view=b)
        self.x.post(u + '/leave', token=self.token, view='x')
        self.wait(u)
        time.sleep(server.chats.LEFT + 2)
        self.assertEqual(self.x.get(u, method='HEAD')[0], 200)
        views = [b, *[re.search('data-view="([^"]+)"', page)[1]]]
        self.slow = .5
        self.ask('long one', chat=u.split('/')[3], temp='1')
        for x in views:
            self.x.post(u + '/leave', token=self.token, view=x)
        self.assertEqual(json.loads(self.x.get('/ai/busy')[2]), {'busy': 1})
        time.sleep(server.chats.LEFT + 3)
        code, _, page = self.x.get(u)
        self.assertEqual(code, 404)
        self.assertEqual(json.loads(self.x.get('/ai/busy')[2]), {'busy': 0})         # the AI does not go on for nobody
        self.slow = 0
        code, page = self.ask('typed too late', chat=u.split('/')[3], temp='1')
        self.assertIn('was deleted', page)
        self.assertIn('>typed too late</textarea>', page)
        self.assertRegex(page, 'name="temp" value="1" checked')                      # sent again, it is still not saved
        u = self.ask('short', temp='1')
        self.wait(u)
        self.x.post(u + '/delete', token=self.token)
        self.assertEqual(self.x.get(u)[0], 404)

    def test_chats_stay(self):
        u = self.ask('how do I disinfect <b>water</b>')
        self.wait(u)
        page = self.x.get('/ai')[2]
        self.assertIn(f'<a href="{u}">how do I disinfect &lt;b&gt;water', page)
        self.assertIn(u, self.x.get('/ai/chats')[2])
        self.x.post(u + '/rename', token='wrong', title='Nonsense')
        self.x.post(u + '/rename', token=self.token, title=' Clean "water"\n<i>')
        page = self.x.get(u)[2]
        self.assertIn('Clean &quot;water&quot; &lt;i&gt;', page)
        self.assertNotIn('Nonsense', page)
        self.again()
        self.assertIn('class="answer', self.x.get(u)[2])
        self.assertIn('Clean &quot;water', self.x.get('/ai')[2])
        self.x.post(u + '/delete', token='wrong')
        self.assertEqual(self.x.get(u)[0], 200)
        db = Path(self.state()) / 'chats.db'
        self.assertIn(b'purple monkeys', db.read_bytes())
        self.assertEqual(db.stat().st_mode & 0o77, 0)
        self.assertEqual(self.x.post(u + '/delete', token=self.token)[1]['Location'], '/ai')
        self.assertEqual(self.x.get(u)[0], 404)
        self.assertNotIn(b'purple monkeys', db.read_bytes())                         # overwritten, not only forgotten
        self.assertIn('was deleted', self.ask(chat=u.split('/')[3])[1])

    def state(self):
        return self.x.state

    def again(self):
        """The website restarts, with the same folder."""
        d = self.x.state
        self.x.stop()
        self.x = Site('--ai-url', f'http://127.0.0.1:{self.k.server_port}', '--state', d)
        self.x.state = d

    def test_restart_in_the_middle(self):
        self.slow = 1
        u = self.ask()
        self.wait(u, '<strong>Boil')
        time.sleep(3.5)                                                              # half answers are saved every 3 seconds
        self.again()
        self.slow = 0
        page = self.x.get(u)[2]
        self.assertIn('restarted before this answer was finished', page)
        self.assertIn('<strong>Boil', page)
        n = re.search(r'name="again" value="(\d+)"', page)[1]
        self.assertEqual(self.x.post('/ai', chat=u.split('/')[3], again=n, token=self.token)[0], 303)      # the old page still works
        part = self.wait(u)
        self.assertIn('Done', part)
        self.assertEqual(self.x.get(u)[2].count('class="you"'), 1)

    def test_only_our_own_form(self):
        self.assertEqual(self.x.post('/ai', question='x')[0], 403)
        self.assertEqual(self.x.post('/ai', question='x', token='wrong')[0], 403)
        self.assertEqual(self.x.post('/ai', headers={'Host': 'evil.example'}, question='x', token=self.token)[0], 421)
        self.assertEqual(self.x.post('/ai', headers={'Content-Type': 'text/plain'}, question='x', token=self.token)[0], 400)
        self.assertEqual(self.x.post('/ai', question='x' * 30000, token=self.token)[0], 400)
        self.assertEqual(self.x.post('/search', question='x', token=self.token)[0], 501)
        self.assertEqual(self.x.post('/ai/chat/' + 'a' * 12 + '/rename', title='x', token=self.token)[0], 303)
        self.assertEqual(self.ask('  ')[0], 400)
        self.assertEqual(self.ask(chat="' or 1=1 --")[0], 429)
        page = self.x.get('/ai?q=water+%3C%2Ftextarea%3E')[2]                      # from the search box: filled in, not asked
        self.assertIn('>water &lt;/textarea&gt;</textarea>', page)
        self.assertIn('formaction="/ai"', self.x.get('/search?q=water')[2])
        self.assertRegex(self.x.get('/status')[2], r'Works</p><div><h2>AI')
        self.assertEqual(self.x.get('/ai/chat/' + 'a' * 12)[0], 404)
        self.assertEqual(self.x.get('/ai/chat/' + 'a' * 22)[0], 404)
        self.assertIn('There are no saved chats', self.x.get('/ai/chats')[2])
        self.assertEqual(self.seen, [])

    def test_stop_and_one_at_a_time(self):
        self.slow = .4
        u = self.ask()
        self.assertEqual(json.loads(self.x.get('/ai/busy')[2]), {'busy': 1})
        self.wait(u, 'Writing')
        self.assertEqual(self.ask()[0], 429)
        self.assertEqual(self.ask(chat=u.split('/')[3])[0], 429)
        self.x.post(u + '/stop', token='wrong')
        self.assertIn('id="job"', self.x.get(u + '?part=1')[2])
        self.x.post(u + '/stop', token=self.token)
        self.assertIn('Stopped', self.wait(u, seconds=4))
        self.assertEqual(self.aborted[0]['genkey'], self.seen[0]['genkey'])
        self.x.post(self.ask() + '/delete', token=self.token)                        # deleted while the AI works on it
        self.slow = 0
        end = time.monotonic() + 8
        while json.loads(self.x.get('/ai/busy')[2])['busy'] and time.monotonic() < end:
            time.sleep(.1)
        self.assertIn('class="answer', self.wait(self.ask()))

    def test_ai_goes_away(self):
        self.broken = True
        u = self.ask()
        self.assertIn('stopped answering', self.wait(u))
        self.assertIn('Ask again', self.x.get(u)[2])
        self.broken = False
        self.assertIn('class="answer', self.wait(self.ask()))


class Lending(AskAI):
    """The same questions, but the AI is on "another computer": the real lend.py, connected with a code."""
    def start_site(self):
        self.dirs = [tempfile.mkdtemp(), tempfile.mkdtemp()]
        for d in self.dirs:
            self.addCleanup(shutil.rmtree, d, True)
        self.port, self.helper = free_port(), None
        self.open_site()
        self.url = f'http://127.0.0.1:{self.port}'
        self.token = self.read_token()
        self.assertIn('Connect an AI computer', self.x.get('/ai')[2])
        self.assertEqual(self.lend('connect', '--url', self.url, '--code', self.code()).returncode, 0)
        self.serve()

    def open_site(self):
        self.x = Site('--host', '0.0.0.0', '--allow-host', '127.0.0.1', '--state', self.dirs[0], port=self.port)

    def state(self):
        return self.dirs[0]

    def again(self):
        self.x.stop()
        self.open_site()
        self.until('The AI is on', 20)

    def read_token(self):
        return re.search(r'name="token" value="([^"]+)"', self.x.get('/ai')[2])[1]

    def env(self):
        return {**os.environ, 'LIBRARY_STATE': self.dirs[1]}

    def lend(self, *a):
        return subprocess.run([sys.executable, str(SERVER.parent / 'lend.py'), *a], env=self.env(), capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)

    def serve(self):
        self.helper = subprocess.Popen([sys.executable, str(SERVER.parent / 'lend.py'), 'serve', '--ai', f'http://127.0.0.1:{self.k.server_port}'], env=self.env(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.until('The AI is on')

    def until(self, what, seconds=12):
        end = time.monotonic() + seconds
        while what not in (page := self.x.get('/ai')[2]):
            self.assertLess(time.monotonic(), end, f'no "{what}"')
            time.sleep(.2)
        return page

    def code(self):
        _, h, _ = self.x.post('/ai/connect', token=self.token)
        self.view = h['Location']
        return re.search(r'<p class="code"[^>]*>([\d ]+)</p>', self.x.get(self.view)[2])[1]

    def quit(self):
        if self.helper and self.helper.poll() is None:
            self.helper.terminate()
        if self.helper:
            out = self.helper.communicate(timeout=10)[0]
            self.helper = None
            return out
        return ''

    def tearDown(self):
        try:
            self.quit()
        finally:
            super().tearDown()

    def call(self, path, body=b'{}', key='', kind='application/json', method='POST', **k):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=30)
        try:
            c.request(method, path, body, {'Content-Type': kind, **({'Authorization': 'Bearer ' + key} if key else {}), **k})
            r = c.getresponse()
            return r.status, r.read().decode()
        finally:
            c.close()

    def key(self):
        return json.loads((Path(self.dirs[1]) / 'lend.json').read_text())['key']

    # ---- only what is new here
    def test_name_and_no_secrets(self):
        page = self.until('is connected since')
        self.assertIn('on the computer ' + link.clean(socket.gethostname()), page)
        saved = Path(self.dirs[0]) / link.FILE
        self.assertNotIn(self.key(), saved.read_text() + page + self.x.get('/help')[2] + ''.join(self.x.log))
        for f in (saved, Path(self.dirs[1]) / 'lend.json'):
            self.assertEqual(f.stat().st_mode & 0o77, 0, f)
        self.wait(self.ask())
        self.assertNotIn('disinfect', self.quit())                            # questions are not written down there either

    def test_strangers_stay_out(self):
        self.assertEqual(self.x.post('/ai/connect', token=self.token)[1]['Location'], '/ai')      # somebody is connected: no new code
        self.assertEqual(json.loads(self.call('/link/pair', b'{"code": "000000"}')[1]), {'error': 'taken'})
        for do in ('next', 'check', 'bye', 'forget'):
            for key in ('', 'x' * 43, link.finger(self.key())):
                self.assertEqual(self.call('/link/' + do, key=key)[0], 401, do)
        self.assertEqual(self.call('/link/part/abcdefgh?status=200&done=1', b'evil', kind='application/octet-stream')[0], 401)
        self.assertEqual(self.x.post('/ai/disconnect', token='wrong')[0], 303)
        key = self.key()
        for path, body, kind in (('/link/next', b'{}', 'text/plain'), ('/link/next', b'[1]', 'application/json'), ('/link/next', b'{', 'application/json'), ('/link/next', b'x' * 5000, 'application/json'), ('/link/evil', b'{}', 'application/json')):
            self.assertEqual(self.call(path, body, key, kind)[0], 400, path)
        self.assertEqual(self.call('/link/check', key=key, Host='evil.example')[0], 421)
        self.assertEqual(json.loads(self.call('/link/part/unknown_number?status=200', b'x', key, 'application/octet-stream')[1]), {'go': False})
        self.assertIn('The AI is on', self.x.get('/ai')[2])

    def test_only_questions_reach_the_ai_computer(self):
        got = []
        me = lend.Lender('http://127.0.0.1:9', 'k', f'http://127.0.0.1:{self.k.server_port}')
        me.part = lambda number, data, status=200, done=False: got.append(status) or True
        for path in ('/api/admin/reload_config', '/api/v1/generate', 'http://evil.example/', '/v1/chat/completions/../../x', None, ['x']):
            me.jobs.acquire()
            me.work({'id': 'abcdefgh', 'path': path, 'body': {}})
        self.assertEqual(got, [403] * 6)
        self.assertEqual(lend.ALLOWED, ('/v1/chat/completions', '/api/extra/abort', '/v1/embeddings'))
        self.assertEqual(self.seen, [])

    def test_website_restarts(self):
        self.x.stop()
        self.open_site()
        self.token = self.read_token()
        self.until('The AI is on', 20)                                       # no new code
        self.assertIn('class="answer', self.wait(self.ask()))

    def test_ai_computer_goes_and_comes_back(self):
        self.slow = .4
        u = self.ask()
        self.wait(u, 'Writing')
        self.quit()
        self.assertIn('The AI is off', self.until('is not connected now'))
        self.assertIn('stopped answering', self.wait(u, 'stopped answering', seconds=6))
        self.slow = 0
        self.assertEqual(self.lend('connect').returncode, 0)                  # knows the way, asks nothing
        self.serve()
        self.assertIn('class="answer', self.wait(self.ask()))

    def crash(self):
        self.helper.kill()                                                    # no goodbye: its last call still waits at the website
        self.helper.communicate(timeout=10)
        self.serve()

    def test_crash_while_idle(self):
        self.crash()
        time.sleep(1)
        self.assertIn('class="answer', self.wait(self.ask()))

    def test_crash_in_the_middle(self):
        self.slow = .5
        u = self.ask()
        self.wait(u, 'Writing')
        self.crash()
        self.assertIn('stopped answering', self.wait(u, 'stopped answering', seconds=6))           # soon, not after 15 minutes
        self.slow = 0
        self.assertIn('class="answer', self.wait(self.ask()))

    def test_typing_the_address(self):
        """Without searching the real network."""
        asked, said = iter(['9', 'evil.invalid', f'http://127.0.0.1:{self.port}/ai']), []
        old = lend.search, lend.say
        lend.search, lend.say, lend.input = lambda: [], said.append, lambda _: next(asked)
        try:
            self.assertEqual(lend.choose(), self.url)
            self.assertEqual(sum('No library website answers' in s for s in said), 2)
            lend.search = lambda: [('http://192.0.2.1:8092', {'library': 'x', 'country': 'Germany'})]
            lend.input = lambda _: ''
            self.assertEqual(lend.choose(), 'http://192.0.2.1:8092')
        finally:
            lend.search, lend.say = old
            del lend.input
        for a, b in (('192.168.1.10', 'http://192.168.1.10:8092'), (' "http://box:99/ai?x" ', 'http://box:99'), ('[fe80::1]', 'http://[fe80::1]:8092'), ('file:///etc', ''), ('a b', '')):
            self.assertEqual(lend.tidy(a), b, a)

    def test_lost_on_the_way(self):
        w = link.Link(self.dirs[1] + '/x')
        w.key = 'x'
        w.next_ = lambda *a: threading.Thread(target=lambda: got.append(w.next(True, *a)), daemon=True).start()
        got, back = [], []
        w.next_()
        time.sleep(.2)
        threading.Thread(target=lambda: back.append(w.open('/p', {}, 9).read()), daemon=True).start()
        time.sleep(.3)
        w.next_()                                                             # it asks again and does not know the first one
        time.sleep(.3)
        self.assertEqual([g['path'] for g in got], ['/p', '/p'])
        self.assertEqual(got[0]['id'], got[1]['id'])
        w.next_([got[0]['id']])                                               # now it works on it: not a third time
        time.sleep(.3)
        self.assertEqual(len(got), 2)
        self.assertTrue(w.part(got[0]['id'], 200, b'ok', True))
        time.sleep(.3)
        self.assertEqual(back, [b'ok'])

    def test_forget_and_connect_again(self):
        old = self.key()
        self.assertEqual(self.lend('forget').returncode, 0)
        self.assertIn('does not know this computer', self.helper.communicate(timeout=30)[0])
        self.helper = None
        self.assertFalse((Path(self.dirs[0]) / link.FILE).exists() or (Path(self.dirs[1]) / 'lend.json').exists())
        self.assertEqual(self.call('/link/check', key=old)[0], 401)
        code = self.code()
        self.assertNotIn(code, self.x.get('/ai/connect')[2])                  # only for the one who asked for it
        for a in server.home.home_addresses()[:1]:
            self.assertIn(f'http://{a}:{self.port}<', self.x.get(self.view)[2])  # not 127.0.0.1
        self.assertNotIn(code, self.x.get('/ai/connect?view=x')[2])
        bad = '000000' if not code.startswith('000') else '111111'
        for _ in range(link.TRIES):
            self.assertEqual(json.loads(self.call('/link/pair', json.dumps({'code': bad}).encode())[1]), {'error': 'wrong'})
        self.assertEqual(json.loads(self.call('/link/pair', json.dumps({'code': code}).encode())[1]), {'error': 'no-code'})      # too many tries
        self.assertEqual(self.lend('connect', '--url', self.url, '--code', self.code()).returncode, 0)
        self.assertNotEqual(self.key(), old)

    def test_a_website_that_cannot_write(self):
        x = Site('--host', '0.0.0.0', '--allow-host', '127.0.0.1', '--state', '/proc/nowhere')
        try:
            token = re.search(r'name="token" value="([^"]+)"', x.get('/ai')[2])[1]
            page = x.get(x.post('/ai/connect', token=token)[1]['Location'])[2]
            code = re.search(r'<p class="code"[^>]*>([\d ]+)</p>', page)[1]
            with tempfile.TemporaryDirectory() as d:
                r = subprocess.run([sys.executable, str(SERVER.parent / 'lend.py'), 'connect', '--url', f'127.0.0.1:{x.port}', '--code', code], env={**os.environ, 'LIBRARY_STATE': d}, capture_output=True, text=True, timeout=30)
            self.assertEqual(r.returncode, 0, r.stdout)
            self.assertIn('cannot save the connection', x.get('/ai')[2])
        finally:
            x.stop()

    def test_not_from_a_private_website(self):
        x = Site()
        try:
            page = x.get('/ai')[2]
            self.assertNotIn('Connect an AI computer', page)
            self.assertIn('choose 2', page)
        finally:
            x.stop()


class NoChats(unittest.TestCase):
    def test_off_and_no_folder(self):
        with tempfile.TemporaryDirectory() as d:
            lib = Path(d) / 'lib'
            (lib / '1-emergency').mkdir(parents=True)
            (lib / 'INDEX.md').write_text('x')
            (lib / 'settings.json').write_text('{"chats": "off"}')
            (lib / '5-software/ai/tools').mkdir(parents=True)
            (lib / '5-software/ai/tools/ask.py').write_text('')
            x = Site(library=lib)
            try:
                self.assertFalse((Path(x.state) / 'chats.db').exists())
                self.assertEqual(x.get('/ai/chats')[2].count('not saved here'), 1)
            finally:
                x.stop()

    def test_memory(self):
        c = server.chats.Chats(on=False)
        i = c.new('secret', 'helper')
        c.add(i, 'you', text='secret')
        self.assertEqual((c.list(), len(c.messages(i))), ([], 1))
        c.do('update chats set changed=0')
        c.new('other', 'helper')
        self.assertIsNone(c.chat(i))
        self.assertEqual(c.messages(i), [])


class Owner(unittest.TestCase):
    """Settings, what is missing, and sharing: a small library made by hand, as the builder would write it."""
    NUMS = '{"code": "XX", "name": "Testland", "numbers": [["111", "Ambulance"], ["222", "Fire"]]}'

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lib = Path(self.tmp.name) / 'lib'
        for d in ('1-emergency', '.index', '2-survival', '4-global', '5-software/ai/tools'):
            (self.lib / d).mkdir(parents=True)
        (self.lib / '1-emergency/burns.md').write_text('# Burns\n\n## Do this first\n\n1. Cool the burn.\n')
        (self.lib / 'START-HERE.md').write_text('# START HERE\n\nEmergency numbers in Testland: **111** (ambulance), **222** (fire).\n')
        (self.lib / 'INDEX.md').write_text('# Index\n')
        (self.lib / '5-software/ai/tools/ask.py').write_text('')
        (self.lib / '.index/country.json').write_text(self.NUMS)

    def tearDown(self):
        self.tmp.cleanup()

    def pages(self, *urls, args=()):
        x = Site(*args, library=self.lib)
        try:
            return [x.get(u)[2] for u in urls], x.first
        finally:
            x.stop()

    def test_numbers_survive_a_broken_file(self):
        for text in (self.NUMS + '\n"ai": ["http://192.168.1.10:5001"]\n', '', '{}', '[]'):
            (self.lib / '.index/country.json').write_text(text)
            (home, helps), _ = self.pages('/', '/help')
            for n in ('111', '222'):
                self.assertIn(f'<b>{n}</b>', home, text)
            self.assertIn('country.json is missing or damaged', helps)
        (self.lib / 'START-HERE.md').unlink()
        (home,), _ = self.pages('/')
        self.assertIn('href="/emergency/numbers-and-sirens"><b>Emergency numbers', home)      # never an empty bar

    def test_settings_mistakes_are_named(self):
        good = 'http://192.168.1.10:5001'
        for text, bad in (('{"ai": ["%s"]}' % good, ''), ('{"ai": "%s/"}' % good, ''), ('"ai": ["%s"]' % good, 'cannot be read'), ('{"ai": ["%s"}' % good, 'cannot be read'),
                          ('[1]', 'cannot be read'), ('{"ai": ["192.168.1.10"]}', 'is not an address'), ('{"ai": 5}', 'is not an address')):
            (self.lib / 'settings.json').write_text(text)
            (home, ai, helps, raw, doc), _ = self.pages('/', '/ai', '/help', '/file/settings.json', '/doc/settings.json')
            self.assertIn('<b>111</b>', home, text)
            for p in (ai, helps):
                self.assertEqual('Needs repair' in p, bool(bad), text)
                self.assertIn(bad, p)
            for p in (raw, doc):
                self.assertNotIn('5001', p)

    def test_says_what_is_missing(self):
        (self.lib / '.index/parts.json').write_text('[{"title": "Emergency pages", "have": true}, {"title": "Repair guides", "have": false}]')
        (ai, maps, find, works), _ = self.pages('/ai', '/browse/4-global', '/search?q=phone+repair', '/status')
        self.assertIn('This copy has no AI', ai)
        self.assertNotIn('start-ai.sh', ai)
        self.assertIn('This copy has no maps', maps)
        self.assertIn('no repair guides', find)
        (self.lib / '3-knowledge/practical').mkdir(parents=True)
        (self.lib / '3-knowledge/practical/appropedia_en_all_maxi_2026-02.zim').write_text('x')
        (self.lib / '.index/parts.json').write_text('[{"title": "Repair guides", "about": "phones, household", "search": true, "have": false}, {"title": "Textbooks", "about": "school", "search": true, "have": false}, {"title": "Map", "have": false}]')
        (home, shelf, broad, helps), _ = self.pages('/', '/archives', '/search?q=broken+phone+screen', '/help')
        self.assertRegex(broad, r'Not in this copy</h2><p>These may fit your words: <b>Repair guides</b> \(phones, household\)\.</p><details>.*Textbooks')
        self.assertNotIn('Map', broad.split('class="lacks"')[1].split('</section>')[0])
        for page in (home, shelf, helps):
            self.assertIn('ow-to and energy guides', page)
            self.assertNotRegex(page.split('<main')[1], r'Wikipedia|medical sites')
        for what in ('Archives', 'AI'):
            self.assertRegex(works, r'Not in this copy</p><div><h2>' + what)
        self.assertNotIn('Ask the AI</button>', find)
        self.assertRegex(works, r'Not in this copy</h3><ul><li>Repair guides</li>')
        for p in (ai, maps, find, works):
            self.assertIn('build.sh', p)

    def test_share(self):
        x = Site('--share', '--open', library=self.lib) if server.home.home_addresses() else self.skipTest('no home network')
        try:
            end = time.monotonic() + 5
            while 'Ctrl+C' not in x.first and time.monotonic() < end:
                x.first += x.p.stdout.readline()
            near = re.findall(r'^ +http://([\d.]+):(\d+)$', x.first, re.M)
            self.assertTrue(near, x.first)
            for a, port in near:
                self.assertEqual(int(port), x.port)
                self.assertEqual(x.get('/', host=f'{a}:{port}')[0], 200)
            self.assertNotIn('0.0.0.0', x.first)
            self.assertEqual(x.get('/', host='evil.example')[0], 421)
        finally:
            x.stop()


class Damage(unittest.TestCase):
    def test_a_partly_damaged_index_is_noticed(self):
        lib = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, lib)
        (lib / '1-emergency').mkdir()
        (lib / '1-emergency/burns.md').write_text('# Burns\n\nCool the burn with water.\n')
        (lib / '.index').mkdir()
        db = lib / '.index/pages.db'
        c = sqlite3.connect(db)
        c.execute("create virtual table pages using fts5(path unindexed, page unindexed, title, body, boost unindexed, tokenize='porter unicode61')")
        c.executemany('insert into pages values(?,?,?,?,?)', [('1-emergency/burns.md', 1, 'Burns', 'Cool the burn with water', 1)] + [(f'2-survival/{i}.txt', 1, f'Book {i}', f'water burn word{i} ' * 60, 1) for i in range(800)])
        c.commit()
        c.close()
        def state():
            x = Site(library=lib)
            try:
                return re.search(r'<p class="state">([^<]*)</p><div><h2>Manuals', x.get('/status')[2])[1]
            finally:
                x.stop()
        self.assertEqual(state(), 'Works')
        data = bytearray(db.read_bytes())
        for at in (len(data) // 3, len(data) // 2):
            data[at:at + 20000] = b'\x5a' * 20000
        db.write_bytes(data)
        self.assertEqual(state(), 'Needs repair')


class Words(unittest.TestCase):
    def test_tables_keep_every_character(self):
        table = ' Age        Weight      100 mg      500 mg\n\n 1 year     10 kg       1 tab       -\n\n 9 years    30 kg       -           1 tab <b>\n'
        text = 'Paracetamol & more\n' + table + '\nDuration\n  As needed'
        got = server.columns(text)
        self.assertEqual(html_unescape(re.sub(r'</?span[^>]*>', '', got)), text)
        self.assertEqual(got.count('class="grid"'), 1)
        self.assertRegex(got, r'(?s)Age.*500 mg.*9 years.*&lt;b&gt;</span>')
        self.assertNotIn('grid', server.columns('One line.\nTwo   words only.\nThree.'))

    def test_tables_in_an_answer(self):
        import askai
        got = askai.show('1. Add this:\n\n| Water | 6% | 5% |\n|---|:-:|---|\n| 1 litre | **2** drops | 3 <b> [1] |\n| 5 litres | 11 drops |\n\n[2]\n2. Wait | stir', ['#a', '#b'])
        rows = [[re.sub('<[^>]+>', '', c) for c in re.findall(r'<t[hd][^>]*>(.*?)</t[hd]>', r)] for r in re.findall('<tr>(.*?)</tr>', got)]
        self.assertEqual(rows, [['Water', '6%', '5%'], ['1 litre', '2 drops', '3 &lt;b&gt; [1]'], ['5 litres', '11 drops', '']])
        self.assertIn('<a href="#a">1</a>', got); self.assertIn('<ol start="2"><li>Wait | stir', got); self.assertNotIn('---', got)
        self.assertNotIn('<table', askai.show('this | that\nand more\n\n- a | b\n- c | d'))

    def test_previews_have_no_table_marks(self):
        got = server.Library.mark('Bleach table\n| Clear water | 6% bleach |\n|---|---|\n| 1 litre | 2 drops |')
        self.assertNotIn('|', got)
        self.assertNotIn('---', got)
        self.assertIn('2 drops', got)


class SmallCopy(unittest.TestCase):
    """A read-only copy with spaces in the path, hostile file content, a link that leads outside, and new pages."""
    def test_read_only_with_spaces(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = Path(tmp) / 'my library ž (copy)'
            shutil.copytree(LIB / '1-emergency', lib / '1-emergency')
            (lib / '2-survival/water').mkdir(parents=True)
            (lib / '.index').mkdir()
            (Path(tmp) / 'secret.txt').write_text('root: secret')
            (lib / '2-survival/water/out.txt').symlink_to(Path(tmp) / 'secret.txt')
            (lib / '2-survival/water/hidden.txt').symlink_to(lib / '.index/warnings.json')
            (lib / '2-survival/water/a b #1 & <i>.txt').write_text('=== page 1 ===\n<script>alert(1)</script> pump\n=== page 7 ===\nseven\n') if os.name != 'nt' else None
            (lib / '2-survival/water/plain file #2.txt').write_text('=== page 1 ===\n<script>alert(1)</script> pump\n=== page 7 ===\nseven\n')
            (lib / '1-emergency/new-topic.md').write_text('# New <b>topic</b>\n\n## Do this first\n\n1. One <img src=x>\n2. Two [x](javascript:alert(1)) [1: p. 7]\n\n```\n**raw** <b>\n```\n\n## Source files\n\n1. `2-survival/water/plain file #2.txt`\n')
            (lib / '2-survival/INDEX.md').write_text('# 2-survival\n\nAbout.\n\n- `2-survival/water`: Water. (1 files)\n')
            (lib / '2-survival/water/INDEX.md').write_text('# x\n\nWater.\n\n- `2-survival/water/plain file #2.txt` (1 KB): Pump <u>book</u> (X, 1999). About.\n- `2-survival/water/gone.pdf` (1 KB): Gone.\n')
            (lib / '.index/warnings.json').write_text('{"2-survival/water/plain file #2.txt": "OUTDATED <x>"}')
            db = sqlite3.connect(lib / '.index/pages.db')
            db.execute("CREATE VIRTUAL TABLE pages using fts5(path unindexed, page unindexed, title, body, boost unindexed, tokenize='porter unicode61')")
            db.execute("insert into pages values('1-emergency/burns.md',1,'Burns','pump burn',1.6)")
            db.execute("insert into pages values('2-survival/water/plain file #2.txt',1,'f','<script>alert(1)</script> pump',1.0)")
            db.commit()
            db.close()
            everything = [lib, *lib.rglob('*')]
            for p in everything:
                if not p.is_symlink():
                    p.chmod(stat.S_IRUSR | (stat.S_IXUSR if p.is_dir() else 0))
            before = {p: p.lstat().st_mtime_ns for p in [lib, *lib.rglob('*')]}
            x = Site(library=lib)
            try:
                code, _, page = x.get('/emergency/new-topic')
                self.assertEqual(code, 200)
                self.assertIn('One &lt;img src=x&gt;', page)
                self.assertNotIn('href="javascript', page)
                self.assertIn('**raw** &lt;b&gt;', page)
                self.assertIn('/read/2-survival/water/plain%20file%20%232.txt?page=7', page)
                self.assertIn('/emergency/new-topic', x.get('/')[2])
                for u in ('/browse/2-survival/water', '/search?q=pump', '/read/2-survival/water/plain%20file%20%232.txt'):
                    code, _, page = x.get(u)
                    self.assertEqual(code, 200, u)
                    self.assertNotRegex(page, '<script>|<u>|<x>')
                self.assertIn('Emergency pages</h2>', x.get('/search?q=pump')[2])
                self.assertIn('Not on this copy', x.get('/browse/2-survival/water')[2])
                self.assertNotIn('out.txt', x.get('/browse/2-survival/water')[2])
                for f in ('out.txt', 'hidden.txt'):
                    for pre in ('/file/', '/read/', '/doc/'):
                        self.assertEqual(x.get(pre + '2-survival/water/' + f)[0], 404)
                self.assertEqual(x.get('/emergency/burns')[0], 200)      # its sources are missing here
                for u in ('/', '/archives', '/browse/2-survival', '/print', '/ai', '/status', '/help'):
                    self.assertEqual(x.get(u)[0], 200, u)
            finally:
                x.stop()
            self.assertEqual({p: p.lstat().st_mtime_ns for p in [lib, *lib.rglob('*')]}, before)
            for p in everything:
                if not p.is_symlink():
                    p.chmod(0o700)
            # broken or missing database: emergency pages are still searched
            (lib / '.index/pages.db').write_bytes(b'broken' * 1000)
            x = Site(library=lib)
            try:
                page = x.get('/search?q=tourniquet')[2]
                self.assertIn('/emergency/severe-bleeding', page)
                self.assertIn('does not work on this copy', page)
                self.assertRegex(x.get('/status')[2], r'Needs repair</p><div><h2>Manuals and their search')
            finally:
                x.stop()

    def test_no_library(self):
        p = subprocess.run([sys.executable, str(SERVER), '--library', '/nowhere'], capture_output=True, text=True, timeout=10)
        self.assertEqual(p.returncode, 2)
        self.assertIn('No library found', p.stderr)


if __name__ == '__main__':
    unittest.main(verbosity=2, warnings='ignore')
