"""Downloads: resumable, checked, and polite. Standard library only."""
from concurrent.futures import ThreadPoolExecutor
import hashlib, re, ssl, threading, time, urllib.error, urllib.request
from pathlib import Path

AGENT = {'User-Agent': 'offline-survival-library-builder/1.0'}
SAY = threading.Lock()
GOT = [0]                       # bytes downloaded since the start, for the progress line


def say(*a):
    with SAY: print(*a, flush=True)


def together(work, things, workers):
    """list(map(work, things)) with several threads. Ctrl+C ends it at once and does not wait for the running ones."""
    ex = ThreadPoolExecutor(workers); jobs = [ex.submit(work, x) for x in things]
    try: return [j.result() for j in jobs]
    except KeyboardInterrupt: print('\nStopping...', flush=True); raise
    finally: ex.shutdown(wait=False, cancel_futures=True)


def size(n):
    return f'{n/1e9:.1f} GB' if n >= 1e9 else f'{n/1e6:.0f} MB' if n >= 1e6 else f'{max(1, n//1000)} KB'


def get(url, seconds=60):
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=seconds) as r: return r.read()


def sha256(path, kind='sha256'):
    h = hashlib.new(kind)
    with open(path, 'rb') as f:
        while b := f.read(1 << 20): h.update(b)
    return h.hexdigest()


def looks_right(path):
    """Does the start of the file fit its name? Catches error pages saved as documents."""
    name = path.name.removesuffix('.part')
    with open(path, 'rb') as f: b = f.read(2048)
    want = {'.pdf': b'%PDF', '.epub': b'PK', '.zip': b'PK', '.apk': b'PK', '.gz': b'\x1f\x8b', '.zim': b'ZIM\x04', '.gguf': b'GGUF', '.exe': b'MZ'}.get(Path(name).suffix)
    if want: return want in b[:1024] if want == b'%PDF' else b.startswith(want)
    if name.endswith(('.html', '.htm')): return b'<' in b and re.search(rb'<(!doctype|html|head)', b, re.I) is not None
    return bool(b)


class Failed(Exception): pass


def download(url, target, tries=5, known=False):
    """Fetch url to target.part, going on where it stopped last time. Returns (the .part path, was the site's certificate right?).
    known: we have the checksum of the file. Only then a certificate that this computer does not know is no reason to stop."""
    target.parent.mkdir(parents=True, exist_ok=True); part = target.with_name(target.name + '.part'); why = ''; proven = True
    for n in range(tries):
        have = part.stat().st_size if part.exists() else 0; got = 0
        try:
            q = urllib.request.Request(url, headers=AGENT | ({'Range': f'bytes={have}-'} if have else {}))
            with urllib.request.urlopen(q, timeout=60, context=None if proven else ssl._create_unverified_context()) as r:
                resumed = r.status == 206 and (r.headers.get('Content-Range') or '').startswith(f'bytes {have}-')
                left = r.headers.get('Content-Length')
                with open(part, 'ab' if resumed else 'wb') as f:
                    while b := r.read(1 << 18):
                        f.write(b); got += len(b); GOT[0] += len(b)
                if left and got < int(left): raise OSError('the connection stopped early')
            return part, proven
        except urllib.error.HTTPError as e:
            why = f'the site answered {e.code}'
            if e.code == 416 and have:           # nothing left to fetch, or a stale part
                if n == 0: return part, proven
                part.unlink()
            elif e.code in (400, 401, 403, 404, 410, 451): break
        except (OSError, ValueError) as e:
            why = str(getattr(e, 'reason', e))
            if known and proven and isinstance(getattr(e, 'reason', e), ssl.SSLCertVerificationError): proven = False; continue
        if got: continue                         # there was progress: go on at once
        time.sleep(min(2 ** n, 20))
    raise Failed(why or 'the connection kept stopping')


def fetch(url, target, sha='', strict=True, tries=5):
    """Download and check. Returns 'have', 'ok' or 'changed' (a document that the publisher has replaced)."""
    if target.is_file() and target.stat().st_size: return 'have'
    known = bool(sha and sha != '-'); half = target.with_name(target.name + '.part').exists()
    part, proven = download(url, target, tries, known); good, same = looks_right(part), not known or sha256(part) == sha
    if half and not (good and same):             # the half file from last time was damaged: once more from the start
        part.unlink(); part, proven = download(url, target, tries, known); good, same = looks_right(part), not known or sha256(part) == sha
    if not good: part.unlink(); raise Failed('the site sent something else than the file')
    state = 'ok'
    if not same:
        if strict or not proven: part.unlink(); raise Failed('the checksum is wrong, so the file was thrown away')
        state = 'changed'
    part.rename(target); return state


def newest(url):
    """Kiwix removes old versions. Find the newest file of the same series in the same folder."""
    folder, name = url.rsplit('/', 1); m = re.match(r'(.+_)\d{4}-\d{2}[a-z]?\.zim$', name)
    if not m: return None
    found = re.findall(r'href="(?:\./)?(' + re.escape(m[1]) + r'\d{4}-\d{2}[a-z]?\.zim)"', get(folder + '/').decode('utf-8', 'replace'))
    return f'{folder}/{max(found)}' if found else None


def fetch_zim(url, folder):
    """One Kiwix archive, checked against the checksum that Kiwix publishes. Returns (state, path)."""
    name = url.rsplit('/', 1)[1]; series = re.sub(r'\d{4}-\d{2}[a-z]?\.zim$', '', name)
    old = sorted(p for p in folder.glob(series + '*.zim') if re.fullmatch(re.escape(series) + r'\d{4}-\d{2}[a-z]?\.zim', p.name)) if folder.is_dir() else []
    if old: return 'have', old[-1]
    try: want = get(url + '.sha256')
    except urllib.error.HTTPError as e:
        if e.code != 404: raise Failed(f'the site answered {e.code}') from None
        new = newest(url)
        if not new or new == url: raise Failed('this archive no longer exists') from None
        say(f'  {name} is gone, using the newer {new.rsplit("/", 1)[1]}'); url = new; want = get(url + '.sha256')
    m = re.match(rb'[0-9a-f]{64}', want)
    if not m: raise Failed('no checksum was published')
    target = folder / url.rsplit('/', 1)[1]; return fetch(url, target, m[0].decode(), tries=12), target
