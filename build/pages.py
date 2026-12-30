"""Fill the page templates with the numbers, sirens and words of one country."""
import json, re

TOKEN = re.compile(r'\{\{(\w+)\}\}')
UNMAS = '2-survival/war/mines-and-explosives/unmas-landmine-erw-ied-safety-handbook-2015.pdf'


def load(folder, code):
    return json.loads((folder / f'{code.upper()}.json').read_text(encoding='utf-8'))


def slug(c): return re.sub(r'[^a-z]+', '-', c['name'].lower()).strip('-')


def values(c):
    top = [n for n in c['numbers'] if n.get('short')]
    return {'country': c['name'], 'country_folder': slug(c), 'ambulance': c['call']['ambulance'], 'fire': c['call']['fire'], 'police': c['call']['police'], 'gas': c['call']['gas'], 'poison': c['call']['poison'], 'crisis': c['call']['crisis'],
            'numbers_line': ', '.join(f"**{n['number']}** ({n['short'].lower()})" for n in top)}


def fill(text, vals):
    def one(m):
        if m[1] not in vals: raise KeyError(f'unknown placeholder {m[0]}')
        return vals[m[1]]
    return TOKEN.sub(one, text)


def numbers_page(c):
    """The page 'numbers and sirens' is written completely from the country file."""
    local = any(n['local'] for n in c['numbers']); o = [f"# Emergency numbers and sirens ({c['name']})", '', '**In a crisis, phones and mobile networks may be down or overloaded.** Write these numbers on paper. Keep a battery radio.', '', '## Numbers', '']
    o += [f"| Number | For | {c['language']} word |", '|---|---|---|'] if local else ['| Number | For |', '|---|---|']
    o += [f"| **{n['number']}** | {n['for']} |" + (f" {n['local']} |" if local else '') for n in c['numbers']]
    o += ['', c['numbers_from'], '', '## Sirens and alerts', '', '| Sound | Length | Meaning |', '|---|---|---|'] + [f"| {s['sound']} | {s['length']} | {s['meaning']} |" for s in c['sirens']]
    o += ['', f"{c['siren_note']} {c['sirens_from']}", '', '## Do this first when you hear a warning', ''] + [f'{i}. {s}' for i, s in enumerate(c['steps'], 1)] + ['', c['steps_from'], '', 'In an air raid or attack, also see `air-raid-and-shelling.md`.', '']
    o += ['## Do not', '', '- Do not call emergency numbers to ask what a siren means. Call only if you need help.', '- Do not go outside to look.', '', '## What to say on the phone', '', 'Say slowly: **what** happened, **where**, **when**, and **how many** are hurt. [1: p. 84]', '']
    if c['words']: o += [f"## {c['language']} words", '', f"| {c['language']} | English |", '|---|---|'] + [f'| {a} | {b} |' for a, b in c['words']] + ['']
    o += ['## Source files', '', '`[1: p. 5]` means source 1, PDF page 5. Web pages were checked on the date shown, some only through search results. **Numbers and siren rules can change: check them once a year.**', '', f'1. `{UNMAS}`']
    for i, s in enumerate(c['sources'], 2): o.append(f"{i}. `{s['file']}` ({s['title']})" if 'file' in s else f"{i}. {s['title']}, checked {s['checked']}: `{s['url']}`")
    return '\n'.join(o) + '\n'


def render(content, out, c):
    """Write every emergency page to out/1-emergency. Returns the number of pages."""
    vals = values(c); d = out / '1-emergency'; d.mkdir(parents=True, exist_ok=True); n = 1
    for f in sorted((content / 'emergency').glob('*.md')): (d / f.name).write_text(fill(f.read_text(encoding='utf-8'), vals), encoding='utf-8'); n += 1
    (d / 'numbers-and-sirens.md').write_text(numbers_page(c), encoding='utf-8')
    return n


def problems(c):
    """What is wrong or missing in a country file. Empty list = good."""
    bad = [f'"{k}" is missing' for k in ('code', 'name', 'adjective', 'language', 'numbers', 'numbers_from', 'call', 'sirens', 'sirens_from', 'siren_note', 'steps', 'steps_from', 'words', 'sources', 'maps', 'neighbours', 'documents') if k not in c]
    if bad: return bad
    known = {n['number'] for n in c['numbers']}
    for k in ('ambulance', 'fire', 'police', 'gas', 'poison', 'crisis'):
        if k not in c['call']: bad.append(f'call.{k} is missing'); continue
        for x in re.findall(r'\d[\d -]*\d', c['call'][k]):
            if x not in known: bad.append(f'call.{k} uses {x}, which is not in the list of numbers')
    if not 1 <= sum(bool(n.get('short')) for n in c['numbers']) <= 4: bad.append('give 1 to 4 numbers a "short" text, for the top of every page')
    for k in ('numbers_from', 'sirens_from', 'steps_from'):
        used = [int(x) for x in re.findall(r'\[(\d+)', c[k])]
        if not used: bad.append(f'{k} names no source')
        bad += [f'{k} names source {x}, which does not exist' for x in used if not 1 <= x <= len(c['sources']) + 1]
    for s in c['sources']:
        if 'file' not in s and not (s.get('url', '').startswith('https://') and s.get('checked')): bad.append(f"source \"{s.get('title')}\" needs an https address and the date it was read")
    for d in c['documents']:
        if not d['url'].startswith('https://') or '/' in d['path'] or d['path'].startswith('.'): bad.append(f"document {d['path']}: bad address or file name")
    return bad


def own_books(lib):
    """What the owner wrote in MY-BOOKS.md about their own files and folders: {path: {'title', 'about', 'caution'}}. See docs/add-documents.md."""
    f = lib / 'MY-BOOKS.md'; out, now, field = {}, None, ''
    for line in f.read_text(encoding='utf-8-sig', errors='replace').splitlines() if f.is_file() else []:
        head, part = re.match(r'##+ +`?(?:\./|/)?(.+?)/?`? *$', line), re.match(r'[-* ]*(title|about|caution)[* ]*:[* ]*(.*)', line, re.I)
        if head: now = out.setdefault(head[1], {'title': '', 'about': '', 'caution': ''}); field = ''
        elif now is None: continue
        elif part: field = part[1].lower(); now[field] = part[2].strip()
        elif not line.strip(): field = ''
        elif field: now[field] = f'{now[field]} {line.strip()}'.strip()         # a long text on more than one line
    return out
