"""Questions to the AI from the website. The AI (KoboldCpp) runs on this computer, or on another one that is connected through link.py.

One question is answered at a time, the others wait in a line. What is said is kept by chats.py.
The searching, the rules for the AI and the check of its amounts and quotes come from ask.py in the library.
"""
import html
import importlib
import json
import re
import secrets
import sys
import threading
import time
import urllib.parse
import urllib.request

import chats
import fieldmd
import home

E = lambda s: html.escape(str(s), quote=True)
MAX_WAITING, MAX_QUESTION = 5, 2000
WAIT_FOR_AI = 900            # seconds without any sign from the AI; slow computers need minutes to read the sources
SOURCES, SOURCE_CHARS = 5, 20000      # less than in the terminal: the first words come sooner
SLOW, SLOW_SOURCES, SLOW_CHARS = 70, 3, 9000      # an AI that reads fewer tokens per second gets less to read: minutes sooner on a processor
SAVE_SECONDS = 3             # a half answer is saved this often
LEVELS, STYLES = ('off', 'low', 'high', 'xhigh'), ('helper', 'strict', 'plain')      # plain: just the AI, without the library and without instructions
LINK = 'link'                # instead of an address: the AI computer that is connected with a code
NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class Stopped(Exception):
    pass


class Job:
    """One question on its way. The answer is message `n` of the chat, which is kept in `store`."""

    def __init__(self, store, chat, n, question, history, level, style, who):
        self.store = store
        self.chat, self.n, self.question, self.history, self.level, self.style, self.who = chat, n, question, history, level, style, who
        self.state, self.steps, self.answer, self.sources, self.problems = 'waiting', [], '', [], []
        self.made, self.started, self.saved = time.monotonic(), 0.0, 0.0
        self.near = None                  # emergency pages to read while waiting
        self.stop, self.key = False, 'web' + secrets.token_hex(6)


class Desk:
    """Takes questions and answers them one after the other."""

    def __init__(self, library, addresses, kiwix, link=None, kept=None):
        self.link, self.chats, self.temp, self.sweeper = link, kept or chats.Chats(on=False), chats.Temporary(), None
        self.library, self.addresses, self.kiwix = library, [a.rstrip('/') for a in addresses], kiwix
        self.tools = library / '5-software/ai/tools'
        self.jobs, self.line, self.lock, self.wake = {}, [], threading.Lock(), threading.Event()
        self.token = self.chats.last('token') or secrets.token_urlsafe(18)       # in our own forms only: other websites cannot ask in the visitor's name
        self.chats.remember('token', self.token)
        self.seen, self.found, self.worker, self.mod = 0.0, None, None, None
        self.slow = {}                          # address of an AI -> does it read slowly?

    def ready(self):
        return (self.tools / 'ask.py').is_file() and (self.library / 'INDEX.md').is_file()

    def ai(self, fresh=False):
        """The address where the AI answers, or None. Remembered for a few seconds."""
        if self.link and self.link.usable():
            self.found = LINK
            return LINK
        if not fresh and self.found != LINK and time.monotonic() - self.seen < 5:
            return self.found
        good = {}

        def look(a):
            try:
                with NO_PROXY.open(a + '/api/extra/version', timeout=1.5) as r:
                    good[a] = b'KoboldCpp' in r.read(2000)
            except Exception:               # noqa: BLE001 - off, asleep or something else
                good[a] = False
        ts = [threading.Thread(target=look, args=(a,), daemon=True) for a in self.addresses]
        for t in ts:
            t.start()
        end = time.monotonic() + 1.8
        for t in ts:
            t.join(max(0, end - time.monotonic()))
        self.found, self.seen = next((a for a in self.addresses if good.get(a)), None), time.monotonic()
        return self.found

    def of(self, chat):
        """Where this chat is kept."""
        return self.temp if self.temp.chat(chat) else self.chats

    def sweep(self):
        """Deletes temporary chats that were left. Runs only while there are some."""
        while True:
            time.sleep(1)
            for c in self.temp.over():
                job = self.running(c)
                if job:
                    self.cancel(job)
                self.temp.delete(c)
            with self.lock:
                if self.temp.empty():
                    self.sweeper = None
                    return

    def add(self, question, level, style, who, chat='', again=0, temp=False):
        """Put a question into a chat, a new one without `chat`. again: this answer is made once more. temp: a new chat is a temporary one. Returns the Job, or a text that says why not."""
        level, style = level if level in LEVELS else 'low', style if style in STYLES else 'helper'
        with self.lock:
            store = self.of(chat) if chat else self.temp if temp else self.chats
            here = store.messages(chat) if chat else []
            if again:
                at = next((i for i, m in enumerate(here) if m['n'] == again and m['who'] == 'ai'), 0)
                if not at or at != len(here) - 1:
                    return 'Only the last question can be asked again.'
                question, level, style = here[at - 1]['text'], here[at]['level'], here[at]['style']
            question = re.sub(r'[ \t]+', ' ', question.replace('\r', '')).strip()[:MAX_QUESTION]
            if not question:
                return 'Please type a question.'
            if chat and not store.chat(chat):
                return 'This chat was deleted.'
            if any(j.who == who or j.chat == chat for j in self.jobs.values()):
                return 'Your last question is not finished yet. Wait for it or stop it first.'
            if len(self.jobs) >= MAX_WAITING:
                return 'Too many questions are waiting. Try again in a few minutes.'
            self.chats.remember('level', level)
            if again:
                n = again
                store.change(n, text='', state='waiting', steps=[], sources=[], problems=[])
            else:
                chat = chat or store.new('Temporary chat' if temp else question if len(question) <= 60 else question[:60].rsplit(' ', 1)[0] + '...', style)
                store.do('update chats set style=? where id=?', style, chat)
                store.add(chat, 'you', text=question)
                n = store.add(chat, 'ai', state='waiting', level=level, style=style)
            job = Job(store, chat, n, question, store.history(chat, n), level, style, who)
            self.jobs[chat] = job
            self.line.append(job)
            if not self.worker:
                self.worker = threading.Thread(target=self.work, daemon=True)
                self.worker.start()
            if store is self.temp and not self.sweeper:
                self.sweeper = threading.Thread(target=self.sweep, daemon=True)
                self.sweeper.start()
        self.wake.set()
        return job

    def running(self, chat):
        """The question of this chat that is not finished yet, or None."""
        with self.lock:
            return next((j for j in self.jobs.values() if j.chat == chat), None)

    def place(self, job):
        """How many questions are before this one."""
        with self.lock:
            return sum(j.state != 'waiting' for j in self.jobs.values()) + (self.line.index(job) if job in self.line else 0)

    def save(self, job, state):
        job.state, job.saved = state, time.monotonic()
        job.store.change(job.n, text=job.answer, state=state, steps=job.steps[-12:], sources=job.sources, problems=job.problems)

    def cancel(self, job):
        with self.lock:
            job.stop = True
            if job in self.line:
                self.line.remove(job)
                self.save(job, 'stopped')
                self.jobs.pop(job.chat, None)
                return
        threading.Thread(target=self.hang_up, args=(job,), daemon=True).start()

    def hang_up(self, job):
        body = {'genkey': job.key}
        try:                                     # only stops our own question, not another program that uses the AI
            if self.found == LINK:
                self.link.open('/api/extra/abort', body, 8).close()
                return
            NO_PROXY.open(urllib.request.Request(f'{self.found}/api/extra/abort', json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=5).close()
        except Exception:                       # noqa: BLE001
            pass

    # ---- the worker
    def load(self):
        if not self.mod:
            sys.path[:0] = [str(self.tools), str(self.tools / 'vendor')]
            self.mod = importlib.import_module('ask')
            self.mod.print = lambda *a, **k: None          # it is made for a terminal; nothing of a question goes into our log
            self.mod.L.ROOTS = [str(self.library)]
            self.mod.MAX_SOURCES, self.mod.SRC_CHARS = SOURCES, SOURCE_CHARS
        return self.mod

    def work(self):
        while True:
            with self.lock:
                job = self.line.pop(0) if self.line else None
                if job:
                    job.state, job.started = 'looking', time.monotonic()
                else:
                    self.wake.clear()
            if not job:
                self.wake.wait()
                continue
            state = 'error'
            try:
                self.answer(job)
                state = 'done'
            except Stopped:
                state = 'stopped'
            except Exception as e:              # noqa: BLE001 - one bad question must not end the worker
                gone = isinstance(e, OSError) or type(e).__name__ == 'AIError'
                state = 'stopped' if job.stop else 'gone' if gone else 'error'
                if not job.stop:
                    print(f'error: AI question: {type(e).__name__}', file=sys.stderr, flush=True)
            try:
                self.save(job, state)
            except Exception as e:              # noqa: BLE001 - for example a full disk
                print(f'error: an answer could not be saved: {type(e).__name__}', file=sys.stderr, flush=True)
            with self.lock:
                self.jobs.pop(job.chat, None)

    def is_slow(self, base):
        """KoboldCpp says how fast it read last time. If that is not known, the last known answer counts."""
        speed = self.link.speed if base == LINK else home.reading_speed(base)
        if speed:
            self.slow[base] = speed < SLOW
        return self.slow.get(base, False)

    def answer(self, job):
        ask, base = self.load(), self.ai(fresh=True)
        if not base:
            raise OSError('no AI')
        ask.API = base
        ask.L._server = self.kiwix.up() or None
        send = ask.__dict__.setdefault('_post', ask.post)
        if base == LINK:
            send = lambda body, seconds: self.link.open('/v1/chat/completions', body, seconds)      # noqa: E731

        def post(body, timeout=0):
            if job.stop:
                raise Stopped
            return send({**body, 'genkey': job.key}, WAIT_FOR_AI)
        ask.post = post
        by_link = ask.__dict__.setdefault('_embed', ask.embed)
        if base == LINK:
            def by_link(texts):
                with self.link.open('/v1/embeddings', {'input': texts}, 20) as r:
                    d = json.loads(r.read())
                return [x['embedding'] for x in d['data']], d.get('model', '')
        ask.embed = by_link

        class Finder(ask.Finder):
            def run(self, name, args):
                if job.stop:
                    raise Stopped
                return super().run(name, args)

            def tell(self, what, text):
                job.steps.append(('Read: ' if what == 'read' else 'Searched: ') + text[:160])
        def slow():
            if not self.is_slow(base):
                return False
            ask.MAX_SOURCES, ask.SRC_CHARS = SLOW_SOURCES, SLOW_CHARS
            job.level = 'off' if job.level == 'low' else job.level
            job.steps.append('This AI reads slowly, so it gets only the best pages.')
            return True
        ask.MAX_SOURCES, ask.SRC_CHARS = SOURCES, SOURCE_CHARS
        if job.style == 'plain':
            src, messages = [], ask.plain(job.question, job.history)
        else:
            f = Finder()
            ask.gather(f, job.question, job.history, slow=slow)
            if job.stop:
                raise Stopped
            src, messages = ask.prompt(f, job.question, job.history, job.style)
        job.sources, text = [(s['title'], s['where']) for s in src], ''
        self.save(job, 'thinking')
        for kind, x in ask.replies(messages, src, ask.known(job.question, job.history), job.level, job.style):
            if job.stop:
                raise Stopped
            if kind == 'text':
                text += x
                job.answer = text.strip()
                if job.state != 'writing' or time.monotonic() - job.saved > SAVE_SECONDS:
                    self.save(job, 'writing')
            elif kind == 'again':                # an amount was in no source: this text must not stay on the screen
                text = job.answer = ''
                self.save(job, 'again')
            elif kind == 'end':
                job.problems = x
        if not job.answer:
            raise OSError('empty answer')


# ---------------------------------------------------------------- text of the AI -> safe HTML
def table(rows, line):
    """The first row is the heading. A short row gets empty cells, so that no number moves to another column."""
    wide = max(len(r) for r in rows)
    rows = [r + [''] * (wide - len(r)) for r in rows]
    head = ''.join(f'<th scope="col">{line(c)}</th>' for c in rows[0])
    body = ''.join(f'<tr><th scope="row">{line(r[0])}</th>' + ''.join(f'<td>{line(c)}</td>' for c in r[1:]) + '</tr>' for r in rows[1:])
    return f'<div class="table" tabindex="0" role="region" aria-label="Table"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def show(text, links=()):
    """A few Markdown signs become HTML, everything else is plain text. [2] becomes a link to the second of `links`."""
    def line(s):
        s = E(s)
        s = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', s)
        s = re.sub(r'(?<![\w*])\*([^*\s][^*]*?)\*(?![\w*])', r'<em>\1</em>', s)
        s = re.sub(r'`([^`]+)`', r'<code>\1</code>', s)

        def cite(m):
            return re.sub(r'\d+', lambda x: f'<a href="{E(links[int(x[0]) - 1])}">{x[0]}</a>' if 1 <= int(x[0]) <= len(links) and links[int(x[0]) - 1] else x[0], m[0])
        return re.sub(r'\[\d{1,2}(?:\s*[,;]\s*\d{1,2})*\]', cite, s)
    out, stack, para = [], [], []

    def flush():
        if para:
            out.append('<p>' + '<br>'.join(para) + '</p>')
            para.clear()

    def close(depth=0):
        while len(stack) > depth:
            out.append(f'</li></{stack.pop()[0]}>')
    rows = text.splitlines()
    skip = 0
    for n, raw in enumerate(rows):
        if n < skip:
            continue
        m = re.match(r'(\s*)([-*•]|\d{1,3}[.)])\s+(.*)', raw)
        if '|' in raw and not m and n + 1 < len(rows) and '|' in rows[n + 1] and re.fullmatch(r'[\s|:-]*-[\s|:-]*', rows[n + 1]):
            flush()
            close()
            skip = n + 2
            while skip < len(rows) and rows[skip].strip() and '|' in rows[skip]:
                skip += 1
            out.append(table([fieldmd.split_row(x) for x in [raw, *rows[n + 2:skip]]], line))
        elif not raw.strip():
            flush()
        elif re.fullmatch(r'\s*([-*_]\s*){3,}', raw):
            flush()
            close()
        elif m:
            flush()
            tag, ind = 'ol' if m[2][0].isdigit() else 'ul', len(m[1].expandtabs(4))
            while stack and ind < stack[-1][1]:
                close(len(stack) - 1)
            if stack and ind < stack[-1][1] + 2 and stack[-1][0] == tag:
                out.append('</li><li>' + line(m[3]))
                continue
            if stack and ind < stack[-1][1] + 2:
                close(len(stack) - 1)
            if len(stack) > 5:
                close(5)
            stack.append((tag, ind))
            start = f' start="{int(m[2][:-1])}"' if tag == 'ol' and int(m[2][:-1]) > 1 else ''
            out.append(f'<{tag}{start}><li>' + line(m[3]))
        elif stack and raw[0].isspace():
            out.append('<br>' + line(raw.strip()))
        else:
            close()
            h = re.match(r'\s*#{1,6}\s+(.*)', raw)
            if h:
                flush()
                out.append(f'<h3>{line(h[1])}</h3>')
            else:
                para.append(line(raw.strip()))
    flush()
    close()
    return ''.join(out)


def place(where):
    """('doc', path, page) or ('archive', book, path) for the 'where' text of a source, else None."""
    m = re.match(r'https?://[^/]+/content/([^/]+)/(.+)$', where)
    if m:
        return 'archive', m[1], urllib.parse.unquote(m[2])
    m = re.match(r'(.+?\.(?:pdf|epub|html|txt|md))(?: \(original PDF: .*\))?(?:, pages? (\d+)(?:-\d+)?)?$', where)
    return ('doc', m[1], int(m[2] or 0)) if m else None
