#!/usr/bin/env python3
"""Build an offline survival library for one country. Usually started through build.sh.

Everything is downloaded from the original publishers. Run it again to continue, repair or enlarge a library.
"""
import argparse, os, platform, shutil, socket, subprocess, sys, tarfile, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent; REPO = HERE.parent; sys.path.insert(0, str(HERE))
import extract, pages  # noqa: E402
from fetch import Failed, fetch, fetch_zim, say, sha256, size  # noqa: E402

SIZES = {'pocket': 'emergency pages, manuals and the website', 'small': '+ medical wiki, practical guides, map, reading programs, small AI if you want one',
         'medium': '+ repair guides, most-read Wikipedia articles, medical archives, questions and answers, bootable Linux', 'full': '+ all of English Wikipedia (text)'}
ORDER = list(SIZES); BIG_MAP = 5_000_000_000
AI = {'none': 'no AI', 'standard': 'the makers\' normal model. It may refuse some questions', 'uncensored': 'a model with its refusals removed. It never refuses and never warns you'}


def table(name): return [l.split('\t') for l in (REPO / 'lists' / name).read_text(encoding='utf-8').splitlines() if l.strip() and not l.startswith('#')]


def map_url(m): return f'https://download.kiwix.org/zim/maps/{m}.zim'


def map_size(m):
    try:
        with urllib.request.urlopen(urllib.request.Request(map_url(m), method='HEAD', headers={'User-Agent': 'offline-survival-library-builder/1.0'}), timeout=20) as r: return int(r.headers.get('Content-Length') or 0)
    except (OSError, ValueError): return 1_500_000_000            # not reachable now, or renamed: a careful guess


def plan(c, countries, want, ai, extra, big_map):
    """Everything to fetch, as dicts with kind, path, bytes, urls."""
    level = ORDER.index(want); fits = lambda t: ORDER.index(t) <= level; out = []; folder = f"4-global/{pages.slug(c)}"; notes = []
    for path, b, sha, urls in table('documents.tsv'): out.append({'kind': 'doc', 'path': path, 'bytes': int(b), 'sha': sha, 'urls': urls.split()})
    for d in c['documents']: out.append({'kind': 'doc', 'path': f"{folder}/{d['path']}", 'bytes': 5_000_000, 'sha': '-', 'urls': [d['url']]})
    for t, part, b, sha, path, urls in table('software.tsv'):
        if fits(t) and (part == 'all' or ai != 'none' and part in ('ai', ai)): out.append({'kind': 'soft', 'path': path, 'bytes': int(b), 'sha': sha, 'urls': urls.split()})
    for t, b, path, url in table('archives.tsv'):
        if fits(t): out.append({'kind': 'zim', 'path': path, 'bytes': int(b), 'urls': [url]})
    if level or extra:
        maps = list(c['maps']) if level else []
        for x in extra: maps += countries[x]['maps']
        with ThreadPoolExecutor(8) as ex: sizes = dict(zip(maps, ex.map(map_size, maps)))
        for m, b in sizes.items():
            if b > BIG_MAP and want != 'full' and not big_map: notes.append(f'The map of {c["name"]} is {size(b)}, so it is left out. Add --big-map to get it.'); continue
            out.append({'kind': 'zim', 'path': f'4-global/maps/{m}.zim', 'bytes': b, 'urls': [map_url(m)]})
    if c.get('maps_note') and level: notes.append(c['maps_note'].replace('`', ''))
    return out, notes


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
    done = 0

    def one(j):
        nonlocal done
        state, why = get_one(j, lib); j['state'], j['why'] = state, why; done += 1
        text = {'ok': 'ok', 'have': 'already there', 'changed': 'ok, but a newer edition than the one that was checked', 'missing': f'MISSING: {why}'}[state]
        say(f"  [{done}/{len(jobs)}] {j['path']}: {text}")
    with ThreadPoolExecutor(workers) as ex: list(ex.map(one, jobs))


def copy_tools(lib):
    skip = shutil.ignore_patterns('__pycache__', '*.pyc')
    shutil.copytree(REPO / 'website', lib / '5-software/website', dirs_exist_ok=True, ignore=skip)
    shutil.copytree(REPO / 'ai/tools', lib / '5-software/ai/tools', dirs_exist_ok=True, ignore=skip); shutil.copy2(REPO / 'ai/models.json', lib / '5-software/ai/')
    shutil.copy2(REPO / 'launcher/README.md', lib / '5-software/ai/README.md')
    for f in ('start-ai.sh', 'start-ai.bat'): shutil.copy2(REPO / 'launcher' / f, lib)
    k = lib / '2-survival/shelter/knots'; k.mkdir(parents=True, exist_ok=True); shutil.copy2(REPO / 'content/knots/essential-knots.md', k)
    for f in ('LICENSE', 'LICENSE-CONTENT.md'): shutil.copy2(REPO / f, lib)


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
    if f.is_file(): when = f.stat().st_mtime; old = {l[66:]: l[:64] for l in f.read_text(encoding='utf-8').splitlines()}
    names = sorted(p.relative_to(lib).as_posix() for p in lib.rglob('*') if p.is_file() and '.build' not in p.parts and '__pycache__' not in p.parts and p != f and p.suffix != '.part')
    def one(n):
        s = (lib / n).stat(); return old[n] if n in old and s.st_size > 50e6 and max(s.st_mtime, s.st_ctime) < when else sha256(lib / n)
    with ThreadPoolExecutor(3) as ex: hs = list(ex.map(one, names))
    f.write_text(''.join(f'{h}  {n}\n' for h, n in zip(hs, names)), encoding='utf-8'); return len(names)


def report(lib, c, want, ai, jobs, notes):
    miss = [j for j in jobs if j['state'] == 'missing']; new = [j for j in jobs if j['state'] == 'changed']; o = ['# Build report', '', f"Country: {c['name']}. Size: {want}. AI: {ai}. Built on {time.strftime('%d %B %Y')}.", '']
    if miss:
        o += ['## Missing files', '', 'Some sites refuse automatic downloads, or were not reachable. Two ways to fix it:', '', '1. Run the builder again later. It only fetches what is missing.', '2. Open the address in a browser, save the file under exactly the name shown, then run the builder again.', '']
        for j in miss: o += [f"- `{j['path']}`: {j['why']}"] + [f'  - {u}' for u in (j['urls'] if len(j['urls']) < 3 else j['urls'][:1] + [f"and {len(j['urls']) - 1} more parts, see lists/documents.tsv in the builder"])]
        o.append('')
    if new: o += ['## Newer editions', '', 'The publisher has replaced these files since they were checked. **Page numbers in the emergency pages may no longer fit.**', ''] + [f"- `{j['path']}`" for j in new] + ['']
    if notes: o += ['## Notes', ''] + [f'- {n}' for n in notes] + ['']
    if not (miss or new or notes): o += ['Everything is there.', '']
    (lib / 'BUILD-REPORT.md').write_text('\n'.join(o), encoding='utf-8'); return len(miss)


def ask(text, options, default):
    """options: [(value, line)]. Returns the value."""
    print('\n' + text)
    for i, (_, line) in enumerate(options, 1): print(f'  {i:2}) {line}')
    pre = [v for v, _ in options].index(default) + 1
    while True:
        k = input(f'Number [{pre}]: ').strip() or str(pre)
        if k.isdigit() and 1 <= int(k) <= len(options): return options[int(k) - 1][0]
        print('Please type one of the numbers.')


def main():
    countries = {f.stem: pages.load(REPO / 'countries', f.stem) for f in sorted((REPO / 'countries').glob('*.json'))}
    a = argparse.ArgumentParser(prog='build.sh', description='Build an offline survival library. Without options it asks.')
    a.add_argument('--country', type=str.upper, choices=countries, help='country code'); a.add_argument('--size', choices=ORDER)
    a.add_argument('--ai', choices=AI, help='AI model to include (small and bigger)'); a.add_argument('--also-maps', default='', metavar='CC,CC', help='maps of more countries, or "neighbours"')
    a.add_argument('--big-map', action='store_true', help='include the map even if it is bigger than 5 GB'); a.add_argument('--out', type=Path, help='folder for the library (default ./library-CC)')
    a.add_argument('--yes', '-y', action='store_true', help='do not ask'); a.add_argument('--dry-run', action='store_true', help='only show what would be downloaded')
    a.add_argument('--parallel', type=int, default=4, metavar='N', help='downloads at the same time (default 4)'); o = a.parse_args()
    asking = sys.stdin.isatty() and not o.yes
    if not o.country:
        if not asking: a.error('give a country, for example --country GB')
        o.country = ask('Which country? It decides the emergency numbers, sirens, maps and local advice.', [(k, c['name']) for k, c in countries.items()], next(iter(countries)))
    c = countries[o.country]; bad = pages.problems(c)
    if bad: sys.exit(f'countries/{o.country}.json has a problem:\n  ' + '\n  '.join(bad))
    if not o.size:
        o.size = 'pocket' if not asking else ask('How big?', [(k, f'{k:7}{v}') for k, v in SIZES.items()], 'small')
    if o.size == 'pocket': o.ai = 'none'
    if not o.ai: o.ai = 'none' if not asking else ask('Include an AI that answers from the library? Small models make mistakes, also with doses.', [(k, f'{k:11}{v}') for k, v in AI.items()], 'none')
    extra = [x.strip().upper() for x in (','.join(c['neighbours']) if o.also_maps == 'neighbours' else o.also_maps).split(',') if x.strip()]
    if set(extra) - set(countries): sys.exit('Unknown country for --also-maps: ' + ', '.join(set(extra) - set(countries)))
    if not shutil.which('pdftotext') or not (shutil.which('pdfunite') or shutil.which('qpdf')):
        sys.exit('The program "pdftotext" is needed (package poppler).\n  Debian, Ubuntu, Mint: sudo apt install poppler-utils\n  Fedora: sudo dnf install poppler-utils\n  Arch: sudo pacman -S poppler\n  Mac: brew install poppler')
    lib = (o.out or Path.cwd() / f'library-{o.country}').expanduser().resolve()
    if lib == REPO or lib in REPO.parents: sys.exit('Choose another folder for the library, not the one with the builder.')
    if lib.is_dir() and any(lib.iterdir()) and not (lib / '.build').is_dir(): sys.exit(f'{lib} already has other files in it. Choose an empty or new folder.')
    jobs, notes = plan(c, countries, o.size, o.ai, extra, o.big_map); total = sum(j['bytes'] for j in jobs)
    left = sum(j['bytes'] for j in jobs if not (lib / j['path']).exists()); near = next(p for p in [lib, *lib.parents] if p.exists()); free = shutil.disk_usage(near).free
    print(f"\n{c['name']}, size {o.size}, AI: {o.ai}\n{len(jobs)} files, {size(total)}. Still to download: about {size(left)}.\nFolder: {lib} ({size(free)} free)")
    for n in notes: print('Note:', n)
    if o.dry_run:
        for j in jobs: print(f"  {size(j['bytes']):>8}  {j['path']}")
        return 0
    if left * 1.05 + 500_000_000 > free: sys.exit('There is not enough free space for this.')
    if asking and input('Start? [Y/n]: ').strip().lower() not in ('', 'y', 'yes'): return 0
    (lib / '.build').mkdir(parents=True, exist_ok=True)

    say('\n1. Writing the emergency pages'); n = pages.render(REPO / 'content', lib, c); copy_tools(lib); say(f"  {n} pages for {c['name']}")
    say('\n2. Downloading'); run(sorted(jobs, key=lambda j: j['bytes']), lib, max(1, min(o.parallel, 8)))
    say('\n3. Making everything searchable'); bad = extract.documents(lib) + with_kiwix(lib, lambda base: extract.collections(lib, base))
    for x in bad: say('  ' + x)
    miss = report(lib, c, o.size, o.ai, jobs, notes + bad); env = os.environ | {'PYTHONUTF8': '1'}
    say('\n4. Writing the indexes'); subprocess.run([sys.executable, str(HERE / 'index.py'), str(lib), o.country], check=True, env=env); subprocess.run([sys.executable, str(HERE / 'search_index.py'), str(lib)], check=True, env=env)
    say('\n5. Writing checksums'); say(f'  {checksums(lib)} files')
    print(f'\nDone: {lib}\n' + (f'{miss} files are missing. BUILD-REPORT.md says which ones and how to add them.\n' if miss else '') + f'Open the website:  sh "{lib}/5-software/website/start-website.sh"\nPrint the pages in 1-emergency. Paper needs no power.')
    return 2 if miss else 0


if __name__ == '__main__':
    try: sys.exit(main())
    except (KeyboardInterrupt, EOFError): print('\nStopped. Run it again to continue where it stopped.'); os._exit(130)
