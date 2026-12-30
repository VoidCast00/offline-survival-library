"""The list to tick: every part of the library with its size, and a running total. "c" opens a part to tick single files. Works in any terminal."""
import re, shutil, textwrap
from fetch import size


DEFAULT_AI = 'uncensored'      # the model that comes when an AI is ticked. build.sh --ai standard takes the makers' own


def weigh(cat, part, ai=DEFAULT_AI): return sum(j['bytes'] for j in cat if j['part'] == part and j.get('ai', 'all') in ('all', ai))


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


def duration(b, speed=50e6):
    m = b * 8 / max(speed, 1) / 60
    return 'about a minute' if m < 2 else f'about {round(m)} minutes' if m < 90 else f'about {m / 60:.0f} hours'


class Choice:
    """What is ticked: whole parts, minus single files in `skip`."""
    def __init__(self, parts, cat, chosen, skip, key, must, ai):
        self.parts, self.cat, self.key, self.ai = parts, cat, key, ai; self.skip = set(skip)
        self.files = {k: [j for j in cat if j['part'] == k and j.get('ai', 'all') in ('all', ai) and not must(j)] for k in [*parts, 'readers', 'ai']}
        self.ids = [k for k in parts if self.files[k]]; self.chosen = {k for k in chosen if k in self.ids}; self.tidy()

    def on(self, k, j): return (k in self.chosen or k in ('readers', 'ai')) and self.key(j) not in self.skip

    def mark(self, k):
        n = sum(self.on(k, j) for j in self.files[k]); return ' ' if not n else 'x' if n == len(self.files[k]) else '-'

    def weight(self, k): return sum(j['bytes'] for j in self.files[k] if self.on(k, j)) if self.mark(k) == '-' else weigh(self.cat, k)

    def flip(self, k):
        """A whole part: on becomes off, off or half becomes on."""
        names = {self.key(j) for j in self.files[k]}
        if self.mark(k) == 'x': self.chosen.discard(k)
        else: self.chosen.add(k)
        self.skip -= names

    def flip_file(self, k, j):
        """One file. In a part that is not ticked, only this file comes along."""
        if k in self.parts and k not in self.chosen: self.chosen.add(k); self.skip |= {self.key(x) for x in self.files[k]}
        self.skip ^= {self.key(j)}; self.tidy()

    def tidy(self):
        for k in list(self.chosen):
            names = {self.key(j) for j in self.files[k]}
            if names <= self.skip: self.chosen.discard(k); self.skip -= names
        self.skip = {x for x in self.skip if any(self.key(j) == x for k in [*self.chosen, 'readers', 'ai'] for j in self.files[k])}


def width(): return min(shutil.get_terminal_size((100, 40)).columns, 120)


def total(c, plan, kept, free):
    """Print the sums. Returns True if it fits on the disk."""
    jobs = plan(c.cat, c.chosen, c.ai, c.skip); have = {j['path'] for j in kept}; left = sum(j['bytes'] for j in jobs if j['path'] not in have); more = sum(j['bytes'] for j in jobs if j['part'] in ('readers', 'ai', 'extra'))
    print(f"\nTotal: {size(sum(j['bytes'] for j in jobs))}" + (f" (with {size(more)} of programs{' and extra maps' if any(j['part'] == 'extra' for j in jobs) else ''} that the ticked parts need)" if more else ''))
    if left: print(f"To download: {size(left)}, {duration(left)} at 50 Mbit/s.", end=' ')
    else: print('Everything ticked is already here.', end=' ')
    print(f'Free on this disk: {size(free)}.')
    room = left * 1.05 + 500_000_000 <= free
    if not room: print('NOT ENOUGH SPACE. Untick something, or start again with another disk.')
    return room


def show(c, always):
    wide = width(); group = None
    print(f"\nWHAT DO YOU WANT IN YOUR LIBRARY?\n\n      [x]  {size(sum(j['bytes'] for j in c.cat if j['part'] == '')):>7}  {always}")
    for n, k in enumerate(c.ids, 1):
        p = c.parts[k]; m = c.mark(k)
        if p['group'] != group: group = p['group']; print(f'\n{group}')
        line = f"{n:4}  [{m}]  {size(c.weight(k)):>7}  {p['title']}"; rest = wide - len(line) - 2
        about = f"{sum(c.on(k, j) for j in c.files[k])} of {len(c.files[k])} files" if m == '-' else p['about']
        print(line + (': ' + textwrap.shorten(about, rest, placeholder='...') if rest > 20 else ''))


def single(c, only, plan, kept, free):
    """The second list: every file of the given parts, the biggest first. Returns when the user goes back."""
    first = only or [k for k in c.ids if k in c.chosen]        # stays the same, so that everything can be ticked again
    while True:
        jobs = plan(c.cat, c.chosen, c.ai, c.skip); parts = [*first, *(k for k in ('readers', 'ai') if any(j['part'] == k for j in jobs) and not only)]; rows = []
        print('\nTICK SINGLE FILES. The biggest are at the top of each part.')
        for k in parts:
            print('\n' + (c.parts[k]['title'] if k in c.parts else {'readers': 'Programs that open the archives. Needed only for the computers you have', 'ai': 'AI programs. Needed only for the computers you have'}[k]))
            for j in sorted(c.files[k], key=lambda j: -j['bytes']):
                rows.append((k, j)); print(f"{len(rows):4}  [{'x' if c.on(k, j) else ' '}]  {size(j['bytes']):>7}  " + textwrap.shorten(j['name'], width() - 22, placeholder='...'))
        total(c, plan, kept, free)
        while True:
            k = input('\nType numbers to tick or untick. Enter = back to the first list.\n> ').strip().lower()
            if not k or k in ('q', 'b', 'back'): return
            got = numbers(k, len(rows))
            if got is not None: break
            print(f'I did not understand "{k[:40]}". Type numbers from 1 to {len(rows)}.')
        for n in dict.fromkeys(got): c.flip_file(*rows[n - 1])


def tick(parts, cat, chosen, skip, preset, presets, plan, key, must, kept, free, always, lib, ai=DEFAULT_AI):
    """Ask until the choice is fine. Returns (part names, files left out), or None for "stop"."""
    c = Choice(parts, cat, chosen, skip, key, must, ai)
    if kept: print(f'\nThere is already a library in {lib}. Unticking something does not delete it.')
    show(c, always); room = total(c, plan, kept, free)
    while True:
        print(f"\nType numbers to tick or untick, for example: 3 10 14-16\nc = customize: tick single books, archives and programs. c 18 = only those of number 18.\nOr a ready-made choice: {', '.join(presets)}. Enter = go on, q = stop.")
        k = input('> ').strip().lower()
        if k in ('q', 'quit', 'n', 'no', 'stop'): return None
        if not k:
            if room: return c.chosen, c.skip
            print('That does not fit on the disk.'); continue
        m = re.fullmatch(r'(?:c|customi[sz]e)\b\s*(.*)', k)
        if m:
            got = numbers(m[1], len(c.ids)) if m[1] else []
            if got is None: print(f'I did not understand "{k[:40]}". Type for example: c 18'); continue
            if not m[1] and not c.chosen: print('Nothing is ticked yet. Tick a part first, or open one, for example: c 18'); continue
            single(c, [c.ids[n - 1] for n in got], plan, kept, free)
        elif k in presets: c = Choice(parts, cat, preset(k) | (c.chosen & {'ai-small', 'ai-medium'}), (), key, must, ai)
        else:
            got = numbers(k, len(c.ids))
            if got is None: print(f'I did not understand "{k[:40]}". Type numbers from 1 to {len(c.ids)}.'); continue
            for n in dict.fromkeys(got): c.flip(c.ids[n - 1])
        show(c, always); room = total(c, plan, kept, free)
