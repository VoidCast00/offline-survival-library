#!/usr/bin/env python3
"""Make the search by meaning for a library: .index/meaning.db. usage: meaning_index.py LIBRARY http://127.0.0.1:5002
The address is a KoboldCpp with an embeddings model. Pieces that did not change are taken from the old file. It can be stopped and goes on later."""
import hashlib, json, os, platform, re, shutil, signal, socket, sqlite3, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
sys.dont_write_bytecode = True
sys.path[:0] = [str(Path(__file__).resolve().parent.parent / 'ai/tools' / x) for x in ('', 'vendor')]
import meaning as M  # noqa: E402


def ask(url, texts):
    r = urllib.request.Request(url.rstrip('/') + '/v1/embeddings', json.dumps({'input': texts}).encode(), {'Content-Type': 'application/json'})
    with urllib.request.urlopen(r, timeout=600) as f: d = json.load(f)
    return [x['embedding'] for x in d['data']], d.get('model', '')


def texts(root):
    """[(path, page, boost, text)] of everything that is searched by meaning. The mixed collections and the archives are left to the word search."""
    from libtools import pages_of
    out, seen = [], set()
    for f in sorted(p for d in ('1-emergency', '2-survival', '4-global') for p in (root / d).rglob('*') if p.suffix in ('.txt', '.md') and p.name != 'INDEX.md'):
        rel = f.relative_to(root).as_posix(); t = f.read_text(encoding='utf-8', errors='replace')
        boost = 1.05 if rel.startswith('1-') else 0.9 if re.search('OUTDATED|OLD-', rel) else 1.0
        if f.suffix == '.md': title = (re.search(r'^# (.+)', t, re.M) or [0, f.stem])[1]; pages = {1: re.sub(r'\n## Source files\b.*', '', re.sub(r'[ \t]*\[\d+(?:: p\.[^\]]*)?\]', '', t), flags=re.S)}
        else: title = (re.search(r'^Title: (.+)', t[:500], re.M) or [0, f.stem.replace('-', ' ')])[1]; pages = pages_of(t)
        for n, x in M.pieces(title, pages):
            if x not in seen: seen.add(x); out.append((rel, n, boost, x))
    return out


def keep_what_fits(root):
    """Without a model: throw out the pieces whose text has changed or is gone, the rest is still right. Returns how many new texts are not in it."""
    file = Path(root) / M.FILE
    if not file.is_file(): return 0
    now = {(r[0], r[1], hashlib.sha256(r[3].encode()).digest()[:12]) for r in texts(Path(root))}; tmp = file.with_name(file.name + '.new'); shutil.copy2(file, tmp); db = sqlite3.connect(tmp)
    try:
        have = {(p, n, h): i for i, p, n, h in db.execute('select rowid, path, page, hash from pieces')}; gone = [(i,) for k, i in have.items() if k not in now]
        db.executemany('delete from pieces where rowid=?', gone); db.commit(); db.execute('vacuum')
    finally: db.close()
    tmp.replace(file) if gone else tmp.unlink(); return len(now - set(have))


def own_ai(lib, work):
    """An AI program and a model for vectors in the library itself, started only for this and only on this computer. Returns False when there is none."""
    pat = {('Linux', 'x86_64'): '*linux-x64*', ('Linux', 'aarch64'): '*linux-arm64*', ('Darwin', 'arm64'): '*mac-arm64*'}.get((platform.system(), platform.machine()), 'none')
    exe = next(iter(sorted((lib / '5-software/ai').glob('koboldcpp' + pat))), None); model = next((p for p in sorted((lib / '5-software/ai/models').glob('*.gguf')) if M.model_of(p.name)[0]), None)
    if not exe or not model: return False
    with socket.socket() as s: s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]
    with tempfile.TemporaryDirectory() as d:
        run = Path(d) / 'koboldcpp'; shutil.copy2(exe, run); run.chmod(0o700)          # the disk may not allow to run programs
        with open(Path(d) / 'log', 'wb') as log: p = subprocess.Popen([str(run), '--embeddingsmodel', str(model), '--host', '127.0.0.1', '--port', str(port), '--usecpu', '--threads', str(max(1, (os.cpu_count() or 2) // 2)), '--skiplauncher', '--quiet'], stdout=log, stderr=log, env=os.environ | {'TMPDIR': d}, start_new_session=True)
        try:
            for _ in range(180):
                if p.poll() is not None: return False
                try:
                    if ask(f'http://127.0.0.1:{port}', [M.PROBE])[0][0]: break
                except (OSError, ValueError, KeyError, IndexError): time.sleep(1)
            else: return False
            work(f'http://127.0.0.1:{port}'); return True
        finally:
            try: os.killpg(p.pid, signal.SIGTERM); p.wait(20)
            except (OSError, subprocess.TimeoutExpired): p.kill()


READY = Path(__file__).resolve().parent / 'meaning-ready.bin'          # finished pieces of the books that everybody gets: only fingerprints and numbers, no text

def ready(info):
    """{fingerprint: numbers} from READY when it was made by the same model with the same settings, else {}."""
    try:
        head, _, data = READY.read_bytes().partition(b'\n'); have = json.loads(head); n = 12 + int(have['dims'])
        if all(have[k] == info[k] for k in ('version', 'model', 'dims')) and len(data) % n == 0 and M.multiply(json.loads(have['probe']), json.loads(info['probe'])) > 0.97: return {data[i:i + 12]: data[i + 12:i + n] for i in range(0, len(data), n)}
    except (OSError, ValueError, KeyError): pass
    return {}


def write_ready(root):
    """For the people who make this project: write READY from the finished search by meaning of a library."""
    db = sqlite3.connect(Path(root) / M.FILE); info = dict(db.execute('select k, v from info')); rows = dict(db.execute("select hash, q from pieces order by hash")); db.close()
    READY.write_bytes(json.dumps(info).encode() + b'\n' + b''.join(h + q for h, q in sorted(rows.items()))); return len(rows)


def make(root, url, say=print):
    probe, name = ask(url, [M.PROBE]); key, m = M.model_of(name)
    if not key: raise ValueError(f'This embeddings model is not known: {name}. Known: {", ".join(M.MODELS)}')
    root = Path(root); file, tmp = root / M.FILE, root / (M.FILE + '.part'); old = {}
    info = {'version': M.VERSION, 'model': key, 'dims': str(m['dims']), 'probe': json.dumps([round(x, 5) for x in M.shorten(probe[0], m['dims'])])}; old.update(ready(info))
    for f in (file, tmp):                                              # finished before, or stopped halfway
        if not f.is_file(): continue
        try:
            db = sqlite3.connect(f); have = dict(db.execute('select k, v from info'))
            if all(have.get(k) == info[k] for k in ('version', 'model', 'dims')) and M.multiply(json.loads(have['probe']), json.loads(info['probe'])) > 0.97: old.update(db.execute('select hash, q from pieces'))
            db.close()
        except (sqlite3.Error, KeyError, ValueError): pass
    rows = [(*r, hashlib.sha256(r[3].encode()).digest()[:12]) for r in texts(root)]; todo = [r for r in rows if r[4] not in old]
    say(f'  {len(rows)} pieces, {len(rows) - len(todo)} already done'); start = last = time.monotonic(); tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp); db.execute('create table info(k text primary key, v text)'); db.execute('create table pieces(path text, page int, boost real, head text, hash blob, q blob)'); db.executemany('insert into info values(?,?)', info.items())
    put = lambda r, q: db.execute('insert into pieces values(?,?,?,?,?,?)', (r[0], r[1], r[2], re.sub(r'\s+', ' ', r[3].split('\n', 1)[-1])[:220], r[4], q))
    for r in rows:
        if r[4] in old: put(r, old[r[4]])
    db.commit(); bad = 0
    for i in range(0, len(todo), 16):
        part = todo[i:i + 16]; got = ask(url, [r[3] for r in part])[0]
        for r, v in zip(part, got):
            if len(v) < m['dims']: bad += 1; continue
            put(r, M.pack(M.shorten(v, m['dims'])))
        db.commit(); now = time.monotonic()
        if now - last > 20: last = now; n = i + len(part); say(f'  ... {n * 100 // len(todo)} %, about {round((now - start) / n * (len(todo) - n) / 60) + 1} minutes left')
    if bad > len(rows) // 100: raise ValueError(f'{bad} pieces got no answer from the model')
    db.execute('vacuum'); db.close(); tmp.replace(file); say(f'  done, {file.stat().st_size // 10**6} MB, {round((time.monotonic() - start) / 60)} minutes'); return len(rows)


if __name__ == '__main__' and sys.argv[1] == '--write-ready': print(write_ready(sys.argv[2]), 'pieces')
elif __name__ == '__main__': make(sys.argv[1], sys.argv[2], lambda s: print(s, flush=True))
