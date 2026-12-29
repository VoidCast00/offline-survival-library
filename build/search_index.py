#!/usr/bin/env python3
"""Build the full-text search database over all document text. usage: search_index.py LIBRARY"""
import re, sqlite3, sys
from pathlib import Path
sys.dont_write_bytecode = True
sys.path[:0] = [str(Path(__file__).resolve().parent.parent / 'ai/tools' / x) for x in ('', 'vendor')]
from libtools import pages_of
R = Path(sys.argv[1]).resolve(); (R/'.index').mkdir(exist_ok=True); tmp = R/'.index/pages.tmp'; tmp.unlink(missing_ok=True)
db = sqlite3.connect(tmp); db.execute("create virtual table pages using fts5(path unindexed, page unindexed, title, body, boost unindexed, tokenize='porter unicode61')")
n = 0
for f in sorted(p for d in ('1-emergency', '2-survival', '3-knowledge', '4-global') for p in (R/d).rglob('*') if p.suffix in ('.txt', '.md') and p.name != 'INDEX.md'):
    rel = str(f.relative_to(R)); t = f.read_text(encoding='utf-8', errors='replace')
    b = 1.6 if rel.startswith('1-') or f.suffix == '.md' else 0.5 if re.search('OUTDATED|OLD-', rel) else 0.8 if 'collections-text' in rel else 1.0
    if f.suffix == '.md': title = (re.search(r'^# (.+)', t, re.M) or [0, f.stem])[1]; pg = {1: t}
    else: title = (re.search(r'^Title: (.+)', t[:500], re.M) or [0, f.stem.replace('-', ' ')])[1]; pg = pages_of(t)
    for k, v in pg.items():
        if len(v.split()) >= 8: db.execute('insert into pages values(?,?,?,?,?)', (rel, k, title, v, b)); n += 1
db.execute("insert into pages(pages) values('optimize')"); db.commit(); db.execute('vacuum'); db.close(); tmp.rename(R/'.index/pages.db')
print(' ', n, 'pages indexed,', (R/'.index/pages.db').stat().st_size//10**6, 'MB')
