"""Search by meaning. Every page of the emergency pages, manuals and official advice is cut into pieces, and a small model turned each piece
into a list of numbers (a vector). A question becomes such a list too; the pieces with the most similar list fit best, also with other words.

This file holds what making (build/meaning_index.py) and searching must have in common. Standard library only: 20,000 pieces need no vector database.
"""
import heapq, json, math, operator, re, sqlite3, threading, urllib.parse
from pathlib import Path

FILE = '.index/meaning.db'; VERSION = '1'
TASK = 'Given a question from a person at home who may be in an emergency, retrieve passages from survival and medical manuals that answer it'
MODELS = {                       # start of the file name -> how this model wants its questions, and how many numbers are kept
    'qwen3-embedding-0.6b': {'ask': f'Instruct: {TASK}\nQuery:', 'dims': 512},
    'bge-small-en-v1.5': {'ask': 'Represent this sentence for searching relevant passages: ', 'dims': 384}}
PROBE = 'Boil the water for one minute before you drink it.'     # its vector is kept, to notice a model with other settings
SIZE, MOST, TAIL = 1400, 2600, 220                               # characters: a piece, a table in one piece, words repeated from the piece before

ROUGH, FEW = 128, 1500


def model_of(name):
    """(short name, settings) for a file name or the name that KoboldCpp gives, or (None, None)."""
    n = str(name).rsplit('/', 1)[-1].lower()
    return next(((k, v) for k, v in MODELS.items() if n.startswith(k)), (None, None))


# ---------------------------------------------------------------- text -> pieces
def tidy(text):
    text = re.sub(r'[\u200b\u00ad\ufeff]', '', text).replace('\t', '  ')
    text = re.sub(r'(?<=\S) {3,}', '  ', text); text = re.sub(r'(?m)^ +| +$', '', text)
    return re.sub(r'\n{3,}', '\n\n', re.sub(r'(?:\. ?){5,}|_{5,}', ' ... ', text)).strip()


def only_a_list(text):
    """The index at the end of a book or a table of contents: many words, but no advice."""
    L = [x for x in text.split('\n') if x.strip()]
    return len(L) > 8 and sum(bool(re.search(r'(?:,| |\.)\s*\d{1,4}(?:[-–,]\s*\d{1,4})*\s*$', x)) and len(x) < 110 for x in L) > 0.55 * len(L) and not re.search(r'\b(mg|ml|kg|drops|hours?|minutes?)\b', text)


def heading(line):
    s = line.strip('# *')
    return s if 4 <= len(s) <= 70 and (line.startswith('#') or (s.upper() == s and sum(ch.isalpha() for ch in s) >= 5 and not re.search(r'\d{3}|\.{3}|[|=]', s))) else ''


def blocks(text):
    """Paragraphs; a table or a paragraph that is too long is cut between lines, a very long line between sentences."""
    for p in re.split(r'\n\s*\n', text):
        table = p.count('|') > 5 or sum('  ' in x for x in p.split('\n')) > 3; top = MOST if table else SIZE
        if len(p) <= top: yield p; continue
        cur = ''
        for x in (y for line in p.split('\n') for y in (re.split(r'(?<=[.;:!?]) ', line) if len(line) > SIZE else [line])):
            for z in (x[i:i + SIZE] for i in range(0, max(1, len(x)), SIZE)):
                if cur and len(cur) + len(z) > SIZE: yield cur; cur = ''
                cur += ('\n' if cur else '') + z
        if cur: yield cur


def pieces(title, pages):
    """[(page, text for the model)]. pages: {number: text}. A piece never crosses a page, so that the page number is always right."""
    out, before = [], ''
    for n in sorted(pages):
        t = tidy(pages[n])
        if len(re.findall(r'[^\W\d_]{2,}', t)) < 12 or only_a_list(t): before = ''; continue
        cur, here, head, chapter = '', [], '', ''        # only headings of this page: a chapter name from pages ago is often wrong
        def done():
            nonlocal cur
            if cur.strip(): here.append((head, cur.strip()))
            cur = ''
        if before and t[:1].islower(): cur = before[-TAIL:].split(' ', 1)[-1] + ' '      # the sentence began on the page before
        for b in blocks(t):
            h = next((x for x in map(heading, b.split('\n')[:2]) if x), '')
            if cur and (len(cur) + len(b) > SIZE or h and len(cur) > SIZE // 2):
                last = cur.rstrip().rsplit('\n\n', 1)[-1]; done(); cur = last + '\n\n' if len(last) <= TAIL and not h else ''
            if h: chapter = h; head = h if len(cur.strip()) < 150 else head
            elif not cur.strip(): head = chapter
            cur += b + '\n\n'
        done(); before = t
        if len(here) > 1 and len(here[-1][1]) < 200: h, x = here.pop(); here[-1] = (here[-1][0], here[-1][1] + '\n\n' + x)
        out += [(n, f'{title}{" > " + h if h and h.lower() not in title.lower() else ""}\n{x}') for h, x in here]
    return out


# ---------------------------------------------------------------- numbers
def shorten(v, dims):
    """The first `dims` numbers, length 1. These models are trained so that the first numbers say the most."""
    v = v[:dims]; n = math.sqrt(sum(x * x for x in v)) or 1.0; return [x / n for x in v]


def pack(v):
    """One byte per number."""
    m = max(map(abs, v)) or 1.0; return bytes(round(x / m * 127) & 255 for x in v)


multiply = getattr(math, 'sumprod', None) or (lambda a, b: sum(map(operator.mul, a, b)))      # Python 3.12 has a fast one


class Meaning:
    """The pieces of one library in memory, about 15 MB."""
    def __init__(self, root):
        self.file, self.lock, self.rows, self.when, self.info = Path(root) / FILE, threading.Lock(), None, None, {}

    def load(self):
        try: s = self.file.stat()
        except OSError: self.rows = None; return False
        with self.lock:
            if self.when == (s.st_mtime_ns, s.st_size): return bool(self.rows)
            self.when, self.rows = (s.st_mtime_ns, s.st_size), None
            try:
                db = sqlite3.connect('file:' + urllib.parse.quote(self.file.resolve().as_posix()) + '?mode=ro&immutable=1', uri=True)
                try:
                    self.info = dict(db.execute('select k, v from info')); dims = int(self.info['dims'])
                    if self.info.get('version') != VERSION: return False
                    rows = []
                    for path, page, boost, head, q in db.execute('select path, page, boost, head, q from pieces'):
                        v = memoryview(q).cast('b')
                        if len(v) == dims: rows.append((path, page, boost / (math.sqrt(multiply(v, v)) or 1.0), head, v, v[:ROUGH], 1 / (math.sqrt(multiply(v[:ROUGH], v[:ROUGH])) or 1.0)))
                    self.rows = rows
                finally: db.close()
            except (sqlite3.Error, KeyError, ValueError, TypeError): self.rows = None
        return bool(self.rows)

    def fits(self, name, probe):
        """Is this the model that made the pieces, with the same settings?"""
        k, m = model_of(name)
        if not self.rows or k != self.info.get('model'): return False
        a, b = shorten(probe, m['dims']), json.loads(self.info['probe']); return len(a) == len(b) and multiply(a, b) > 0.97

    def search(self, vector, n=50):
        """[(score, path, page, first words)] the best pages, each once."""
        v = shorten(vector, int(self.info['dims'])); best = {}; short = v[:ROUGH]
        some = heapq.nlargest(FEW, self.rows, key=lambda r: multiply(short, r[5]) * r[6])            # a quick look with the first numbers, then exactly
        for path, page, w, head, q, *_ in some:
            s = multiply(v, q) * w
            if s > best.get((path, page), (0,))[0]: best[path, page] = (s, path, page, head)
        return sorted(best.values(), reverse=True)[:n]
