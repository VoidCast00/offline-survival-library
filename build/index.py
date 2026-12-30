#!/usr/bin/env python3
"""Generate every INDEX.md, the file list FILES.md and the source warnings from what is on the disk. usage: index.py LIBRARY COUNTRY"""
import json, re, sys
from pathlib import Path
sys.dont_write_bytecode = True
import pages
R = Path(sys.argv[1]).resolve(); HERE = Path(__file__).resolve().parent.parent
C = pages.load(HERE/'countries', sys.argv[2]); V = pages.values(C); FOLDER = f"4-global/{V['country_folder']}"
DESC = {}
for l in (HERE/'lists/descriptions.tsv').read_text(encoding='utf-8').splitlines():
    a = l.split('\t')
    if len(a) >= 4 and (R/a[0]).exists(): DESC[a[0]] = a[1:4]
for d in C['documents']:
    if (R/FOLDER/d['path']).exists(): DESC[f"{FOLDER}/{d['path']}"] = [d['title'], d['about'], d['caution'] or '-']
ZIMS = ' '.join(p.name for p in (R/'3-knowledge').rglob('*.zim')) if (R/'3-knowledge').is_dir() else ''
AI = any((R/'5-software/ai').glob('koboldcpp*')); HAS = lambda d: (R/d).is_dir()
DIRS = {
 '1-emergency': 'Short action pages. Open these first when something is happening now.',
 '2-survival': 'Manuals and books (PDF) by topic: water, medical, war, power, food, shelter, self-defence, communication, repair.',
 '3-knowledge': 'Big archives: ' + (', '.join(t for t, k in (('Wikipedia', 'wikipedia_en_[at]'), ('medical encyclopedias', 'mdwiki|medlineplus|wikipedia_en_medicine'), ('repair guides', 'ifixit'), ('how-to and energy sites', 'appropedia|energypedia|solar|cd3wd|zimgit'), ('Q&A', 'stackexchange'), ('textbooks', 'wikibooks')) if re.search(k, ZIMS)) or 'none in this copy') + '. Search them with search_archives.',
 '4-global': f"{'Offline maps and official' if HAS('4-global/maps') else 'Official'} advice for {C['name']}.",
 '5-software': 'Programs that work without internet: ' + ', '.join(['the library website'] + [t for d, t in (('kiwix-readers', 'readers for the archives'), ('pdf-readers', 'PDF reader'), ('phone-maps', 'phone maps'), ('bootable-linux', 'bootable Linux')) if HAS('5-software/' + d)] + (['AI program'] if AI else [])) + '.',
 '2-survival/water': 'Find, clean, store and test water.', '2-survival/water/treatment': 'Boiling, bleach, sun, sand filter.', '2-survival/water/supply': 'Wells, tanks, trucks, latrine distances.', '2-survival/water/quality': 'Limits for chemicals and germs.',
 '2-survival/medical': 'First aid, injuries, illness, medicines, birth, teeth, mental health.', '2-survival/medical/first-aid': 'What to do before a doctor.', '2-survival/medical/injuries': 'Bleeding, burns, cold injuries.', '2-survival/medical/injuries/bleeding': 'Severe bleeding and tourniquets.', '2-survival/medical/injuries/burns': 'Burn care over days.', '2-survival/medical/injuries/cold': 'Frostbite and trench foot.', '2-survival/medical/general': 'Books on diagnosing and treating illness without a hospital.', '2-survival/medical/medicines': 'Doses and warnings for medicines.', '2-survival/medical/childbirth': 'Pregnancy, birth, newborns.', '2-survival/medical/dental': 'Toothache, abscess, extraction.', '2-survival/medical/mental-health': 'Stress and panic.',
 '2-survival/war': 'Shelling, air raids, mines, nuclear, chemical, shelters, family planning.', '2-survival/war/civilian-guides': 'Household guides for war and crisis.', '2-survival/war/mines-and-explosives': 'Recognise and avoid mines and unexploded weapons.', '2-survival/war/nuclear': 'Fallout, shelter, radiation.', '2-survival/war/chemical-biological': 'Chemical and biological exposure.', '2-survival/war/shelters': 'Protective positions and shelter building.', '2-survival/war/family': 'Money, documents, planning.',
 '2-survival/power': 'Outages, generators, solar, batteries, wiring.', '2-survival/power/outage': 'Living without power, generators, carbon monoxide.', '2-survival/power/solar-and-batteries': 'Small solar systems and lead-acid batteries.', '2-survival/power/wiring': 'Electrical installation (US standard).',
 '2-survival/food': 'Preserve, grow, raise and trap food.', '2-survival/food/preserving': 'Canning and preserving.', '2-survival/food/growing': 'Seeds.', '2-survival/food/animals': 'Chickens and rabbits.', '2-survival/food/trapping': 'Trapping (old book).',
 '2-survival/shelter': 'Wilderness survival, cold, navigation, knots, simple buildings.', '2-survival/shelter/wilderness': 'General survival manual: fire, shelter, water, food.', '2-survival/shelter/cold-weather': 'Clothing and living in winter.', '2-survival/shelter/navigation': 'Map and compass.', '2-survival/shelter/knots': 'Knots, ropes, lifting loads.', '2-survival/shelter/building': 'Simple huts and shelters.',
 '2-survival/self-defence': 'Avoiding violence, unarmed defence, knives as tools.', '2-survival/self-defence/awareness': 'Spotting danger, calming people, leaving.', '2-survival/self-defence/combatives': 'Unarmed defence manuals.', '2-survival/self-defence/knives': 'Choosing, using and sharpening knives.',
 '2-survival/communication': 'Radio and signals.', '2-survival/communication/radio': 'Ham bands and improvised antennas.', '2-survival/communication/signals': 'Visual signals.',
 '2-survival/repair': 'Sanitation, carpentry, hand tools.', '2-survival/repair/sanitation': 'Toilets, waste, hygiene.', '2-survival/repair/tools': 'Carpentry and saws.',
 '3-knowledge/wikipedia': 'English Wikipedia.', '3-knowledge/medical': 'Medical archives.', '3-knowledge/practical': 'Repair, appropriate technology, energy, survival collections.', '3-knowledge/general': 'Textbooks.', '3-knowledge/q-and-a': 'Questions and answers by practitioners.',
 '3-knowledge/collections-text': 'Searchable text of the PDFs inside the zimgit and USDA archives.', '3-knowledge/collections-text/post-disaster': 'Post-disaster collection by topic. Mixed quality; prefer 2-survival.',
 '4-global/maps': 'Offline maps, opened in a browser or a Kiwix reader.', FOLDER: f"Official advice from {C['name']}.",
 '5-software/kiwix-readers': 'Open the ZIM archives without the server.', '5-software/phone-maps': 'Offline phone maps. Download map regions in the app while there is internet.', '5-software/ai': 'Everything start-ai needs: KoboldCpp, models, tools.' if AI else 'Only the tools for an AI. This copy has no AI program and no model.', '5-software/ai/models': 'Small AI models. They make mistakes.', '5-software/ai/tools': 'Scripts that let the AI read the library.', '5-software/ai/runtime': 'Python for Windows.', '5-software/builder': 'The builder of this library. Adds and repairs parts: `bash 5-software/builder/build.sh`.', '5-software/website': 'The library website, runs on any computer with Python.', '5-software/bootable-linux': 'Linux that runs from a USB stick.', '5-software/pdf-readers': 'PDF reader for Windows.'}
ZIM = {'wikipedia_en_all_mini': 'The introduction of every English Wikipedia article', 'wikipedia_en_all_nopic': 'All of English Wikipedia, no pictures', 'wikipedia_en_top': 'Most-read Wikipedia articles, with pictures', 'wikipedia_en_medicine': 'Medical Wikipedia articles, with pictures', 'mdwiki': 'Medical encyclopedia edited by doctors', 'medlineplus': 'US health encyclopedia for patients (January 2025)', 'zimgit-medicine': '12 medical and first aid PDFs', 'irp.fas.org': 'US military medicine manuals', 'nhs.uk': 'UK patient information on medicines', 'ifixit': 'Step-by-step repair guides with photos', 'energypedia': 'Solar, cooking and off-grid energy', 'solar.lowtech': 'Low-tech Magazine: low-energy solutions', 'zimgit-post-disaster': '102 mixed survival PDFs', 'appropedia': 'Low-cost technology projects', 'cd3wdproject': 'Development library: farming, water, health, building', 'zimgit-food': 'Outdoor cooking PDFs', 'zimgit-knots': 'Knot books', 'zimgit-water': 'Water treatment PDFs', 'usda-2015': 'USDA home canning guide', 'wikibooks': 'Open textbooks, no pictures', 'maps_en_': 'Map: '}
SOFT = {'start.sh': 'START HERE on Linux or Mac: opens the library, and the AI if there is one', 'chats.py': 'Part of the library website: keeps the chats with the AI', 'meaning.py': 'Part of the AI tools: the search by meaning', 'link.py': 'Part of the library website: the AI on another computer', 'lend.py': 'Lends the AI of this computer to a library website, used by start.sh', 'home.py': 'Part of the library website: addresses in the home network', 'icons.py': 'Part of the library website: small drawings', 'start-ai.sh': 'Used by start.sh: checks the computer and picks an AI that fits', 'start-ai.bat': 'Starts the AI or the website on Windows. Never tested on real Windows', 'Qwen3.5-4B-Q4': 'Medium AI model, about 8 GB memory. Makes mistakes', 'Qwen3.5-2B-Q4': 'Small AI model, about 4 GB memory. Makes many mistakes', 'settings.json': 'Your own settings, for example the address of the AI', 'MY-NOTES': 'Your own notes. They are shown in START-HERE.md', 'BUILD-REPORT': 'What was built, and what is missing', 'Qwen3.5-4B-heretic': 'Medium AI model without refusals, about 8 GB memory. Makes mistakes', 'Huihui-Qwen3.5-2B': 'Small AI model without refusals, about 4 GB memory. Makes many mistakes', 'models.json': 'Memory needs of known AI models, used by start-ai', 'python-3.14': 'Python for Windows, used by start-ai.bat', 'koboldcpp-1.127.1-mac': 'KoboldCpp for Mac M1 or newer', 'server.py': 'The library website', 'start-website.sh': 'Starts the library website on Linux', 'start-website.bat': 'Starts the library website on Windows. Not tested on real Windows', 'libtools.py': 'Library search and reading, used by the AI', 'mcp_server.py': 'Offers the library to other AI programs (MCP)', 'fieldmd.py': 'Part of the library website', 'reader.py': 'Part of the library website: shows archive pages', 'askai.py': 'Part of the library website: questions to the AI', 'urgent.py': 'Part of the AI tools: knows which emergency page fits a danger', 'Qwen3-Embedding': 'Small extra model for the search by meaning. It cannot chat', 'Qwen4-35B': 'Big AI model, about 24 GB memory or more. Makes mistakes', 'ask.py': 'Ask the AI in a terminal, answers with sources', 'kiwix-desktop_x86': 'Kiwix reader for Linux PC', 'kiwix-desktop_windows': 'Kiwix reader for Windows', 'kiwix-android': 'Kiwix reader for Android', 'kiwix-tools_linux-x86_64': 'Archive server for Linux PCs, used by start.sh', 'kiwix-tools_linux-aarch64': 'Archive server for Linux on ARM, for example Raspberry Pi', 'kiwix-tools_macos': 'Archive server for Mac M1 or newer', 'kiwix-tools_win': 'Archive server for Windows', 'CoMaps': 'Offline maps with routing for Android', 'koboldcpp-1.127.1-linux': 'KoboldCpp for Linux (no NVIDIA CUDA; Vulkan works)', 'koboldcpp-1.127.1-windows': 'KoboldCpp for Windows (no NVIDIA CUDA)', 'debian-live': 'Debian Linux desktop, runs from USB', 'ventoy': 'Puts ISO files on a USB stick', 'SumatraPDF': 'PDF reader for Windows'}
for k, v in pages.own_books(R).items():                        # what the owner wrote about their own files and folders
    if not (R/k).exists(): print(f'  MY-BOOKS.md: there is no {k}')
    elif (R/k).is_dir(): DIRS.setdefault(k, v['about'] or v['title'])
    elif k in DESC: print(f'  MY-BOOKS.md: {k} already has a description')
    else: DESC[k] = [v['title'] or Path(k).stem.replace('-', ' '), v['about'], v['caution'] or '-']
def size(n): return f'{n/1e9:.1f} GB' if n >= 1e9 else f'{n/1e6:.0f} MB' if n >= 1e6 else f'{max(1, n//1000)} KB'
def about(p):
    rel = str(p.relative_to(R))
    if rel in DESC: return (DESC[rel][0].rstrip('.') + '. ' + DESC[rel][1]).strip()
    if p.suffix == '.md': t = p.read_text(encoding='utf-8'); return (re.search(r'^# (.+)', t, re.M) or [0, p.stem])[1]
    if p.suffix == '.txt':
        t = p.read_text(encoding='utf-8', errors='replace')[:700]; g = lambda k: (re.search(rf'^{k}: (.+)', t, re.M) or [0, ''])[1]
        return f"{g('Title')} ({g('Author')}). {g('About')[:110]}" if g('Title') else ''
    for d in (ZIM, SOFT):
        for k, v in d.items():
            if p.name.startswith(k): return v + (p.name[len(k):].split('_')[0].title() if v == 'Map: ' else '')
    if 'stackexchange' in p.name: return f"Q&A site: {p.name.split('.')[0]}"
    return ''
def items(d):
    ds = sorted(x for x in d.iterdir() if x.is_dir() and not x.name.startswith('.') and x.name not in ('vendor', 'static', 'tests', 'builder', '__pycache__'))
    fs = sorted(x for x in d.iterdir() if x.is_file() and x.name != 'INDEX.md' and not x.name.startswith('.') and x.suffix not in ('.part', '.tmp') and not (x.suffix == '.txt' and any(x.with_suffix(e).exists() for e in ('.pdf', '.epub', '.html'))))
    return ds, fs
undesc = []; allf = []
def folder(d):
    rel = str(d.relative_to(R)); ds, fs = items(d); o = [f'# {rel}', '', DIRS.get(rel, d.name.replace('-', ' ').capitalize() + '.'), '']
    if ds: o += ['## Folders', ''] + [f"- `{rel}/{x.name}`: {DIRS.get(f'{rel}/{x.name}', x.name.replace('-', ' '))} ({sum(1 for y in x.rglob('*') if y.is_file() and y.name != 'INDEX.md' and not (y.suffix == '.txt' and any(y.with_suffix(e).exists() for e in ('.pdf', '.epub', '.html'))))} files)" for x in ds] + ([f"- `{rel}/builder`: {DIRS[f'{rel}/builder']}"] if (d/'builder').is_dir() else []) + ['']
    if fs:
        o += ['## Files', '']
        for x in fs:
            a = about(x); allf.append((x, a))
            if not a: undesc.append(str(x.relative_to(R)))
            o.append(f'- `{rel}/{x.name}` ({size(x.stat().st_size)}): {a}')
    (d/'INDEX.md').write_text('\n'.join(o).rstrip() + '\n', encoding='utf-8')
    for x in ds: folder(x)
tops = [R/x for x in list(DIRS)[:5] if (R/x).is_dir()]
for d in tops: folder(d)
em = [f'- `1-emergency/{p.name}`: {about(p)}' for p in sorted((R/'1-emergency').glob('*.md')) if p.name != 'INDEX.md']
(R/'INDEX.md').write_text('# Library: top index\n\n' + '\n'.join(f'- `{d.name}`: {DIRS[d.name]}' for d in tops) + '\n\n## Emergency pages\n\n' + '\n'.join(em) + '\n\n## Survival topics\n\n' + '\n'.join(f'- `2-survival/{x.name}`: {DIRS.get(f"2-survival/{x.name}", x.name.replace("-", " "))}' for x in items(R/'2-survival')[0]) + '\n', encoding='utf-8')
(R/'.index').mkdir(exist_ok=True); (R/'.index/warnings.json').write_text(json.dumps({k: v[2] for k, v in DESC.items() if v[2] not in ('-', '')}, indent=0))
out = []
last = None
for x, a in allf:
    if x.parent != last: last = x.parent; out += ['', f'### {last.relative_to(R)}', '']
    out.append(f'- {a or x.name}\n  `{x.relative_to(R)}`')
own = R/'MY-NOTES.md'; notes = own.read_text(encoding='utf-8', errors='replace').strip() if own.is_file() else ''      # the owner's own words: shown, never changed
if notes: notes = '## Notes for this copy\n\n' + re.sub(r'^#+(?= )', lambda m: '#' * max(3, len(m[0])), re.sub(r'^# .*\n+', '', notes), flags=re.M) + '\n\n'
(R/'START-HERE.md').write_text(pages.fill((HERE/'content/START-HERE.md').read_text(encoding='utf-8'), V | {'notes': notes}), encoding='utf-8')
(R/'FILES.md').write_text('# Every file\n\nFirst line: what it is. Then where it is.\n\n' + '\n'.join(out).strip() + '\n', encoding='utf-8')
(R/'AI-GUIDE.md').write_text(pages.fill((HERE/'content/AI-GUIDE.md').read_text(encoding='utf-8'), V), encoding='utf-8')
old = R/'.index/country.json'; mine = R/'settings.json'
if old.exists() and not mine.exists():                        # the owner's addresses used to be in this file: move them, never drop them
    try: keep = {k: v for k, v in json.loads(old.read_text(encoding='utf-8')).items() if k in ('ai', 'kiwix')}
    except (ValueError, AttributeError): keep = {}
    if keep: mine.write_text(json.dumps(keep, indent=1) + '\n', encoding='utf-8'); print('  your addresses are now in settings.json')
old.write_text(json.dumps({'code': C['code'], 'name': C['name'], 'numbers': [[n['number'], n['short']] for n in C['numbers'] if n.get('short')], 'poison': C['call']['poison'].strip(',').replace('`', ''), 'crisis': C['call']['crisis']}, ensure_ascii=False), encoding='utf-8')
print(f'  {len(allf)} files listed'); own = [x for x in undesc if x[0] in '24']; rest = [x for x in undesc if x not in own]; rest and print('  without a description:', rest)
own and print('  Found, but nobody has said what is in them: ' + ', '.join(own) + '\n  Describe them in MY-BOOKS.md. How: 5-software/builder/docs/add-documents.md')
