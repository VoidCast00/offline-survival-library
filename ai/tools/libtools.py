"""Read-only tools over the offline library. Shared by ask.py (terminal) and mcp_server.py (web UI)."""
import html, json, os, re, sqlite3, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from bs4 import BeautifulSoup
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

def search_documents(query, limit=8):
    w = words(query)
    if not w: raise ToolError('Give some keywords.')
    db = sqlite3.connect(f'file:{urllib.parse.quote((root()/".index/pages.db").as_posix())}?mode=ro&immutable=1', uri=True)
    sql = "select path,page,title,snippet(pages,3,'','',' ... ',30), bm25(pages,0,0,4.0,1.0)*boost as s from pages where pages match ? order by s limit 60"
    hits, seen = [], {}
    try:
        for expr in (' AND '.join(f'"{x}"' for x in w), ' OR '.join(f'"{x}"' for x in w)):
            for path, page, title, snip, _ in db.execute(sql, (expr,)):
                if (path, page) in [(h[0], h[1]) for h in hits] or seen.get(path, 0) >= 2: continue
                seen[path] = seen.get(path, 0)+1; hits.append((path, page, title, re.sub(r'\s+', ' ', snip)))
            if len(hits) >= limit: break
    finally: db.close()
    if not hits: return 'No documents matched. Try other or fewer keywords.', None
    return '\n'.join(f'- path="{p}" page={n} | {t} | {s}' for p, n, t, s in hits[:limit]), None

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

def _search(books, w, n):
    q = urllib.parse.urlencode([('books.name', b) for b in books] + [('pattern', ' '.join(w)), ('format', 'xml'), ('pageLength', n)])
    try: x = urllib.request.urlopen(f'{server()}/search?{q}', timeout=60).read()
    except urllib.error.HTTPError as e:
        if e.code in (400, 404): return None
        raise ToolError(f'Archive search failed ({e.code}).')
    except OSError as e: raise ToolError(f'Archive search failed ({e}).')
    out = []
    for i in ET.fromstring(x).iter('item'):
        g = lambda k: ' '.join(''.join(i.find(k).itertext()).split()) if i.find(k) is not None else ''
        out.append((g('title'), g('link'), re.sub(r'<[^>]+>', '', html.unescape(g('description')))[:220], g('book/title')))
    return out

def search_archives(query, topic='encyclopedia', limit=6):
    if topic not in TOPICS: raise ToolError('topic must be one of: ' + ', '.join(TOPICS))
    w = words(query)
    if not w: raise ToolError('Give some keywords.')
    books = TOPICS[topic]; hits = []
    for k in dict.fromkeys((len(w), 3, 2)):          # fewer words when nothing matches
        if k > len(w): continue
        r = _search(books, w[:k], limit)
        if r is None:                                # one archive missing: ask each on its own
            r = [h for b in books for h in (_search([b], w[:k], 2) or [])]
        hits += [h for h in r if h[1] not in {x[1] for x in hits}]
        if len(hits) >= 3: break
    if not hits: return 'No articles matched. Try other or fewer keywords.', None
    return '\n'.join(f'- link="{l}" | {t} ({b}) | {d}' for t, l, d, b in hits[:limit]), None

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
    for x in s.select('.navbox,.reflist,.references,.mw-editsection,.toc,#toc'): x.decompose()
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
