"""The website's end of the connection to an AI on another computer.

The other computer (lend.py) calls us, asks "any questions?" and brings the answers back. We never call it, so it needs
no open port and may change its address. It is connected once: this website shows a code, somebody types it there, and
both keep a long secret key. We only keep a fingerprint of the key.

Only one AI computer is connected at a time. Once there is one, visitors cannot put another in its place.
"""
import hashlib
import hmac
import json
import re
import secrets
import threading
import time

import home

CODE_SECONDS, TRIES = 600, 5
WAIT, WAIT_LOADING = 20, 4           # how long "any questions?" stays open
GONE = 45                            # no sign for this long: the AI computer is off
MAX_REPLY = 8_000_000
FILE = 'ai-computer.json'


class Reply:
    """The answer of the AI, while it is still coming in. Can be used like the answer of urlopen()."""

    def __init__(self, link, number):
        self.link, self.number, self.parts, self.size = link, number, [], 0
        self.status, self.done, self.job, self.given, self.lost = 0, False, None, False, False

    def wait(self, ready, seconds):
        end = time.monotonic() + seconds
        with self.link.news:
            while not ready():
                if self.lost or not self.link.alive() or time.monotonic() > end:
                    raise OSError('the AI computer is gone')
                self.link.news.wait(1)

    def chunks(self):
        while True:
            self.wait(lambda: self.parts or self.done, 900)
            with self.link.news:
                got, self.parts = b''.join(self.parts), []
            if got:
                yield got
            elif self.done:
                return

    def read(self, *_):
        return b''.join(self.chunks())

    def __iter__(self):
        rest = b''
        for c in self.chunks():
            *lines, rest = (rest + c).split(b'\n')
            for x in lines:
                yield x + b'\n'
        if rest:
            yield rest

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        with self.link.news:
            self.link.replies.pop(self.number, None)


class Link:
    def __init__(self, folder=None):
        self.file = home.own_folder(folder) / FILE
        self.news = threading.Condition()
        self.key = self.name = self.since = ''
        self.kept = True                       # False: this website cannot write, so the connection is lost when it restarts
        self.code, self.until, self.tries, self.view = '', 0.0, 0, ''
        self.seen, self.ready, self.speed = 0.0, False, 0        # speed: tokens per second it reads, 0 = not known
        self.todo, self.replies, self.turn = [], {}, 0
        try:
            d = json.loads(self.file.read_text(encoding='utf-8'))
            if re.fullmatch(r'[0-9a-f]{64}', d['key']):
                self.key, self.name, self.since = d['key'], clean(d['name']), str(d['since'])[:20]
        except (OSError, ValueError, KeyError, TypeError):
            pass

    # ---- connecting once
    def new_code(self):
        """A fresh code, or '' if an AI computer is already connected."""
        with self.news:
            if self.key:
                return ''
            self.code, self.until, self.tries, self.view = f'{secrets.randbelow(10 ** 6):06d}', time.monotonic() + CODE_SECONDS, TRIES, secrets.token_urlsafe(16)
            return self.code

    def pair(self, code, name):
        """The secret key for the AI computer, or a word that says why not."""
        code = re.sub(r'\D', '', str(code))
        with self.news:
            if self.key:
                return 'taken'
            if not self.code or time.monotonic() > self.until:
                self.code = ''
                return 'no-code'
            if not hmac.compare_digest(code, self.code):
                self.tries -= 1
                if self.tries <= 0:
                    self.code = ''
                return 'wrong'
            key = secrets.token_urlsafe(32)
            self.key, self.name, self.since, self.code, self.speed = finger(key), clean(name), time.strftime('%d %B %Y'), '', 0
            self.kept = home.save(self.file, json.dumps({'key': self.key, 'name': self.name, 'since': self.since}))
            self.seen, self.ready = time.monotonic(), False
        return {'key': key}

    def knows(self, header):
        m = re.fullmatch(r'Bearer ([\w-]{20,100})', header or '')
        return bool(m and self.key and hmac.compare_digest(finger(m[1]), self.key))

    def forget(self):
        with self.news:
            self.key = self.name = self.since = ''
            self.seen, self.ready, self.todo, self.replies, self.turn = 0.0, False, [], {}, self.turn + 1
            self.news.notify_all()
        try:
            self.file.unlink(missing_ok=True)
        except OSError:
            pass

    # ---- what the AI computer asks and brings
    def alive(self):
        return bool(self.key) and time.monotonic() - self.seen < GONE

    def usable(self):
        return self.alive() and self.ready

    def next(self, ready, busy=()):
        """The next request for the AI, or None after a while. busy: the numbers it is working on now."""
        end = time.monotonic() + (WAIT if ready else WAIT_LOADING)
        with self.news:
            self.turn += 1                     # an older call that still waits belongs to a broken line: it gets nothing
            turn = self.turn
            self.seen, self.ready = time.monotonic(), bool(ready)
            for r in self.replies.values():
                if r.given and not r.done and r.number not in busy:
                    if r.status:
                        r.lost = True          # the AI computer was restarted in the middle of the answer
                    else:
                        r.given = False        # it never arrived there: once more
                        self.todo.insert(0, r.job)
            self.news.notify_all()
            while turn == self.turn and not self.todo and (left := end - time.monotonic()) > 0:
                self.news.wait(left)
            if turn != self.turn:
                return None
            self.seen = time.monotonic()
            while self.todo:
                job = self.todo.pop(0)
                if r := self.replies.get(job['id']):
                    r.given = True
                    return job
        return None

    def part(self, number, status, data, done, speed=0):
        """A piece of an answer. False: nobody waits for it any more."""
        with self.news:
            self.seen, self.speed = time.monotonic(), speed or self.speed
            r = self.replies.get(number)
            if not r:
                return False
            r.size += len(data)
            if r.size > MAX_REPLY:
                self.replies.pop(number)
                r.status, r.done = 500, True
            else:
                r.status = r.status or status
                if data:
                    r.parts.append(data)
                r.done = r.done or done
            self.news.notify_all()
        return True

    def bye(self):
        with self.news:
            self.seen, self.ready, self.turn = 0.0, False, self.turn + 1
            self.news.notify_all()

    # ---- what the website asks
    def open(self, path, body, seconds=900):
        """Send a request to the AI and wait until its answer begins."""
        if not self.usable():
            raise OSError('the AI computer is not connected')
        r = Reply(self, secrets.token_urlsafe(12))
        with self.news:
            r.job = {'id': r.number, 'path': path, 'body': body}
            self.replies[r.number] = r
            self.todo.append(r.job)
            self.news.notify_all()
        try:
            r.wait(lambda: r.status or r.done, seconds)
            if r.status != 200:
                raise OSError(f'the AI answered {r.status}')
        except OSError:
            r.close()
            raise
        return r


def finger(key):
    return hashlib.sha256(key.encode()).hexdigest()


def clean(name):
    return re.sub(r'[^\w .-]', '', str(name)).strip()[:40] or 'AI computer'
