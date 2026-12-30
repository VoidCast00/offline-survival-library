"""Read-only tools over the offline library. Shared by ask.py (terminal) and mcp_server.py (web UI)."""
import html, json, os, re, sqlite3, time, urllib.error, urllib.parse, urllib.request, warnings
import xml.etree.ElementTree as ET
from pathlib import Path
warnings.filterwarnings('ignore', message='The soupsieve')      # not needed, and its new versions do not run on Python 3.10
from bs4 import BeautifulSoup  # noqa: E402
import meaning
try: import lxml; PARSER = 'lxml'
except ImportError: PARSER = 'html.parser'   # always there, a bit slower

PART = 6500                      # characters per part, about 1,600 tokens
SERVERS = [os.environ.get('KIWIX_URL'), 'http://127.0.0.1:8090', 'http://127.0.0.1:8091']
ROOTS = [os.environ.get('LIBRARY_DIR'), *Path(__file__).resolve().parents[1:5], Path.home()/'library']
TOPICS = {
    'medical': ['mdwiki_en_all_maxi', 'wikipedia_en_medicine_maxi', 'medlineplus.gov_en_all', 'nhs.uk_en_medicines', 'irp.fas.org_en_military-medicine', 'medicalsciences.stackexchange.com_en_all'],
    'practical': ['appropedia_en_all_maxi', 'energypedia_en_all_maxi', 'solar.lowtechmagazine.com_mul_all', 'cd3wdproject.org_en_all', 'outdoors.stackexchange.com_en_all', 'sustainability.stackexchange.com_en_all', 'gardening.stackexchange.com_en_all', 'cooking.stackexchange.com_en_all'],
    'repair': ['ifixit_en_all', 'diy.stackexchange.com_en_all', 'mechanics.stackexchange.com_en_all', 'woodworking.stackexchange.com_en_all', 'ham.stackexchange.com_en_all'],
    'encyclopedia': ['wikipedia_en_all_nopic', 'wikipedia_en_top_maxi', 'wikipedia_en_all_mini', 'wikibooks_en_all_nopic'],
}
STOP = set('a an and are as at be by can could do does for from has have how i if in into is it its me my of on or our should so some that the their then there they this to use used using was we what when where which who why will with without would you your get make need best way much many long'.split())

class ToolError(Exception): pass

def root():
    for r in ROOTS:
        if r and (Path(r)/'INDEX.md').is_file() and (Path(r)/'1-emergency').is_dir(): return Path(r).resolve()
    raise ToolError('Library folder not found. Set LIBRARY_DIR to the folder that contains 1-emergency.')

def own_servers():
    """Archive servers the owner wrote into settings.json, for example on a home server."""
    try: v = json.loads((root()/'settings.json').read_text(encoding='utf-8-sig')).get('kiwix', [])
    except (OSError, ValueError, AttributeError, ToolError): return []
    return [str(x).rstrip('/') for x in ([v] if isinstance(v, str) else v if isinstance(v, list) else []) if str(x).startswith(('http://', 'https://'))]

_server = None
def server():
    global _server
    if _server: return _server
    for s in [*SERVERS, *own_servers()]:
        if not s: continue
        try:
            urllib.request.urlopen(s + '/catalog/v2/root.xml', timeout=3).read(); _server = s; return s
        except OSError: continue
    raise ToolError('The archive server (Wikipedia etc.) is not reachable. Documents still work.')

def words(q):
    w = [x for x in re.findall(r'[a-z0-9]+', q.lower()) if x not in STOP and (len(x) > 1 or x.isdigit())]
    return list(dict.fromkeys(w))[:12]

def safe(path):
    r = root(); p = (r/str(path).strip().lstrip('/')).resolve()
    if p != r and r not in p.parents: raise ToolError('That path is outside the library.')
    return p

def clip(text, part):
    text = text.strip(); n = max(1, -(-len(text)//PART)); part = min(max(1, part), n)
    more = f'\n[part {part} of {n}; ask for part {part+1} to continue]' if part < n else ''
    return text[(part-1)*PART:part*PART] + more

# ---- tools: each returns (text, source) ; source is None when nothing citable was read ----
def read_index(path=''):
    p = safe(path or '.')
    if p.is_file() and p.name != 'INDEX.md': raise ToolError('That is a file. Use read_document.')
    f = p if p.is_file() else p/'INDEX.md'
    if not f.is_file(): raise ToolError(f'No index in "{path}". Start with an empty path.')
    return clip(f.read_text(encoding='utf-8'), 1), None

EMBED = None                     # set by the program that knows the AI: texts -> (vectors, name of the model). None = search by words only
_meaning, _no_embed = None, 0.0
def by_meaning(queries, n=50):
    """One list of (path, page, first words) per question, or [] when there is no search by meaning here."""
    global _meaning, _no_embed
    if not EMBED or time.monotonic() < _no_embed: return []
    if not _meaning or _meaning.file != root()/meaning.FILE: _meaning = meaning.Meaning(root())
    if not _meaning.load(): return []
    how = meaning.MODELS[_meaning.info['model']]['ask'] if _meaning.info.get('model') in meaning.MODELS else ''
    try:
        v, name = EMBED([meaning.PROBE] + [how + q for q in queries])
        if len(v) == len(queries) + 1 and all(v) and _meaning.fits(name, v[0]): return [[h[1:] for h in _meaning.search(x, n)] for x in v[1:]]
    except (OSError, ValueError, KeyError, TypeError, IndexError): pass
    _no_embed = time.monotonic() + 300; return []         # no such model in this AI, or another one: do not ask again for a while

def by_words(db, query, n=50):
    """Pages with all the words, then pages with some of them: [(path, page)]."""
    w, out = words(query), []
    if not w: return out
    for expr in (' AND '.join(f'"{x}"' for x in w), ' OR '.join(f'"{x}"' for x in w)):
        for path, page in db.execute('select path, page from (select path, page, bm25(pages,0,0,4.0,1.0)*boost as s from pages where pages match ? order by s limit 60)', (expr,)):
            if (path, page) not in out: out.append((path, page))
        if len(out) >= n: break
    return out[:n]

def find_documents(queries, limit=8, per_book=2):
    """Search by words and by meaning, and join the lists by rank (reciprocal rank fusion): [(path, page, title, first or matching words)]."""
    queries = [q for q in dict.fromkeys(str(q).strip()[:400] for q in queries) if q][:4]
    if not any(words(q) for q in queries): raise ToolError('Give some keywords.')
    db = sqlite3.connect(f'file:{urllib.parse.quote((root()/".index/pages.db").as_posix())}?mode=ro&immutable=1', uri=True)
    try:
        score, heads = {}, {}
        for q in queries:
            for i, h in enumerate(by_words(db, q)): score[h] = score.get(h, 0) + WORDS/(61 + i)/len(queries)
        for L in by_meaning(queries):
            for i, (path, page, head) in enumerate(L): score[path, page] = score.get((path, page), 0) + MEANING/(61 + i)/len(queries); heads.setdefault((path, page), head)
        out, count, seen = [], {}, set()
        expr = ' OR '.join(f'"{x}"' for x in dict.fromkeys(x for q in queries for x in words(q)))
        for path, page in sorted(score, key=lambda h: -score[h]):
            if count.get(path, 0) >= per_book: continue
            row = db.execute("select rowid, title, body from pages where path=? and page=? limit 1", (path, page)).fetchone() if (path, page) in heads else None
            hit = db.execute("select title, snippet(pages,3,'','',' ... ',30), substr(body,1,900) from pages where pages match ? and path=? and page=? limit 1", (expr, path, page)).fetchone()
            title, text, body = hit or ((row[1], '', row[2]) if row else ('', '', ''))
            if not body: continue
            same = re.sub(r'\W+', '', body.lower())[-160:]             # the same book is in the library more than once
            if len(same) > 80 and same in seen: continue
            seen.add(same); count[path] = count.get(path, 0) + 1
            text = re.sub(r'\s+', ' ', text).strip(); head = heads.get((path, page), '')
            out.append((path, page, title, f'{head} ... {text}' if head and text and text[:40] not in head else text or head))
            if len(out) >= limit: break
    finally: db.close()
    return out
WORDS, MEANING = 1.0, 1.0

def search_documents(query, limit=8):
    hits = find_documents([query], limit)
    if not hits: return 'No documents matched. Try other or fewer keywords.', None
    return '\n'.join(f'- path="{p}" page={n} | {t} | {s}' for p, n, t, s in hits), None

# Words in a question to the AI that mean: this emergency page now. The website shows it at once, and the AI always reads it.
URGENT = [(page, re.compile(r'\b(?:' + w + ')', re.I)) for page, w in (
    ('unconscious-not-breathing', r"cho[ck]+ing|chokes?\b|unconscious|not brea?th|isn.?t brea?th|stopped brea?th|no pulse|cpr\b|collapsed|drown(?:ed|ing)|electrocut|won.?t wake|not wak|cannot breathe|can.?t breathe"),
    ('severe-bleeding', r"ble+d|blood (?:loss|every)|stab(?:bed)?\b|(?:gun)?shot (?:in|wound)|tourniquet|(?:knife|glass|nail|metal) (?:is )?(?:still )?in (?:his|her|my|their)|hole in (?:his|her|my|their)|amputat"),
    ('sudden-illness', r"heart attack|chest pain|pain in (?:his|her|my|the|their) chest|chest (?:hurts|feels)|(?<!two )(?<!four )(?<![24] )(?<!-)stroke\b(?! engine)|(?:face|mouth) .{0,12}(?:droop|hanging)|slur|seizure|convuls|epilep|having a fit|anaphyla|allergic (?:reaction|shock)|epi ?pen|(?:stung|sting|bee|wasp) .{0,40}(?:swell|swollen|breath)|(?:tongue|throat|lips?|face) .{0,15}(?:swell|swollen)|asthma|inhaler|diabet|low (?:blood )?sugar|hypogly|heat ?stroke|heat exhaustion|stiff neck|mening"),
    ('poisoning', r"poison|swallow|overdos|bleach\b.{0,30}\b(?:drank|drunk|ate|eaten|swallow)|(?:drank|drunk|ate|eaten|took|taken) .{0,30}(?:bleach|clean|pills?|tablets|mushroom|berr|petrol|battery|chemical)|toxic"),
    ('carbon-monoxide-and-heating', r"carbon monoxide|co (?:alarm|detector|leak|poison)|leaking co\b|generator .{0,25}(?:garage|inside|indoors|room|cellar|basement)|(?:heater|stove|barbecue|bbq|grill) .{0,25}(?:inside|indoors|bedroom|tent)|everyone .{0,20}headache|all .{0,12}headache"),
    ('burns', r"burn(?:s|ed|t)?\b.{0,40}(?:skin|hand|arm|leg|face|finger|blister|himself|herself|myself|child|baby)|(?:skin|hand|arm|leg|face|finger|oil|chemical|sun) ?burn|scald|blisters?\b"),
    ('childbirth', r"giv(?:e|ing) birth|childbirth|in labou?r|baby is coming|water broke|contractions|newborn|umbilical|deliver (?:a|the|my) baby|pregnant .{0,30}(?:bleed|pain)"),
    ('cold-and-hypothermia', r"h[yi]pothe?rmi|frostbit|freezing (?:to|cold)|fell .{0,20}(?:ice|cold water)|(?:toes?|fingers?|feet|ears?|nose) .{0,20}(?:white|numb|frozen)"),
    ('dehydration-and-diarrhoea', r"diarr?h|dehydrat|vomit|throwing up|cholera"),
    ('wounds-and-infection', r"infected|sepsis|(?:dog|cat|animal|bat) .{0,8}bit|bitten|rabies|red streak|\bpus\b|stitch|tetanus"),
    ('broken-bones', r"(?:broken|broke|break|breaks) (?:(?:his|her|my|a|an|the|their) )?(?:bone|leg|arm|hip|wrist|ankle|finger|toe|rib|nose|neck|back|foot|hand|elbow|knee|shoulder|jaw|skull|pelvis|collar ?bone|thigh)s?\b(?! (?:pump|drill|tool|saw|mill|crank|mixer|brake|door|seat|light|wheel))|fractur|dislocat|sprain|splint\b|head injur|concussion|(?:hit|hurt|banged) (?:(?:his|her|my|their|the) )?head|(?:fell|fall) .{0,25}(?:head|ladder|roof|stairs|tree)|twisted .{0,8}(?:ankle|knee)"),
    ('stress-and-panic', r"panic|suicid|kill myself|(?:don.?t|not) want to live|want to die"),
    ('nuclear-fallout', r"nuclear|nuke|fallout|radioactiv|radiation|potassium iod|iodine (?:tablet|pill)"),
    ('chemical-or-biological', r"nerve (?:gas|agent)|chemical (?:attack|weapon)|tear gas|chlorine gas|anthrax|sarin"),
    ('air-raid-and-shelling', r"air ?raid|shelling|missile|bomb(?:s|ing|ed)?\b|drone attack|phosphorus|sirens?\b"),
    ('mines-and-unexploded', r"landmine|mine ?field|unexploded|grenade|found a (?:shell|bomb|mine)"),
    ('evacuation', r"evacuat|flee(?:ing)?\b"),
    ('danger-from-people', r"break(?:ing)? in(?:to)?\b|intruder|looters?|looting|robb|attack(?:ed|ing) (?:me|us)|follow(?:ing|ed) me"),
    ('own-well', r"\bwells?\b.{0,40}(?:water|flood|disinfect|clean|dug|litre|liter)|(?:dug|water|my|our|from the|in the) well\b"),
    ('no-clean-water', r"(?:clean|dirty|purif|disinfect|filter|boil|safe|drinking|store|chlorin|bleach).{0,25}wat+er|wat+er.{0,25}(?:clean|purif|disinfect|filter|boil|safe|chlorin|bleach|drink)"),
    ('food-without-fridge', r"without (?:a )?(?:fridge|refrigerator)|fridge (?:is|stopped|broke|off)|insulin .{0,20}(?:cold|cool|fridge)"),
    ('blackout', r"black ?out|power (?:cut|is out|outage|went)|no (?:power|electricity)|(?:plug|connect|wire|run) .{0,20}generator"),
    ('toilet-and-hygiene', r"toilet|sewage|no running water"))]

def urgent_pages(query):
    """Paths of the 1-emergency pages for a danger that the question names, most life-threatening first."""
    return [p for p in (f'1-emergency/{n}.md' for n, w in URGENT if w.search(query)) if (root()/p).is_file()]

def emergency_pages(query):
    """Paths of the 1-emergency pages whose title shares a word with the question, best first."""
    w, out = [x for x in words(query) if len(x) > 3], []
    for p in sorted((root()/'1-emergency').glob('*.md')):
        if p.name == 'INDEX.md': continue
        t = [x for x in words(p.read_text(encoding='utf-8').split('\n', 1)[0]) if len(x) > 3]
        n = sum(any(a.startswith(b) or b.startswith(a) for b in t) for a in w)
        if n: out.append((-n, f'1-emergency/{p.name}'))
    return [p for _, p in sorted(out)]

def pages_of(text):
    parts = re.split(r'^=== page (\d+) ===\n', text, flags=re.M)
    return {int(parts[i]): parts[i+1] for i in range(1, len(parts), 2)}

def read_document(path, page=1):
    p = safe(path)
    if p.suffix in ('.pdf', '.epub', '.html'): p = p.with_suffix('.txt')
    if not p.is_file() or p.suffix not in ('.txt', '.md'): raise ToolError(f'No readable document "{path}". Copy the path from a search result or index.')
    rel = p.relative_to(root()); t = p.read_text(encoding='utf-8', errors='replace')
    if p.suffix == '.md': return clip(t, page), {'title': (re.search(r'^# (.+)', t, re.M) or [0, rel.stem])[1], 'where': rel.as_posix(), 'text': t}
    pg = pages_of(t); ns = sorted(pg)
    if not ns: raise ToolError('That document has no text.')
    start = next((n for n in ns if n >= page), ns[-1]); out, used = '', []
    for n in ns[ns.index(start):]:
        block = f'=== page {n} ===\n' + re.sub(r'[ \t]{3,}', '  ', re.sub(r'\n\s*\n+', '\n\n', pg[n])).strip() + '\n'
        if used and len(out)+len(block) > PART: break
        out += block[:PART*2]; used.append(n)
    orig = next((rel.with_suffix(e).as_posix() for e in ('.pdf', '.epub', '.html') if p.with_suffix(e).exists()), rel.as_posix())
    title = (re.search(r'^Title: (.+)', t[:500], re.M) or [0, rel.stem.replace('-', ' ')])[1]
    m = re.search(r'^Original: (\S+) :: (.+)', t[:900], re.M)
    if m: orig = f'{orig} (original PDF: archive {m[1]}, {urllib.parse.unquote(m[2])})'
    try: warn = json.loads((root()/'.index/warnings.json').read_text(encoding='utf-8')).get(orig, '')
    except (OSError, ValueError): warn = ''
    note = f'CAUTION ABOUT THIS SOURCE: {warn}\n' if warn else ''
    rng = f'page {used[0]}' if len(used) == 1 else f'pages {used[0]}-{used[-1]}'
    return f'{note}{out}[document has pages up to {ns[-1]}]', {'title': title, 'where': f'{orig}, {rng}', 'text': out}

def _search(books, w, n, wait=60):
    q = urllib.parse.urlencode([('books.name', b) for b in books] + [('pattern', ' '.join(w)), ('format', 'xml'), ('pageLength', n)])
    try: x = urllib.request.urlopen(f'{server()}/search?{q}', timeout=wait).read()
    except urllib.error.HTTPError as e:
        if e.code in (400, 404): return None
        raise ToolError(f'Archive search failed ({e.code}).')
    except OSError as e: raise ToolError(f'Archive search failed ({e}).')
    out = []
    for i in ET.fromstring(x).iter('item'):
        g = lambda k: ' '.join(''.join(i.find(k).itertext()).split()) if i.find(k) is not None else ''
        out.append((g('title'), g('link'), re.sub(r'<[^>]+>', '', html.unescape(g('description')))[:220], g('book/title')))
    return out

def find_articles(query, topic='encyclopedia', limit=6, wait=60):
    """[(title, link, text, name of the archive)]"""
    if topic not in TOPICS: raise ToolError('topic must be one of: ' + ', '.join(TOPICS))
    w = words(query)
    if not w: raise ToolError('Give some keywords.')
    books, hits = TOPICS[topic], []
    for k in dict.fromkeys((len(w), 3, 2)):          # fewer words when nothing matches
        if k > len(w): continue
        r = _search(books, w[:k], limit, wait)
        if r is None:                                # one archive missing: ask each on its own
            r = [h for b in books for h in (_search([b], w[:k], 2, wait) or [])]
        hits += [h for h in r if h[1] not in {x[1] for x in hits} and not re.search(r'/[a-z]{2,3}(-[a-z]+)?$|^(Highest Voted|Newest|Recently Active|Unanswered) |^Category:', h[0])]
        if len(hits) >= 3: break
    return hits[:limit]

def search_archives(query, topic='encyclopedia', limit=6):
    hits = find_articles(query, topic, limit)
    if not hits: return 'No articles matched. Try other or fewer keywords.', None
    return '\n'.join(f'- link="{l}" | {t} ({b}) | {d}' for t, l, d, b in hits), None

def read_article(link, part=1):
    m = re.match(r'^(?:https?://[^/]+)?/(?:content/([^/]+)|raw/([^/]+)/content)/(.+)$', link.strip())
    if not m: raise ToolError('Copy the link exactly from search_archives.')
    book, path = m[1] or m[2], m[3]
    if '..' in path: raise ToolError('Bad link.')
    try:
        r = urllib.request.urlopen(f'{server()}/raw/{book}/content/{urllib.parse.quote(path, safe="/%:=&?+,;@!()*~$")}', timeout=60)
        raw = r.read(); kind = r.headers.get_content_type()
    except urllib.error.HTTPError as e: raise ToolError(f'Article not found ({e.code}). Copy the link exactly.')
    except OSError as e: raise ToolError(f'Could not read the article ({e}).')
    if 'html' not in kind: raise ToolError(f'That link is not an article ({kind}).')
    s = BeautifulSoup(raw, PARSER)
    title = s.title.get_text(' ', strip=True) if s.title else path
    for x in s(['script', 'style', 'nav', 'header', 'footer', 'noscript', 'sup', 'form']): x.decompose()
    for x in s.find_all(lambda x: x.get('id') == 'toc' or {'navbox', 'reflist', 'references', 'mw-editsection', 'toc'} & set(x.get('class') or ())): x.decompose()
    for x in s(['td', 'th']): x.append(' | ')
    for x in s(['p', 'li', 'tr', 'h1', 'h2', 'h3', 'h4', 'br', 'div']): x.append('\n')
    text = '\n'.join(l for l in (re.sub(r'\s+', ' ', y).strip() for y in s.get_text().splitlines()) if l and l != '|')
    out = clip(text, part)
    return out, {'title': f'{title} [{re.sub(r"_20[0-9-]+[a-z]?$", "", book)}]', 'where': f'{server()}/content/{book}/{path}', 'text': out}

FUNCS = {f.__name__: f for f in (read_index, search_documents, read_document, search_archives, read_article)}
def _t(name, desc, props, req):
    return {'type': 'function', 'function': {'name': name, 'description': desc, 'parameters': {'type': 'object', 'properties': props, 'required': req}}}
S, I = (lambda d: {'type': 'string', 'description': d}), (lambda d: {'type': 'integer', 'description': d})
TOOLS = [
    _t('read_index', 'Read the index of a library folder: what is in it and what each file answers. Empty path = top folder.', {'path': S('folder, e.g. "2-survival/water"')}, []),
    _t('search_documents', 'Search emergency pages, manuals and PDFs (survival, first aid, water, war, power, food, self-defence, radio). Use this first.', {'query': S('2-5 keywords')}, ['query']),
    _t('read_document', 'Read pages of a document found in an index or by search_documents.', {'path': S('exact path'), 'page': I('page to start at')}, ['path']),
    _t('search_archives', 'Search Wikipedia and other big archives.', {'query': S('2-4 keywords'), 'topic': {'type': 'string', 'enum': list(TOPICS)}}, ['query', 'topic']),
    _t('read_article', 'Read an article found by search_archives.', {'link': S('exact link from the result'), 'part': I('part number, default 1')}, ['link']),
]
def call(name, args):
    """Validate and run a tool. Returns (text, source)."""
    if name not in FUNCS: raise ToolError(f'Unknown tool "{name}". Tools: ' + ', '.join(FUNCS))
    spec = next(t for t in TOOLS if t['function']['name'] == name)['function']['parameters']
    if not isinstance(args, dict): raise ToolError('Arguments must be a JSON object.')
    clean = {}
    for k, v in args.items():
        if k not in spec['properties'] or v in (None, ''): continue
        if spec['properties'][k]['type'] == 'integer':
            try: v = max(1, int(v))
            except (TypeError, ValueError): raise ToolError(f'{k} must be a number.')
        else: v = str(v)
        clean[k] = v
    miss = [k for k in spec['required'] if k not in clean]
    if miss: raise ToolError('Missing: ' + ', '.join(miss))
    return FUNCS[name](**clean)
