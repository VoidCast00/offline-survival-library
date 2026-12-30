"""Make plain text beside every PDF, EPUB and saved web page, so that search and the AI can read them."""
import ast, re, shutil, subprocess, sys, tempfile, urllib.parse, warnings, zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'ai/tools/vendor'))
warnings.filterwarnings('ignore', message='The soupsieve')      # not needed, and its new versions do not run on Python 3.10
from bs4 import BeautifulSoup  # noqa: E402
from fetch import get, say, together

COLLECTIONS = ('zimgit-water', 'zimgit-food-preparation', 'zimgit-knots', 'zimgit-medicine', 'zimgit-post-disaster', 'usda-2015')


def pages(texts): return ''.join(f'=== page {n} ===\n{t}\n' for n, t in enumerate(texts, 1) if t.strip())


def pdf_text(path):
    out = subprocess.run(['pdftotext', '-layout', str(path), '-'], capture_output=True).stdout.decode('utf-8', 'replace'); t = pages(out.split('\f'))
    if len(t.split()) > 300 or not (shutil.which('tesseract') and shutil.which('pdftoppm')): return t
    with tempfile.TemporaryDirectory() as d:                     # a scan: read the pictures
        subprocess.run(['pdftoppm', '-r', '200', '-png', str(path), f'{d}/p'], capture_output=True)
        with ThreadPoolExecutor(4) as ex: got = list(ex.map(lambda p: subprocess.run(['tesseract', str(p), '-', '-l', 'eng'], capture_output=True, env={'OMP_THREAD_LIMIT': '1', 'PATH': '/usr/local/bin:/usr/bin:/bin:/opt/homebrew/bin'}).stdout.decode('utf-8', 'replace'), sorted(Path(d).glob('*.png'))))
    return max(t, pages(got), key=len)


def html_text(raw):
    s = BeautifulSoup(raw, 'html.parser')
    for x in s(['script', 'style', 'nav', 'header', 'footer', 'noscript']): x.decompose()
    return '\n'.join(l.strip() for l in s.get_text('\n').splitlines() if l.strip())


def one(f):
    o = f.with_suffix('.txt')
    if o.exists() and o.stat().st_mtime >= f.stat().st_mtime: return None
    try:
        if f.suffix == '.pdf': t = pdf_text(f)
        elif f.suffix == '.epub':
            with zipfile.ZipFile(f) as z: t = pages([html_text(z.read(n)) for n in sorted(x for x in z.namelist() if x.endswith(('.xhtml', '.html', '.htm')))])
        else: t = pages([html_text(f.read_bytes())])
    except Exception as e: return f'{f.name}: no text ({e})'       # noqa: BLE001 - one bad book must not stop the build
    if len(t.split()) < 100: return f'{f.name}: has no text to search. If it is a scan, install tesseract and build again.'
    o.write_text(t, encoding='utf-8'); return None


def documents(lib, new=False):
    """new: only the books that have no text at all, for example your own ones."""
    todo = [f for d in ('2-survival', '4-global') for f in sorted((lib / d).rglob('*')) if f.suffix in ('.pdf', '.epub', '.html') and not (new and f.with_suffix('.txt').exists())]
    return [x for x in together(one, todo, 6) if x] + unread(lib)


def unread(lib):
    """Own files that the search would pass over without a word, each with what to do."""
    out = []
    for f in sorted(p for d in ('2-survival', '4-global') for p in (lib / d).rglob('*') if p.is_file() and not p.name.startswith('.')):
        end = f.suffix.lower(); do = ''
        if end in ('.pdf', '.epub', '.html', '.md', '.txt') and f.suffix != end: do = f'change its ending to {end}, in small letters'
        elif end == '.htm': do = 'change its ending to .html'
        elif end in ('.doc', '.docx', '.odt', '.rtf', '.mobi', '.azw3', '.djvu'): do = 'save it as a PDF'
        elif end == '.txt':
            with open(f, encoding='utf-8', errors='replace') as t:
                if '=== page ' not in t.read(4000): do = 'change its ending to .md'
        if do: out.append(f'{f.relative_to(lib).as_posix()} cannot be searched: {do}.')
    return out


def collections(lib, base):
    """Text of the PDFs inside the collection archives. base = address of a running kiwix-serve."""
    out, jobs, bad = lib / '3-knowledge/collections-text', [], []
    for z in sorted(p.stem for p in (lib / '3-knowledge').rglob('*.zim') if p.name.startswith(COLLECTIONS)):
        name = z.split('_')[0].replace('zimgit-', '')
        if (out / name).is_dir() and any((out / name).iterdir()): continue
        try:
            s = get(f'{base}/raw/{z}/content/database.js').decode(); db = ast.literal_eval(s[s.index('['):s.rindex(']') + 1])
        except Exception as e: bad.append(f'{z}: could not read its list ({e})'); continue     # noqa: BLE001
        jobs += [(z, name, d, fp) for d in db for fp in d['fp']]

    def pull(j):
        z, name, d, fp = j; q = urllib.parse.quote(fp); data = b''
        for pre in ('files/', ''):
            try: data = get(f'{base}/raw/{z}/content/{pre}{q}'); path = pre + q; break
            except OSError: continue
        if not data.startswith(b'%PDF'): return f'{name}: "{d["ti"]}" could not be read'
        with tempfile.NamedTemporaryFile(suffix='.pdf') as t:
            t.write(data); t.flush(); text = pages(subprocess.run(['pdftotext', '-layout', t.name, '-'], capture_output=True).stdout.decode('utf-8', 'replace').split('\f'))
        if len(text.split()) < 60: return f'{name}: "{d["ti"]}" has no text (a scan)'
        o = out / name / f"{d['_id'][-3:]}-{re.sub(r'[^a-z0-9]+', '-', d['ti'].lower()).strip('-')[:70]}.txt"; o.parent.mkdir(parents=True, exist_ok=True)
        o.write_text(f"Title: {d['ti']}\nAuthor: {d['aut']}\nAbout: {d['dsc']}\nOriginal: {re.sub(r'_20[0-9-]+$', '', z)} :: {path}\n{text}", encoding='utf-8')
    bad += [x for x in together(pull, jobs, 6) if x]
    if jobs: say(f'  {len(jobs)} guides from the collections')
    return bad
