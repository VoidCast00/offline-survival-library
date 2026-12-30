#!/usr/bin/env python3
"""Website for reading the offline library. Python 3.10+, standard library only.

    python3 server.py --library PATH --port 8092 [--open]

It only reads. It never writes to the library. It accepts GET and HEAD, and POST only for the AI.
The chats with the AI, and which computer lends its AI, are kept in a folder of its own (--state).
"""
import argparse
import datetime
import html
import http.server
import json
import os
import re
import secrets
import signal
import socket
import socketserver
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:            # needed by the embeddable Python on Windows
    sys.path.insert(0, str(HERE))
from fieldmd import E, Markdown, split_sections  # noqa: E402
import askai  # noqa: E402
import chats  # noqa: E402
import home  # noqa: E402
import icons  # noqa: E402
import link  # noqa: E402
import reader  # noqa: E402
sys.path.append(str(HERE.parent / 'ai/tools'))
try:
    import urgent  # noqa: E402
except ImportError:                      # somebody took the AI tools away: the search still works, only with less help
    urgent = None

CHUNK = 64 * 1024
MAX_URL = 2000
HEADER_SECONDS = 10          # time to send a complete request
STALL_SECONDS = 120          # a download may pause this long
KIWIX_WAIT = 1.2             # a page waits at most this long to learn if the archive server is up
KIWIX_SEARCH_WAIT = 10.0
BEST = 4                     # pages of each group of archives in the big search
BOOKS = 5                    # manuals shown at once; the others are folded
MAX_ARTICLE = 6_000_000      # bytes of HTML; bigger pages open in the archive server
DB_SECONDS = 10.0

# Emergency pages: groups in order, most life-threatening first. New pages that are not named here
# still appear, in a group of their own. The short hints only help people find the page.
START = [('first-hour', 'Something big happened and you do not know what'),
         ('numbers-and-sirens', 'Who to call, what a siren means')]
GROUPS = [
    ('Life in danger now', 'now', [
        ('unconscious-not-breathing', 'CPR, choking, recovery position'),
        ('severe-bleeding', 'Pressing, tourniquet'),
        ('sudden-illness', 'Chest pain, asthma, low sugar, heatstroke'),
        ('poisoning', 'Swallowed cleaner, medicine, battery'),
        ('carbon-monoxide-and-heating', 'Headache near a heater, or a smell of gas'),
        ('burns', 'Cooling, chemical burns'),
        ('cold-and-hypothermia', 'Freezing, frostbite'),
        ('childbirth', 'Birth, baby not breathing'),
    ]),
    ('Attack or danger outside', 'war', [
        ('air-raid-and-shelling', 'Bombs, phosphorus'),
        ('nuclear-fallout', 'Bright flash, radiation'),
        ('chemical-or-biological', 'Poison gas, germs'),
        ('mines-and-unexploded', 'Strange objects, mined ground'),
        ('danger-from-people', 'Violence, armed people'),
        ('evacuation', 'Stay or go, what to pack'),
    ]),
    ('Illness, injury and fear', 'care', [
        ('wounds-and-infection', 'Cuts, bites, tetanus'),
        ('broken-bones', 'Splint, head injury, back injury'),
        ('dehydration-and-diarrhoea', 'Rehydration drink'),
        ('stress-and-panic', 'Calming yourself or others'),
    ]),
    ('No water, power or toilet', 'home', [
        ('no-clean-water', 'Boiling, bleach table'),
        ('blackout', 'Power cut, generators'),
        ('radio-and-news', 'What is going on when phones are dead'),
        ('charge-laptop-no-power', 'Solar, car, homemade generators'),
        ('own-well', 'Protect it, get water without power'),
        ('food-without-fridge', 'What to keep, what to throw away'),
        ('toilet-and-hygiene', 'Bag toilet, washing hands'),
    ]),
    ('For calm days', 'care', [
        ('prepare-now', 'Supplies, crank radio, solar, tools'),
    ]),
]
SECTIONS = {
    '2-survival': ('Manuals', 'Books and manuals by topic.'),
    '4-global': ('Maps and local advice', 'Official advice for your country, and offline maps if this copy has them.'),
    '5-software': ('Software', 'Programs that install without internet.'),
    '3-knowledge/collections-text': ('Extra collections', 'Text of 154 smaller guides. Quality is mixed. Use the manuals first.'),
}
NAV = [('/', 'Emergencies'), ('/browse/2-survival', 'Manuals'), ('/search', 'Search'), ('/browse/4-global', 'Maps'),
       ('/archives', 'Archives'), ('/browse/5-software', 'Software'), ('/ai', 'Ask the AI'), ('/print', 'Print')]
MORE_PAGES = [('/status', 'What works'), ('/help', 'Help')]
ARCHIVE_TOPICS = [
    ('medical', 'Medical', ['mdwiki_en_all_maxi', 'wikipedia_en_medicine_maxi', 'medlineplus.gov_en_all', 'nhs.uk_en_medicines', 'irp.fas.org_en_military-medicine', 'medicalsciences.stackexchange.com_en_all']),
    ('practical', 'Practical and energy', ['appropedia_en_all_maxi', 'energypedia_en_all_maxi', 'solar.lowtechmagazine.com_mul_all', 'cd3wdproject.org_en_all', 'outdoors.stackexchange.com_en_all', 'sustainability.stackexchange.com_en_all', 'gardening.stackexchange.com_en_all', 'cooking.stackexchange.com_en_all']),
    ('repair', 'Repair', ['ifixit_en_all', 'diy.stackexchange.com_en_all', 'mechanics.stackexchange.com_en_all', 'woodworking.stackexchange.com_en_all', 'ham.stackexchange.com_en_all']),
    ('wikipedia', 'Wikipedia', ['wikipedia_en_all_nopic', 'wikipedia_en_all_mini', 'wikipedia_en_top_maxi', 'wikibooks_en_all_nopic']),
]
NAMES = {'wikipedia_en_all_mini': 'Wikipedia: introductions', 'wikipedia_en_all': 'Wikipedia', 'wikipedia_en_top': 'Wikipedia: most read', 'wikipedia_en_medicine': 'Wikipedia: medicine', 'mdwiki': 'MDWiki', 'medlineplus': 'MedlinePlus',
         'nhs.uk': 'NHS medicines', 'irp.fas.org': 'Military medicine', 'ifixit': 'iFixit', 'energypedia': 'Energypedia', 'appropedia': 'Appropedia', 'cd3wd': 'CD3WD',
         'solar.lowtech': 'Low-tech Magazine', 'wikibooks': 'Wikibooks', 'diy.': 'Q&A: home repair', 'gardening.': 'Q&A: gardening', 'mechanics.': 'Q&A: cars and engines', 'cooking.': 'Q&A: cooking',
         'outdoors.': 'Q&A: outdoors', 'woodworking.': 'Q&A: woodworking', 'ham.': 'Q&A: ham radio', 'medicalsciences.': 'Q&A: medicine', 'sustainability.': 'Q&A: sustainable living'}
SLOW = ('wikipedia_en_all',)       # searching every word takes long: look for titles first
MINI, BEST_OF = 'wikipedia_en_all_mini', 'wikipedia_en_top_maxi'       # every article, but only its introduction; whole articles, but only the most read
MAPS = 'maps_'                     # maps need the archive server's own page
LISTS = ('zimgit-', 'usda-')       # only a list of PDFs made by a script; the texts are in collections-text
LISTING = re.compile(r"^(Highest Voted|Newest|Recently Active|Unanswered) '|^(Category|Portal|Template):|\(disambiguation\)$")      # pages that only list other pages
FOREIGN = re.compile(r'/[a-z]{2,3}(-[a-z]+)?$')            # "Rocket stove/th": the same page in another language
STOP = set('a an and are as at be by can could do does for from has have how i if in into is it its me my of on or our should so some that the their then there they this to use using was we what when where which who why will with would you your get need make much many happens happened someone somebody'.split())
INLINE = {'.pdf': 'application/pdf', '.txt': 'text/plain; charset=utf-8', '.md': 'text/plain; charset=utf-8', '.html': 'text/html; charset=utf-8',
          '.htm': 'text/html; charset=utf-8', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg'}
SAVE = {'.epub': 'application/epub+zip', '.apk': 'application/vnd.android.package-archive', '.zip': 'application/zip', '.gz': 'application/gzip'}
KIND = {'.pdf': 'PDF', '.epub': 'EPUB book', '.html': 'Saved web page', '.htm': 'Saved web page', '.txt': 'Text', '.md': 'Page', '.zim': 'ZIM archive',
        '.apk': 'Android app', '.iso': 'Disk image', '.exe': 'Windows program', '.zip': 'ZIP file', '.gz': 'Archive file', '.appimage': 'Linux program'}
READABLE = ('.pdf', '.epub', '.html', '.htm', '.txt', '.md')
CSP = "default-src 'none'; style-src 'self'; script-src 'self'; img-src 'self'; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
LOOPBACK = ('localhost', '127.0.0.1', '::1')
SETTINGS = 'settings.json'
MORE = 'To add something while there is internet: open a terminal in the library folder, run <code>bash 5-software/builder/build.sh</code> and tick what you want. What you have stays.'


class NotFound(Exception):
    pass


def q(path):
    return urllib.parse.quote(str(path), safe='/~')


def human(n):
    for unit, size in (('GB', 1e9), ('MB', 1e6)):
        if n >= size:
            return f'{n / size:.1f} {unit}' if n < size * 10 else f'{n / size:.0f} {unit}'
    return f'{max(1, round(n / 1000))} KB'


def words(text):
    w = [x.lower()[:40] for x in re.findall(r'[^\W_]+', text)]
    good = [x for x in w if x not in STOP and (len(x) > 1 or x.isdigit())]
    return list(dict.fromkeys(good or w))[:10]


def columns(text):
    """Book text as HTML. Tables keep their columns on a small screen and can be moved sideways. No character changes."""
    lines, row = text.split('\n'), re.compile(r'\S {3,}\S.* {3,}\S')
    at = [i for i, x in enumerate(lines) if row.search(x)]
    blocks = []
    for i in at:
        if blocks and i - blocks[-1][1] <= 4:
            blocks[-1][1] = i
            blocks[-1][2] += 1
        else:
            blocks.append([i, i, 1])
    out, pos = [], 0
    for a, b, n in blocks:
        if n >= 3:
            out += [E(x) + '\n' for x in lines[pos:a]]
            out.append('<span class="grid" tabindex="0">' + E('\n'.join(lines[a:b + 1])) + '</span>\n')
            pos = b + 1
    return ''.join(out) + E('\n'.join(lines[pos:]))


def split_title(desc, path):
    """The index line is 'Title (publisher, year). What it answers.' -> (title, rest)."""
    m = re.match(r'(.{4,260}?\([^()]*\))\. (?=\S)', desc)
    if not m or re.search(r'[a-z]{3}\. [A-Z]', m[1]):
        m = re.match(r'(.{4,260}?[^\s.]{3})\. (?=\S)', desc)
    if m:
        return m[1], desc[m.end():]
    return (desc.strip(' .') or path.rsplit('/', 1)[-1]), ''


# ---------------------------------------------------------------- the library on disk
class Library:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.db_path = self.root / '.index' / 'pages.db'
        self.files, self.dirs, self.warnings = {}, {}, {}
        self.country, self.numbers, self.servers, self.ais = '', [], [], []
        self.chats = True
        self.parts, self.lacks, self.problems = [], [], []       # what the builder put in; what the owner should repair
        self.db_slots = threading.Semaphore(3)
        self.lately = {}                                         # small answers from the disk that hold for a moment
        self.load()

    def recent(self, key, make):
        """make(), or what it said in the last two seconds. One page asks the same things about the disk many times,
        and with many visitors at once every single question to the disk has to wait for its turn."""
        now, old = time.monotonic(), self.lately.get(key)
        if old and now - old[0] < 2:
            return old[1]
        if len(self.lately) > 3000:
            self.lately = {}
        value = make()
        self.lately[key] = now, value
        return value

    def load(self):
        try:
            w = json.loads((self.root / '.index' / 'warnings.json').read_text(encoding='utf-8'))
            self.warnings = {str(k): str(v) for k, v in w.items()}
        except (OSError, ValueError, AttributeError):
            self.warnings = {}
        c = {}
        try:                                     # written by the builder: the numbers at the top of the emergency pages
            c = json.loads((self.root / '.index' / 'country.json').read_text(encoding='utf-8'))
            self.country, self.numbers = str(c['name']), [(str(n), str(t)) for n, t in c['numbers']][:4]
        except (OSError, ValueError, KeyError, TypeError):
            c = {}
        if not self.numbers:                     # the file is broken or gone: the same numbers stand in START-HERE.md
            self.numbers_from_text()
        self.settings(c)
        try:
            found = json.loads((self.root / '.index' / 'parts.json').read_text(encoding='utf-8'))
            self.parts = [(str(p['title']), bool(p['have'])) for p in found]
            self.lacks = [(str(p['title']), str(p.get('about', ''))) for p in found if p.get('search') and not p['have']]
        except (OSError, ValueError, KeyError, TypeError):
            self.parts, self.lacks = [], []
        todo, seen = [d for d in ('2-survival', '3-knowledge', '4-global', '5-software')], set()
        while todo:
            d = todo.pop()
            if d in seen or d.count('/') > 8:
                continue
            seen.add(d)
            try:
                text = (self.root / d / 'INDEX.md').read_text(encoding='utf-8', errors='replace')
            except OSError:
                continue
            lines = text.split('\n')
            about = next((x for x in lines[1:] if x.strip()), '')
            self.dirs.setdefault(d, '' if about.startswith(('#', '- ', 'Server:')) else about.strip())
            for line in lines:
                m = re.match(r'- `([^`]+)`(?: \(([^()]*)\))?:? ?(.*)$', line)
                if not m or '..' in m[1]:
                    continue
                if m[2] is None and '.' not in m[1].rsplit('/', 1)[-1]:
                    self.dirs[m[1]] = re.sub(r' \(\d+ files?\)$', '', m[3])
                    todo.append(m[1])
                else:
                    self.files[m[1]] = m[3].replace(' ().', '.')

    def numbers_from_text(self):
        try:
            m = re.search(r'^Emergency numbers in (.+?): (.+)$', (self.root / 'START-HERE.md').read_text(encoding='utf-8'), re.M)
        except (OSError, ValueError):
            m = None
        if m:
            self.country = m[1]
            self.numbers = [(n, t[:1].upper() + t[1:]) for n, t in re.findall(r'\*\*([\d ]+)\*\* \(([^()]+)\)', m[2])][:4]
        if (self.root / '1-emergency').is_dir():
            self.problems.append('The file .index/country.json is missing or damaged. Run the builder again to repair it.')

    def settings(self, old):
        """The owner's own choices, in settings.json in the top folder. `old`: country.json, where they were kept before."""
        try:
            c = json.loads((self.root / SETTINGS).read_text(encoding='utf-8-sig'))
            if not isinstance(c, dict):
                raise ValueError
        except FileNotFoundError:
            c = {}
        except (OSError, ValueError):
            c = {}
            self.problems.append(f'The file {SETTINGS} cannot be read, so its settings are not used. Look for a missing comma, quote or bracket. It should look like this: {{"ai": ["http://192.168.1.10:5001"]}}')
        self.chats = str(c.get('chats', 'on')).lower() not in ('off', 'false', 'no')
        for key, into in (('kiwix', self.servers), ('ai', self.ais)):
            v = c.get(key, old.get(key, []))
            for x in [v] if isinstance(v, str) else v if isinstance(v, list) else [str(v)]:
                x = str(x).strip().rstrip('/')
                if re.fullmatch(r'https?://[A-Za-z0-9._\[\]:-]+', x):
                    into.append(x)
                else:
                    self.problems.append(f'In {SETTINGS}, "{x[:80]}" is not an address. It should look like this: http://192.168.1.10:5001')

    # ---- safe paths
    def find(self, rel):
        """The one way from a web address to a file. Raises NotFound for anything outside or hidden."""
        parts = rel.split('/')
        if not rel or len(rel) > 1000 or len(parts) > 20:
            raise NotFound
        for p in parts:
            if not p or p.startswith('.') or p.endswith(('.', ' ')) or re.search(r'[\x00-\x1f\x7f\\:*?"<>|]', p):
                raise NotFound
        try:
            real = self.root.joinpath(*parts).resolve(strict=True)
            inside = real.relative_to(self.root)
        except (OSError, ValueError, RuntimeError):
            raise NotFound from None
        if any(p.startswith('.') for p in inside.parts) or inside.as_posix().lower() == SETTINGS:
            raise NotFound
        return real

    def has(self, rel):
        def look():
            try:
                return self.find(rel)
            except NotFound:
                return None
        return self.recent(rel, look)

    # ---- emergency pages
    def emergency_text(self, name):
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,100}', name):
            raise NotFound
        p = self.find(f'1-emergency/{name}.md')
        if not p.is_file() or name.upper() == 'INDEX':
            raise NotFound
        return p.read_text(encoding='utf-8', errors='replace')

    def emergencies(self):
        """{name: title} from what is on the disk now."""
        return dict(self.recent('/titles', self.read_titles))

    def read_titles(self):
        out = {}
        try:
            names = sorted(p.stem for p in (self.root / '1-emergency').iterdir() if p.suffix == '.md')
        except OSError:
            return out
        for n in names:
            try:
                t = self.emergency_text(n)
            except (NotFound, OSError):
                continue
            m = re.search(r'^# (.+)$', t, re.M)
            out[n] = re.sub(r'[*`]', '', m[1]).strip() if m else n.replace('-', ' ')
        return out

    def groups(self):
        """[(heading, css name, [(name, title, hint)])], every page exactly once."""
        left, out = self.emergencies(), []
        for head, css, names in [('Start here', 'start', START)] + GROUPS:
            rows = [(n, left.pop(n), hint) for n, hint in names if n in left]
            if rows:
                out.append((head, css, rows))
        if left:
            out.append(('More pages', 'care', [(n, t, '') for n, t in left.items()]))
        return out

    # ---- documents
    def original(self, rel):
        """'x.txt' is the text of x.pdf, x.epub or x.html when one of them exists."""
        if rel.endswith('.txt'):
            for e in ('.pdf', '.epub', '.html'):
                if rel[:-4] + e in self.files or self.has(rel[:-4] + e):
                    return rel[:-4] + e
        return rel

    def text_of(self, rel):
        base, ext = os.path.splitext(rel)
        t = rel if ext in ('.txt', '.md') else base + '.txt' if ext in READABLE else None
        p = self.has(t) if t else None
        return p if p and p.is_file() else None

    def title(self, rel):
        if rel.startswith('1-emergency/') and rel.endswith('.md'):
            return self.emergencies().get(rel[12:-3], rel)
        d = self.files.get(rel, '')
        if d:
            return split_title(d, rel)[0]
        name = os.path.splitext(rel.rsplit('/', 1)[-1])[0]
        return re.sub(r'^\d{3}-', '', name).replace('-', ' ').replace('_', ' ')

    def about(self, rel):
        d = self.files.get(rel, '')
        return split_title(d, rel)[1] if d else ''

    def caution(self, rel):
        """(short label, text). Both can be empty."""
        name, text = rel.rsplit('/', 1)[-1], self.warnings.get(rel, '')
        label = 'Outdated' if name.startswith('OUTDATED') or 'OUTDATED' in text else 'Old book' if name.startswith('OLD') else 'Note' if re.match(r'(Newest|Current\b|In Slovak)', text) else 'Caution' if text else ''
        if rel.startswith('3-knowledge/collections-text/') and not text:
            return 'Mixed quality', 'From a mixed collection. Nobody has checked it. Use the manuals first.'
        return label, text or ('An old source. Newer advice may be different.' if label else '')

    def tag(self, rel, css='tag'):
        label, warn = self.caution(rel)
        if not label:
            return ''
        head = '' if warn.upper().startswith(label.upper()) else f'<b>{E(label)}.</b> '
        return f'<p class="{css}">{head}{E(warn)}</p>'

    def listing(self, d):
        """(folders, files) of one folder: what is on the disk plus what the index names."""
        real = self.find(d)
        if not real.is_dir():
            raise NotFound
        ds, fs = set(), set()
        for x in real.iterdir():
            if x.name.startswith('.') or x.name in ('INDEX.md', 'vendor', 'static', 'tests', 'builder', '__pycache__') or not self.has(f'{d}/{x.name}'):
                continue
            (ds if x.is_dir() else fs).add(f'{d}/{x.name}')
        fs = {f for f in fs if self.original(f) == f}
        fs |= {f for f in self.files if f.rsplit('/', 1)[0] == d}
        return sorted(ds), sorted(fs)

    def page(self, p, want):
        """One page out of a '=== page N ===' text file, read line by line so that memory use stays small.
        Returns (page, text, previous, next, last)."""
        mark = re.compile(rb'^=== page (\d{1,7}) ===\s*$')
        got, prev, nxt, last, cur, size, any_mark, intro = [], None, None, 0, None, 0, False, []
        with open(p, 'rb') as f:
            for line in f:
                m = mark.match(line) if line.startswith(b'=== page') else None
                if m:
                    any_mark, cur = True, int(m[1])
                    last = max(last, cur)
                    if want is None:
                        want = cur
                    if cur < want:
                        prev = cur
                    elif cur > want and nxt is None:
                        nxt = cur
                elif not any_mark and size < 3_000_000:
                    intro.append(line)
                    size += len(line)
                elif cur == want and size < 3_000_000:
                    got.append(line)
                    size += len(line)
        body = b''.join(got if any_mark else intro).decode('utf-8', 'replace')
        return want or 1, body.replace('\f', '').strip('\n'), prev, nxt, last or 1

    # ---- search
    def connect(self):
        s = self.db_path.as_posix()
        uri = 'file://' + urllib.parse.quote(s if s.startswith('/') else '/' + s, safe='/:') + '?mode=ro&immutable=1'
        db = sqlite3.connect(uri, uri=True, timeout=1)
        end = time.monotonic() + DB_SECONDS
        db.set_progress_handler(lambda: time.monotonic() > end, 20000)
        db.execute('pragma query_only=1')
        db.execute('pragma cache_size=-4000')
        return db

    def search(self, text):
        """-> dict(emergency, documents, partial, error, urgent). Results: (rel, page, snippet html). The page for a danger in the words comes first,
        even if it uses other words: "diarrhea", "landmine", "overdose"."""
        res, now = self.look_up(text), [p for p in (urgent.pages(text) if urgent else []) if self.has(p)][:2]
        old = {r[0]: r for r in res['emergency']}
        res['emergency'] = [old.get(p) or (p, 1, self.first_step(p)) for p in now] + [r for r in res['emergency'] if r[0] not in now]
        res['sure'] += sum(p not in old for p in now)
        res['urgent'] = bool(now)
        return res

    def first_step(self, rel):
        m = re.search(r'^1\. +(.+)', self.emergency_text(rel[12:-3]), re.M)
        return E(re.sub(r'\[\d+: p\.[^\]]*\]|[*`]', '', m[1]).strip()) if m else ''

    def look_up(self, text):
        """The search for the words themselves."""
        w = words(text)
        res = {'emergency': [], 'documents': [], 'partial': False, 'error': '', 'sure': 0}        # sure: emergency pages with all the words
        if not w:
            return res
        both = ' AND '.join(f'"{x}"' for x in w)
        starts = ' AND '.join(f'"{x}"*' for x in w)
        either = ' OR '.join(f'"{x}"' for x in w)
        if not self.db_slots.acquire(timeout=DB_SECONDS):
            res['error'] = 'The search is busy. Please try again in a moment.'
            res['emergency'] = self.scan(w)
            return res
        db = None
        try:
            db = self.connect()
            limit = db.execute("select max(i) from (select rowid i, path from pages order by rowid limit 200) where path glob '1-emergency/*'").fetchone()[0] or 0
            em, docs = {}, {}
            for expr in (both, starts, either):
                if len(em) < 4:
                    for rid, _ in db.execute('select rowid, bm25(pages,0,0,6.0,1.0) s from pages where pages match ? and rowid <= ? order by s limit 12', (expr, limit)):
                        em.setdefault(rid, expr)
                if len(docs) < 5:
                    res['partial'] = expr is either and len(w) > 1
                    rows = []
                    # all rows in one answer: with many visitors every single row would have to wait for its turn
                    for rid, s, path, page, boost, start in json.loads(db.execute(
                            'select json_group_array(json_array(i, s, path, page, boost, substr(body,1,120))) from '
                            '(select rowid i, bm25(pages,0,0,4.0,1.0) s from pages where pages match ? and rowid > ? order by s limit 150) join pages p on p.rowid = i', (expr, limit)).fetchone()[0]):
                        first = next((x for x in start.lower().split('\n') if x.strip()), '')
                        about = 1.3 if any(re.search(r'\b' + re.escape(x), first) for x in w if not x.isdigit()) else 1      # the page starts with the word: it is about it
                        rows.append((s * float(boost or 1) * about, rid, path, page))
                    for _, rid, path, page in sorted(rows):
                        docs.setdefault(rid, (path, page, expr))
            for rid, expr in list(em.items())[:8]:
                path, page = db.execute('select path, page from pages where rowid=?', (rid,)).fetchone()
                if self.has(path):
                    s = re.sub(r'\[[^\[\]]*(\]|$)', '', self.snippet(db, rid, expr))        # source numbers are noise here
                    res['sure'] += expr is not either or len(w) == 1
                    res['emergency'].append((path, page, re.sub(r'^( ?\.\.\. )[^\[\]]{0,40}\]', r'\1', s)))
            count = {}
            for rid, (path, page, expr) in docs.items():
                if count.get(path, 0) >= 3 or path.startswith('1-emergency/') or (path not in count and len(count) >= 15):
                    continue
                orig = self.original(path)
                if not self.has(path) and not self.has(orig):
                    continue
                count[path] = count.get(path, 0) + 1
                res['documents'].append((orig, int(page), self.snippet(db, rid, expr)))
        except (sqlite3.Error, OSError) as e:
            slow = 'interrupted' in str(e)
            res['error'] = 'The document search took too long and was stopped. Try fewer or rarer words.' if slow else 'The document search does not work on this copy. The emergency pages were still searched.'
        finally:
            if db:
                db.close()
            self.db_slots.release()
        if not res['emergency']:
            res['emergency'] = self.scan(w)
        return res

    whole = (None, False)        # what was found out about the search index: (its size and time, is it undamaged)

    def index_works(self):
        """Searches like a visitor, and reads the whole index once: damage in the middle shows only there."""
        try:
            s = self.db_path.stat()
        except OSError:
            return False
        if self.whole[0] != (s.st_size, s.st_mtime):
            db = None
            try:
                db = self.connect()
                db.set_progress_handler(None, 0)
                self.whole = (s.st_size, s.st_mtime), db.execute('pragma quick_check(1)').fetchone()[0] == 'ok'
            except (sqlite3.Error, OSError):
                self.whole = (s.st_size, s.st_mtime), False
            finally:
                if db:
                    db.close()
        r = self.search('water burn') if self.whole[1] else {'error': 'damaged'}
        return not r['error'] and bool(r['documents'] or r['emergency'])

    def fits(self, w, rels):
        """Does an emergency page have a word in its title, or all the words in its text?"""
        stem = lambda x: re.escape(x[:-1] if len(x) > 4 and x.endswith('s') else x)
        for rel in rels:
            title = self.title(rel).lower()
            if any(re.search(r'\b' + stem(x), title) for x in w):
                return True
            low = self.emergency_text(rel[12:-3]).lower()
            if all(re.search(r'\b' + stem(x), low) for x in w):
                return True
        return False

    @staticmethod
    def snippet(db, rid, expr):
        s = db.execute("select snippet(pages,3,char(2),char(3),' ... ',28) from pages where pages match ? and rowid=?", (expr, rid)).fetchone()
        return Library.mark(s[0] if s else '')

    @staticmethod
    def mark(s):
        s = re.sub(r'(?:\. ?){5,}|_{5,}', ' ... ', s)                         # dotted lines of a table of contents
        s = re.sub(r'\*\*|`|^#+ |(?<=\n)#+ |\\(?=\*)', '', s)
        s = re.sub(r' *\|[ |]*', ' \u00b7 ', re.sub(r'\|?(?: *:?-{3,}:? *\|)+(?: *:?-{3,}:?)?', ' ', s)).strip(' \u00b7\n') if '|' in s else s       # tables
        s = E(re.sub(r'\s+', ' ', re.sub(r'[\x00\x01\x04-\x08\x0b-\x1f]', ' ', s)).strip())
        return s.replace('\x02', '<mark>').replace('\x03', '</mark>')

    def scan(self, w):
        """Search the emergency pages without the database."""
        hits = []
        for n in self.emergencies():
            t = self.emergency_text(n)
            low = t.lower()
            found = [x for x in w if re.search(r'\b' + re.escape(x), low)]
            if not found:
                continue
            score = len(found) * 100 + sum(min(low.count(x), 20) for x in found) + (50 if any(x in low[:80] for x in found) else 0)
            at = re.search(r'\b' + re.escape(found[0]), low).start()
            cut = t[max(0, at - 60):at] + '\x02' + t[at:at + len(found[0])] + '\x03' + t[at + len(found[0]):at + 160]
            hits.append((-score, f'1-emergency/{n}.md', self.mark(cut)))
        return [(p, 1, s) for _, p, s in sorted(hits)[:8]]


# ---------------------------------------------------------------- the archive server (kiwix-serve)
NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def in_time(work, seconds):
    """Run work() in a thread and wait at most `seconds`. Returns its result or None."""
    box = []

    def run():
        try:
            box.append(work())
        except Exception:                   # noqa: BLE001 - any failure means "no answer"
            box.append(None)
    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(seconds)
    return box[0] if box else None


class Kiwix:
    def __init__(self, address=None, link=None, more=()):
        env = os.environ.get('KIWIX_URL')
        self.known = [address.rstrip('/')] if address else [x.rstrip('/') for x in (env, 'http://127.0.0.1:8090', *more) if x]
        self.link, self.port = link.rstrip('/') if link else None, 8090
        self.base, self.books, self.checked = None, {}, 0.0
        self.icons, self.drawn = {}, {}          # archive -> address of its icon, and the pictures we already have
        self.mixed = set()                       # archives in many languages: the server refuses to search their text
        self.tried = {}                          # group -> (when, state) of the last real search made for the page "What works"
        self.lock, self.done = threading.Lock(), threading.Event()
        self.busy = False
        self.slots, self.quick, self.pages = threading.Semaphore(2), threading.Semaphore(4), threading.Semaphore(4)

    @staticmethod
    def get(url, timeout, limit=4_000_000):
        with NO_PROXY.open(url, timeout=timeout) as r:
            data = r.read(limit)
        if b'<!DOCTYPE' in data[:2000] or b'<!ENTITY' in data:
            raise ValueError('unexpected answer')
        return data

    def ask(self, base):
        data = self.get(base + '/catalog/v2/entries?count=-1', 4)
        found = re.findall(rb'href="/content/([^"/]+)"', data)
        pics = {}
        for e in data.split(b'<entry>')[1:]:
            a, b = re.search(rb'href="/content/([^"/]+)"', e), re.search(rb'href="(/catalog/v2/illustration/[\w-]+/\?size=\d+)"', e)
            if a and b:
                pics[urllib.parse.unquote(a[1].decode('utf-8', 'replace'))] = b[1].decode()
        if b'<feed' not in data[:500]:
            raise ValueError
        mixed = {urllib.parse.unquote(a[1].decode('utf-8', 'replace')) for e in data.split(b'<entry>')[1:]
                 if b',' in (re.search(rb'<language>([^<]*)', e) or [b'', b''])[1] and (a := re.search(rb'href="/content/([^"/]+)"', e))}
        return {re.sub(r'_\d{4}-\d\d[a-z]?$', '', b): b for b in (urllib.parse.unquote(x.decode('utf-8', 'replace')) for x in found)}, pics, mixed

    def icon(self, book):
        """The small picture (PNG) of an archive, or None."""
        where = self.icons.get(book) if self.up() else None
        if not where:
            return None
        if where not in self.drawn:
            try:
                data = self.get(self.base + where, 4, 100_000)
            except Exception:               # noqa: BLE001 - only a decoration
                return None
            if not data.startswith(b'\x89PNG\r\n\x1a\n') or len(data) >= 100_000:
                return None
            self.drawn[where] = data
        return self.drawn[where]

    def refresh(self):
        results = {}

        def one(base):
            try:
                results[base] = self.ask(base)
            except Exception:               # noqa: BLE001
                results[base] = None
            good = next((b for b in self.known if results.get(b) is not None), None)
            if good or len(results) == len(set(self.known)):
                with self.lock:
                    self.base = good
                    self.books, self.icons, self.mixed = results.get(good) or ({}, {}, set())
                    self.checked = time.monotonic()
                self.done.set()
        ts = [threading.Thread(target=one, args=(b,), daemon=True) for b in dict.fromkeys(self.known)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(15)
        with self.lock:
            self.busy = False
            self.checked = time.monotonic()
        self.done.set()

    def up(self, wait=KIWIX_WAIT):
        """Is the archive server there? Waits a little the first time, then answers from memory."""
        with self.lock:
            old = not self.checked or time.monotonic() - self.checked > (60 if self.base else 10)
            if old and not self.busy:
                self.busy = True
                if not self.base:
                    self.done.clear()
                threading.Thread(target=self.refresh, daemon=True).start()
        self.done.wait(wait)
        return self.base

    def listens(self):
        """Is a program there at all? A busy one takes the call, a stopped one does not."""
        for base in dict.fromkeys(self.known):
            u = urllib.parse.urlsplit(base)
            try:
                socket.create_connection((u.hostname, u.port or 80), 1.5).close()
                return True
            except OSError:
                continue
        return False

    def check(self):
        """Like up(), but asks the archive server now."""
        with self.lock:
            self.checked = 0.0
            if not self.busy:
                self.done.clear()
        return self.up(5)

    def search(self, names, text, n=12):
        """List of (title, path, snippet, book), or None when there was no answer in time.
        An archive in many languages can only be asked for its titles, and must not stop the others."""
        if not self.up():
            return None
        books = [self.books[b] for b in names if b in self.books] or names     # full names: the server does not know every short one
        odd = [b for b in books if b in self.mixed]
        found = [] if len(odd) == len(books) else self.pages_with([b for b in books if b not in odd], text, n)
        if found == 'refused':
            odd, found = books, []
        for b in odd[:6]:
            t = self.titles(b, text, 4)
            if t is None:
                return found or None
            found = (found or []) + [(name, f'/content/{b}/{urllib.parse.quote(path)}', '', '') for name, path in t]
        return found

    def pages_with(self, books, text, n):
        """The search of the archive server: a list, None for no answer, 'refused' when it does not want to search these archives."""
        if not self.slots.acquire(timeout=4):
            return None
        query = urllib.parse.urlencode([('books.name', b) for b in books] + [('pattern', text), ('format', 'xml'), ('pageLength', n)])

        def work():
            try:
                try:
                    data = self.get(f'{self.base}/search?{query}', KIWIX_SEARCH_WAIT)
                except urllib.error.HTTPError as e:
                    return [] if e.code == 404 else 'refused' if e.code == 400 else None
                out = []
                for i in ET.fromstring(data).iter('item'):
                    def g(k):
                        x = i.find(k)
                        return ' '.join(''.join(x.itertext()).split()) if x is not None else ''
                    if g('link').startswith('/content/'):
                        out.append((g('title'), g('link'), re.sub(r'<[^>]*>', '', html.unescape(g('description')))[:260].rsplit(' ', 1)[0], g('book/title')))
                return out
            finally:
                self.slots.release()
        return in_time(work, KIWIX_SEARCH_WAIT + 0.5)

    def probe(self, groups, wait):
        """Make one real search in every group: {key: 'ok' | 'slow' | 'bad'}. Waits at most `wait` seconds; a late answer counts the next time."""
        def one(key, names):
            start, big = time.monotonic(), [b for b in names if b.startswith(SLOW)]
            rest, state = [b for b in names if b not in big], 'ok'
            if any(self.titles(self.books.get(b, b), 'water', 2) is None for b in big) or rest and self.search(rest, 'water', 2) is None:
                state = 'bad' if time.monotonic() - start < 3.5 else 'slow'          # an error comes at once
            self.tried[key] = (time.monotonic(), state)
        fresh = lambda k: k in self.tried and time.monotonic() - self.tried[k][0] < (300 if self.tried[k][1] == 'ok' else 5)
        ts = [threading.Thread(target=one, args=g, daemon=True) for g in groups if not fresh(g[0])]
        for x in ts:
            x.start()
        end = time.monotonic() + wait
        for x in ts:
            x.join(max(0, end - time.monotonic()))
        return {k: self.tried[k][1] if fresh(k) else 'slow' for k, _ in groups}

    def titles(self, book, text, n=8):
        """Pages of one archive whose title starts with or contains the words: [(title, path)], or None when there was no answer in time.
        Often fast, but the first look into Wikipedia can take many seconds on a slow disk."""
        if not self.up() or not self.quick.acquire(timeout=2):
            return None

        def work():
            try:
                data = json.loads(self.get(f'{self.base}/suggest?' + urllib.parse.urlencode({'content': book, 'term': text, 'count': n}), KIWIX_SEARCH_WAIT))
                return [(html.unescape(str(x['value'])), str(x['path'])) for x in data if x.get('kind') == 'path' and x.get('path')]
            finally:
                self.quick.release()
        return in_time(work, KIWIX_SEARCH_WAIT + 0.5)

    def open(self, book, path):
        """A page or file of an archive: (answer to read from, its real path). Follows redirects only inside the same archive."""
        name = urllib.parse.quote(book, safe='')
        inside = (f'{self.base}/raw/{name}/content/', f'{self.base}/content/{name}/')

        class Stay(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                return super().redirect_request(req, fp, code, msg, headers, newurl) if newurl.startswith(inside) else None
        url = inside[0] + urllib.parse.quote(path, safe='/') if path else inside[1]
        try:
            r = urllib.request.build_opener(urllib.request.ProxyHandler({}), Stay).open(url, timeout=20)
        except urllib.error.HTTPError as e:
            e.close()
            raise NotFound from None
        end = next((r.url[len(i):] for i in inside if r.url.startswith(i)), path)
        return r, urllib.parse.unquote(end.split('#')[0].split('?')[0])


# ---------------------------------------------------------------- the pages
class Site:
    def __init__(self, library, kiwix, public=False, ai=None, desk=None, wire=None, kept=None):
        self.lib, self.kiwix, self.public, self.ai, self.wire = library, kiwix, public, ai, wire or link.Link()
        self.desk = desk or askai.Desk(library.root, [ai] if ai else ['http://127.0.0.1:5001', *library.ais], kiwix, self.wire, kept)

    # ---- frame
    def there(self, u):
        """Small libraries have no archives or maps. Do not link to what is not on the disk."""
        return bool(self.lib.has('3-knowledge' if u == '/archives' else u[8:])) if u.startswith(('/browse/', '/archives')) else True

    def reader(self):
        return 'a Kiwix reader from <a href="/browse/5-software/kiwix-readers">the software folder</a>' if self.lib.has('5-software/kiwix-readers') else 'a Kiwix reader'

    def frame(self, title, body, path='/', wide=False, strong=False, side='', foot=True):
        """The menu stands at the left on wide screens and opens as a panel on small ones; CSS shows one of the two.
        strong: an emergency page, with the red numbers on top. side: more for the left side, only on wide screens. foot: with the links at the bottom."""
        def items(pages, draw=''.format):
            here = {path: ' aria-current="page"'}
            return ''.join(f'<li><a href="{u}"{here.get(u, "")}>{draw(icons.PAGES[u])}{t}</a></li>' for u, t in pages if self.there(u))
        nums = ''.join(f'<li><a href="tel:{re.sub("[^0-9]", "", n)}"><b>{E(n)}</b> <span>{E(t)}</span></a></li>' for n, t in self.lib.numbers)
        where = f' in {E(self.lib.country)}' if self.lib.country else ''
        nums = nums or '<li><a href="/emergency/numbers-and-sirens"><b>Emergency numbers</b> <span>Open the list</span></a></li>'
        sos = f'<aside class="sos" aria-label="Emergency numbers{where}"><ul role="list">{nums}</ul></aside>\n' if strong else ''
        menu = f'<ul role="list">{items([*NAV, *MORE_PAGES], icons.draw)}</ul>'
        name = 'Library' if title == 'Library' else f'{E(title)} - Library'
        footer = f'''<footer class="foot">
<nav aria-label="All sections"><ul role="list">{items([*NAV, *MORE_PAGES])}</ul></nav>
<p>This site works without internet. It cannot change the files of the library.</p>
</footer>
''' if foot else ''
        return f'''<!doctype html>
<html lang="en"{' class="alert"' if strong else ''}>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>{name}</title>
<link rel="icon" href="/static/icon.svg" type="image/svg+xml">
<link rel="stylesheet" href="/static/site.css">
<script src="/static/site.js"></script>
</head>
<body>
<a class="skip" href="#main">Skip to the content</a>
<header class="top"><nav aria-label="Main"><div class="menu"><details><summary>{icons.draw("menu")}Menu</summary><div class="panel">{menu}</div></details></div><ul role="list">{items(NAV[:1], icons.draw)}{items(NAV[2:3], icons.draw)}</ul></nav></header>
<div class="rail"><nav aria-label="Main">{menu}</nav>{side}</div>
{sos}<main id="main" tabindex="-1"{' class="wide"' if wide else ''}>
{body}
</main>
{footer}</body>
</html>
'''

    def search_form(self, text='', where='/search', extra='', label='Search the library', ai=True):
        ask = f'<button class="btn two ai" type="submit" formaction="/ai" title="Ask the AI">{icons.draw("chat")}<span>Ask the AI</span></button>' if ai and where == '/search' and self.ai_known() else ''
        return (f'<form class="find" action="{where}" method="get" role="search"><label class="hide" for="q">{label}</label>'
                f'<div class="row"><input id="q" name="q" type="search" value="{E(text)}" placeholder="{label}" maxlength="200" autocomplete="off" spellcheck="false">'
                f'<button type="submit" title="Search">{icons.draw("search")}<span>Search</span></button>{ask}</div>{extra}</form>')

    @staticmethod
    def on_page(links, more=''):
        """The headings of a long page, twice: folded above the text on small screens, beside it on wide ones. CSS shows one of them."""
        return (f'<details class="onpage"><summary>On this page</summary><ul role="list">{links}</ul></details>',
                f'<nav class="side" aria-label="On this page"><h2>On this page</h2><ul role="list">{links}</ul>{more}</nav>')

    # ---- links inside library text
    def link_for(self, s):
        s = re.sub(r'^/(?:[^/]+/)*?library/(?=[1-5]-)', '', s.strip().rstrip('/'))      # a full path on some computer
        if re.fullmatch(r'[\w-]+\.md', s) and self.lib.has(f'1-emergency/{s}') and s != 'INDEX.md':
            return f'/emergency/{s[:-3]}', self.lib.title(f'1-emergency/{s}')
        if re.match(r'[1-5]-[a-z]+(/|$)', s) or s in ('AI-GUIDE.md', 'START-HERE.md', 'FILES.md'):
            p = self.lib.has(s)
            if p:
                return self.href(s, p.is_dir()), self.lib.title(s) if not p.is_dir() else 'Open this folder'
        return None

    def href(self, rel, folder=False):
        if folder:
            return '/' if rel == '1-emergency' else '/archives' if rel == '3-knowledge' else '/browse/' + q(rel)
        if rel.startswith('1-emergency/') and rel.endswith('.md') and rel.count('/') == 1:
            return '/emergency/' + q(rel[12:-3])
        return ('/read/' if rel.endswith('.md') else '/doc/') + q(rel)

    def at_page(self, rel, page):
        """The address that shows a document at a page. PDFs open in the browser, the rest as text.
        Phones download a PDF or open it at page 1, so they get the text of the page, with a link to the PDF."""
        if rel.endswith('.pdf') and not (self.phone and self.lib.text_of(rel)) and self.lib.has(rel):
            return f'/file/{q(rel)}' + (f'#page={page}' if page else '')
        if self.lib.text_of(rel):
            return f'/read/{q(rel)}' + (f'?page={page}' if page else '')
        return None

    @staticmethod
    def sources(text):
        """{number: path} from the 'Source files' list of an emergency page."""
        out = {}
        for head, body in split_sections(text):
            if head and re.match(r'## Sources?( files)?\s*$', head):
                for m in re.finditer(r'^(\d{1,3})\. +.*?`([^`]+)`', body, re.M):
                    out[int(m[1])] = m[2]
        return out

    # ---- emergency pages
    def article(self, name, prefix='', plain=False):
        """(title html, body html, headings, sources). The words are those of the file, in the same order."""
        text = self.lib.emergency_text(name)
        src = self.sources(text)

        def cite(n, page):
            rel = src.get(n)
            u = self.at_page(rel, page) if rel else None
            if not u:
                return None
            return u, f'{self.lib.title(rel)}' + (f', page {page}' if page else '')
        name_only = lambda s: ('', hit[1]) if re.fullmatch(r'[\w-]+\.md', s) and (hit := self.link_for(s)) else None        # on paper there is nothing to tap
        md = Markdown(name_only if plain else self.link_for, None if plain else cite, prefix)
        parts, title, main = [], '', True
        for head, body in split_sections(text):
            if head is None:
                m = re.match(r'\s*# (.+)\n?', body)
                if m:
                    title = md.render('# ' + m[1])
                    body = body[m.end():]
                    md.heads.clear()
                if body.strip():
                    parts.append(f'<div class="intro">{md.render(body)}</div>')
                continue
            h = head[3:].lower()
            steps = bool(re.search(r'^1\. ', body, re.M))
            if h.startswith('do not'):
                css = 'dont'
            elif h.startswith('get help'):
                css = 'help'
            elif h.startswith('source'):
                css = 'sources'
            elif h.startswith(('do this first', 'you ')) or (steps and main and '## Do this first' not in text):
                css, main = 'steps first', False
            else:
                css = 'steps' if steps else 'notes' if 'disagree' in h else 'more'
            out, tail = md.render(head + chr(10) + body), ''
            if css == 'dont' and '</ul>' in out:         # text after the list is not a "do not": keep it out of the red box
                out, end, tail = out.rpartition('</ul>')
                out += end
            parts.append(f'<section class="{css}">{out}</section>')
            if tail.strip():
                parts.append(f'<div class="more">{tail}</div>')
        return title or f'<h1>{E(name)}</h1>', '\n'.join(parts), md.heads, src

    def emergency(self, name):
        title, body, heads, src = self.article(name)
        fold, side = self.on_page(''.join(f'<li class="l{lv}"><a href="#{i}">{E(t)}</a></li>' for lv, i, t in heads if lv in (2, 3)),
                                  f'<button class="btn two" type="button" data-print hidden>{icons.draw("print")}Print this page</button>')
        rows = []
        for n, rel in sorted(src.items()):
            links = []
            if rel.endswith('.pdf') and self.lib.has(rel):
                links.append(f'<a href="/file/{q(rel)}">Open PDF</a>')
            if self.lib.text_of(rel):
                links.append(f'<a href="/read/{q(rel)}">Read as text</a>')
            rows.append(f'<li value="{n}"><strong>{E(self.lib.title(rel))}</strong>{self.lib.tag(rel)}<p>{" ".join(links) or "This file is not on this copy."}</p></li>')
        extra = (f'<section class="open-sources" aria-labelledby="open-sources"><h2 id="open-sources">Open the sources</h2>'
                 f'<p>The small page numbers in the text open {"the text of that page" if self.phone else "the PDF at that page"}. {"The PDF has the pictures." if self.phone else "If a PDF does not open, read it as text."}</p><ol>{"".join(rows)}</ol></section>') if rows else ''
        main = f'''<div class="topic">
<div class="src title">{title}</div>
{fold}{side}
<article class="src md">{body}</article>
<div class="after">{extra}
<nav class="others" aria-labelledby="others"><h2 id="others">All emergency pages</h2>{self.short_list(name)}</nav></div>
</div>'''
        t = html.unescape(re.sub(r'<[^>]+>', '', title))
        return self.frame(t, main, '/emergency/' + name, wide=True, strong=True)

    def short_list(self, current=''):
        out = []
        for head, css, rows in self.lib.groups():
            li = ''.join(f'<li><a href="/emergency/{q(n)}"{" aria-current=page" if n == current else ""}>{E(t)}</a></li>' for n, t, _ in rows)
            out.append(f'<div><h3>{E(head)}</h3><ul role="list">{li}</ul></div>')
        return '<div class="cols">' + ''.join(out) + '</div>'

    def home(self):
        out = [f'<div class="hero"><h1>What is happening?</h1>{self.search_form()}</div>']
        groups = sorted(self.lib.groups(), key=lambda g: g[1] != 'now')          # danger to life first, so that a small phone shows it at once
        if not groups:
            out.append('<p class="note">No emergency pages were found in this library.</p>')
        for head, css, rows in groups:
            tiles = ''.join(f'<li><a href="/emergency/{q(n)}"><strong>{E(t)}</strong>{f"<span>{E(h)}</span>" if h else ""}</a></li>' for n, t, h in rows)
            out.append(f'<section class="group {css}"><h2>{E(head)}</h2><ul class="tiles" role="list">{tiles}</ul></section>')
        rest = [('/browse/2-survival', 'Manuals', 'Books on first aid, water, food, power, shelter, war and repair.'),
                ('/archives', 'Archives', (k := self.archive_kinds())[0].upper() + k[1:] + '. Needs the archive server.'),
                ('/browse/4-global', 'Maps and local advice', 'Offline maps, and official advice for your country.' if self.lib.has('4-global/maps') else 'Official advice for your country. This copy has no maps.'),
                ('/browse/5-software', 'Software', 'Readers and tools that install without internet.'),
                ('/ai', 'Ask the AI', 'How to start it, and when not to trust it.' if self.has_ai() or self.lib.ais or self.wire.key else 'How to add one, or connect a PC that has one.' if self.public else 'This copy has no AI. How to add one.'),
                ('/print', 'Print the emergency pages', 'Paper needs no power. Do this before you need it.')]
        li = ''.join(f'<li><a class="ic" href="{u}">{icons.draw(icons.PAGES[u])}<strong>{t}</strong><span>{d}</span></a></li>' for u, t, d in rest if self.there(u))
        out.append(f'<section class="group rest"><h2>The rest of the library</h2><ul class="tiles" role="list">{li}</ul></section>')
        return self.frame('Library', '\n'.join(out), '/', wide=True, strong=True)

    def print_all(self):
        groups = self.lib.groups()
        toc, arts, n = [], [], 0
        for head, _, rows in groups:
            li = ''
            for name, title, _hint in rows:
                n += 1
                li += f'<li><a href="#p{n}">{n}. {E(title)}</a></li>'
                t, body, _, _ = self.article(name, prefix=f'p{n}-', plain=True)
                arts.append(f'<article class="sheet md" id="p{n}"><p class="folio">Topic {n}</p><div class="src">{t}{body}</div></article>')
            toc.append(f'<div><h3>{E(head)}</h3><ul role="list">{li}</ul></div>')
        body = f'''<div class="cover"><h1>Emergency pages</h1>
<p class="screen-only">Print these {n} topics now and keep them on paper. Each topic starts on a new sheet. In the print window choose A4. Printing on both sides saves paper.</p>
<p class="screen-only"><button type="button" data-print hidden>Print everything</button> <span class="nojs">Use the browser menu, then Print. On a PC: Ctrl+P.</span></p>
<h2>Topics</h2><div class="cols">{''.join(toc)}</div></div>
{''.join(arts)}'''
        return self.frame('Print the emergency pages', body, '/print', strong=True)

    # ---- browsing
    def crumbs(self, rel):
        parts, out, cur = rel.split('/'), [], ''
        for p in parts[:-1]:
            cur = f'{cur}/{p}' if cur else p
            out.append(f'<li><a href="{self.href(cur, True)}">{E(self.folder_name(cur))}</a></li>')
        return f'<nav class="crumbs" aria-label="You are here"><ol role="list">{"".join(out)}</ol></nav>' if out else ''

    @staticmethod
    def folder_name(d):
        if d in SECTIONS:
            return SECTIONS[d][0]
        if d == '3-knowledge':
            return 'Archives'
        n = d.rsplit('/', 1)[-1]
        fixed = {'bootable-linux': 'Bootable Linux', 'pdf-readers': 'PDF readers', 'ai': 'AI program', 'usda-2015': 'USDA home canning', 'q-and-a': 'Questions and answers', 'self-defence': 'Self-defence', 'first-aid': 'First aid'}
        return fixed.get(n, n.replace('-', ' ').capitalize())

    def doc_row(self, rel, level=3):
        real = self.lib.has(rel)
        title, about = self.lib.title(rel), self.lib.about(rel)
        ext = os.path.splitext(rel)[1].lower()
        meta = KIND.get(ext, 'File') + (f', {human(real.stat().st_size)}' if real else '')
        name = f'<a href="{E(self.href(rel))}">{E(title)}</a>' if real else E(title)
        file = f' <code>{E(rel.rsplit("/", 1)[-1])}</code>' if ext not in READABLE else ''
        out = [f'<li><h{level}>{name}</h{level}><p class="meta">{E(meta)}{file}</p>']
        if not rel.startswith('3-knowledge/collections-text/'):      # these folders say it once at the top
            out.append(self.lib.tag(rel))
        if about:
            out.append(f'<p>{E(about)}</p>')
        if not real:
            out.append('<p class="meta">Not on this copy of the library.</p>')
        elif ext == '.pdf':
            text = f' <a href="/read/{q(rel)}">Read as text</a>' if self.lib.text_of(rel) else ''
            out.append(f'<p class="acts"><a href="/file/{q(rel)}">Open PDF</a>{text}</p>')
        return ''.join(out) + '</li>'

    def count(self, d, depth=0):
        ds, fs = self.lib.listing(d)
        return len(fs) + (sum(self.count(x, depth + 1) for x in ds) if depth < 6 else 0)

    def browse(self, d):
        if d == '1-emergency':
            return self.home()
        if d.split('/')[0] not in ('2-survival', '3-knowledge', '4-global', '5-software'):
            raise NotFound
        if d == '3-knowledge':
            return self.archives()
        ds, fs = self.lib.listing(d)
        about = SECTIONS[d][1] if d in SECTIONS else self.lib.dirs.get(d, '')
        out = [self.crumbs(d), f'<h1>{E(self.folder_name(d))}</h1>', f'<p class="lead">{E(about)}</p>' if about else '']
        if d == '2-survival':
            out.append(self.search_form())
        if d.startswith('3-knowledge/collections-text'):
            out.append('<p class="caution"><b>Mixed quality.</b> Nobody has checked these guides. Use the manuals first.</p>')
        if d == '4-global' and not self.lib.has('4-global/maps'):
            out.append(f'<p class="note"><b>This copy has no maps.</b> {MORE}</p>')
        if d == '4-global' and self.lib.has('4-global/maps'):
            out.append(f'<p>Maps are ZIM archives. Open them through <a href="/archives#maps">the archive server</a>, or with {self.reader()}.</p>')
        if d == '5-software':
            out.append('<p>Save a file, then open it. On this disk the files are in the folder <code>5-software</code>.</p>')
        if fs:
            out.append(f'<ul class="docs" role="list">{"".join(self.doc_row(f, 2) for f in fs)}</ul>')
        if ds and (d == '2-survival' or self.count(d) > 40):
            pic = {x: icons.draw(x.rsplit('/', 1)[-1]) for x in ds}
            ic = ' class="ic"'
            li = ''.join(f'<li><a{ic if pic[x] else ""} href="/browse/{q(x)}">{pic[x]}<strong>{E(self.folder_name(x))}</strong><span>{E(self.lib.dirs.get(x, ""))}</span><span class="meta">{self.files_word(self.count(x))}</span></a></li>' for x in ds)
            out.append(f'<ul class="tiles plain" role="list">{li}</ul>')
        else:
            out += [self.folder_part(x) for x in ds]
        return self.frame(self.folder_name(d), '\n'.join(out), '/browse/' + d)

    @staticmethod
    def files_word(n):
        return f'{n} file' + ('' if n == 1 else 's')

    def folder_part(self, d, above=''):
        ds, fs = self.lib.listing(d)
        name = (above + ': ' if above else '') + self.folder_name(d)
        rows = ''.join(self.doc_row(f) for f in fs)
        part = f'<section class="part"><h2 id="{E(d.rsplit("/", 1)[-1])}">{E(name)}</h2><p>{E(self.lib.dirs.get(d, ""))}</p><ul class="docs" role="list">{rows}</ul></section>' if fs else ''
        return part + ''.join(self.folder_part(x, name) for x in ds)

    def caution_box(self, rel):
        return self.lib.tag(rel, 'caution')

    def document(self, rel):
        real = self.lib.find(rel)
        if real.is_dir():
            return self.browse(rel)
        if rel.endswith('.md'):
            return self.read(rel, None)
        orig = self.lib.original(rel)
        if orig != rel:
            return self.document(orig)
        ext, size = os.path.splitext(rel)[1].lower(), human(real.stat().st_size)
        acts, note = [], ''
        text = self.lib.text_of(rel)
        if ext == '.pdf':
            acts.append(f'<a class="btn" href="/file/{q(rel)}">Open the PDF</a>')
            note = 'If the PDF does not open, read it as text. The text has no pictures, and tables can look wrong.'
        if ext == '.epub':
            acts.append(f'<a class="btn" href="/file/{q(rel)}">Save the EPUB</a>')
            note = 'An EPUB needs a book reader app. The text has no pictures. The drawings are only in the EPUB.'
        if ext == '.zim':
            stem = rel.rsplit('/', 1)[-1][:-4]
            note = f'This is a big archive. Open it through <a href="/archives">the archive server</a>, or with {self.reader()}. The file name is <code>{E(stem)}.zim</code>.'
        if text:
            acts.append(f'<a class="btn{" two" if acts else ""}" href="/read/{q(rel)}">Read as text</a>')
        if ext in ('.html', '.htm'):
            acts.append(f'<a class="btn two" href="/file/{q(rel)}">Open the saved web page</a>')
            note = 'The saved page has no pictures. Its links do not work without internet.'
        if ext not in ('.pdf', '.epub', '.html', '.htm'):
            acts.append(f'<a class="btn two" href="/file/{q(rel)}?save=1">Save the file ({size})</a>')
        about = self.lib.about(rel)
        body = f'''{self.crumbs(rel)}<h1>{E(self.lib.title(rel))}</h1>
<p class="meta">{E(KIND.get(ext, "File"))}, {size}</p>
{self.caution_box(rel)}
{f'<p class="lead">{E(about)}</p>' if about else ''}
<p class="btns">{"".join(acts)}</p>
{f'<p>{note}</p>' if note else ''}
<p class="meta">In the library folder: <code>{E(rel)}</code></p>'''
        return self.frame(self.lib.title(rel), body, '')

    def read(self, rel, page):
        real = self.lib.find(rel)
        if real.is_dir():
            raise NotFound
        if rel.endswith('.md'):
            if rel.startswith('1-emergency/') and not rel.endswith('INDEX.md'):
                return self.emergency(rel[12:-3])
            md = Markdown(self.link_for)
            body = md.render(real.read_text(encoding='utf-8', errors='replace'))
            title = next((t for lv, _, t in md.heads if lv == 1), self.lib.title(rel))
            return self.frame(title, f'{self.crumbs(rel)}{self.caution_box(rel)}<article class="src md book">{body}</article>', '')
        rel = self.lib.original(rel)
        p = self.lib.text_of(rel)
        if not p:
            raise NotFound
        page, text, prev, nxt, last = self.lib.page(p, page)
        if page > last or page < 1:
            raise NotFound
        u, title = f'/read/{q(rel)}', self.lib.title(rel)
        prose = ' prose' if rel.endswith(('.epub', '.html')) else ''
        turn = '<nav class="turn" aria-label="{}">' + (f'<a rel="prev" href="{u}?page={prev}">Page {prev}</a>' if prev else '<span></span>') + \
            (f'<a rel="next" href="{u}?page={nxt}">Page {nxt}</a>' if nxt else '<span></span>') + '</nav>'
        jump = (f'<form class="jump" action="{u}" method="get"><label for="page">Page</label> <input id="page" name="page" type="number" min="1" max="{last}" value="{page}"> '
                f'<span>of {last}</span> <button type="submit">Go</button></form>') if last > 1 else ''
        pdf = f'<a href="/file/{q(rel)}#page={page}">Open this page in the PDF</a>' if rel.endswith('.pdf') and self.lib.has(rel) else ''
        if rel.endswith('.epub'):
            pdf = f'<a href="/file/{q(rel)}">Save the EPUB with the drawings</a>'
        if rel.endswith('.txt'):
            pdf = self.in_archive(p)
        if text.strip():
            show = f'<pre class="page{prose}" tabindex="0">{E(text) if prose else columns(text)}</pre>'
        else:
            show = '<p class="note">This page has no text. It may be a picture or an empty page.</p>'
        body = f'''{self.crumbs(rel)}<h1 class="small"><a href="/doc/{q(rel)}">{E(title)}</a></h1>
{self.caution_box(rel)}
<div class="bar">{jump}{f"<p>{pdf}</p>" if pdf else ""}</div>
<p class="meta">Plain text, page {page}. Pictures are missing and tables can look wrong. Wide tables can be moved sideways.{" Check numbers in the PDF." if rel.endswith(".pdf") else ""}</p>
{show}
{turn.format("Turn the page") if prev or nxt else ""}'''
        return self.frame(f'{title}, page {page}', body, '', wide=True)

    def in_archive(self, p):
        """Collections: the PDF with pictures is inside a ZIM archive."""
        with open(p, 'rb') as f:
            m = re.search(r'^Original: (\S+) :: (\S+)$', f.read(3000).decode('utf-8', 'replace'), re.M)
        if not m:
            return ''
        book = self.kiwix.books.get(m[1]) if self.kiwix.up() else None
        if book and self.pub:
            return f'<a href="/a/{q(book)}/{q(urllib.parse.unquote(m[2]))}">Open the PDF with pictures</a>'
        return f'The PDF with pictures is inside the archive <code>{E(m[1])}</code>.'

    # ---- search
    def search(self, text, everything=False):
        """Emergency pages and manuals at once. The archives are slow, so the page fetches them group by group afterwards;
        everything=True puts them in right away, for browsers without the script."""
        text = text.strip()[:200]
        out = ['<h1>Search</h1>', self.search_form(text)]
        if not text:
            out.append('<p>Type two or three words, for example <a href="/search?q=boil+water">boil water</a> or <a href="/search?q=tourniquet">tourniquet</a>. Use English words.</p>'
                       f'<p>It looks in the emergency pages and the manuals{", then in the archives: {self.archive_kinds()}" if self.there("/archives") else ""}.</p>')
            return self.frame('Search', '\n'.join(out), '/search')
        r = self.lib.search(text)
        if r['error']:
            out.append(f'<p class="note" role="status">{E(r["error"])}</p>')
        em, later, docs, li = '', False, {}, []
        if r['emergency']:
            rows = [f'<li><h3><a href="{self.href(p)}">{E(self.lib.title(p))}</a></h3><p>{s}</p></li>' for p, _, s in r['emergency']]
            n = max(r['sure'], 3)                # pages with only one of the words are folded, never left out
            fold = f'<details><summary>Show {len(rows) - n} more with only part of your words</summary><ul role="list">{"".join(rows[n:])}</ul></details>' if len(rows) > n else ''
            em = f'<section class="hits em" id="em"><h2>Emergency pages</h2><ul role="list">{"".join(rows[:n])}</ul>{fold}</section>'
            w = words(text)
            # books go first only when they have every word, no emergency page has them all, and no title fits
            later = bool(r['documents']) and not r['urgent'] and not r['partial'] and len(w) > 1 and not self.lib.fits(w, [p for p, _, _ in r['emergency']])
        for rel, page, s in r['documents']:
            docs.setdefault(rel, []).append((page, s))
        for rel, hits in docs.items():
            rows, also = [], []
            for page, s in hits:
                main, txt = self.at_page(rel, page), f'/read/{q(rel)}?page={page}'
                if rel.endswith('.md'):
                    main = self.href(rel)
                if not main:
                    continue
                if rows:                         # only the best page with its words, the others as short links
                    also.append(f'<a href="{main}">{page}</a>')
                    continue
                alt = f' <a href="{txt}">Text</a>' if main.startswith('/file/') and self.lib.text_of(rel) else ''
                rows.append(f'<li><p class="acts"><a href="{main}">Page {page}</a>{alt}</p><p>{s}</p></li>')
            if rows:
                more = f'<p class="also">Also on page {" ".join(also)}</p>' if also else ''
                li.append(f'<li><h3><a href="{self.href(rel)}">{E(self.lib.title(rel))}</a></h3>{self.lib.tag(rel)}<ul role="list">{"".join(rows)}</ul>{more}</li>')
        archives = self.archive_groups(text, everything)
        jump = [(i, t) for i, t, there in (('em', f'Emergency pages ({len(r["emergency"])})', em), ('docs', f'Manuals ({len(li)})', li), ('archives', 'Archives', archives)) if there]
        if later:
            jump[0], jump[1] = jump[1], jump[0]
        if len(jump) > 1:
            out.append('<nav class="found" aria-label="Results on this page"><ul role="list">' + ''.join(f'<li><a href="#{i}">{t}</a></li>' for i, t in jump) + '</ul></nav>')
        lacks = self.not_searched(text) if archives else ''
        weak = not r['sure'] and r['partial'] and 'These may fit' in lacks        # nothing here fits well, but a missing part might: say so first
        if weak:
            out.append(lacks)
        if later:
            out.append('<p>The emergency pages have only part of your words. They are <a href="#em">further down</a>.</p>')
        else:
            out.append(em)
        if li:
            some = '<p>Few pages have all your words. Some of these have only part of them.</p>' if r['partial'] else ''
            rest = f'<details><summary>Show {len(li) - BOOKS} more</summary><ul role="list">{"".join(li[BOOKS:])}</ul></details>' if len(li) > BOOKS else ''
            out.append(f'<section class="hits" id="docs"><h2>Manuals and documents</h2>{some}<ul role="list">{"".join(li[:BOOKS])}</ul>{rest}</section>')
        if later:
            out.append(em)
        if not li and not em and not r['error']:
            out.append(f'<p class="note" role="status">Nothing found{" in the emergency pages and manuals" if archives else ""}. Try other or fewer words. Use English words.</p>')
        out.append(archives or f'<p class="next">This copy has no archives: no Wikipedia, no repair guides, no question sites. {MORE}</p>')
        if not weak:
            out.append(lacks)
        return self.frame(f'Search: {text}', '\n'.join(out), '/search')

    def not_searched(self, text):
        """The books and archives that this copy does not have. The ones that seem to fit the words are named first."""
        if not self.lib.lacks:
            return ''
        stem = lambda x: re.escape(x[:-1] if len(x) > 4 and x.endswith('s') else x)
        fit = [(t, a) for t, a in self.lib.lacks if any(re.search(r'(?i)\b' + stem(x), f'{t} {a}') for x in words(text))]
        rest = [t for t, a in self.lib.lacks if (t, a) not in fit]
        named = f'<p>These may fit your words: {"; ".join(f"<b>{E(t)}</b> ({E(a)})" if a else f"<b>{E(t)}</b>" for t, a in fit)}.</p>' if fit else ''
        more = f'<details><summary>{"The others" if fit else "Show them"}</summary><p>{", ".join(map(E, rest))}</p></details>' if rest else ''
        return f'<section class="lacks"><h2>Not in this copy</h2>{named or "<p>This copy leaves out some books and archives.</p>"}{more}<p>{MORE}</p></section>'

    def archive_kinds(self):
        """What the archives on this disk are about, in words, for the texts that name them."""
        names = ' '.join(b for _, rows in self.shelf() for b, *_ in rows)
        kinds = [t for t, k in (('Wikipedia', 'wikipedia_en_(?!medicine)'), ('medical sites', 'mdwiki|medlineplus|nhs|irp|wikipedia_en_medicine|zimgit-medicine'), ('repair guides', 'ifixit'),
                                ('how-to and energy guides', 'appropedia|energypedia|lowtech|cd3wd|zimgit|usda'), ('questions and answers', 'stackexchange'), ('textbooks', 'wikibooks'), ('maps', MAPS)) if re.search(k, names)]
        return ', '.join(kinds[:-1]) + ' and ' + kinds[-1] if len(kinds) > 1 else kinds[0] if kinds else 'big websites'

    def groups_here(self):
        """The groups of archives that the archive server has: [(key, name, [short names])]"""
        books = self.kiwix.books if self.kiwix.up() else {}
        return [(k, t, here) for k, t, names in ARCHIVE_TOPICS if (here := [b for b in names if b in books])]

    def archive_groups(self, text, everything=False):
        """The part of the search page about the archives, or '' if this copy has none."""
        if not self.there('/archives'):
            return ''
        groups, qs = self.groups_here(), urllib.parse.urlencode({'q': text})
        if not groups:
            if self.kiwix.up():
                return ''
            body = '<p class="note" role="status"><b>The archive server does not answer</b>, so the archives were not searched. <a href="/status">See what works right now</a>.</p>'
        elif everything:
            body = ''.join(self.archive_part(k, text) for k, _, _ in groups)
        else:
            body = (f'<p class="nojs"><a class="btn two" href="/search?{E(qs)}&amp;all=1#archives">Search the archives too</a></p>'
                    + ''.join(f'<div class="group-hits" data-from="/search?{E(qs)}&amp;part={k}"><h3 class="sub">{t}</h3><p class="note busy">Searching...</p></div>' for k, t, _ in groups))
        return f'<section class="hits" id="archives"><h2>Archives</h2>{body}</section>'

    @staticmethod
    def tidy(hits, once=True):
        """Pages in other languages and pages that only list other pages go last, and the same article from several archives stands there once."""
        best = {}
        for r in sorted(hits, key=lambda r: 2 * bool(FOREIGN.search(r[0])) + bool(LISTING.search(r[0]))):
            best.setdefault(r[0].lower() if once else r[1], r)
        return list(best.values())

    def silent(self):
        """Why the archive server gave no answer, and where to read what to do."""
        return (('It is slow or busy. Wikipedia can take a minute the first time.' if self.kiwix.listens() else '<b>The archive server has stopped.</b> Waiting does not help.')
                + ' <a href="/status">See what works</a>.')

    def archive_part(self, key, text):
        """The best few pages of one group of archives. The search page fetches this."""
        text = text.strip()[:200]
        name, names = next(((t, n) for k, t, n in self.groups_here() if k == key), ('', []))
        if not text or not names:
            raise NotFound
        rows, lost, books = [], False, self.kiwix.books
        big = [b for b in names if b.startswith(SLOW)]
        for b in big:
            found = self.kiwix.titles(books[b], text)
            lost |= found is None
            rows += [(t, f'/content/{books[b]}/{q(path)}', '', self.book_title(b)) for t, path in (found or [])[:BEST - 1]]
        rest = [b for b in names if b not in big]
        if rest:
            found = self.kiwix.search(rest, ' '.join(words(text)) or text)
            lost |= found is None
            rows += found or []
        best = self.tidy(rows)
        more = f'/archives?{E(urllib.parse.urlencode({"q": text, "topic": key}))}'
        out = f'<div class="group-hits"><h3 class="sub">{name}</h3>'
        if best:
            out += self.hit_list(best[:BEST])
        if lost:
            out += f'<p class="note">{"Part of this group" if best else "This group"} gave no answer. {self.silent()} <a href="{more}">Try it again</a></p>'
        elif best:
            out += f'<p><a href="{more}">More from this group<span class="hide">: {name}</span></a></p>'
        else:
            out += '<p class="meta">Nothing found here.</p>'
        return out + '</div>'

    # ---- archives
    phone = False                # the visitor uses a phone; set per request
    address = ''                 # of this website, as the visitor typed it; set per request
    local = False                # the visitor sits at this computer; set per request
    pub = None                   # address of the archive server for the visitor's browser; set per request

    def shelf(self):
        """All archives on the disk: [(folder, [(name in the archive server, file, title, about)])]"""
        out = []
        for d in ['3-knowledge/' + x for x in ('medical', 'practical', 'q-and-a', 'wikipedia', 'general')] + ['4-global/maps']:
            if self.lib.has(d):
                out.append((d, [(f.rsplit('/', 1)[-1][:-4], f, re.sub(r' \((?:[^()]*, )?(?:20\d\d[^()]*|undated)\)$', '', self.lib.title(f)), self.lib.about(f)) for f in self.lib.listing(d)[1] if f.endswith('.zim')]))
        return out

    def book_title(self, book):
        return next((v for k, v in NAMES.items() if book.startswith(k)), None) or next((t for _, rows in self.shelf() for b, _, t, _ in rows if b == book), None) or re.sub(r'_en.*|_mul.*', '', book)

    def book_of(self, name):
        """The full name of an archive, from the full name or the name without the date."""
        books = self.kiwix.books if self.kiwix.up() else {}
        return name if name in books.values() else books.get(name)

    def book_search(self, book, text='', label='Search in this archive'):
        return self.search_form(text, '/archives', f'<input type="hidden" name="book" value="{E(book)}">', label)

    def hit_list(self, hits, show_book=True):
        return '<ul role="list">' + ''.join(
            f'<li><h3><a href="/a/{q(urllib.parse.unquote(link[9:]))}">{E(t)}</a></h3>{f"""<p class="meta">{E(b or self.book_title(link.split("/")[2]))}</p>""" if show_book else ""}<p>{E(s)}</p></li>' for t, link, s, b in hits) + '</ul>'

    def archives(self, text='', topic='medical', book='', full=False):
        text = text.strip()[:200]
        base = self.kiwix.up()
        books = dict(self.kiwix.books) if base else {}
        topic = topic if topic in [t[0] for t in ARCHIVE_TOPICS] else 'medical'
        if book and base:
            book = self.book_of(book)
            if not book:
                raise NotFound
        if book and base:
            title = self.book_title(book)
            out = [f'{self.archive_crumbs(book, title)}<h1>Search in {E(title)}</h1>', self.book_search(book, text, 'Search words')]
            names, here = [re.sub(r'_\d{4}-\d\d[a-z]?$', '', book)], {'book': book}
        elif text:
            back = E(urllib.parse.urlencode({'q': text}))
            links = ''.join(f'<li><a href="/archives?{back}&amp;topic={k}"{" aria-current=page" if k == topic else ""}>{t}</a></li>' for k, t, _ in self.groups_here())
            out = [f'<nav class="crumbs" aria-label="Where you are"><ol role="list"><li><a href="/search?{back}">Search: {E(text)}</a></li></ol></nav>',
                   f'<h1>{next(t for k, t, _ in ARCHIVE_TOPICS if k == topic)}: all results</h1>', self.search_form(text)]
            out.append(f'<nav class="found" aria-label="Groups of archives"><ul role="list">{links}</ul></nav>' if links else '' if base else self.archive_help())
            names, here = next(([b for b in n if b in books] or n) for k, _, n in ARCHIVE_TOPICS if k == topic), {'topic': topic}
        else:
            out = ['<h1>Archives</h1><p class="lead">Offline copies: ' + self.archive_kinds() + '.</p>', '' if base else self.archive_help(), self.search_form()]
            names, here = [], {}
        if text and base:
            res = []
            single = books.get(names[0]) if names[0].startswith(SLOW) or here.get('book') else None
            if single:
                t = self.kiwix.titles(single, text)
                if t is None:
                    res.append(f'<p class="note" role="status">No titles yet. {self.silent()} Reload this page to try again.</p>')
                if t:
                    res.append('<ul role="list" class="titles">' + ''.join(f'<li><a href="/a/{q(single)}/{q(path)}">{E(name)}</a></li>' for name, path in t) + '</ul>')
            if single and names[0].startswith(SLOW) and not full:
                more = E(urllib.parse.urlencode({'q': text, **here, 'full': 1}))
                res.append(('' if res else '<p class="note" role="status">No page has a title like this.</p>') +
                           f'<p><a class="btn two" href="/archives?{more}#results">Search inside all pages</a></p><p class="meta">This can take 10 seconds or more.</p>')
            else:
                hits = self.kiwix.search(names, ' '.join(words(text)) or text)
                if hits is None:
                    direct = f'{self.pub}/search?' + urllib.parse.urlencode([('books.name', books.get(b, b)) for b in names] + [('pattern', text)])
                    res.append(f'<p class="note" role="status">No answer yet. {self.silent()} Try again in a minute, or <a href="{E(direct)}">search on the archive server itself</a>.</p>')
                elif hits:
                    res.append(('<h3 class="sub">Pages with these words</h3>' if res else '') + self.hit_list(self.tidy(hits, 'book' not in here), 'book' not in here))
                elif not res:
                    res.append(f'<p class="note" role="status">Nothing found. Try other or fewer words{"" if "book" in here else ", or another group"}.</p>')
            out.append(f'<section class="hits" id="results"><h2>Results for {E(text)}</h2>{"".join(res)}</section>')
        elif text:
            out.append('<p class="note" id="results" role="status">This search needs the archive server. The <a href="/search?' + E(urllib.parse.urlencode({'q': text})) + '">search of the manuals</a> works without it.</p>')
        if here:
            return self.frame(f'Search: {text}' if text else 'Search', '\n'.join(out), '/archives')
        out.append('<h2 class="all">All archives</h2>')
        for d, rows in self.shelf():
            li = []
            for b, f, title, about in rows:
                name = self.book_title(b)
                short = title.removeprefix(name + ': ')
                title, about = name, about or ('' if title == name or name.startswith('Q&A') else short[:1].upper() + short[1:])
                real = self.lib.has(f)
                size = human(real.stat().st_size) if real else ''
                if b in books.values():
                    pic = f'<img src="/icon/{q(b)}" alt="" width="48" height="48" loading="lazy">' if b in self.kiwix.icons else icons.draw('globe')
                    li.append(f'<li><a class="ic" href="/a/{q(b)}/">{pic}<strong>{E(title)}</strong><span>{E(about)}</span><span class="size">{size}</span></a></li>')
                else:
                    li.append(f'<li class="off"><strong>{E(title)}</strong><span>{E(about)}</span><span class="size">{size}, <code>{E(f)}</code></span></li>')
            out.append(f'<section class="part"><h3 id="{d.rsplit("/", 1)[-1]}">{E(self.folder_name(d))}</h3><ul class="tiles shelf" role="list">{"".join(li)}</ul></section>')
        if self.lib.has('3-knowledge/collections-text'):
            out.append(f'<section class="part"><h3>Extra collections</h3><p>{SECTIONS["3-knowledge/collections-text"][1]} <a href="/browse/3-knowledge/collections-text">Browse them here</a>. They need no archive server.</p></section>')
        return self.frame('Archives', '\n'.join(out), '/archives', wide=True)

    @staticmethod
    def archive_crumbs(book, title, link=True):
        last = f'<li><a href="/a/{q(book)}/">{E(title)}</a></li>' if link else ''
        return f'<nav class="crumbs" aria-label="Where you are"><ol role="list"><li><a href="/archives">Archives</a></li>{last}</ol></nav>'

    def special_book(self, book):
        """Start page of the archives that are no collection of web pages."""
        title = self.book_title(book)
        about = next((a for _, rows in self.shelf() for b, _, _, a in rows if b == book), '')
        if book.startswith(MAPS):
            act = f'<p class="btns"><a class="btn" href="{E(self.pub)}/content/{q(book)}/">Open the map</a></p><p>The map opens on its own page. Use the Back button to return.</p>'
        else:
            texts = '3-knowledge/collections-text/' + re.sub(r'_en.*', '', book)
            texts = next((x for x in (texts, texts.replace('zimgit-', ''), '3-knowledge/collections-text/' + re.sub(r'_\d{4}-\d\d[a-z]?$', '', book)) if self.lib.has(x)), None)
            act = (f'<p class="btns"><a class="btn" href="/browse/{q(texts)}">Show the guides</a></p><p>Each guide opens as text, with a link to the PDF with pictures.</p>' if texts else
                   f'<p class="btns"><a class="btn" href="{E(self.pub)}/content/{q(book)}/">Open the list</a></p>')
        return self.frame(title, f'{self.archive_crumbs(book, title, False)}<h1>{E(title)}</h1><p class="lead">{E(about)}</p>{act}', '/archives')

    def archive_article(self, book, path, raw):
        """A page of an archive in the style of this site."""
        with self.kiwix.pages:
            page = reader.Page(raw, book, path)
        name = self.book_title(book)
        short = '<p class="note">This is only the introduction. This copy of the library has whole Wikipedia articles only for the most-read ones.</p>\n' if book.startswith(MINI) and path else ''
        toc = side = ''
        if len(page.toc) > 2:
            toc, side = self.on_page(''.join(f'<li><a href="#{E(i)}">{E(t)}</a></li>' for i, t in page.toc[:80]))
        body = page.body if re.search(r'\w|<img', re.sub(r'<(?!img)[^>]*>', '', page.body)) else '<p class="note">This page has no text that can be shown here.</p>'
        return self.frame(page.title, f'''<div class="reader{" two" if side else ""}"><div class="text">{self.archive_crumbs(book, name)}
{self.book_search(book)}
<h1>{E(page.title)}</h1>
{short}{toc}
<article class="art">{body}</article>
<p class="meta end">From the archive {E(name)}. Something missing? <a href="{E(self.pub)}/content/{q(book)}/{q(path)}">Open the original page</a>.</p></div>{side}</div>''', '/archives', wide=True)

    def archive_help(self):
        reader = '<a href="/browse/5-software/kiwix-readers">Kiwix reader</a>' if self.lib.has('5-software/kiwix-readers') else 'Kiwix reader'
        return f'''<div class="note" role="status"><p><b>The archive server does not answer.</b> The emergency pages, manuals and their search still work.</p>
<p><a href="/status">What to do</a></p>
<p>To open an archive without the server: install a {reader}, then open the <code>.zim</code> file with it. The file names are in the list below.</p></div>'''

    # ---- AI and help
    AI_CAUTION = '''<div class="caution"><p><b>The AI can be confidently wrong.</b> In an emergency use <a href="/">the emergency pages</a>.</p>
<p>Never act on an AI answer alone for medicine, doses, bleach, water, wild plants, mushrooms, wounds, gas, electricity or canning.</p></div>'''

    def has_ai(self):
        """An AI program and a model on this disk."""
        d = self.lib.root / '5-software/ai'
        return any(d.glob('koboldcpp*')) and any(d.glob('models/*.gguf'))

    def ai_known(self):
        """Is there an AI for this library at all, on or off?"""
        return self.desk.ready() and bool(self.lib.ais or self.wire.key or self.desk.found or self.has_ai())

    THINKING = (('off', 'Off (fastest)'), ('low', 'Low'), ('high', 'High (slow)'), ('xhigh', 'Extra high (very slow)'))
    STYLES = (('helper', 'Helper: talks like a person'), ('strict', 'Strict: only the library'))

    def ask_form(self, text='', chat='', style='helper', label='Your question', rows=3, busy=False, temp=False):
        """The box for a question. The last thinking level is remembered for everybody, the way of answering for each chat."""
        def tick(name, title, on):
            return f'<label class="tick"><input type="checkbox" name="{name}" value="1"{" checked" if on else ""}><span>{title}</span></label>'
        def pick(name, title, choices, now):
            return f'<label><span>{title}</span> <select name="{name}">' + ''.join(f'<option value="{k}"{" selected" if k == now else ""}>{v}</option>' for k, v in choices) + '</select></label>'
        return f'''<form class="ask" action="/ai" method="post"{" hidden" if busy else ""}><label class="hide" for="question">{label}</label>
<textarea id="question" name="question" placeholder="{label}" rows="{rows}" maxlength="{askai.MAX_QUESTION}" required>{E(text)}</textarea>
<div class="ticks">{tick("plain", "Plain AI", style == "plain")}{"" if chat else tick("temp", "Temporary chat", temp)}</div>
<div class="how">{pick("style", "Answer", self.STYLES, style)}{pick("level", "Thinking", self.THINKING, self.desk.chats.last("level", "low"))}<button type="submit">{icons.draw("send")}Ask</button></div>
<input type="hidden" name="token" value="{self.desk.token}"><input type="hidden" name="chat" value="{E(chat)}">{'<input type="hidden" name="temp" value="1">' if chat and temp else ""}</form>'''

    def button(self, to, text, css='btn two', more=''):
        return f'<form class="stop" action="/ai{"/" + to if to else ""}" method="post"><input type="hidden" name="token" value="{self.desk.token}">{more}<button class="{css}" type="submit">{text}</button></form>'

    def ai_state(self, fresh=False):
        """-> (on | loading | off | none, title, why, what to do as HTML)"""
        w, name = self.wire, E(self.wire.name)
        if not self.desk.ready():
            return 'none', 'Asking is not possible here.', 'It needs the folder <code>5-software/ai/tools</code>, which is not in this copy of the library.', ''
        on = self.desk.ai(fresh)
        if on:
            where = f'on the computer {name}' if on == askai.LINK else 'on the computer with this website' if urllib.parse.urlsplit(on).hostname in LOOPBACK else 'on another computer in your home network'
            return 'on', 'The AI is on.', f'It runs {where}.', ''
        if w.alive():
            return 'loading', 'The AI is still loading.', f'The computer {name} is connected. Loading can take several minutes. Then reload this page.', ''
        steps = '<ol><li>{}Close games and other heavy programs.</li><li>Open a terminal in {} library folder and run <code>bash start.sh</code>.{}</li><li>Wait. Loading can take several minutes. Then reload this page.</li></ol>'
        if w.key:
            return 'off', 'The AI is off.', f'It runs on the computer {name}, which is not connected now.', steps.format(f'Go to the computer <b>{name}</b>. ', 'its', ' It remembers what to do.')
        if self.has_ai():
            return 'off', 'The AI is off.', 'It is in this copy of the library, but it is not running.', steps.format('', 'the', '')
        if self.lib.ais:
            return 'off', 'The AI is off.', 'It runs on another computer. That computer must be on, with the AI started. Its address is in <code>settings.json</code>.', ''
        return 'none', 'The AI is off.', 'This copy of the library has none.', f'<p><b>This copy has no AI.</b> {MORE}</p>'

    def ai_page(self, problem='', text='', style='helper', temp=False):
        state, head, why, how = self.ai_state()
        note = f'<p class="note" role="alert"><b>{E(problem)}</b></p>' if problem else ''
        note += ''.join(f'<p class="note" role="alert"><b>Needs repair:</b> {E(x)}</p>' for x in self.lib.problems)
        if state == 'on':
            body = f'''{note}{self.ask_form(text, style=style, temp=temp)}
<p class="meta"><b>Plain AI:</b> just the AI. No library, no instructions, nothing is checked. <b>Temporary chat:</b> it is not saved, and deleted when you leave it.</p>{self.AI_CAUTION}
<p class="meta">{head} {why} It looks in the library first and shows its sources. An answer takes a few minutes. You can leave this page and come back.</p>
<p class="meta">{self.who_reads()}</p>'''
        else:
            how = f'<h2>How to {"add an AI" if state == "none" else "start the AI"}</h2>{how}' if how else ''
            body = f'''{note}<div class="note" role="status"><p><b>{head}</b> {why}</p></div>
<h2>Search without the AI</h2>{self.search_form(text, ai=False)}{how}{self.AI_CAUTION}'''
        guide = '<p><a href="/read/AI-GUIDE.md">More about the AI</a></p>' if self.lib.has('AI-GUIDE.md') else ''
        return self.beside('Ask the AI', f'{self.all_chats()}<div class="hero"><h1>Ask the AI</h1></div>{body}{self.other_ai() if self.desk.ready() else ""}{guide}')

    # ---- chats
    def who_reads(self):
        c = self.desk.chats
        if c.kept:
            return 'Chats are saved on the computer with this website until somebody deletes them. ' + ('Everybody who can open this website can read, rename and delete them.' if self.public else 'Everybody who uses this computer can read them.')
        return 'Chats are not saved here. They are forgotten after an hour, or when the website restarts.' + (' It has no folder it may write to: start it with <code>--state FOLDER</code>.' if c.on else '')

    @staticmethod
    def day(when):
        n = (datetime.date.today() - datetime.date.fromtimestamp(when)).days
        return 'Today' if n <= 0 else 'Yesterday' if n == 1 else f'{n} days ago' if n < 7 else time.strftime('%d %b %Y', time.localtime(when)).lstrip('0')

    def chat_list(self, now='', most=1000):
        """Links to all chats, under the day they were last used."""
        out, day = [], ''
        for c in self.desk.chats.list()[:most]:
            if self.day(c['changed']) != day:
                day = self.day(c['changed'])
                out.append(('</ul>' if out else '') + f'<h3>{day}</h3><ul role="list">')
            here = ' aria-current="page"' if c['id'] == now else ''
            out.append(f'<li><a href="/ai/chat/{c["id"]}"{here}>{E(c["title"])}</a></li>')
        return ''.join(out) + ('</ul>' if out else '')

    def all_chats(self):
        """On small screens the list is a page of its own."""
        n = len(self.desk.chats.list())
        return f'<p class="allchats"><a class="btn two" href="/ai/chats">{icons.draw("chat")}All chats ({n})</a></p>' if n else ''

    def beside(self, title, body, now='', foot=True):
        """A page about the AI. On wide screens the chats stand under the menu."""
        list_, new = self.chat_list(now, 60), f'<a class="btn two" href="/ai">{icons.draw("plus")}New chat</a>'
        more = '<p><a href="/ai/chats">All chats</a></p>' if len(self.desk.chats.list()) > 60 else ''
        return self.frame(title, body, '/ai', side=f'<nav class="chats" aria-label="Chats">{new}{list_}{more}</nav>' if list_ else '', foot=foot)

    def chats_page(self):
        return self.frame('All chats', f'<h1>All chats</h1><p><a class="btn" href="/ai">{icons.draw("plus")}New chat</a></p><nav class="chats own" aria-label="Chats">{self.chat_list() or "<p>There are no saved chats.</p>"}</nav><p class="meta">{self.who_reads()}</p>', '/ai')

    def chat_page(self, c, problem='', text='', style='', view=''):
        """One chat: what was said, and the box for the next question below. view: the number of this page, for a temporary chat."""
        store = self.desk.of(c['id'])
        here, temp = store.messages(c['id']), store is self.desk.temp
        job, i = self.desk.running(c['id']), c['id']
        said = ''.join(f'<div class="you" id="m{m["n"]}"><p>{"<br>".join(E(x) for x in m["text"].split(chr(10)))}</p></div>' if m['who'] == 'you' else self.ai_part(m, job, m is here[-1]) for m in here)
        stop = self.button(f'chat/{i}/stop', 'Stop') if job else ''
        note = f'<p class="note" role="alert"><b>{E(problem)}</b></p>' if problem else ''
        if self.desk.ai() or job:
            box = self.ask_form(text, i, style or c['style'], 'Next question' if here else 'Your question', 2, bool(job), temp)
        else:
            box = f'<p class="note"><b>{self.ai_state()[1]}</b> You can still read this chat. <a href="/ai">How to start the AI</a></p>'
        token = f'<input type="hidden" name="token" value="{self.desk.token}">'
        change = f'''<details class="change"><summary>Rename or delete</summary>
<form action="/ai/chat/{i}/rename" method="post">{token}<label for="title">New name</label> <input id="title" name="title" maxlength="80" value="{E(c["title"])}" required> <button class="btn two" type="submit">Rename</button></form>
<p>Deleting removes this chat for everybody. It cannot be brought back here.</p><form action="/ai/chat/{i}/delete" method="post">{token}<button class="btn two danger" type="submit">Delete this chat</button></form></details>''' if store.kept else self.button(f'chat/{i}/delete', 'Delete now') if temp else ''
        first = '<p class="note temp">This chat is not saved. It is deleted when you leave this page, at the latest after an hour without use.</p>' if temp else ''
        hint = 'Plain AI: it did not look in the library, and nothing was checked.' if here and here[-1]['style'] == 'plain' else 'Open the source before you use a dose, bleach, gas, a wild plant or a mushroom.'
        return self.beside(c['title'], f'''{'<noscript><meta http-equiv="refresh" content="5"></noscript>' if job else ''}<div class="chat"{f' data-view="{E(view)}"' if view else ''}><p class="allchats"><a class="btn two" href="/ai">{icons.draw("plus")}New chat</a> <a class="btn two" href="/ai/chats">{icons.draw("chat")}All chats</a></p>
<div class="head"><h1>{E(c["title"])}</h1>{change}</div>
{first}<div class="said">{said}</div>
<p class="meta">{hint}</p>
<div class="box">{note}{stop}{box}<p class="meta">The AI can be confidently wrong. In danger use <a href="/">the emergency pages</a>.</p></div></div>''', i, foot=False)

    def other_ai(self):
        """The part of the page about an AI on another computer."""
        w = self.wire
        if w.key:
            how = self.button('disconnect', 'Disconnect it') if self.local else f'<p>To end this or to use another computer: on {E(w.name)}, run <code>bash start.sh lend --forget</code>. Is that computer gone? Then delete the file <code>{E(str(w.file))}</code> on the computer with this website and restart the website.</p>'
            lost = '' if w.kept else '<p class="note"><b>This website cannot save the connection.</b> After a restart you need a new code. Start it with <code>--state FOLDER</code> and a folder it may write to.</p>'
            return f'<h2>The AI computer</h2><p>{E(w.name)} is connected since {E(w.since)}.</p>{lost}{how}'
        if self.public:
            return f'<h2>AI on another computer</h2><p>Do you have a stronger PC at home? It can answer the questions for this website. You connect it once, with a code.</p>{self.button("connect", "Connect an AI computer", "btn")}'
        return '<h2>AI on another computer</h2><p>A stronger PC at home can answer the questions for this website. For that, this website must be open to your home network: stop it, run <code>bash start.sh --ask</code> and choose 2.</p>'

    def connect_page(self, view):
        w = self.wire
        if w.key:
            return self.frame('Connected', f'<h1>Connected</h1><p class="lead">{E(w.name)} now answers the questions for this website. You will not need a code again.</p><p>The AI there may still need a few minutes to load.</p><p class="btns"><a class="btn" href="/ai">Ask the AI</a></p>', '/ai')
        left = int(w.until - time.monotonic())
        if not w.code or left <= 0 or not secrets.compare_digest(view.encode(), w.view.encode()):
            return self.frame('Connect an AI computer', f'<h1>Connect an AI computer</h1><p>The code is used up or too old.</p>{self.button("connect", "Show a new code", "btn")}', '/ai')
        address = self.seen_at()
        return self.frame('Connect an AI computer', f'''<meta http-equiv="refresh" content="5"><h1>Connect an AI computer</h1>
<p class="lead">Your code:</p><p class="code" aria-label="Code {" ".join(w.code)}">{w.code[:3]} {w.code[3:]}</p>
<p class="meta">Valid for {max(1, round(left / 60))} more minutes. This page notices by itself when the computer is connected.</p>
<h2>On the computer with the AI</h2><ol>
<li>It needs its own copy of this library, with an AI in it.</li>
<li>Open a terminal in its library folder and run <code>bash start.sh</code>. Choose <b>3) Lend its AI</b>.</li>
<li>It looks for this website by itself. If it does not find it, type this address: <code>{E(address)}</code></li>
<li>Type the code.</li></ol>
<p>Do this in your own home network, not in a public Wi-Fi.</p>''', '/ai')

    def source_link(self, where):
        p = askai.place(where)
        if p and p[0] == 'archive':
            return f'/a/{q(p[1])}/{q(p[2])}', self.book_title(p[1])
        if p and self.lib.has(p[1]):
            page = f'page {p[2]}' if p[2] else ''
            return (self.href(p[1]) if p[1].endswith('.md') else self.at_page(p[1], p[2] or 1) or self.href(p[1])), page
        return None, where

    def near(self, job):
        """The one or two emergency pages that fit a question. The AI needs a minute or more, these are there at once."""
        if job.near is None:
            job.near = [p for p in (urgent.pages(job.question) if urgent else []) if self.lib.has(p)][:2]
        return job.near

    def ai_part(self, m, job=None, last=False):
        """One answer. The newest one changes while the AI works."""
        live = job and job.n == m['n']
        st = job.state if live else m['state']
        steps, text, sources, problems = (list(job.steps), job.answer, list(job.sources), job.problems) if live else (m['steps'], m['text'], m['sources'], m['problems'])
        n = self.desk.place(job) if live and st == 'waiting' else 0
        now = {'waiting': f'Waiting. {n} question{"" if n == 1 else "s"} before yours.', 'looking': 'Looking in the library...', 'thinking': 'Thinking...' if m['style'] == 'plain' else 'Reading the sources and thinking...', 'writing': 'Writing...',
               'again': 'An amount was not in the library pages. Writing it once more...', 'stopped': 'Stopped.', 'cut': 'The website was restarted before this answer was finished.', 'done': '',
               'gone': 'The AI stopped answering. It may have been closed, or the computer went to sleep.'}.get(st, 'Something went wrong.')
        out = [f'<div class="ai" id="m{m["n"]}">' if not live else f'<div class="ai" id="job" data-n="{m["n"]}" aria-live="off">']
        if now:
            secs = int(time.monotonic() - (job.started or job.made)) if live else 0
            retry = self.button('', 'Ask again', more=f'<input type="hidden" name="chat" value="{m["chat"]}"><input type="hidden" name="again" value="{m["n"]}">') if last and not live else ''
            out.append(f'<div class="note{" busy" if live else ""}"><b>{E(now)}</b>{f" {secs // 60}:{secs % 60:02d}" if live else ""}{retry}</div>')
        if steps and not text:
            out.append('<ul class="did">' + ''.join(f'<li>{E(x)}</li>' for x in steps[-8:]) + '</ul>')
        if live and not text and (near := self.near(job)):
            out.append('<div class="note now"><b>Is it urgent? Do not wait for the AI.</b> Read now: ' + ' '.join(f'<a class="btn two" href="{self.href(p)}">{E(self.lib.title(p))}</a>' for p in near) + '</div>')
        links, li = [], []
        for i, (title, where) in enumerate(sources, 1):
            u, more = self.source_link(where)
            p = askai.place(where)
            title = self.lib.title(p[1]) if p and p[0] == 'doc' and self.lib.has(p[1]) else re.sub(r' \[[\w.-]+\]$', '', title)
            links.append(u)
            li.append(f'<li><b>[{i}]</b> ' + (f'<a href="{E(u)}">{E(title)}</a>' if u else E(title)) + (f' <span class="meta">{E(more)}</span>' if more else '') + '</li>')
        if text:
            out.append(f'<div class="answer art">{askai.show(text, links)}</div>')
        if problems and not live:
            red = any(x.startswith('Do not use') for x in problems)
            out.append(f'<div class="caution{" red" if red else ""}"><p><b>Check these before you rely on them</b></p><ul>' + ''.join(f'<li>{E(x)}</li>' for x in problems) + '</ul></div>')
        if li and text:
            out.append(f'<details class="src"><summary>Sources ({len(li)})</summary><ul class="from" role="list">{"".join(li)}</ul></details>')
        return ''.join(out) + '</div>'

    # ---- what works right now
    def seen_at(self):
        """The address of this website for other devices at home."""
        near = home.home_addresses() if self.local else []
        return f'http://{near[0]}:{urllib.parse.urlsplit(self.address).port or 80}' if near else self.address      # 127.0.0.1 would be of no use there

    def status(self):
        """One page that says in plain words what works, what does not, and what to do."""
        words_ = {'on': 'Works', 'loading': 'Loading', 'part': 'Works in part', 'off': 'Off', 'none': 'Not in this copy', 'bad': 'Needs repair'}
        rows = [('bad', 'Settings', E(x), '') for x in self.lib.problems]
        pages = len(self.lib.emergencies())
        rows.append(('on', 'Emergency pages', f'{pages} pages. They need nothing else.', '') if pages else ('bad', 'Emergency pages', 'The folder <code>1-emergency</code> is empty.', f'<p>{MORE}</p>'))
        rows.append(('on', 'Manuals and their search', 'You can read and search them.', '') if self.lib.index_works() else
                    ('bad', 'Manuals and their search', 'The search index is missing or damaged. The manuals can still be opened, and the emergency pages are still searched.', '<p>Open a terminal in the library folder and run <code>bash 5-software/builder/build.sh --update</code>. It makes a new index and needs no internet.</p>'))
        rows += [self.archive_state(), ('', 'AI', '', '')]
        state, _, why, how = self.ai_state(fresh=True)
        rows[-1] = (state, 'AI', why, how + ('<p><a href="/ai">Ask the AI</a></p>' if state == 'on' else ''))
        rows.append(('on', 'Phones and other computers', f'In the same Wi-Fi, type this address in the browser: <code>{E(self.seen_at())}</code>', '') if self.public else
                    ('off', 'Phones and other computers', 'Only this computer can open the library right now.', '<p><a href="/help#phone">How to open it for everyone at home</a></p>'))
        bad = sum(r[0] in ('bad', 'part') for r in rows)
        off = [r[1] for r in rows if r[0] == 'off' and not r[1].startswith('Phones')]
        lead = ('Something needs repair. The rest can be used.' if bad else f'The emergency pages and manuals work. Off right now: {", ".join(off)}.' if off else 'Everything in this copy works.')
        li = ''.join(f'<li class="{k}"><p class="state">{words_[k]}</p><div><h2>{t}</h2><p>{why}</p>{how}</div></li>' for k, t, why, how in rows)
        have, miss = [t for t, h in self.lib.parts if h], [t for t, h in self.lib.parts if not h]
        ul = lambda x: '<ul>' + ''.join(f'<li>{E(i)}</li>' for i in x) + '</ul>'
        copy = (f'<h2 id="copy">What is in this copy</h2>{ul(have)}' + (f'<h3>Not in this copy</h3>{ul(miss)}<p>{MORE}</p>' if miss else '')) if self.lib.parts else ''
        return self.frame('What works', f'<h1>What works right now</h1><p class="lead">{lead}</p><ul class="states" role="list">{li}</ul><p class="btns"><a class="btn two" href="/status">Check again</a></p>{copy}', '/status')

    def archive_state(self):
        disk = [(b, f) for _, rows in self.shelf() for b, f, _, _ in rows if self.lib.has(f)]
        title = 'Archives'
        if not disk:
            return 'none', title, 'This copy has no archives.', f'<p>{MORE}</p>'
        if not self.kiwix.check():
            start = ('<p>On the computer with this website: c' if self.public and not self.local else '<p>C') + 'lose the website with Ctrl+C, open a terminal in the library folder and run <code>bash start.sh</code>. It starts the archives too. If you run your own archive server (kiwix-serve), start that one again.</p>'
            return 'off', title, f'{len(disk)} are on the disk, but the archive server does not answer. It is a second program that opens them.', start
        lost = [f for b, f in disk if b not in self.kiwix.books.values()]
        if lost:
            return 'part', title, f'{len(disk) - len(lost)} of {len(disk)} can be opened. The archive server does not show these:', '<ul>' + ''.join(f'<li><code>{E(f)}</code></li>' for f in lost) + '</ul><p>Start the archive server again. If it stays like this, the file may be damaged: delete that file and run <code>bash 5-software/builder/build.sh</code>. It downloads it again.</p>'
        groups = self.groups_here()
        names, state = {k: t for k, t, _ in groups}, self.kiwix.probe([(k, b) for k, _, b in groups], 6)
        bad, slow = [names[k] for k in names if state[k] == 'bad'], [names[k] for k in names if state[k] == 'slow']
        if bad:
            return 'part', title, f'{len(disk)} can be opened, but the search does not work in: {", ".join(bad)}.', '<p>Start the archive server again. Until then, open one archive on the page <a href="/archives">Archives</a> and search there.</p>'
        if slow:
            return 'on', title, f'{len(disk)} can be opened. The search in {", ".join(slow)} has not answered yet. The first search after a start can take a minute.', '<p>Check again in a minute.</p>'
        return 'on', title, f'{len(disk)} can be opened and searched. A test search just worked.' if len(disk) > 1 else 'It can be opened and searched. A test search just worked.', ''

    def help(self):
        links = ''.join(f'<li><a href="/read/{f}">{t}</a></li>' for f, t in (('START-HERE.md', 'START HERE: the guide for this disk'), ('FILES.md', 'Every file and what it is'), ('AI-GUIDE.md', 'Asking the AI')) if self.lib.has(f))
        bad = ''.join(f'<p class="note" role="alert"><b>Needs repair:</b> {E(x)}</p>' for x in self.lib.problems)
        phone = f'''<p>Every phone and computer in your Wi-Fi can open this library. Type this address in its browser:</p><p><code>{E(self.seen_at())}</code></p>''' if self.public else '''<p>Right now only this computer can open the library. To use it on a phone in the same Wi-Fi:</p><ol>
<li>Stop the website: press Ctrl+C in the window where it runs.</li>
<li>Open a terminal in the library folder and run <code>bash start.sh --ask</code>. Choose <b>2, the library for everyone at home</b>.</li>
<li>It shows an address. Type it in the browser of the phone.</li></ol>
<p>Everyone in the same network can then read the library, also your notes in START HERE. Do not do this in a public Wi-Fi.</p>'''
        where = '' if self.public else f'<p>The library folder on this PC: <code>{E(str(self.lib.root))}</code></p>'
        zoom = 'Spread two fingers on the screen, or make the text bigger in the menu of the browser.' if self.phone else 'Press Ctrl and + or Ctrl and -. On a Mac: Cmd.'
        then = f', then the archives ({self.archive_kinds()})' if self.there('/archives') else ''
        paper = len(self.lib.emergencies())
        ask = f'<h2>Asking the AI</h2><p><a href="/ai">Ask in normal words</a> and ask on in the same chat. <b>Helper</b> talks like a person and says what is not from the library. <b>Strict</b> only uses the library. <b>Plain AI</b> does not look in the library, and nothing is checked. {self.who_reads()} A <b>temporary chat</b> is not saved, and deleted when you leave it.</p>\n' if self.ai_known() else ''
        return self.frame('Help', f'''<h1>Help</h1>{bad}
<h2>Something does not work?</h2>
<p><a href="/status">What works right now</a> tests everything, says what is off and what to do. It also lists what is in this copy.</p>
<h2>Searching</h2>
<p>There is one search for everything. Emergency pages come first, then the manuals{then}. Two or three English words work best.</p>
{ask}<h2>Reading</h2><ul>
<li><b>Text too small or too big?</b> {zoom}</li>
<li><b>Colours and a dark screen:</b> the two round buttons in the menu. The first one opens a list of colours. A dark screen saves battery on many phones.</li>
<li><b>Back:</b> the Back button of the browser takes you back from a PDF.</li>
<li><b>A PDF does not open?</b> Choose "Read as text".</li></ul>
<h2>What the marks mean</h2><ul>
<li><b>Numbers like [1: p. 257]</b> show where a sentence comes from: source 1, page 257 of the PDF. Select one to check it. A phone shows the text of that page, a PC shows the PDF.</li>
<li><b>A yellow box</b> above a book says what is wrong with it, for example that it is old. Read it first.</li>
<li><b>Mixed quality</b> means: nobody has checked this text. Trust the emergency pages and the manuals more.</li></ul>
<h2>On paper</h2>
<p><a href="/print">Print the emergency pages</a>. It is one document with all {paper} pages, about 45 sheets of A4 if you print on one side. A single page has its own print button.</p>
<h2 id="phone">On a phone</h2>{phone}
<h2>More</h2><ul>{links}</ul>{where}''', '/help')

    def error(self, code, title, text):
        return self.frame(title, f'<h1>{E(title)}</h1><p class="lead">{E(text)}</p><p><a href="/">Go to the emergency pages</a> or <a href="/search">search</a>.</p>', '')


# ---------------------------------------------------------------- the web server
class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    server_version = 'Library'
    sys_version = ''
    site = None
    quiet = False
    hosts = frozenset(LOOPBACK)

    def setup(self):
        self.timeout = HEADER_SECONDS
        super().setup()
        self.server.waiting[self.connection] = time.monotonic() + HEADER_SECONDS

    def handle(self):
        try:
            super().handle()
        except (ConnectionError, TimeoutError, socket.timeout, OSError):
            pass                            # the visitor went away

    def log_message(self, fmt, *args):
        pass

    def log_request(self, code='-', size='-'):
        if not self.quiet:
            line = urllib.parse.quote(self.path.split('?')[0][:200], safe='/%')    # without the search words
            print(f'{time.strftime("%Y-%m-%d %H:%M:%S")} {self.client_address[0]} {self.command or "-"} {line} {int(code) if str(code).isdigit() else code}', file=sys.stderr, flush=True)

    # ---- answers
    def start(self, code, kind, length, extra=(), csp=CSP):
        self.close_connection = True
        self.send_response(code)
        h = {'Content-Type': kind, 'Content-Length': str(length), 'Connection': 'close', 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer',
             'Cross-Origin-Resource-Policy': 'same-origin', 'X-Frame-Options': 'DENY', 'Cache-Control': 'no-cache', 'Vary': 'User-Agent'}
        if csp:
            h['Content-Security-Policy'] = csp
        h.update(extra)
        if code == 304:
            del h['Content-Length']
        for k, v in h.items():
            self.send_header(k, v)
        self.end_headers()

    def html(self, text, code=200, extra=()):
        data = text.encode('utf-8', 'replace')
        self.start(code, 'text/html; charset=utf-8', len(data), extra)
        if self.command != 'HEAD':
            self.wfile.write(data)

    def send_error(self, code, message=None, explain=None):
        """Also used by http.server itself for broken requests."""
        self.command = getattr(self, 'command', None) or 'GET'
        self.path = getattr(self, 'path', None) or '/'
        data = f'{int(code)} {message or "Error"}\n'.encode('ascii', 'replace')
        extra = {'Allow': 'GET, HEAD'} if int(code) in (405, 501) else {}
        try:
            self.start(int(code), 'text/plain; charset=utf-8', len(data), extra)
            if self.command != 'HEAD':
                self.wfile.write(data)
        except OSError:
            pass

    def file(self, p, name, kind, save=False, csp=CSP):
        with open(p, 'rb') as f:
            st = os.fstat(f.fileno())
            size, tag = st.st_size, f'"{st.st_mtime_ns:x}-{st.st_size:x}"'
            extra = {'ETag': tag, 'Accept-Ranges': 'bytes', 'Last-Modified': self.date_time_string(int(st.st_mtime))}
            if save:
                extra['Content-Disposition'] = "attachment; filename*=UTF-8''" + urllib.parse.quote(name, safe='')
            seen = self.headers.get('If-None-Match', '')
            if seen and (seen.strip() == '*' or tag in [x.strip().removeprefix('W/') for x in seen.split(',')]):
                return self.start(304, kind, 0, extra, csp)
            code, first, last = 200, 0, size - 1
            rng = self.headers.get('Range', '')
            if rng and self.headers.get('If-Range', tag) == tag:
                m = re.fullmatch(r'\s*bytes\s*=\s*([0-9]{0,18})\s*-\s*([0-9]{0,18})\s*', rng)
                if m and (m[1] or m[2]):        # several ranges at once: the whole file is a correct answer
                    if m[1]:
                        first, last = int(m[1]), min(int(m[2]) if m[2] else size - 1, size - 1)
                        bad = first >= size
                        if not bad and m[2] and int(m[2]) < first:
                            first, last, m = 0, size - 1, None      # not a valid range: ignore it
                    else:
                        first, bad = max(0, size - int(m[2])), int(m[2]) == 0 or size == 0
                    if bad:
                        extra['Content-Range'] = f'bytes */{size}'
                        return self.start(416, kind, 0, extra, csp)
                    if m:
                        code = 206
                        extra['Content-Range'] = f'bytes {first}-{last}/{size}'
            left = last - first + 1
            self.start(code, kind, left, extra, csp)
            if self.command == 'HEAD':
                return None
            self.connection.settimeout(STALL_SECONDS)
            f.seek(first)
            while left > 0:
                data = f.read(min(CHUNK, left))
                if not data:
                    break
                self.wfile.write(data)
                left -= len(data)
        return None

    # ---- requests
    def host_name(self):
        """The host the visitor used, if it is one of ours. Stops DNS rebinding."""
        got = self.headers.get_all('Host') or [] if self.headers else []        # very old programs send no headers at all
        if len(got) != 1:
            return None
        m = re.fullmatch(r'(\[[0-9a-fA-F:.]+\]|[A-Za-z0-9._-]+)(?::[0-9]{1,5})?', got[0].strip())
        name = m[1].strip('[]').rstrip('.').lower() if m else None
        return name if name in self.hosts else None

    def do_GET(self):
        self.server.waiting.pop(self.connection, None)
        if len(self.path) > MAX_URL:
            return self.send_error(414, 'Address too long')
        host = self.host_name()
        if not host:
            return self.send_error(421, 'This host name is not allowed here')
        raw, _, query = self.path.partition('?')
        try:
            path = urllib.parse.unquote(raw, errors='strict')
            args = {k: v[0] for k, v in urllib.parse.parse_qs(query, max_num_fields=20).items()}
        except ValueError:
            return self.send_error(400, 'Bad address')
        site = Site(self.site.lib, self.site.kiwix, self.site.public, self.site.ai, self.site.desk, self.site.wire)
        site.address = f'http://{self.headers["Host"]}'
        site.local = self.client_address[0] in LOOPBACK
        site.pub = self.archive_link(host)
        site.phone = bool(re.search(r'Android|iPhone|iPad|Mobile', self.headers.get('User-Agent', '')))
        try:
            return self.route(site, path, args)
        except (NotFound, FileNotFoundError, PermissionError, IsADirectoryError):
            return self.html(site.error(404, 'Not found', 'This page or file is not in this copy of the library.'), 404)
        except (ConnectionError, TimeoutError):
            raise
        except Exception as e:              # noqa: BLE001 - one bad page must not hide the others
            print(f'error: {type(e).__name__}: {e} at {raw[:200]!r}', file=sys.stderr, flush=True)
            return self.html(site.error(500, 'Something went wrong', 'This page could not be shown. The disk may have a problem. Try another page.'), 500)

    do_HEAD = do_GET

    def do_POST(self):
        """Only for the AI: a new question, stop, rename and delete a chat, and leave a temporary one."""
        if self.path.startswith('/link/'):
            return self.wire()
        m = re.fullmatch(r'/ai(?:/(connect|disconnect)|/chat/(' + chats.ID + r')/(stop|rename|delete|leave))?', self.path)
        if not m:
            return self.send_error(501, 'Not supported')
        if not self.host_name():
            return self.send_error(421, 'This host name is not allowed here')
        size = self.headers.get('Content-Length', '')
        if not re.fullmatch(r'\d{1,5}', size) or int(size) > 20000 or self.headers.get_content_type() != 'application/x-www-form-urlencoded':
            return self.send_error(400, 'Bad form')
        data = self.rfile.read(int(size))
        self.server.waiting.pop(self.connection, None)
        try:
            form = {k: v[0] for k, v in urllib.parse.parse_qs(data.decode('utf-8'), max_num_fields=10).items()}
        except ValueError:
            return self.send_error(400, 'Bad form')
        site = self.site
        ok = secrets.compare_digest(form.get('token', '').encode(), site.desk.token.encode())
        if m[1]:
            if ok and m[1] == 'connect' and site.public:
                site.wire.new_code()
            if ok and m[1] == 'disconnect' and self.client_address[0] in LOOPBACK:
                site.wire.forget()
            to = f'/ai/connect?view={site.wire.view}' if ok and m[1] == 'connect' and not site.wire.key else '/ai'
        elif m[2]:
            job, to = site.desk.running(m[2]), f'/ai/chat/{m[2]}'
            if m[3] == 'leave':                         # the page says goodbye by itself, nobody waits for an answer
                if ok:
                    site.desk.temp.leave(m[2], form.get('view', ''))
                return self.start(204, 'text/plain', 0)
            if ok and job and m[3] in ('stop', 'delete'):
                site.desk.cancel(job)
            if ok and m[3] == 'rename':
                site.desk.chats.rename(m[2], form.get('title', ''))
            if ok and m[3] == 'delete':
                site.desk.of(m[2]).delete(m[2])
                to = '/ai'
        else:
            text, chat, again = form.get('question', ''), form.get('chat', ''), form.get('again', '')
            store = site.desk.of(chat) if chat else None
            old, temp = store and store.chat(chat), store is site.desk.temp or form.get('temp') == '1'
            style = 'plain' if form.get('plain') == '1' else form.get('style', '')

            def no(why, code):
                return self.html(site.chat_page(old, why, text, style, site.desk.temp.view(chat) if temp else '') if old else site.ai_page(why, text, style, temp), code, {'Cache-Control': 'no-store'} if temp else ())
            if not ok:
                return no('The page was too old. Please send the question again.', 403)
            if not site.desk.ready() or not site.desk.ai(fresh=True):
                return no('The AI does not answer.', 503)
            job = site.desk.add(text, form.get('level', ''), style, self.client_address[0], chat, int(again) if again.isdecimal() and len(again) < 16 else 0, temp)
            if isinstance(job, str):
                return no(job, 429 if text.strip() else 400)
            to = f'/ai/chat/{job.chat}#m{job.n - 1}'          # the question on top, the answer grows below it
        self.start(303, 'text/plain', 0, {'Location': to})

    def json(self, d, code=200):
        data = json.dumps(d).encode()
        self.start(code, 'application/json', len(data))
        self.wfile.write(data)

    def wire(self):
        """For the AI computer (lend.py). Everything except connecting needs the secret key."""
        w, (path, _, query) = self.site.wire, self.path.partition('?')
        if not self.host_name():
            return self.send_error(421, 'This host name is not allowed here')
        do, _, number = path[6:].partition('/')
        kind = 'application/octet-stream' if do == 'part' else 'application/json'       # a web page of someone else cannot send these
        size = self.headers.get('Content-Length', '')
        if do not in ('pair', 'check', 'next', 'part', 'bye', 'forget') or self.headers.get_content_type() != kind or not re.fullmatch(r'\d{1,7}', size) or int(size) > (2_000_000 if do == 'part' else 2000):
            return self.send_error(400, 'Bad request')
        if do != 'pair' and not w.knows(self.headers.get('Authorization')):
            return self.send_error(401, 'Not connected')
        data = self.rfile.read(int(size))
        self.server.waiting.pop(self.connection, None)
        if len(data) != int(size):
            return self.send_error(400, 'Bad request')
        if do == 'part':
            a = urllib.parse.parse_qs(query, max_num_fields=5)
            status = int(a['status'][0]) if re.fullmatch(r'\d{3}', a.get('status', [''])[0]) else 500
            return self.json({'go': w.part(number, status, data, a.get('done') == ['1'], int(speed) if re.fullmatch(r'\d{1,6}', speed := a.get('speed', [''])[0]) else 0)})
        try:
            d = json.loads(data)
        except ValueError:
            d = None
        if not isinstance(d, dict):
            return self.send_error(400, 'Bad request')
        if do == 'pair':
            got = w.pair(d.get('code', ''), d.get('name', '')) if self.site.public or self.client_address[0] in LOOPBACK else 'no-code'
            return self.json(got if isinstance(got, dict) else {'error': got})
        if do == 'next':
            busy = d.get('busy')
            return self.json(w.next(d.get('ai') is True, busy if isinstance(busy, list) else ()) or {})
        if do in ('bye', 'forget'):
            getattr(w, do)()
        return self.json({'ok': True})

    def archive_link(self, host):
        k = self.site.kiwix
        if k.link:
            return k.link
        if self.site.public:
            return f'http://{"[" + host + "]" if ":" in host else host}:{k.port}'
        return k.base or k.known[0]

    def route(self, site, path, args):
        head, _, rest = path.lstrip('/').partition('/') if path.startswith('/') and not path.startswith('//') else ('?', '', '')
        page = args.get('page', '').strip()
        if path == '/':
            return self.html(site.home())
        if head == 'emergency':
            return self.html(site.emergency(rest) if rest else site.home())
        if head == 'browse':
            return self.html(site.browse(rest.rstrip('/')))
        if head == 'doc':
            return self.html(site.document(rest))
        if head == 'read':
            if page and not re.fullmatch(r'0*[1-9][0-9]{0,5}', page):
                raise NotFound
            return self.html(site.read(rest, int(page) if page else None))
        if head == 'file':
            return self.library_file(rest, 'save' in args)
        if path == '/link/hello':
            return self.json({'library': 1, 'country': site.lib.country})
        if path == '/ai/connect':
            return self.html(site.connect_page(args.get('view', '')))
        if path == '/ai/busy':                      # for programs that want to restart the website
            return self.json({'busy': len(site.desk.jobs)})
        if path == '/ai/chats':
            return self.html(site.chats_page())
        if m := re.fullmatch('/ai/chat/(' + chats.ID + ')', path):
            store = site.desk.of(m[1])
            chat, temp = store.chat(m[1]), store is site.desk.temp
            if not chat:
                return self.html(site.error(404, 'This chat is gone', 'It was deleted, it was too old, or it was a temporary chat.'), 404)
            extra = {'Cache-Control': 'no-store'} if temp else ()
            if 'part' in args:
                if temp:
                    store.touch(m[1])
                here, job = store.messages(m[1]), site.desk.running(m[1])
                return self.html(site.ai_part(here[-1], job, True) if here else '', 200, extra)
            return self.html(site.chat_page(chat, view=store.view(m[1]) if temp and self.command == 'GET' else ''), 200, extra)
        if head == 'a':
            return self.archive_page(site, rest)
        if head == 'static':
            return self.static(rest)
        if head == 'icon':
            data = site.kiwix.icon(rest)
            if not data:
                raise NotFound
            self.start(200, 'image/png', len(data), {'Cache-Control': 'private, max-age=86400'}, "sandbox; default-src 'none'")
            if self.command != 'HEAD':
                self.wfile.write(data)
            return None
        if path == '/search' and 'part' in args:
            return self.html(site.archive_part(args['part'], args.get('q', '')))
        if path == '/archives' and args.get('q', '').strip() and not ('topic' in args or 'book' in args):
            path = '/search'
        simple = {'/search': lambda: site.search(args.get('q', ''), 'all' in args), '/archives': lambda: site.archives(args.get('q', ''), args.get('topic', ''), args.get('book', ''), 'full' in args),
                  '/ai': lambda: site.ai_page(text=args.get('q', '').strip()[:askai.MAX_QUESTION]), '/status': site.status, '/print': site.print_all, '/help': site.help}
        if path in simple:
            return self.html(simple[path]())
        raise NotFound

    def archive_page(self, site, rest):
        name, _, path = rest.partition('/')
        k = site.kiwix
        if not k.up():
            return self.html(site.frame('Archives', '<h1>Archives</h1>' + site.archive_help(), '/archives'), 503)
        book = site.book_of(name)
        if not book or '..' in path.split('/') or '\0' in path:
            raise NotFound
        if not path and book.startswith((MAPS, *LISTS)):
            return self.html(site.special_book(book))
        try:
            r, real = k.open(book, path)
        except (NotFound, OSError) as e:
            title = site.book_title(book)
            gone = isinstance(e, NotFound)
            text = 'This page is not in the archive. Many archives leave out some pages to save space.' if gone else site.silent()
            return self.html(site.frame('Not in this archive' if gone else 'No answer', f'{site.archive_crumbs(book, title)}<h1>{"Not in this archive" if gone else "No answer"}</h1><p class="lead">{text}</p>{site.book_search(book)}', '/archives'), 404 if gone else 503)
        with r:
            kind = r.headers.get_content_type()
            if kind in ('text/html', 'application/xhtml+xml'):
                data = r.read(MAX_ARTICLE + 1)
                if len(data) > MAX_ARTICLE:
                    data = data[:MAX_ARTICLE]
                try:
                    text = data.decode('utf-8')
                except UnicodeDecodeError:
                    text = data.decode('cp1252' if data.count(b'\xc3') < 5 else 'utf-8', 'replace')
                move = re.search(r'''(?i)<meta[^>]+http-equiv=["']?refresh["']?[^>]+content=["']\s*[0-5]\s*;\s*url=([^"'>]+)''', text[:4000])
                to = reader.address(html.unescape(move[1]), book, real) if move else None
                if to and to != f'/a/{q(book)}/{q(real)}':
                    return self.start(302, 'text/plain', 0, {'Location': to})
                if book.startswith(MINI) and real:         # is the whole article among the most-read ones?
                    whole = k.books.get(BEST_OF)
                    try:
                        found, there = k.open(whole, real) if whole else (None, '')
                        if found:
                            found.close()
                            return self.start(302, 'text/plain', 0, {'Location': f'/a/{q(whole)}/{q(there)}'})
                    except (NotFound, OSError):
                        pass
                return self.html(site.archive_article(book, real, text))
            return self.archive_file(r, kind, real)

    def archive_file(self, r, kind, path):
        """Pictures and PDFs are passed on as they are. Everything else is only saved, never shown."""
        shown = kind in ('image/png', 'image/jpeg', 'image/gif', 'image/webp', 'image/svg+xml', 'application/pdf')
        size = r.headers.get('Content-Length', '')
        if not size.isdigit():
            raise NotFound
        extra = {'Cache-Control': 'private, max-age=86400'}
        if not shown:
            extra['Content-Disposition'] = "attachment; filename*=UTF-8''" + urllib.parse.quote(path.rsplit('/', 1)[-1] or 'file', safe='')
        csp = None if kind == 'application/pdf' else "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:"
        self.start(200, kind if shown else 'application/octet-stream', int(size), extra, csp)
        if self.command == 'HEAD':
            return
        self.connection.settimeout(STALL_SECONDS)
        while data := r.read(CHUNK):
            self.wfile.write(data)

    def library_file(self, rel, save):
        p = self.site.lib.find(rel)
        if not p.is_file():
            raise NotFound
        ext = p.suffix.lower()
        if ext in ('.html', '.htm'):        # saved web pages: no scripts, nothing from outside
            csp = "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:"
            if not save and p.stat().st_size < MAX_ARTICLE:       # links to other pages of their old site lead nowhere here: only the words stay
                data = re.sub(rb"""(?i)(<a\b[^>]*?)\shref\s*=\s*(?:"(?!#|https?:|mailto:|tel:)[^"]*"|'(?!#|https?:|mailto:|tel:)[^']*')""", rb'\1', p.read_bytes())
                self.start(200, INLINE[ext], len(data), csp=csp)
                return self.wfile.write(data) if self.command != 'HEAD' else None
        else:
            csp = None if ext == '.pdf' else CSP
        kind = INLINE.get(ext) or SAVE.get(ext) or 'application/octet-stream'
        return self.file(p, p.name, kind, save or ext not in INLINE, csp)

    def static(self, name):
        kinds = {'site.css': 'text/css; charset=utf-8', 'site.js': 'text/javascript; charset=utf-8', 'icon.svg': 'image/svg+xml'}
        if name not in kinds:
            raise NotFound
        return self.file(HERE / 'static' / name, name, kinds[name])


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    block_on_close = False
    allow_reuse_address = os.name != 'nt'        # on Windows this would let two programs share a port
    request_queue_size = 64

    def __init__(self, address, handler, limit=32):
        self.address_family = socket.AF_INET6 if ':' in address[0] else socket.AF_INET
        self.waiting, self.limit, self.active, self.lock = {}, limit, {}, threading.Lock()
        super().__init__(address, handler)

    def server_bind(self):
        if os.name == 'nt':
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        socketserver.TCPServer.server_bind(self)     # HTTPServer would look up a name, which is slow without internet
        self.server_name, self.server_port = self.server_address[:2]

    def process_request(self, request, client_address):
        ip = client_address[0]
        with self.lock:
            ok = sum(self.active.values()) < self.limit and self.active.get(ip, 0) < max(4, self.limit * 3 // 4)
            if ok:
                self.active[ip] = self.active.get(ip, 0) + 1
        if ok:
            return super().process_request(request, client_address)
        try:
            request.settimeout(0.2)
            request.sendall(b'HTTP/1.1 503 Busy\r\nContent-Type: text/plain\r\nRetry-After: 2\r\nContent-Length: 38\r\nConnection: close\r\n\r\nToo many visitors. Please try again.\r\n')
        except OSError:
            pass
        return self.shutdown_request(request)

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.waiting.pop(request, None)
            with self.lock:
                n = self.active.get(client_address[0], 1) - 1
                if n > 0:
                    self.active[client_address[0]] = n
                else:
                    self.active.pop(client_address[0], None)

    def service_actions(self):
        """Runs about twice a second: drop visitors who are too slow to finish their request."""
        now = time.monotonic()
        for s, end in list(self.waiting.items()):
            if now > end:
                self.waiting.pop(s, None)
                try:
                    s.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def handle_error(self, request, client_address):
        print('error: a request failed:', repr(sys.exc_info()[1])[:200], file=sys.stderr, flush=True)


def address(s):
    if not re.fullmatch(r'https?://[A-Za-z0-9._\[\]:-]+/?', s):
        raise argparse.ArgumentTypeError('use an address like http://127.0.0.1:8090')
    return s


def options(argv=None):
    a = argparse.ArgumentParser(description='Website for reading the offline library. It never changes the library.')
    a.add_argument('--library', type=Path, default=HERE.parent.parent, help='the library folder (default: two levels above this program)')
    a.add_argument('--port', type=int, default=8092, help='default 8092; the next free one is used if it is taken')
    a.add_argument('--host', default='127.0.0.1', help='address to listen on (default 127.0.0.1: only this computer)')
    a.add_argument('--share', action='store_true', help='let phones and computers in your network read the library, and show the address to type')
    a.add_argument('--allow-host', action='append', default=[], metavar='NAME', help='host name or address that visitors may use; repeat for more')
    a.add_argument('--kiwix', type=address, metavar='URL', help='archive server used for searches, for example http://127.0.0.1:8090')
    a.add_argument('--kiwix-link', type=address, metavar='URL', help='archive server address put in links (default with --host: the name the visitor used, port 8090)')
    a.add_argument('--kiwix-port', type=int, default=8090, help='port of the archive server in links for other devices (default 8090)')
    a.add_argument('--state', type=Path, metavar='FOLDER', help='where this website may keep the chats and remember its AI computer (default: ~/.config/offline-library). Never inside the library')
    a.add_argument('--ai-url', type=address, metavar='URL', help='where KoboldCpp runs (default: this computer, then the "ai" list in settings.json)')
    a.add_argument('--max-requests', type=int, default=32, help='requests answered at the same time (default 32)')
    a.add_argument('--quiet', action='store_true', help='no line per request')
    a.add_argument('--open', action='store_true', help='open the site in the browser (not with a public --host)')
    return a.parse_args(argv)


def main(argv=None):
    o = options(argv)
    try:
        root = o.library.resolve(strict=True)
    except OSError:
        root = None
    if not root or not (root / '1-emergency').is_dir():
        print(f'No library found at: {o.library}\nStart it like this: python3 server.py --library PATH_TO_LIBRARY', file=sys.stderr)
        return 2
    near = home.home_addresses() if o.share else []
    if o.share:
        if not near:
            print('No home network was found. Connect this computer to the Wi-Fi and start again.', file=sys.stderr)
            return 1
        o.host = '0.0.0.0' if o.host in LOOPBACK else o.host
        o.allow_host += near
    host = o.host.strip('[]')
    public = not (host in LOOPBACK or re.fullmatch(r'127(\.\d{1,3}){3}', host))
    Handler.hosts = frozenset(LOOPBACK) | {h.strip().strip('[]').rstrip('.').lower() for h in o.allow_host} | (set() if public else {host})
    Handler.quiet = o.quiet
    lib = Library(root)
    Handler.site = Site(lib, Kiwix(o.kiwix, o.kiwix_link, lib.servers), public, o.ai_url, wire=link.Link(o.state), kept=chats.Chats(o.state, lib.chats))
    Handler.site.kiwix.port = o.kiwix_port
    server = None
    for port in list(range(o.port, min(o.port + 50, 65536))) + [0]:
        try:
            server = Server((host, port), Handler, max(4, o.max_requests))
            break
        except PermissionError as e:
            err = e                          # Windows says this for some taken ports
        except (OSError, OverflowError) as e:
            err = e
            if getattr(e, 'errno', None) not in (48, 98, 10013, 10048, None):
                break
    if not server:
        print(f'Cannot listen on {host}: {err}', file=sys.stderr)
        return 1
    show = f'[{host}]' if ':' in host else host
    url = f'http://{show}:{server.server_port}/'
    if o.port and server.server_port != o.port:
        print(f'Port {o.port} is taken. Using {server.server_port}.')
    here = f'http://127.0.0.1:{server.server_port}/' if o.share else url
    print(f'The library is at {here}', flush=True)
    for x in lib.problems:
        print('NEEDS REPAIR: ' + x, file=sys.stderr, flush=True)
    if near:
        print('\nOn a phone or another computer in the same Wi-Fi, type this in the browser:\n' + ''.join(f'    http://{x}:{server.server_port}\n' for x in near) +
              ('If the first one does not open, try the next.\n' if len(near) > 1 else '') +
              f'Nothing opens? The firewall of this computer may block port {server.server_port}.\nEveryone in this network can now read the library. Press Ctrl+C to stop.', flush=True)
    elif public and not o.allow_host:
        print('WARNING: other devices can reach this address, but no --allow-host was given.\n'
              'WARNING: visitors will be refused. Add for example: --allow-host myserver.local', file=sys.stderr, flush=True)
    elif public:
        print('Other devices may use: ' + ', '.join(sorted(Handler.hosts - set(LOOPBACK))), flush=True)
    else:
        print('Only this computer can open it. Press Ctrl+C to stop.', flush=True)
    if o.open and (o.share or not public):
        import webbrowser
        threading.Timer(0.5, webbrowser.open, (here,)).start()
    elif o.open:
        print('--open is ignored on a server.', file=sys.stderr, flush=True)

    def stop(*_):
        threading.Thread(target=server.shutdown, daemon=True).start()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    if hasattr(signal, 'SIGBREAK'):
        signal.signal(signal.SIGBREAK, stop)
    server.serve_forever(poll_interval=0.5)
    server.server_close()
    print('Stopped.', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
