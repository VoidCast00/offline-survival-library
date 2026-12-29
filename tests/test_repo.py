#!/usr/bin/env python3
"""Checks that need no download: country files, page templates, lists, links, private data."""
import re, subprocess, sys, tempfile, unittest
from pathlib import Path
sys.dont_write_bytecode = True
R = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(R / 'build'))
import pages  # noqa: E402
CODES = sorted(f.stem for f in (R / 'countries').glob('*.json')); C = {k: pages.load(R / 'countries', k) for k in CODES}
rows = lambda n: [l.split('\t') for l in (R / 'lists' / n).read_text(encoding='utf-8').splitlines() if l and not l.startswith('#')]
DOCS = {a[0] for a in rows('documents.tsv')}


class Repo(unittest.TestCase):
    def test_countries_are_complete(self):
        self.assertGreaterEqual(len(CODES), 9)
        for k, c in C.items():
            self.assertEqual((k, pages.problems(c)), (c['code'], []))
            self.assertLessEqual(set(c['neighbours']), set(CODES), k)

    def test_every_page_in_every_country(self):
        for k, c in C.items():
            with tempfile.TemporaryDirectory() as d:
                pages.render(R / 'content', Path(d), c); names = {p.name for p in Path(d, '1-emergency').iterdir()}
                docs = DOCS | {f"4-global/{pages.slug(c)}/{x['path']}" for x in c['documents']}
                for p in Path(d, '1-emergency').iterdir():
                    t = p.read_text(encoding='utf-8'); self.assertNotIn('{{', t, (k, p.name)); self.assertTrue(t.startswith('# '))
                    for f in re.findall(r'`(2-survival/[^`]+\.\w+|4-global/[^`]+\.\w+)`', t): self.assertIn(f, docs, (k, p.name))
                    for f in re.findall(r'`([\w-]+\.md)`', t): self.assertIn(f, names, (k, p.name))
                    if '## Source files' in t:
                        body, _, tail = t.partition('## Source files'); have = {int(x) for x in re.findall(r'^(\d+)\. ', tail, re.M)}
                        used = {int(x) for m in re.findall(r'\[(\d[^\]]*)\]', body) for x in re.findall(r'(?:^|; )(\d+)(?=:|;|$)', m)}
                        self.assertLessEqual(used, have, (k, p.name))

    def test_numbers_reach_the_pages(self):
        for k, c in C.items():
            with tempfile.TemporaryDirectory() as d:
                pages.render(R / 'content', Path(d), c); e = Path(d, '1-emergency')
                self.assertIn(f"Call {c['call']['ambulance']}", (e / 'severe-bleeding.md').read_text()); self.assertIn(f"call {c['call']['gas']}", (e / 'blackout.md').read_text())
                for n in c['numbers']: self.assertIn(f"**{n['number']}**", (e / 'numbers-and-sirens.md').read_text())

    def test_no_phone_numbers_in_templates(self):
        for p in (R / 'content/emergency').glob('*.md'):
            self.assertNotRegex(p.read_text(encoding='utf-8'), r'(?i)\bcall (\*\*)?\d{3}\b', p.name)

    def test_lists(self):
        for n, col, width in (('documents.tsv', 0, 4), ('archives.tsv', 2, 4), ('software.tsv', 4, 6)):
            r = rows(n); self.assertEqual({len(a) for a in r}, {width}, n); self.assertEqual(len({a[col] for a in r}), len(r), n)
            for a in r:
                self.assertTrue(all(u.startswith('https://') for u in a[-1].split()), a); self.assertNotRegex(a[col], r'(^/|\.\.)')
        for a in rows('software.tsv'): self.assertRegex(a[3], r'^[0-9a-f]{64}$')
        self.assertEqual({a[0] for a in rows('descriptions.tsv')}, DOCS)

    def test_plans(self):
        for args, want in ((['--country', 'SK', '--size', 'pocket'], '1-emergency'), ):
            r = subprocess.run([sys.executable, str(R / 'build/build.py'), *args, '--dry-run', '--yes'], capture_output=True, text=True); self.assertEqual(r.returncode, 0, r.stderr); self.assertIn('4-global/slovakia/', r.stdout); self.assertNotIn('.gguf', r.stdout)

    def test_nothing_private(self):
        """No home folders, e-mail addresses, private network addresses or machine names."""
        bad = re.compile(r'/home/(?!me\b)\w+|/mnt/\w+|[\w.+-]+@(?:gmail|outlook|proton|yahoo)[\w.]*|\b192\.168\.(?!1\.10\b)\d+\.\d+|\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.(?!0\.9\b)\d+\.\d+|\w+\.ts\.net', re.I)
        for p in R.rglob('*'):
            if p.is_file() and '.git' not in p.parts and 'vendor' not in p.parts and not any(x.startswith('library-') for x in p.parts) and p != Path(__file__).resolve():
                self.assertEqual(bad.findall(p.read_text(encoding='utf-8', errors='replace')), [], p)


if __name__ == '__main__': unittest.main()
