"""Turns a page from a Kiwix archive (Wikipedia, iFixit, Q&A sites...) into plain, safe HTML in the style of this site.

The page is read into a small tree. Only known tags and attributes are written out again, so nothing from the
archive can run, load things from outside or change the look. Links and pictures are rewritten to this site.
Standard library only.
"""
import html
import re
import urllib.parse
from html.parser import HTMLParser

E = lambda s: html.escape(s, quote=True)

VOID = {'br', 'hr', 'img', 'input', 'meta', 'link', 'source', 'wbr', 'col', 'area', 'base', 'embed', 'track', 'param'}
GONE = {'script', 'style', 'noscript', 'template', 'iframe', 'object', 'embed', 'form', 'button', 'input', 'select', 'textarea', 'svg', 'canvas', 'video',
        'audio', 'nav', 'footer', 'head', 'link', 'meta', 'search', 'dialog', 'annotation', 'annotation-xml', 'map', 'title'}
PLAIN = {'p', 'ul', 'ol', 'li', 'dl', 'dt', 'dd', 'strong', 'b', 'em', 'i', 'u', 's', 'sub', 'sup', 'code', 'kbd', 'samp', 'var', 'pre', 'blockquote', 'figure', 'figcaption',
         'h2', 'h3', 'h4', 'h5', 'h6', 'small', 'cite', 'q', 'del', 'ins', 'abbr', 'details', 'summary', 'mark', 'tr', 'thead', 'tbody', 'tfoot', 'caption'}
MATH = {'math', 'semantics', 'mrow', 'mi', 'mo', 'mn', 'ms', 'mtext', 'mspace', 'msup', 'msub', 'msubsup', 'mfrac', 'msqrt', 'mroot', 'mover', 'munder', 'munderover',
        'mtable', 'mtr', 'mtd', 'mstyle', 'mpadded', 'mphantom', 'menclose', 'mmultiscripts', 'mprescripts', 'none', 'merror'}
BLOCK = {'p', 'div', 'ul', 'ol', 'dl', 'table', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'section', 'article', 'main', 'aside', 'header', 'footer', 'nav', 'blockquote', 'pre', 'hr', 'figure', 'form', 'details', 'center'}
INLINE = {'a', 'b', 'strong', 'i', 'em', 'u', 's', 'span', 'font', 'small', 'big', 'sub', 'sup', 'code', 'tt', 'cite', 'abbr', 'label', 'ins', 'del', 'mark', 'q', 'kbd'}
# opening one of these ends an open one from the list, but never beyond the stop tags
ENDS = {'li': ({'li'}, {'ul', 'ol'}), 'dt': ({'dt', 'dd'}, {'dl'}), 'dd': ({'dt', 'dd'}, {'dl'}), 'td': ({'td', 'th'}, {'tr', 'table'}), 'th': ({'td', 'th'}, {'tr', 'table'}),
        'tr': ({'tr'}, {'table'}), 'tbody': ({'thead', 'tbody', 'tfoot'}, {'table'}), 'thead': ({'thead', 'tbody'}, {'table'}), 'tfoot': ({'thead', 'tbody'}, {'table'})}
# parts of the original sites that are no use here: menus, share buttons, shop lists, hidden texts
DROP = re.compile(
    r'(?:^|\s)(?:mw-editsection|navbox(?:-styles|-inner)?|toc|toclimit-\d|noprint|metadata|mw-jump-link|catlinks|printfooter|sistersitebox|side-box|mwe-math-fallback-image-\w+|Z3988|mw-empty-elt|vector-toc|mw-indicators?|mw-cite-backlink|authority-control'
    r'|s-topbar|site-header|left-sidebar|s-user-card--awards|s-avatar|user-gravatar32|comment-score|comment-date|js-comment-actions|more-tags|d-none|s-pagination|kiwix-topbar-fill'
    r'|js-comment-container|actionbar-portal|fragment-link|page-callout|wiki-author|banner-small-photo|add-comment-button-container|item-list-parts|js-dynamic-toc|hidden-desktop|guide-author|clearer'
    r'|nhsuk-(?:header|footer|breadcrumb|skip-link|back-link|feedback|review-date|pagination)\S*|usa-(?:banner|skipnav)\S*|hide-offscreen|page-actions|page-info|share-buttons|social\S*|breadcrumbs?|skip-?link|sr-only|\S*visually-hidden|cookie\S*|post-page-links|addthis\S*'
    r'|battery\S*|guide-author-section|print-only|page-url|lang-menu|languages|menu-s|comments-button-container)(?=\s|$)')
DROP_ID = re.compile(r'^(?:toc|mw-navigation|contentSub|siteSub|jump-to-nav|mobile-wiki-toc|left-sidebar|breadcrumbs?|languages|lang-menu|battery\S*|carbonbadge|mplus-(?:header|nav|orgs|logo|footer|search)|toc-section|section_toc|catlinks)$')
ROOTS = (('id', 'mw-content-text'), ('class', 'mw-parser-output'), ('id', 'mainbar'), ('id', 'mainbar-full'), ('id', 'guide-intro'), ('id', 'topic'), ('id', 'maincontent'), ('tag', 'main'), ('tag', 'article'), ('id', 'main'), ('id', 'content'))
MARKS = ('black', 'red', 'orange', 'yellow', 'green', 'blue', 'light_blue', 'violet', 'pink')
MAX_DEPTH = 150


class Node:
    __slots__ = ('tag', 'at', 'kids', 'up', 'deep')

    def __init__(self, tag, at=None, up=None):
        self.tag, self.at, self.kids, self.up, self.deep = tag, at or {}, [], up, up.deep + 1 if up else 0

    def cls(self):
        return self.at.get('class') or ''

    def walk(self):
        todo = [self]
        while todo:
            n = todo.pop()
            yield n
            todo += [k for k in reversed(n.kids) if isinstance(k, Node)]

    def text(self):
        out, todo = [], [self]
        while todo:
            n = todo.pop()
            if isinstance(n, str):
                out.append(n)
            elif n.tag not in GONE:
                todo += reversed(n.kids)
                if n.tag in BLOCK or n.tag in ('li', 'td', 'br'):
                    out.append(' ')
        return re.sub(r'\s+', ' ', ''.join(out)).strip()


class Tree(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.root = self.at = Node('root')
        self.name = ''
        self.feed(text)
        self.close()

    def shut(self, names, stop):
        n = self.at
        while n.up and n.tag not in stop:
            if n.tag in names:
                self.at = n.up
                return
            n = n.up

    def handle_starttag(self, tag, attrs):
        if tag in BLOCK:                                       # a new block ends an open paragraph
            n = self.at
            while n.up and n.tag in INLINE:
                n = n.up
            if n.tag == 'p':
                self.at = n.up
        if tag in ENDS:
            self.shut(*ENDS[tag])
        n = Node(tag, {k: v or '' for k, v in attrs}, self.at)
        self.at.kids.append(n)
        if tag not in VOID and n.deep < MAX_DEPTH:
            self.at = n

    def handle_startendtag(self, tag, attrs):
        here = self.at
        self.handle_starttag(tag, attrs)
        if tag not in VOID and self.at is not here and self.at.tag == tag and (tag in MATH or tag in ('path', 'circle', 'rect', 'use', 'line', 'svg')):
            self.at = self.at.up                               # self-closing is only real inside SVG and MathML

    def handle_endtag(self, tag):
        n = self.at
        while n.up:
            if n.tag == tag:
                self.at = n.up
                return
            if n.tag in ('td', 'th', 'table') and tag not in ('table', 'tr', 'tbody', 'thead', 'tfoot', 'div', 'body', 'html', 'main', 'article', 'section'):
                return
            n = n.up

    def handle_data(self, data):
        self.at.kids.append(data)


class Page:
    """The cleaned page: .title, .body (safe HTML), .toc [(id, text)]"""

    def __init__(self, raw, book, path, prefix='/a/'):
        """path: address inside the archive, not quoted."""
        self.book, self.prefix = book, prefix
        self.here = '/' + urllib.parse.quote(path, safe="/:@!$&'()*,;=~+")
        self.host = path.split('/', 1)[0] if re.match(r'[\w-]+(\.[\w-]+)+/', path) else ''        # saved websites: www.site.org/page
        tree = Tree(raw)
        top = tree.root
        by_tag = lambda t: next((n for n in top.walk() if n.tag == t), None)
        name = by_tag('title')
        root = self.find_root(by_tag('body') or top)
        h1 = next((n for n in root.walk() if n.tag == 'h1' and n.text()), None) or next((n for n in top.walk() if n.tag == 'h1' and n.text() and not DROP.search(n.cls())), None)
        self.title = (h1.text() if h1 else '') or (''.join(k for k in name.kids if isinstance(k, str)).strip() if name else '') or path.rsplit('/', 1)[-1].replace('_', ' ')
        self.title = re.sub(r'\s+', ' ', self.title)[:200]
        self.skip = h1
        if not h1 and re.search(r'(?i)\.html?$|^untitled|^$', self.title):          # old pages without a real title
            better = next((n.text() for n in root.walk() if n.tag in ('h2', 'h3', 'b', 'strong') and len(n.text()) > 3), '')
            self.title = better[:120] or self.title
        self.wanted = {urllib.parse.unquote(n.at['href'].split('#', 1)[1]) for n in root.walk() if n.tag == 'a' and '#' in n.at.get('href', '')}
        self.toc, self.used, self.pics = [], set(), set()
        self.body = re.sub(r'(?:<br>\s*){3,}', '<br><br>', self.kids(root))

    @staticmethod
    def find_root(body):
        whole = len(body.text())
        nodes = list(body.walk())
        for kind, want in ROOTS:
            for n in nodes:
                if (n.tag == want if kind == 'tag' else want in n.at.get(kind, '').split()):
                    if want in ('guide-intro', 'topic') and n.up:
                        n = n.up                               # these are only the first part
                    if len(n.text()) > min(200, whole * 0.2):
                        return n
                    break
        return body

    # ---- addresses
    def link(self, url, picture=False):
        """An address inside this archive as an address of this site. None for everything else."""
        url = re.sub(r'[\x00-\x20]+', '', url or '') if picture else (url or '').strip()
        if not url or re.match(r'(?i)(?!https?:)[a-z][a-z0-9+.-]*:', url) and not url.startswith('./'):
            return None
        try:
            p = urllib.parse.urlsplit(urllib.parse.urljoin('http://zim.invalid' + self.here, url))
        except ValueError:
            return None
        path = p.path
        if p.netloc != 'zim.invalid':
            if not self.host or p.netloc.removeprefix('www.') != self.host.removeprefix('www.'):
                return None
            path = f'/{self.host}{path or "/"}'
        path = urllib.parse.quote(urllib.parse.unquote(path + (f'?{p.query}' if p.query else '')), safe="/:@!$'()*,;=~")
        if '/../' in path + '/':
            return None
        frag = ''
        if p.fragment and not picture:
            frag = '#' + self.ident(urllib.parse.unquote(p.fragment))
            if urllib.parse.unquote(p.path) == urllib.parse.unquote(self.here):
                return frag
        return f'{self.prefix}{urllib.parse.quote(self.book)}{path}{frag}'

    @staticmethod
    def ident(s):
        """Ids of the page get a prefix, so that they never clash with ours."""
        return 'z-' + re.sub(r'[^\w.:-]+', '_', s)[:120]

    # ---- writing
    def kids(self, n):
        return ''.join(E(k) if isinstance(k, str) else self.node(k) for k in n.kids)

    def id_of(self, n):
        i = n.at.get('id') or (n.at.get('name') if n.tag == 'a' else '')
        if i and i in self.wanted and i not in self.used:
            self.used.add(i)
            return f' id="{E(self.ident(i))}"'
        return ''

    def node(self, n):
        t, c = n.tag, n.cls()
        if t in GONE or n is self.skip or 'hidden' in n.at or (c and DROP.search(c)) or DROP_ID.match(n.at.get('id', '')) or (
                re.search(r'display\s*:\s*none', n.at.get('style', '')) and 'mwe-math' not in c):      # Wikipedia hides its formulas and shows pictures of them
            return ''
        if t == 'br':
            return '<br>'
        if t == 'hr':
            return '<hr>'
        if t == 'img':
            return self.img(n)
        if t in MATH:
            show = ' display="block"' if t == 'math' and n.at.get('display') == 'block' else ''
            return f'<{t}{show}>{self.kids(n)}</{t}>'
        if t == 'table':
            return self.table(n)
        special = self.special(n, t, c)
        if special is not None:
            return special
        body = self.kids(n)
        here = self.id_of(n)
        if not body.strip() and t not in ('td', 'th'):
            return f'<span{here}></span>' if here else body and ' '
        if t == 'a':
            return self.anchor(n, body, here)
        if t in ('h1', 'h2'):
            words = n.text()
            i = re.search(r'"(.+)"', here)[1] if here else f'part-{len(self.toc) + 1}'
            self.toc.append((i, words[:90]))
            return f'<h2 id="{i}">{body}</h2>'
        if t in ('td', 'th'):
            span = ''.join(f' {k}="{int(n.at[k])}"' for k in ('colspan', 'rowspan') if re.fullmatch(r'[1-9]\d?', n.at.get(k, '')))
            return f'<{t}{here}{span}>{body}</{t}>'
        if t in PLAIN:
            start = f' start="{n.at["start"]}"' if t == 'ol' and re.fullmatch(r'\d{1,4}', n.at.get('start', '')) else ''
            return f'<{t}{here}{start}>{body}</{t}>'
        if t in BLOCK:
            return f'<div{here}>{body}</div>'
        return f'<span{here}>{body}</span>' if here else body

    def anchor(self, n, body, here):
        url = self.link(n.at.get('href', '')) if n.at.get('href') else None
        file_page = '<img' in body and re.search(r'(?i)/(?:File|Image)(?::|%3A)|\.(?:jpe?g|png|gif|svg|webp)$', url or '')
        if not url or file_page:
            return f'<span{here}>{body}</span>' if here else body
        return f'<a{here} href="{E(url)}">{body}</a>'

    def img(self, n):
        at = n.at
        src = at.get('src', '')
        if not src or src.startswith('data:'):
            src = at.get('data-src', '')
        url = self.link(src, picture=True)
        if not url:
            return ''
        size = [int(m[1]) if (m := re.match(r'(\d{1,4})(?:\.\d+)?(?:px)?$', at.get(k, '').strip())) else 0 for k in ('width', 'height')]
        if 0 < size[0] < 4 or 0 < size[1] < 4 or re.search(r'(?i)(?:spacer|blank|tabspace|pixel)\.gif', url):
            return ''                                          # invisible helpers of old websites
        alt = at.get('alt', '').strip()
        alt = '' if re.fullmatch(r'\w{12,}|[\w./-]+\.\w{3,4}', alt) else alt[:300]
        dims = f' width="{size[0]}" height="{size[1]}"' if all(size) else ''
        small = ' class="inl"' if 0 < size[0] <= 48 or 'math' in n.cls() else ''
        return f'<img{small} src="{E(url)}" alt="{E(alt)}"{dims} loading="lazy">'

    def table(self, n):
        rows, nested, todo = [], False, list(n.kids)
        while todo:
            k = todo.pop(0)
            if isinstance(k, Node):
                if k.tag == 'tr':
                    rows.append([x for x in k.kids if isinstance(x, Node) and x.tag in ('td', 'th')])
                elif k.tag in ('tbody', 'thead', 'tfoot'):
                    todo = k.kids + todo
        nested = any(k.tag == 'table' for k in n.walk() if k is not n)
        c = n.cls()
        if 'infobox' in c.split() or re.search(r'\binfobox', c):
            body = self.kids(n)
            return f'<details class="facts"><summary>Quick facts</summary><div class="table"><table>{body}</table></div></details>' if re.search(r'\w', re.sub('<[^>]*>', '', body)) else ''
        if nested or not rows or max(map(len, rows)) < 2:      # only used for the layout: write the cells one after the other
            out = ''.join(f'<div>{b}</div>' for r in rows for d in r if (b := self.kids(d)).strip())
            return out
        body = self.kids(n)
        return f'<div class="table" tabindex="0"><table{self.id_of(n)}>{body}</table></div>' if re.sub(r'<(?!img)[^>]*>|\s', '', body) else ''

    def special(self, n, t, c):
        """Things that need more than their tag: votes, answers, repair steps, warnings, tiles."""
        have = c.split()
        if 'js-vote-count' in have:
            return f'<p class="votes">{E(n.text())} vote{"" if n.text() == "1" else "s"}</p>' if n.text() else ''
        if 'votecell' in have:
            got = self.kids(n)
            return got + ('<p class="votes ok">Accepted answer</p>' if any('js-accepted-answer-indicator' in k.cls() and 'd-none' not in k.cls() for k in n.walk()) else '')
        if 'stats' in have or 'statscontainer' in have:
            return f'<p class="meta">{E(n.text())}</p>'
        if 'post-signature' in have:
            who = next((k.text() for k in n.walk() if 's-user-card--link' in k.cls().split()), '')
            return f'<p class="meta">By {E(who)}</p>' if who else ''
        if 'question-summary' in have or 'answer' in have:
            return f'<section class="qa">{self.kids(n)}</section>'
        if 'comments' in have and 'js-comments-container' in have:
            body, count = self.kids(n), sum('js-comment' in k.cls().split() for k in n.walk())
            return f'<details class="talk"><summary>{count} comment{"" if count == 1 else "s"}</summary>{body}</details>' if count else ''
        if 'comment-user' in have:
            return f' <span class="meta">({E(n.text())})</span>'
        if 'js-step' in have and t == 'li':
            self.pics = set()
            title = next((k for k in n.walk() if 'step-title' in k.cls().split()), None)
            name = E(title.text()) if title else 'Step'
            if title:
                title.tag = 'template'
            pics = []
            for k in list(n.walk()):
                if k.tag == 'img' and 'stepImage' in k.cls():
                    stem = re.sub(r'\.\w+$', '', k.at.get('src', '').rsplit('/', 1)[-1])
                    k.tag = 'template'
                    if stem not in self.pics:
                        self.pics.add(stem)
                        k.at = {'src': k.at.get('src', ''), 'width': k.at.get('width', ''), 'height': k.at.get('height', '')}
                        pics.append(self.img(k))
            show = f'<div class="pics">{"".join(pics)}</div>' if pics else ''
            return f'<li{self.id_of(n)} class="step"><h3>{name}</h3>{show}{self.kids(n)}</li>'
        if t == 'ol' and n.at.get('id') == 'steps-container':
            return f'<ol class="steps">{self.kids(n)}</ol>'
        if 'bullet' in have:
            m = re.search(r'bullet_(\w+)', c)
            if m and m[1] in MARKS and m[1] != 'black':
                return f'<b class="dot {m[1]}">{m[1].replace("_", " ")}</b> '
            m = re.search(r'bullet-line-icon-(caution|note|reminder)', c)
            return f'<b class="dot c-{m[1]}">{m[1].title()}:</b> ' if m else ''
        if 'step-lines' in have:
            return f'<ul class="lines">{self.kids(n)}</ul>'
        if 'categoryListCell' in have or 'featured-category-item' in have:
            a = n if t == 'a' else next((k for k in n.walk() if k.tag == 'a'), None)
            url = self.link(a.at.get('href', '')) if a else None
            name = n.text() or (a.at.get('title', '') if a else '')
            return f'<a class="cat" href="{E(url)}">{E(name)}</a>' if url and name else ''
        if t == 'div' and re.search(r'(?:^|\s)(?:ambox|tmbox|ombox|warningbox|hatnote|bg-warning|nhsuk-warning-callout|nhsuk-care-card|alert)(?:\s|$)', c):
            return f'<div class="{"hat" if "hatnote" in have else "caution"}">{self.kids(n)}</div>'
        return None


def address(url, book, path):
    """Where a link on the page `path` leads on this site, or None."""
    p = Page.__new__(Page)
    p.book, p.prefix = book, '/a/'
    p.here = '/' + urllib.parse.quote(path, safe="/:@!$&'()*,;=~+")
    p.host = path.split('/', 1)[0] if re.match(r'[\w-]+(\.[\w-]+)+/', path) else ''
    return p.link(url)
