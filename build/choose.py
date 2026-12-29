"""The list to tick: every part of the library with its size, and a running total. Works in any terminal."""
import re, shutil, textwrap
from fetch import size


def weigh(cat, part): return sum(j['bytes'] for j in cat if j['part'] == part and j.get('ai', 'all') in ('all', 'standard'))


def numbers(text, top):
    """'3 5, 9-12' -> [3, 5, 9, 10, 11, 12], or None if something else was typed."""
    out = []
    for x in re.split(r'[\s,]+', text.strip()):
        m = re.fullmatch(r'(\d{1,3})(?:-(\d{1,3}))?', x)
        if not m: return None
        a, b = int(m[1]), int(m[2] or m[1])
        if not 1 <= a <= b <= top: return None
        out += range(a, b + 1)
    return out


def duration(b):
    m = b * 8 / 50e6 / 60
    return 'about a minute' if m < 2 else f'about {round(m)} minutes' if m < 90 else f'about {m / 60:.0f} hours'


def show(parts, ids, cat, chosen, plan, kept, free, always):
    wide = min(shutil.get_terminal_size((100, 40)).columns, 120); group = None
    print(f"\nWHAT DO YOU WANT IN YOUR LIBRARY?\n\n      [x]  {size(sum(j['bytes'] for j in cat if j['part'] == '')):>7}  {always}")
    for n, k in enumerate(ids, 1):
        p = parts[k]
        if p['group'] != group: group = p['group']; print(f'\n{group}')
        line = f"{n:4}  [{'x' if k in chosen else ' '}]  {size(weigh(cat, k)):>7}  {p['title']}"; rest = wide - len(line) - 2
        print(line + (': ' + textwrap.shorten(p['about'], rest, placeholder='...') if rest > 20 else ''))
    jobs = plan(cat, chosen, 'standard'); have = {j['path'] for j in kept}; left = sum(j['bytes'] for j in jobs if j['path'] not in have); more = sum(j['bytes'] for j in jobs if j['part'] in ('readers', 'ai', 'extra'))
    print(f"\nTotal: {size(sum(j['bytes'] for j in jobs))}" + (f" (with {size(more)} of programs{' and extra maps' if any(j['part'] == 'extra' for j in jobs) else ''} that the ticked parts need)" if more else ''))
    if left: print(f"To download: {size(left)}, {duration(left)} at 50 Mbit/s.", end=' ')
    else: print('Everything ticked is already here.', end=' ')
    print(f'Free on this disk: {size(free)}.')
    room = left * 1.05 + 500_000_000 <= free
    if not room: print('NOT ENOUGH SPACE. Untick something, or start again with another disk.')
    return room


def tick(parts, cat, chosen, preset, presets, plan, kept, free, always, lib):
    """Ask until the choice is fine. Returns the set of part names, or None for "stop"."""
    ids = [k for k in parts if any(j['part'] == k for j in cat)]; chosen = {k for k in chosen if k in ids}
    if kept: print(f'\nThere is already a library in {lib}. Unticking a part does not delete it.')
    room = show(parts, ids, cat, chosen, plan, kept, free, always)
    while True:
        print(f"\nType numbers to tick or untick, for example: 3 10 14-16\nOr a ready-made choice: {', '.join(presets)}. Enter = go on, q = stop.")
        k = input('> ').strip().lower()
        if k in ('q', 'quit', 'n', 'no', 'stop'): return None
        if not k:
            if room: return chosen
            print('That does not fit on the disk.'); continue
        if k in presets: chosen = {x for x in preset(k) if x in ids} | (chosen & {'ai-small', 'ai-medium'})
        else:
            got = numbers(k, len(ids))
            if got is None: print(f'I did not understand "{k[:40]}". Type numbers from 1 to {len(ids)}.'); continue
            chosen = chosen ^ {ids[n - 1] for n in got}
        room = show(parts, ids, cat, chosen, plan, kept, free, always)
