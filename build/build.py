#!/usr/bin/env python3
"""Build an offline survival library for one country. Usually started through build.sh.

Everything is downloaded from the original publishers. Run it again to continue, repair or enlarge a library.
"""
import argparse, json, os, platform, re, shutil, socket, subprocess, sys, tarfile, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent; REPO = HERE.parent; INSIDE = REPO.parents[1] if REPO.parent.name == '5-software' and (REPO.parents[1] / '1-emergency').is_dir() else None; sys.path.insert(0, str(HERE))
import choose, extract, pages  # noqa: E402
from fetch import GOT, Failed, fetch, fetch_zim, say, sha256, size, together  # noqa: E402

SIZES = {'pocket': 'emergency pages, books and the website', 'small': '+ medical encyclopedia, how-to and energy guides, map, phone apps',
         'medium': '+ repair guides, most-read Wikipedia articles, more medicine, questions and answers, Linux on USB', 'max': '+ the introductions of all Wikipedia articles, maps of the countries around you',
         'xmax': '+ every English Wikipedia article in full, without pictures'}
ORDER = list(SIZES); BIG_MAP = 5_000_000_000; ALWAYS = 'Emergency pages, the books they name, official advice, website'
AI = ('none', 'standard', 'uncensored')


def table(name): return [l.split('\t') for l in (REPO / 'lists' / name).read_text(encoding='utf-8').splitlines() if l.strip() and not l.startswith('#')]


PARTS = {a[0]: {'size': a[1], 'group': a[2], 'title': a[3], 'about': a[4]} for a in table('parts.tsv')}


def map_url(m): return f'https://download.kiwix.org/zim/maps/{m}.zim'


@cache
def map_size(m):
    try:
        with urllib.request.urlopen(urllib.request.Request(map_url(m), method='HEAD', headers={'User-Agent': 'offline-survival-library-builder/1.0'}), timeout=20) as r: return int(r.headers.get('Content-Length') or 0)
    except (OSError, ValueError): return 1_500_000_000            # not reachable now, or renamed: a careful guess


def preset(name):
    got = {k for k, p in PARTS.items() if p['size'] in ORDER[:ORDER.index(name) + 1]}
    return got - {'wiki-intro'} if 'wiki-all' in got else got      # whole articles have their introductions


def named():
    """Books that an emergency page names as its source. They always come along, so that every page can be checked."""
    return {x for p in (REPO / 'content/emergency').glob('*.md') for x in re.findall(r'`(2-survival/[^`]+\.\w+)`', p.read_text(encoding='utf-8'))} | {pages.UNMAS}


def catalogue(c, countries, extra=(), online=True):
    """Everything that can be fetched for this country, as dicts with part, kind, path, bytes, urls. Part '' always comes along. online=False: do not ask for the sizes of maps."""
    out, always, title = [], named(), {a[0]: a[1] for a in table('descriptions.tsv')}
    for path, b, sha, urls in table('documents.tsv'): out.append({'part': '' if path in always else 'book-' + path.split('/')[1], 'kind': 'doc', 'path': path, 'name': title[path], 'bytes': int(b), 'sha': sha, 'urls': urls.split()})
    for d in c['documents']: out.append({'part': '', 'kind': 'doc', 'path': f"4-global/{pages.slug(c)}/{d['path']}", 'bytes': 5_000_000, 'sha': '-', 'urls': [d['url']]})
    for part, ai, b, sha, path, name, urls in table('software.tsv'): out.append({'part': part, 'ai': ai, 'kind': 'soft', 'path': path, 'name': name, 'bytes': int(b), 'sha': sha, 'urls': urls.split()})
    for part, b, path, name, url in table('archives.tsv'): out.append({'part': part, 'kind': 'zim', 'path': path, 'name': name, 'bytes': int(b), 'urls': [url]})
    maps = {m: 'map' for m in c['maps']}
    for part, codes in (('extra', extra), ('neighbours', c['neighbours'])):
        for x in codes:
            for m in countries[x]['maps']: maps.setdefault(m, part)
    with ThreadPoolExecutor(8) as ex: sizes = dict(zip(maps, ex.map(map_size if online else lambda m: 0, maps)))
    return out + [{'part': p, 'kind': 'zim', 'path': f'4-global/maps/{m}.zim', 'name': 'Map: ' + re.sub(r'^maps_en_|_\d{4}-\d\d$', '', m).replace('-', ' ').title(), 'bytes': sizes[m], 'urls': [map_url(m)]} for m, p in maps.items()]


def key(j):
    """A short name for one file, the same for newer versions of an archive."""
    n = j['path'].rsplit('/', 1)[1]; return re.sub(r'_\d{4}-\d\d[a-z]?$', '', n[:-4]) if j['kind'] == 'zim' else n


NEEDED = {'Linux': ('kiwix-tools_linux', 'linux-x64'), 'Darwin': ('kiwix-tools_macos', 'mac-arm64')}.get(platform.system(), ('kiwix-tools_linux', 'linux-x64'))


def must(j):
    """Files that nobody can leave out: without them the ticked archives or the AI do not work on this kind of computer."""
    return j['part'] in ('readers', 'ai') and any(x in j['path'] for x in NEEDED)


def plan(cat, chosen, ai, skip=()):
    """The files for the chosen parts, without the ones in `skip`. Readers come with any archive, the AI program with any AI."""
    want = set(chosen) | {'', 'extra'}; keep = lambda j: j['part'] in want and j.get('ai', 'all') in ('all', ai) and (j['part'] == '' or must(j) or key(j) not in skip)
    if any(j['part'].startswith('ai-') and keep(j) for j in cat): want.add('ai')
    if any(j['kind'] == 'zim' and keep(j) for j in cat): want.add('readers')
    return [dict(j) for j in cat if keep(j)]


def there(lib, j):
    """Is the file on the disk? An archive may be there in a newer version."""
    if j['kind'] != 'zim': return (lib / j['path']).is_file()
    p = lib / j['path']; return p.is_file() or p.parent.is_dir() and any(p.parent.glob(re.sub(r'\d{4}-\d\d[a-z]?\.zim$', '', p.name) + '*.zim'))


def still(lib, j):
    """Bytes that are missing of one file. A half file of an earlier try counts."""
    if there(lib, j): return 0
    p = lib / (j['path'] + '.part'); return max(0, j['bytes'] - (p.stat().st_size if p.is_file() else 0))


def remember(lib, c, chosen, ai, extra, skip=()):
    (lib / '.build').mkdir(parents=True, exist_ok=True)
    (lib / '.build/choice.json').write_text(json.dumps({'country': c['code'], 'parts': sorted(chosen), 'ai': ai, 'maps': list(extra), 'without': sorted(skip)}, indent=1), encoding='utf-8')


def recall(lib):
    """What was chosen for this library before, or {}."""
    for f in ('.build/choice.json', '.index/country.json'):
        try: d = json.loads((lib / f).read_text(encoding='utf-8'))
        except (OSError, ValueError): continue
        if isinstance(d, dict) and (d.get('country') or d.get('code')): return {'country': d.get('country') or d['code'], 'parts': [x for x in d.get('parts', []) if x in PARTS], 'ai': d.get('ai') if str(d.get('ai')) in AI else None, 'maps': d.get('maps', []) if 'parts' in d else [], 'without': [str(x) for x in d.get('without', [])]}
    return {}


def merge(parts, target):
    tool = ['pdfunite', *map(str, parts), str(target)] if shutil.which('pdfunite') else ['qpdf', '--empty', '--pages', *map(str, parts), '--', str(target)]
    subprocess.run(tool, check=True, capture_output=True)


def get_one(job, lib):
    """Fetch one planned file. Returns (state, reason)."""
    target = lib / job['path']
    try:
        if job['kind'] == 'zim':
            state, p = fetch_zim(job['urls'][0], target.parent); job['path'] = str(p.relative_to(lib)); return state, ''
        if job['kind'] == 'soft':
            why = ''
            for u in job['urls']:
                try: return fetch(u, target, job['sha'], tries=8), ''
                except Failed as e: why = str(e)
            raise Failed(why)
        if len(job['urls']) == 1: return fetch(job['urls'][0], target, job['sha'], strict=False, tries=3), ''
        if target.is_file(): return 'have', ''
        d = lib / '.build/parts' / target.stem; ps = [d / f'{i:03d}.pdf' for i in range(len(job['urls']))]
        for u, p in zip(job['urls'], ps): fetch(u, p, strict=False)
        target.parent.mkdir(parents=True, exist_ok=True); tmp = target.with_name('merging.tmp.pdf'); merge(ps, tmp); tmp.rename(target); shutil.rmtree(d); return 'ok', ''
    except Failed as e: return 'missing', str(e)
    except (OSError, subprocess.CalledProcessError) as e: return 'missing', f'could not be saved ({e})'


def run(jobs, lib, workers):
    done = 0; todo = sum(still(lib, j) for j in jobs); over = threading.Event(); GOT[0] = 0; seen = [(time.monotonic(), 0)]

    def progress():
        while not over.wait(15):
            seen.append((time.monotonic(), GOT[0])); del seen[:-9]          # the speed of the last two minutes: at the end only the slow sites are left
            speed = (seen[-1][1] - seen[0][1]) / (seen[-1][0] - seen[0][0]); left = max(0, todo - GOT[0])
            if GOT[0] and left: say(f"  ... {min(99, GOT[0] * 100 // todo)} %, {size(GOT[0])} of {size(todo)}, {len(jobs) - done} files to go, {choose.duration(left, speed * 8) + ' left' if speed > 1000 else 'waiting for a slow site'}. Ctrl+C stops, and next time it goes on from here.")
    if todo > 50e6: threading.Thread(target=progress, daemon=True).start()

    def one(j):
        nonlocal done
        state, why = get_one(j, lib); j['state'], j['why'] = state, why; done += 1
        text = {'ok': 'ok', 'have': 'already there', 'changed': 'ok, but a newer edition than the one that was checked', 'missing': f'MISSING: {why}'}[state]
        say(f"  [{done}/{len(jobs)}] {j['path']}: {text}")
    try: together(one, jobs, workers)
    finally: over.set()


def damaged(lib, jobs):
    """Books and archives that changed on the disk since the last run, for example after a power cut or on a dying disk. They are put aside, so that
    they are fetched again: {file: where it was put}. The checksums of very big files would take too long; an archive says itself how long it must be."""
    for p in lib.rglob('*.damaged'):                       # stopped in the middle of a repair last time
        if not (q := p.with_suffix('')).exists(): p.rename(q)
        else: p.unlink()
    f = lib / 'CHECKSUMS.sha256'; old = {l[66:].removeprefix('./'): l[:64] for l in f.read_text(encoding='utf-8').splitlines()} if f.is_file() else {}
    def bad(j):
        p = lib / j['path']
        if not p.is_file() or not p.stat().st_size: return False
        if p.suffix == '.zim':
            with open(p, 'rb') as z: head = z.read(80)
            return len(head) < 80 or int.from_bytes(head[72:80], 'little') + 16 != p.stat().st_size
        return j['path'] in old and p.stat().st_size <= 50e6 and sha256(p) != old[j['path']]
    out = {lib / j['path']: (lib / j['path']).with_name(Path(j['path']).name + '.damaged') for j, x in zip(jobs, together(bad, jobs, 3)) if x}
    for p, q in out.items(): say(f'  {p.name} is damaged and will be fetched again'); p.rename(q)
    return out


def repaired(lib, aside):
    """After the downloads: the new copies stay. Where there is none, the damaged one comes back, it may still be readable."""
    for p, q in aside.items():
        if there(lib, {'kind': 'zim' if p.suffix == '.zim' else 'doc', 'path': str(p.relative_to(lib))}): q.unlink(); p.suffix == '.zim' or p.with_suffix('.txt').unlink(missing_ok=True)       # its text is made again too
        else: q.rename(p); say(f'  {p.name} is damaged, and there is no new copy yet')


def copy_tools(lib, tidy=True):
    skip = shutil.ignore_patterns('__pycache__', '*.pyc')
    shutil.copytree(REPO / 'website', lib / '5-software/website', dirs_exist_ok=True, ignore=skip)
    for d in ('5-software/ai/tools/vendor', *(() if INSIDE else ('5-software/builder/ai/tools/vendor',))): shutil.rmtree(lib / d, ignore_errors=True)      # included libraries: no leftovers of an older one
    shutil.copytree(REPO / 'ai/tools', lib / '5-software/ai/tools', dirs_exist_ok=True, ignore=skip); shutil.copy2(REPO / 'ai/models.json', lib / '5-software/ai/')
    shutil.copy2(REPO / 'launcher/README.md', lib / '5-software/ai/README.md')
    for f in ('start.sh', 'start-ai.bat'): shutil.copy2(REPO / 'launcher' / f, lib)
    shutil.copy2(REPO / 'launcher/start-ai.sh', lib / '5-software/ai/')
    if tidy: (lib / 'start-ai.sh').unlink(missing_ok=True)      # it was in the top folder before
    k = lib / '2-survival/shelter/knots'; k.mkdir(parents=True, exist_ok=True); shutil.copy2(REPO / 'content/knots/essential-knots.md', k)
    for f in ('LICENSE', 'LICENSE-CONTENT.md'): shutil.copy2(REPO / f, lib)
    if INSIDE: return                                          # started from the copy in this library
    b = lib / '5-software/builder'; b.mkdir(exist_ok=True)      # so that the library can be repaired and enlarged without looking for this project
    for d in ('ai', 'build', 'content', 'countries', 'docs', 'launcher', 'lists', 'website'): shutil.copytree(REPO / d, b / d, dirs_exist_ok=True, ignore=skip)
    for f in ('build.sh', 'README.md', 'CONTRIBUTING.md', 'SOURCES.md', 'LICENSE', 'LICENSE-CONTENT.md'): shutil.copy2(REPO / f, b)


def with_kiwix(lib, work):
    """Run kiwix-serve on this computer only, for as long as work(address) needs it."""
    zims = [str(p) for p in (lib / '3-knowledge').rglob('*.zim') if p.name.startswith(extract.COLLECTIONS)]
    if not zims: return []
    kind = {('Linux', 'x86_64'): 'linux-x86_64', ('Linux', 'aarch64'): 'linux-aarch64', ('Darwin', 'arm64'): 'macos-arm64'}.get((platform.system(), platform.machine()), 'none')
    tar = next(iter(sorted((lib / '5-software/kiwix-readers').glob(f'kiwix-tools_{kind}*.tar.gz'))), None); exe = shutil.which('kiwix-serve')
    if tar:
        d = lib / '.build/kiwix'; d.mkdir(parents=True, exist_ok=True)
        with tarfile.open(tar) as t: t.extractall(d, filter='data')
        exe = str(next(d.rglob('kiwix-serve')))
    if not exe: return ['The guides inside the collections were not made searchable: no kiwix-serve for this computer.']
    with socket.socket() as s: s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]
    p = subprocess.Popen([exe, '--address=127.0.0.1', f'--port={port}', '--nodatealiases', *zims], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); base = f'http://127.0.0.1:{port}'
    try:
        for _ in range(60):
            try: urllib.request.urlopen(base + '/catalog/v2/root.xml', timeout=2).read(); return work(base)
            except OSError: time.sleep(0.5)
        return ['The guides inside the collections were not made searchable: kiwix-serve did not start.']
    finally: p.terminate(); p.wait(10)


def checksums(lib):
    """CHECKSUMS.sha256 for every file. Big files that did not change are not read again."""
    f = lib / 'CHECKSUMS.sha256'; old, when = {}, 0
    if f.is_file(): when = f.stat().st_mtime; old = {l[66:].removeprefix('./'): l[:64] for l in f.read_text(encoding='utf-8').splitlines()}
    OWN = {lib / x for x in ('settings.json', 'MY-NOTES.md', 'MY-BOOKS.md')}                   # the owner may change these at any time
    names = sorted(p.relative_to(lib).as_posix() for p in lib.rglob('*') if p.is_file() and '.build' not in p.parts and '__pycache__' not in p.parts and p != f and p.suffix != '.part' and p not in OWN)
    def one(n):
        s = (lib / n).stat(); return old[n] if n in old and s.st_size > 50e6 and max(s.st_mtime, s.st_ctime) < when else sha256(lib / n)
    hs = together(one, names, 3)
    f.write_text(''.join(f'{h}  {n}\n' for h, n in zip(hs, names)), encoding='utf-8'); return len(names)


def report(lib, c, chosen, ai, jobs, notes, left_out=()):
    miss = [j for j in jobs if j['state'] == 'missing']; new = [j for j in jobs if j['state'] == 'changed']; o = ['# Build report', '', f"Country: {c['name']}. AI: {ai}. Built on {time.strftime('%d %B %Y')}.", '']
    if miss:
        o += ['## Missing files', '', 'Some sites refuse automatic downloads, or were not reachable. Two ways to fix it:', '', '1. Run the builder again later. Open a terminal in the library folder and type `bash 5-software/builder/build.sh`. It knows your choices and only fetches what is missing.', '2. Open the address in a browser, save the file under exactly the name shown, then run the builder again.', '']
        for j in miss: o += [f"- `{j['path']}`: {j['why']}"] + [f'  - {u}' for u in (j['urls'] if len(j['urls']) < 3 else j['urls'][:1] + [f"and {len(j['urls']) - 1} more parts, see lists/documents.tsv in the builder"])]
        o.append('')
    if new: o += ['## Newer editions', '', 'The publisher has replaced these files since they were checked. **Page numbers in the emergency pages may no longer fit.**', ''] + [f"- `{j['path']}`" for j in new] + ['']
    if notes: o += ['## Notes', ''] + [f'- {n}' for n in notes] + ['']
    if not (miss or new or notes): o += ['Everything is there.', '']
    o += ['## What was chosen', '', f'- {ALWAYS}'] + [f"- {p['title']}" for k, p in PARTS.items() if k in chosen] + ([''] + ['Left out by you:', ''] + [f'- {x}' for x in left_out] if left_out else []) + ['', 'Want more? Open a terminal in the library folder, type `bash 5-software/builder/build.sh` and tick more. What is here stays.', '']
    (lib / 'BUILD-REPORT.md').write_text('\n'.join(o), encoding='utf-8'); return len(miss)


def ask(text, options, default):
    """options: [(value, line)]. Returns the value."""
    print('\n' + text)
    for i, (_, line) in enumerate(options, 1): print(f'  {i:2}) {line}')
    pre = [v for v, _ in options].index(default) + 1
    while True:
        k = input(f'Number [{pre}]: ').strip() or str(pre)
        if k.isdigit() and 1 <= int(k) <= len(options): return options[int(k) - 1][0]
        same = [v for v, line in options if k.lower() == v.lower()] or [v for v, line in options if line.lower().startswith(k.lower())]
        if len(same) == 1: return same[0]
        print('Please type one of the numbers, or the name.')


def parts_file(lib, cat, jobs):
    """.index/parts.json: the website shows from this what is in this copy and what is not."""
    now = {j['path'] for j in jobs if j['state'] != 'missing'}; rows = []
    for k, p in PARTS.items():
        files = [j for j in cat if j['part'] == k]
        if files: rows.append({'title': p['title'], 'about': p['about'], 'search': files[0]['kind'] != 'soft' and k not in ('map', 'neighbours'), 'have': any(j['path'] in now or there(lib, j) for j in files)})
    (lib / '.index/parts.json').write_text(json.dumps([{'title': ALWAYS, 'have': True}] + rows, ensure_ascii=False, indent=0), encoding='utf-8')


def indexes(lib, code, cat, jobs):
    env = os.environ | {'PYTHONUTF8': '1'}
    subprocess.run([sys.executable, str(HERE / 'index.py'), str(lib), code], check=True, env=env); parts_file(lib, cat, jobs); subprocess.run([sys.executable, str(HERE / 'search_index.py'), str(lib)], check=True, env=env)
    if (lib / '.index/meaning.db').is_file():
        import meaning_index  # noqa: PLC0415
        if n := meaning_index.keep_what_fits(lib): say(f'  {n} new or changed pieces of text are not in the search by meaning yet')


def by_meaning(lib, url=''):
    """Make .index/meaning.db for the search by meaning, or only its new pieces. It needs a small AI model: the one in the library, or a KoboldCpp at `url` that has one."""
    import meaning_index as m  # noqa: PLC0415  (often not needed)
    if not url and not any(m.M.model_of(p.name)[0] for p in (lib / '5-software/ai/models').glob('*.gguf')): return
    say('\nThe search by meaning. Most of it comes ready with the builder, the rest takes some minutes. The library already works: Ctrl+C stops this, and next time it goes on from here.')
    try:
        done = m.make(lib, url, say) if url else m.own_ai(lib, lambda u: m.make(lib, u, say))
        if done: checksums(lib)
        else: say('  Not made: the AI program in this library does not run on this computer. The search by words works without it.')
    except (OSError, ValueError, KeyError) as e: say(f'  Not made: {e}. The search by words works without it.')


def update(lib, countries, url=''):
    """Renew everything that comes from this repository: pages, website, tools, indexes. Downloads nothing and deletes nothing."""
    old = recall(lib)
    if not (lib / '1-emergency').is_dir() or old.get('country') not in countries: sys.exit(f'There is no library in {lib}. Nothing was changed.')
    c = countries[old['country']]; bad = pages.problems(c)
    if bad: sys.exit(f"countries/{c['code']}.json has a problem:\n  " + '\n  '.join(bad))
    cat = catalogue(c, countries, [x for x in old['maps'] if x in countries], online=False)
    if not (lib / '.build/choice.json').is_file():                 # an old library: what is there is what was chosen
        ai = next((k for k in ('uncensored', 'standard') if any(j.get('ai') == k and there(lib, j) for j in cat)), 'none')
        remember(lib, c, {j['part'] for j in cat if j['part'] in PARTS and there(lib, j)}, ai, old['maps'])
    say(f"Updating {lib} ({c['name']}). Books, archives and programs stay as they are.\n\n1. Emergency pages, website and tools"); n = pages.render(REPO / 'content', lib, c); copy_tools(lib, tidy=False); say(f"  {n} pages")
    say('\n2. Writing the indexes'); [say('  ' + x) for x in extract.documents(lib, new=True)]; indexes(lib, c['code'], cat, [])
    say('\n3. Writing checksums'); say(f'  {checksums(lib)} files\n\nDone. If the website is running, stop it and start it again.')
    now = recall(lib); new = [j['path'] for j in plan(cat, now['parts'], now['ai'], now['without']) if j['kind'] == 'doc' and not there(lib, j)]
    if new: say(f"\n{len(new)} {'book of your choice is' if len(new) == 1 else 'books of your choice are'} not in this library yet: {', '.join(x.rsplit('/', 1)[1] for x in new[:6])}{' and more' if len(new) > 6 else ''}.\nTo get {'it' if len(new) == 1 else 'them'} while there is internet:  bash \"{lib}/5-software/builder/build.sh\"")
    if (lib / 'MY-NOTES.md').is_file(): say('Your notes from MY-NOTES.md are now in START-HERE.md. Everyone who can open the website can read them there: no passwords.')
    by_meaning(lib, url); return 0


def main():
    countries = {f.stem: pages.load(REPO / 'countries', f.stem) for f in sorted((REPO / 'countries').glob('*.json'))}
    code = lambda x: next((k for k, c in countries.items() if x.strip().lower() in (k.lower(), c['name'].lower())), x.upper())
    codes = lambda x: [y.strip() for y in x.split(',') if y.strip()]
    a = argparse.ArgumentParser(prog='build.sh', description='Build an offline survival library. Without options it asks, and shows a list to tick with the size of everything.')
    a.add_argument('--country', type=code, choices=countries, help='country, for example PL or Poland'); a.add_argument('--size', choices=ORDER, help='a ready-made choice')
    a.add_argument('--add', type=codes, default=[], metavar='PART,PART', help='parts to add, names from --list'); a.add_argument('--skip', type=codes, default=[], metavar='PART,PART', help='parts to leave out, or single files with the names from --list --files')
    a.add_argument('--files', action='store_true', help='with --list: show every single file too')
    a.add_argument('--list', action='store_true', help='show all parts with their size, and stop')
    a.add_argument('--ai', choices=AI, help="AI to include: the small one, from medium up also the medium one. Without this, a ticked AI is uncensored; standard is the makers' own"); a.add_argument('--also-maps', default='', metavar='CC,CC', help='maps of more countries, or "neighbours"')
    a.add_argument('--big-map', action='store_true', help='include the map even if it is bigger than 5 GB'); a.add_argument('--out', type=Path, help='folder for the library (default ./library-CC)')
    a.add_argument('--change-country', action='store_true', help='allow changing the country of a library that is already there')
    a.add_argument('--update', action='store_true', help='with --out: renew the pages, website and tools of a library from this version of the builder. Downloads nothing')
    a.add_argument('--meaning', default='', metavar='URL', help='a running KoboldCpp with an embeddings model, for the search by meaning. Not needed when that model is in the library')
    a.add_argument('--yes', '-y', action='store_true', help='do not ask'); a.add_argument('--dry-run', action='store_true', help='only show what would be downloaded')
    a.add_argument('--parallel', type=int, default=4, metavar='N', help='downloads at the same time (default 4)'); o = a.parse_args()
    asking = sys.stdin.isatty() and not o.yes
    wrong = [x for x in o.add if x not in PARTS]
    if wrong: sys.exit(f"Unknown part: {', '.join(wrong)}. The parts are: {', '.join(PARTS)}")
    folder = lambda p: Path(p).expanduser().resolve()
    if INSIDE and not o.out: o.out = INSIDE; print(f'Library: {INSIDE}')
    if o.update: return update(folder(o.out), countries, o.meaning) if o.out else a.error('say which library, for example --update --out /media/me/usb-disk/library')
    old = recall(folder(o.out)) if o.out else {}
    if not o.country and old.get('country') in countries: o.country = old['country']; print(f"This library is for {countries[o.country]['name']}.")
    if not o.country and o.list: o.country = next(iter(countries))
    if not o.country:
        if not asking: a.error('give a country, for example --country GB')
        o.country = ask('Which country? It decides the emergency numbers, sirens, maps and local advice.', [(k, c['name']) for k, c in countries.items()], next(iter(countries)))
    c = countries[o.country]; bad = pages.problems(c)
    if bad: sys.exit(f'countries/{o.country}.json has a problem:\n  ' + '\n  '.join(bad))
    if o.list:
        cat = catalogue(c, countries); print(f"Parts for {c['name']}. The sizes are downloads.\n\n{size(sum(j['bytes'] for j in cat if j['part'] == '')):>8}  {'(always)':19} {ALWAYS}")
        for k, p in PARTS.items(): print(f"{size(choose.weigh(cat, k)):>8}  {k:19} {p['title']}: {p['about']}" + ('' if p['size'] == '-' else f" [{p['size']}]")); [print(f"{'':8}    {size(j['bytes']):>8}  {key(j)}  ({j['name']})") for j in cat if o.files and j['part'] == k and j.get('ai', 'all') in ('all', choose.DEFAULT_AI)]
        return 0
    if not shutil.which('pdftotext') or not (shutil.which('pdfunite') or shutil.which('qpdf')):
        sys.exit('The program "pdftotext" is needed (package poppler).\n  Debian, Ubuntu, Mint: sudo apt install poppler-utils\n  Fedora: sudo dnf install poppler-utils\n  Arch: sudo pacman -S poppler\n  Mac: brew install poppler')
    if not o.out and asking and not o.size:
        print('\nWhere should the library go? For a USB disk, type its folder, for example /media/me/usb-disk/library.'); o.out = input(f'Folder [library-{o.country}]: ').strip().strip('\'"') or None
    def wrong_place(lib):
        if lib == REPO or lib in REPO.parents and lib != INSIDE: return 'Choose another folder for the library, not the one with the builder.'
        if lib.is_file(): return f'{lib} is a file, not a folder.'
        if lib.is_dir() and any(lib.iterdir()) and not (lib / '.build').is_dir(): return f'{lib} already has other files in it. Choose an empty or new folder, for example {lib}/library'
        return ''
    lib = folder(o.out or Path.cwd() / f'library-{o.country}')
    while why := wrong_place(lib):
        if not asking: sys.exit(why)
        print(why); k = input('Folder, q = stop: ').strip().strip('\'"')
        if k.lower() in ('q', ''): print('Nothing was downloaded.'); return 0
        lib = folder(k)
    old = recall(lib)
    if old and old['country'] != o.country and not o.change_country:
        was = countries.get(old['country'], {}).get('name', old['country']); print(f"\nThe library in {lib} is for {was}. Going on changes its emergency numbers, sirens and pages to {c['name']}.")
        if not asking: sys.exit('Nothing was changed. Choose another folder with --out, or add --change-country.')
        if input(f"Change it to {c['name']}? [y/N]: ").strip().lower() not in ('y', 'yes'): sys.exit('Nothing was changed.')
    extra = c['neighbours'] if o.also_maps == 'neighbours' else [code(x) for x in codes(o.also_maps)]
    if set(extra) - set(countries): sys.exit('Unknown country for --also-maps: ' + ', '.join(set(extra) - set(countries)))
    extra = list(dict.fromkeys([*extra, *(x for x in old.get('maps', []) if x in countries)]))
    near = next(p for p in [lib, *lib.parents] if p.exists()); free = shutil.disk_usage(near).free
    print('\nLooking up the sizes...', flush=True); cat = catalogue(c, countries, extra); notes = []
    if o.size: chosen = preset(o.size)
    elif old.get('parts'): chosen = set(old['parts'])
    else: chosen = preset('small' if asking else 'pocket')
    ai = o.ai or old.get('ai') or 'none'; kind = choose.DEFAULT_AI if ai == 'none' else ai      # an older library keeps its kind
    if o.ai == 'none': chosen -= {'ai-small', 'ai-medium', 'ai-meaning'}
    elif o.ai: chosen |= {'ai-meaning', 'ai-small'} | ({'ai-medium'} if o.size in ('medium', 'max', 'xmax') else set())
    big = choose.weigh(cat, 'map') > BIG_MAP and 'map' not in old.get('parts', []) and not o.big_map
    if big and 'map' in chosen and (o.size or 'small') not in ('max', 'xmax'): chosen.discard('map'); notes.append(f"The map of {c['name']} is {size(choose.weigh(cat, 'map'))}, so it is left out. Tick it, or add --big-map, to get it.")
    names = {key(j) for j in cat if j['part'] and not must(j)}; wrong = [x for x in o.skip if x not in PARTS and x not in names]
    if wrong: sys.exit(f"Unknown part or file: {', '.join(wrong)}. See ./build.sh --list --files")
    chosen = (chosen | set(o.add)) - set(o.skip); skip = ({x for x in old.get('without', []) if x in names} if not o.size else set()) | {x for x in o.skip if x not in PARTS}
    if asking and not o.size and not o.add and not o.skip:
        for n in notes: print('Note:', n)
        kept = [j for j in cat if there(lib, j)]
        got = choose.tick(PARTS, cat, chosen, skip, preset, ORDER, plan, key, must, kept, free, ALWAYS, lib, kind); notes = []
        if got is None: print('Nothing was downloaded.'); return 0
        chosen, skip = got
    ai = kind if chosen & {'ai-small', 'ai-medium'} else 'none'
    if c.get('maps_note') and 'map' in chosen: notes.append(c['maps_note'].replace('`', ''))
    jobs = plan(cat, chosen, ai, skip); total = sum(j['bytes'] for j in jobs); left = sum(still(lib, j) for j in jobs)
    print(f"\n{c['name']}, {len(chosen)} parts, AI: {ai}\n{len(jobs)} files, {size(total)}. Still to download: about {size(left)}.\nFolder: {lib} ({size(free)} free)")
    for n in notes: print('Note:', n)
    if o.dry_run:
        for j in jobs: print(f"  {size(j['bytes']):>8}  {j['path']}")
        return 0
    if left * 1.05 + 500_000_000 > free: sys.exit('There is not enough free space for this.')
    if asking and input('Start? [Y/n]: ').strip().lower() not in ('', 'y', 'yes'): print('Nothing was downloaded.'); return 0
    remember(lib, c, chosen, ai, extra, skip)

    say('\n1. Writing the emergency pages'); n = pages.render(REPO / 'content', lib, c); copy_tools(lib); say(f"  {n} pages for {c['name']}")
    say('\n2. Downloading'); aside = damaged(lib, jobs)
    try: run(sorted(jobs, key=lambda j: j['bytes']), lib, max(1, min(o.parallel, 8)))
    finally: repaired(lib, aside)
    say('\n3. Making everything searchable'); bad = extract.documents(lib) + with_kiwix(lib, lambda base: extract.collections(lib, base))
    for x in bad: say('  ' + x)
    miss = report(lib, c, chosen, ai, jobs, notes + bad, [j['name'] for j in cat if key(j) in skip and j['part'] in chosen | {'readers', 'ai'}])
    say('\n4. Writing the indexes'); indexes(lib, o.country, cat, jobs)
    say('\n5. Writing checksums'); say(f'  {checksums(lib)} files')
    lost = f"{miss} file{' is' if miss == 1 else 's are'} missing. BUILD-REPORT.md says which and how to add {'it' if miss == 1 else 'them'}.\n" if miss else ''
    print(f'\nDone: {lib}\n{lost}Start it:  bash "{lib}/start.sh"\nAdd or repair something later:  bash "{lib}/5-software/builder/build.sh"\nPrint the pages in 1-emergency. Paper needs no power.')
    if o.meaning or 'ai-meaning' in chosen: by_meaning(lib, o.meaning)
    return 2 if miss else 0


if __name__ == '__main__':
    try: sys.exit(main())
    except (KeyboardInterrupt, EOFError): print('\nStopped. What is downloaded stays, also half files. Run it again to go on from here.'); os._exit(130)
