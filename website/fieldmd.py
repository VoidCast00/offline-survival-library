"""A small Markdown renderer for the library pages. Standard library only.

It never changes, drops or reorders words. Anything it does not understand is shown as plain text.
All text is escaped. Links are only made for addresses that `link_for` or `cite` approve.
"""
import html
import re

E = lambda s: html.escape(s, quote=True)

ITEM = re.compile(r'^( *)([-*+]|\d{1,4}[.)])( +)(?=\S)')
HEAD = re.compile(r'^(#{1,6}) +(.*?)(?: +#+)?\s*$')
FENCE = re.compile(r'^ {0,3}(```+|~~~+)')
RULE = re.compile(r'^ {0,3}([-*_])(?: *\1){2,} *$')
DELIM = re.compile(r'^ *\|? *:?-+:? *(\| *:?-+:? *)*\|? *$')
CITE = r'\[\d{1,3}(?:: p\. [\d, -]+)?(?:; \d{1,3}(?:: p\. [\d, -]+)?)*\]'
INLINE = re.compile(
    r'(?P<esc>\\[!-/:-@\[-`{-~])'
    r'|(?P<tick>`+)(?P<code>.+?)(?<!`)(?P=tick)(?!`)'
    r'|\*\*(?P<bold>(?=\S)(?:\\.|`[^`]*`|[^\\])+?)\*\*(?!\*)'
    r'|\*(?P<ital>(?=[^\s*])(?:\\.|[^\\*])*?(?<!\s))\*'
    r'|(?P<cite>' + CITE + r')(?!\()'
    r'|\[(?P<text>[^\[\]]+)\]\((?P<url>[^()\s]+)\)', re.S)


def slug(text, seen):
    """A unique id for a heading."""
    s = re.sub(r'[^a-z0-9]+', '-', re.sub(r'[*`]', '', text).lower()).strip('-') or 'part'
    n, base = 2, s
    while s in seen:
        s, n = f'{base}-{n}', n + 1
    seen.add(s)
    return s


def split_row(line):
    """Cells of a table row. `\\|` and pipes inside code do not split."""
    s = line.strip()
    s = s[1:] if s.startswith('|') else s
    cells, cur, tick, i = [], '', False, 0
    while i < len(s):
        c = s[i]
        if c == '\\' and i + 1 < len(s):
            cur += s[i:i + 2] if s[i + 1] != '|' else '|'
            i += 2
            continue
        if c == '`':
            tick = not tick
        if c == '|' and not tick:
            cells.append(cur.strip())
            cur = ''
        else:
            cur += c
        i += 1
    if cur.strip():
        cells.append(cur.strip())
    return cells


class Markdown:
    def __init__(self, link_for=None, cite=None, prefix=''):
        """link_for(code text or url) -> (href, tooltip) or None. cite(source number, page or None) -> (href, tooltip) or None."""
        self.link_for = link_for or (lambda s: None)
        self.cite = cite or (lambda n, p: None)
        self.seen = set()
        self.prefix = prefix
        self.heads = []              # (level, id, plain text)

    # ---- inside a line
    def inline(self, s):
        out, pos = [], 0
        for m in INLINE.finditer(s):
            out.append(E(s[pos:m.start()]))
            pos = m.end()
            if m['esc']:
                out.append(E(m['esc'][1]))
            elif m['code'] is not None:
                c = m['code']
                c = c[1:-1] if len(c) > 2 and c[0] == c[-1] == ' ' and c.strip() else c
                hit = self.link_for(c)
                code = f'<code>{E(c)}</code>'
                if hit and re.fullmatch(r'[\w-]+\.md', c) and hit[1]:            # another page: its title says more than its file name
                    out.append(f'<a href="{E(hit[0])}">{E(hit[1])}</a>' if hit[0] else f'<em>{E(hit[1])}</em>')
                else:
                    out.append(f'<a href="{E(hit[0])}" title="{E(hit[1])}">{code}</a>' if hit else code)
            elif m['bold'] is not None:
                out.append(f'<strong>{self.inline(m["bold"])}</strong>')
            elif m['ital'] is not None:
                out.append(f'<em>{self.inline(m["ital"])}</em>')
            elif m['cite']:
                out.append(self.citation(m['cite']))
            else:
                hit = self.link_for(m['url'])
                t = self.inline(m['text'])
                out.append(f'<a href="{E(hit[0])}">{t}</a>' if hit else f'{t} ({E(m["url"])})')
        out.append(E(s[pos:]))
        return ''.join(out)

    def citation(self, s):
        """[1: p. 256, 258; 2: p. 3-4] with a link on every page number."""
        def a(n, page, label):
            hit = self.cite(n, page)
            return f'<a href="{E(hit[0])}" title="{E(hit[1])}">{E(label)}</a>' if hit else E(label)
        parts = []
        for one in s[1:-1].split('; '):
            n, sep, pages = one.partition(': p. ')
            if not sep:
                parts.append(a(int(n), None, one))
                continue
            bits = []
            for i, p in enumerate(pages.split(', ')):
                first = re.match(r'\d+', p)
                label = (n + sep if i == 0 else '') + p
                bits.append(a(int(n), int(first[0]), label) if first else E(label))
            parts.append(', '.join(bits))
        body = '; '.join(parts)
        return f'<span class="cite">[{body}]</span>'

    # ---- blocks
    def render(self, text):
        return self.blocks(text.replace('\r\n', '\n').expandtabs(4).split('\n'))

    def starts_block(self, line, nxt=''):
        return bool(HEAD.match(line) or FENCE.match(line) or ITEM.match(line) or RULE.match(line)
                    or line.lstrip().startswith('>') or ('|' in line and '|' in nxt and DELIM.match(nxt)))

    def blocks(self, L, tight=False):
        out, i, n = [], 0, len(L)
        while i < n:
            line = L[i]
            if not line.strip():
                i += 1
                continue
            f = FENCE.match(line)
            if f:
                j = i + 1
                while j < n and not L[j].strip().startswith(f[1]):
                    j += 1
                body = '\n'.join(L[i + 1:j])
                out.append(f'<pre tabindex="0"><code>{E(body)}</code></pre>')
                i = j + 1
                continue
            h = HEAD.match(line)
            if h:
                lv = len(h[1])
                hid = self.prefix + slug(h[2], self.seen)
                self.heads.append((lv, hid, re.sub(r'[*`]', '', h[2])))
                out.append(f'<h{lv} id="{hid}">{self.inline(h[2])}</h{lv}>')
                i += 1
                continue
            if RULE.match(line):
                out.append('<hr>')
                i += 1
                continue
            if '|' in line and i + 1 < n and '|' in L[i + 1] and DELIM.match(L[i + 1]):
                i = self.table(L, i, out)
                continue
            if line.lstrip().startswith('>'):
                q = []
                while i < n and L[i].lstrip().startswith('>'):
                    q.append(re.sub(r'^ *> ?', '', L[i]))
                    i += 1
                out.append(f'<blockquote>{self.blocks(q)}</blockquote>')
                continue
            if ITEM.match(line):
                i = self.list(L, i, out)
                continue
            p = [line.strip()]
            i += 1
            while i < n and L[i].strip() and not self.starts_block(L[i], L[i + 1] if i + 1 < n else ''):
                p.append(L[i].strip())
                i += 1
            t = self.inline('\n'.join(p))
            out.append(t if tight else f'<p>{t}</p>')
        return '\n'.join(out)

    def table(self, L, i, out):
        head = split_row(L[i])
        i += 2
        rows = []
        while i < len(L) and L[i].strip() and '|' in L[i]:
            rows.append(split_row(L[i]))
            i += 1
        width = max([len(head)] + [len(r) for r in rows])
        pad = lambda r: r + [''] * (width - len(r))
        t = ['<div class="table" tabindex="0" role="region" aria-label="Table"><table><thead><tr>']
        t += [f'<th scope="col">{self.inline(c)}</th>' for c in pad(head)]
        t.append('</tr></thead><tbody>')
        for r in rows:
            r = pad(r)
            t.append('<tr>' + f'<th scope="row">{self.inline(r[0])}</th>' + ''.join(f'<td>{self.inline(c)}</td>' for c in r[1:]) + '</tr>')
        t.append('</tbody></table></div>')
        out.append(''.join(t))
        return i

    def list(self, L, i, out):
        m = ITEM.match(L[i])
        base, ordered = len(m[1]), m[2][0].isdigit()
        items, first, n = [], int(m[2][:-1]) if ordered else 0, len(L)
        while i < n:
            m = ITEM.match(L[i])
            if not m or len(m[1]) < base or len(m[1]) > base + 1 or m[2][0].isdigit() != ordered or RULE.match(L[i]):
                break
            if ordered and int(m[2][:-1]) != first + len(items):
                break                       # keep the printed numbers exactly: start a new list
            width = len(m[1]) + len(m[2]) + min(len(m[3]), 4)
            body, i, blank = [L[i][width:]], i + 1, False
            while i < n:
                s = L[i]
                if not s.strip():
                    j = i + 1
                    while j < n and not L[j].strip():
                        j += 1
                    if j < n and len(L[j]) - len(L[j].lstrip()) >= width:
                        body.append('')
                        blank = True
                        i += 1
                        continue
                    break
                ind = len(s) - len(s.lstrip())
                if ind >= width:
                    body.append(s[width:])
                elif ITEM.match(s) and ind > base + 1:
                    body.append(s.lstrip())
                elif self.starts_block(s, L[i + 1] if i + 1 < n else '') or blank:
                    break
                else:
                    body.append(s.strip())
                i += 1
            items.append(self.item(body))
            j = i
            while j < n and not L[j].strip():
                j += 1
            nxt = ITEM.match(L[j]) if j < n else None
            if j > i and nxt and base <= len(nxt[1]) <= base + 1 and nxt[2][0].isdigit() == ordered:
                i = j
        if ordered:
            st = f' start="{first}"' if first != 1 else ''
            out.append(f'<ol{st} role="list">' + ''.join(items) + '</ol>')
        else:
            out.append('<ul role="list">' + ''.join(items) + '</ul>')
        return i

    def item(self, body):
        """A cross is only put on items that really forbid something. Some items in a "Do not" list say what to do."""
        plain = re.sub(r'^[*_]+', '', body[0])
        no = ' class="no"' if re.match(r'(Do not|Never|No [a-z-]+(,| or) )', plain) else ''
        return f'<li{no}>{self.blocks(body, tight="" not in body)}</li>'


def split_sections(text):
    """[(heading line or None, body)] split at '## ' outside code fences. Joining them gives the text back."""
    out, cur, head, fence = [], [], None, None
    for line in text.split('\n'):
        f = FENCE.match(line)
        if f:
            fence = None if fence and line.strip().startswith(fence) else (fence or f[1])
        if not fence and not f and line.startswith('## '):
            out.append((head, '\n'.join(cur)))
            head, cur = line, []
        else:
            cur.append(line)
    out.append((head, '\n'.join(cur)))
    return out
