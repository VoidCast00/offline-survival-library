"""The chats with the AI. They are kept in one small file in the website's own folder (--state), never inside the library.

Everybody who can open the website can read, rename and delete them. Nothing is deleted by itself.
A temporary chat (class Temporary) is never written to a file and is deleted when its page is closed.
With "chats": "off" in settings.json, or without a folder to write to, they are only in memory: not listed, and forgotten after an hour.
"""
import json
import os
import re
import secrets
import sqlite3
import sys
import threading
import time

import home

FILE = 'chats.db'
FORGET = 3600                # seconds, only for chats in memory
LEFT = 10                    # seconds a temporary chat waits after its page was closed: a reload or the next question opens it again
OPEN = ('waiting', 'looking', 'thinking', 'writing', 'again')
FIELDS = ('text', 'state', 'level', 'style', 'steps', 'sources', 'problems')
LISTS = ('steps', 'sources', 'problems')
ID = r'[\w-]{12}'


def clean(title):
    return re.sub(r'\s+', ' ', re.sub(r'[\x00-\x1f\x7f]', ' ', str(title))).strip()[:80]


class Chats:
    def __init__(self, folder=None, on=True):
        self.lock, self.kept, self.on = threading.RLock(), False, on
        self.db = None
        if on:
            try:
                f = home.own_folder(folder) / FILE
                f.parent.mkdir(parents=True, exist_ok=True)
                os.close(os.open(f, os.O_RDWR | os.O_CREAT, 0o600))
                self.db, self.kept = self.start(f), True
            except (OSError, sqlite3.Error) as e:
                print(f'error: chats cannot be kept: {type(e).__name__}', file=sys.stderr, flush=True)
        if not self.db:
            self.db = self.start(':memory:')

    @staticmethod
    def start(where):
        db = sqlite3.connect(str(where), check_same_thread=False, isolation_level=None, timeout=10)
        try:
            db.row_factory = sqlite3.Row
            for x in ('secure_delete=ON', 'journal_mode=TRUNCATE', 'foreign_keys=ON', 'synchronous=NORMAL'):      # a deleted chat is overwritten, not only forgotten
                db.execute('pragma ' + x)
            db.executescript('''
create table if not exists chats(id text primary key, title text not null, style text not null, changed real not null);
create table if not exists messages(n integer primary key autoincrement, chat text not null references chats(id) on delete cascade, who text not null, text text not null default '',
 state text not null default 'done', level text not null default '', style text not null default '', steps text not null default '[]', sources text not null default '[]', problems text not null default '[]', made real not null);
create index if not exists of_chat on messages(chat, n);
create table if not exists own(k text primary key, v text not null);''')
            db.execute(f"update messages set state='cut' where state in ({','.join('?' * len(OPEN))})", OPEN)      # the website was stopped in the middle of an answer
        except sqlite3.Error:
            db.close()
            raise
        return db

    def do(self, sql, *a):
        with self.lock:
            return self.db.execute(sql, a)

    def rows(self, sql, *a):
        with self.lock:
            return self.db.execute(sql, a).fetchall()

    # ---- small things to remember
    def remember(self, k, v):
        try:
            self.do('insert or replace into own values(?,?)', k, v)
        except sqlite3.Error:
            pass

    def last(self, k, other=''):
        r = self.rows('select v from own where k=?', k)
        return r[0]['v'] if r else other

    # ---- chats
    def list(self):
        """All chats, the newest first. Empty when they are not kept: then nobody sees what others ask."""
        return self.rows('select id, title, changed from chats order by changed desc') if self.kept else []

    def new(self, title, style):
        if not self.kept:
            for r in self.rows('select id from chats where changed < ?', time.time() - FORGET):
                self.delete(r['id'])
        c = secrets.token_urlsafe(9)
        self.do('insert into chats values(?,?,?,?)', c, clean(title) or 'Chat', style, time.time())
        return c

    def chat(self, c):
        r = self.rows('select * from chats where id=?', c)
        return dict(r[0]) if r else None

    def rename(self, c, title):
        if clean(title):
            self.do('update chats set title=? where id=?', clean(title), c)

    def delete(self, c):
        self.do('delete from chats where id=?', c)

    # ---- messages
    @staticmethod
    def open_up(r):
        d = dict(r)
        for k in LISTS:
            d[k] = json.loads(d[k])
        return d

    def messages(self, c):
        return [self.open_up(r) for r in self.rows('select * from messages where chat=? order by n', c)]

    def message(self, n):
        r = self.rows('select * from messages where n=?', n)
        return self.open_up(r[0]) if r else None

    def add(self, c, who, **f):
        with self.lock:
            n = self.do('insert into messages(chat, who, made) values(?,?,?)', c, who, time.time()).lastrowid
            self.change(n, **f)
            self.do('update chats set changed=? where id=?', time.time(), c)
        return n

    def change(self, n, **f):
        assert set(f) <= set(FIELDS)
        if f:
            self.do(f'update messages set {", ".join(k + "=?" for k in f)} where n=?', *(json.dumps(v) if k in LISTS else v for k, v in f.items()), n)

    def history(self, c, before):
        """[(question, answer, all its amounts were in the library)] of the finished answers before message `before`."""
        out, asked = [], None
        for m in self.messages(c):
            if m['n'] >= before:
                break
            if m['who'] == 'you':
                asked = m['text']
            elif asked and m['text'] and m['state'] == 'done':
                out.append((asked, m['text'], m['style'] != 'plain' and not any(p.startswith('Do not use') for p in m['problems'])))
                asked = None
        return out


class Temporary(Chats):
    """Chats in memory only. Every opened page of a chat is a view. When the last view is closed, the chat is over.
    A page without JavaScript, or a phone that is switched off, cannot say that it was closed: then the chat is over after an hour without use."""

    def __init__(self):
        super().__init__(on=False)
        self.views, self.left = {}, {}

    def touch(self, c):
        self.do('update chats set changed=? where id=?', time.time(), c)

    def view(self, c):
        """A page of this chat was opened."""
        v = secrets.token_urlsafe(9)
        with self.lock:
            self.views.setdefault(c, set()).add(v)
            self.left.pop(c, None)
            self.touch(c)
        return v

    def leave(self, c, v):
        """A page of this chat was closed. The next page of the same chat may already be open."""
        with self.lock:
            mine = self.views.get(c, set())
            if v in mine:
                mine.remove(v)
                if not mine:
                    self.left[c] = time.monotonic()

    def over(self):
        with self.lock:
            now, old = time.monotonic(), time.time() - FORGET
            return [r['id'] for r in self.rows('select id, changed from chats') if r['changed'] < old or now - self.left.get(r['id'], now) > LEFT]

    def empty(self):
        return not self.rows('select 1 from chats limit 1')

    def delete(self, c):
        with self.lock:
            super().delete(c)
            self.views.pop(c, None)
            self.left.pop(c, None)
