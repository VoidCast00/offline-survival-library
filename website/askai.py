"""Questions to the AI from the website. The AI (KoboldCpp) runs on this computer, or on another one that is connected through link.py.

One question is answered at a time, the others wait in a line. Questions and answers are only kept in memory, for an hour.
The searching, the rules for the AI and the check of its quotes come from ask.py in the library.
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

E = lambda s: html.escape(str(s), quote=True)
MAX_WAITING, MAX_KEPT, KEEP_SECONDS, MAX_QUESTION = 5, 30, 3600, 1000
WAIT_FOR_AI = 900            # seconds without any sign from the AI; slow computers need minutes to read the sources
SOURCES, SOURCE_CHARS = 5, 20000      # less than in the terminal: the first words come sooner
LINK = 'link'                # instead of an address: the AI computer that is connected with a code
NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class Stopped(Exception):
    pass


class Job:
    def __init__(self, question, level, who, before=None):
        self.id, self.question, self.level, self.who = secrets.token_urlsafe(16), question, level, who
        self.history = [(before.question, before.answer)] if before and before.answer else []
        self.state, self.steps, self.answer, self.sources, self.problems, self.error = 'waiting', [], '', [], [], ''
        self.made, self.started, self.ended = time.monotonic(), 0.0, 0.0
        self.stop, self.key = False, 'web' + secrets.token_hex(6)

    @property
    def over(self):
        return self.state in ('done', 'error', 'stopped')


class Desk:
    """Takes questions and answers them one after the other."""

    def __init__(self, library, addresses, kiwix, link=None):
        self.link = link
        self.library, self.addresses, self.kiwix = library, [a.rstrip('/') for a in addresses], kiwix
        self.tools = library / '5-software/ai/tools'
        self.jobs, self.line, self.lock, self.wake = {}, [], threading.Lock(), threading.Event()
        self.token = secrets.token_urlsafe(18)       # in our own form only: other websites cannot ask in the visitor's name
        self.seen, self.found, self.worker, self.mod = 0.0, None, None, None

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

    def add(self, question, level, who, before=''):
        """A new Job, or a text that says why not."""
        question = re.sub(r'\s+', ' ', question).strip()[:MAX_QUESTION]
        if not question:
            return 'Please type a question.'
        with self.lock:
            now = time.monotonic()
            for k in [k for k, j in self.jobs.items() if j.over and now - j.ended > KEEP_SECONDS]:
                del self.jobs[k]
            open_ = [j for j in self.jobs.values() if not j.over]
            if any(j.who == who for j in open_):
                return 'Your last question is not finished yet. Wait for it or stop it first.'
            if len(open_) >= MAX_WAITING:
                return 'Too many questions are waiting. Try again in a few minutes.'
            old = [k for k, j in self.jobs.items() if j.over]
            for k in old[:max(0, len(self.jobs) - MAX_KEPT + 1)]:
                del self.jobs[k]
            job = Job(question, level if level in ('low', 'high') else 'low', who, self.jobs.get(before))
            self.jobs[job.id] = job
            self.line.append(job)
            if not self.worker:
                self.worker = threading.Thread(target=self.work, daemon=True)
                self.worker.start()
        self.wake.set()
        return job

    def place(self, job):
        """How many questions are before this one."""
        with self.lock:
            busy = sum(not j.over and j.state != 'waiting' for j in self.jobs.values())
            return busy + (self.line.index(job) if job in self.line else 0)

    def cancel(self, job):
        with self.lock:
            job.stop = True
            if job in self.line:
                self.line.remove(job)
                job.state, job.ended = 'stopped', time.monotonic()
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
            try:
                self.answer(job)
                job.state = 'done'
            except Stopped:
                job.state = 'stopped'
            except Exception as e:              # noqa: BLE001 - one bad question must not end the worker
                job.state = 'stopped' if job.stop else 'error'
                job.error = 'The AI stopped answering. It may have been closed, or the computer went to sleep.' if isinstance(e, OSError) or type(e).__name__ == 'AIError' else 'Something went wrong. Try again.'
                if not job.stop:
                    print(f'error: AI question: {type(e).__name__}', file=sys.stderr, flush=True)
            job.ended = time.monotonic()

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

        class Finder(ask.Finder):
            def run(self, name, args):
                if job.stop:
                    raise Stopped
                n = len(self.sources)
                out = super().run(name, args)
                if len(self.sources) > n:
                    job.steps.append('Read: ' + self.sources[-1]['title'])
                elif name.startswith('search'):
                    job.steps.append('Searched: ' + str((args or {}).get('query', '') if isinstance(args, dict) else ''))
                return out
        f = Finder()
        ask.gather(f, job.question, job.history)
        if job.stop:
            raise Stopped
        src, messages = ask.prompt(f, job.question, job.history)
        job.sources = [(s['title'], s['where']) for s in src]
        level = job.level
        while True:
            job.state, why, text = 'thinking', None, ''
            for kind, t in ask.events(messages, level):
                if job.stop:
                    raise Stopped
                if kind == 'end':
                    why = t
                elif kind == 'text':
                    text += t
                    job.answer, job.state = text.strip(), 'writing'
            if job.answer or level == 'off':
                break
            level = ask.LEVELS[ask.LEVELS.index(level) - 1]      # the thinking used up all the space: think less
        if not job.answer:
            raise OSError('empty answer')
        job.problems = ask.check(job.answer, src, job.question) + (['The answer was cut off.'] if why == 'length' else [])


# ---------------------------------------------------------------- text of the AI -> safe HTML
def show(text, sources):
    """A few Markdown signs become HTML, everything else is plain text. [2] becomes a link to source 2."""
    def line(s):
        s = E(s)
        s = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', s)
        s = re.sub(r'(?<![\w*])\*([^*\s][^*]*?)\*(?![\w*])', r'<em>\1</em>', s)
        s = re.sub(r'`([^`]+)`', r'<code>\1</code>', s)

        def cite(m):
            return re.sub(r'\d+', lambda n: f'<a href="#source-{n[0]}">{n[0]}</a>' if 1 <= int(n[0]) <= sources else n[0], m[0])
        return re.sub(r'\[\d{1,2}(?:\s*[,;]\s*\d{1,2})*\]', cite, s)
    out, stack, para = [], [], []

    def flush():
        if para:
            out.append('<p>' + '<br>'.join(para) + '</p>')
            para.clear()

    def close(depth=0):
        while len(stack) > depth:
            out.append(f'</li></{stack.pop()[0]}>')
    for raw in text.splitlines():
        m = re.match(r'(\s*)([-*•]|\d{1,3}[.)])\s+(.*)', raw)
        if not raw.strip():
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
