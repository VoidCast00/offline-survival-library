#!/usr/bin/env python3
"""Lends the AI of this computer to a library website on another computer in the home network.

  lend.py connect [--url http://ADDRESS:8092] [--code 123456]    once: find the website and type its code
  lend.py serve [--ai http://127.0.0.1:5001]                     wait for questions and answer them
  lend.py status        which website is it?
  lend.py forget        end the connection

This computer calls the website, never the other way round: no port is opened here. The website can only use the three
things in ALLOWED, nothing else on this computer. Standard library only.
"""
import argparse
import concurrent.futures
import ipaddress
import json
import re
import signal
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import home  # noqa: E402

ALLOWED = ('/v1/chat/completions', '/api/extra/abort', '/v1/embeddings')
PORT, FILE = 8092, 'lend.json'
WEB = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class Refused(Exception):
    pass


def say(s=''):
    print(s, flush=True)


def load():
    try:
        d = json.loads((home.own_folder() / FILE).read_text(encoding='utf-8'))
        return d if isinstance(d, dict) and d.get('url') and d.get('key') else {}
    except (OSError, ValueError):
        return {}


def call(url, path, data=None, key='', kind='application/json', seconds=30):
    """One request to the website. Returns its answer as a dict."""
    head = {'Content-Type': kind} | ({'Authorization': f'Bearer {key}'} if key else {})
    try:
        with WEB.open(urllib.request.Request(url + path, data, head), timeout=seconds) as r:
            return json.loads(r.read(2_000_000) or b'{}')
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise Refused from None
        raise OSError(f'the website answered {e.code}') from None
    except ValueError:
        raise OSError('this is not a library website') from None


def post(url, path, body, key='', seconds=30):
    return call(url, path, json.dumps(body).encode(), key, seconds=seconds)


def hello(url, seconds=4):
    """{'library': ..., 'country': ...} if a library website answers there, else None."""
    try:
        d = call(url, '/link/hello', seconds=seconds)
        return d if isinstance(d, dict) and d.get('library') else None
    except (OSError, Refused):
        return None


def search():
    """Library websites in the home network: [(address, what it says)]. Knocks on one door of each neighbour, once."""
    own = home.home_addresses()
    near = [str(h) for a in own for h in ipaddress.ip_network(a + '/24', strict=False).hosts() if str(h) not in own]

    def knock(a):
        try:
            socket.create_connection((a, PORT), timeout=0.7).close()
        except OSError:
            return None
        d = hello(f'http://{a}:{PORT}')
        return (f'http://{a}:{PORT}', d) if d else None
    with concurrent.futures.ThreadPoolExecutor(100) as ex:
        return [x for x in ex.map(knock, dict.fromkeys(near)) if x]


def tidy(s):
    s = s.strip().strip('"\'')
    m = re.match(r'(?:(https?)://)?([^/\s:]+|\[[0-9a-fA-F:]+\])(?::(\d{1,5}))?(?:/.*)?$', s)
    return f'{m[1] or "http"}://{m[2]}:{m[3] or PORT}' if m else ''


def choose():
    say('Looking for a library website in your home network...')
    found = search()
    for n, (u, d) in enumerate(found, 1):
        say(f'  {n}) {u}' + (f'  (library for {d["country"]})' if d.get('country') else ''))
    if not found:
        say('None was found. On the website, open "Ask the AI" and press "Connect an AI computer". It shows its address.')
    while True:
        k = input('Number, or the address of the website' + (' [1]' if found else '') + ': ').strip() or ('1' if found else '')
        if k in ('q', 'quit'):
            return ''
        if k.isdigit() and 1 <= int(k) <= len(found):
            return found[int(k) - 1][0]
        u = tidy(k) if k and not k.isdigit() else ''
        if u and hello(u, 8):
            return u
        say(f'No library website answers at {u or "that address"}. It must be on, and shared in the home network. q = stop.')


WHY = {'wrong': 'The code is not right.', 'no-code': 'There is no valid code now. On the website, open "Ask the AI" and press "Connect an AI computer" for a new one.',
       'taken': 'This website already has another AI computer. Its page "Ask the AI" says how to change that.'}


def connect(url='', code=''):
    """Returns True when this computer is connected."""
    d = load()
    if d and not url:
        try:
            call(d['url'], '/link/check', b'{}', d['key'], seconds=6)
            say(f'Connected to the library at {d["url"]}.')
            return True
        except Refused:
            say(f'The library at {d["url"]} does not know this computer any more. Connect it again.')
        except OSError:
            say(f'The library at {d["url"]} does not answer now. This computer keeps trying.')
            say('Is the website somewhere else now? Then stop this and choose "Connect to another website".')
            return True
    asked = not code
    url = tidy(url) if url else choose()
    if not url:
        return False
    if asked:
        say(f'\nOn the website {url}:\n  1. Open "Ask the AI".\n  2. Press "Connect an AI computer". It shows a code.')
    while True:
        code = code or input('Type the code here: ')
        if code.strip().lower() in ('q', 'quit'):
            return False
        try:
            r = post(url, '/link/pair', {'code': code, 'name': socket.gethostname()})
        except (OSError, Refused) as e:
            say(f'The website does not answer: {e}')
            return False
        if r.get('key'):
            if not home.save(home.own_folder() / FILE, json.dumps({'url': url, 'key': r['key']})):
                say(f'The connection could not be saved in {home.own_folder()}.')
                return False
            say('Connected. You will not need the code again.')
            return True
        say(WHY.get(r.get('error'), 'That did not work.'))
        if not asked or r.get('error') == 'taken':
            return False
        code = ''


class Lender:
    def __init__(self, url, key, ai):
        self.url, self.key, self.ai = url, key, ai.rstrip('/')
        self.checked, self.ready, self.jobs, self.speed = 0.0, False, threading.Semaphore(4), 0
        self.busy = set()                      # numbers of the requests we work on; the website asks lost ones again

    def ai_ready(self):
        if time.monotonic() - self.checked > (15 if self.ready else 3):
            try:
                with WEB.open(self.ai + '/api/extra/version', timeout=3) as r:
                    self.ready = b'KoboldCpp' in r.read(2000)
            except (OSError, ValueError):
                self.ready = False
            self.checked = time.monotonic()
        return self.ready

    def part(self, number, data, status=200, done=False):
        """Bring a piece of an answer. False: nobody waits for it any more."""
        for n in range(3):
            try:
                return call(self.url, f'/link/part/{number}?status={status}&done={int(done)}&speed={self.speed}', data, self.key, 'application/octet-stream').get('go', False)
            except OSError:
                time.sleep(1 + n)
        return False

    def work(self, job):
        number, path, t = str(job.get('id', '')), job.get('path'), time.monotonic()
        quiet = path != ALLOWED[0]
        try:
            if path not in ALLOWED or not re.fullmatch(r'[\w-]{8,40}', number):
                return self.part(number, b'', 403, True) if re.fullmatch(r'[\w-]{8,40}', number) else None
            try:
                r = WEB.open(urllib.request.Request(self.ai + path, json.dumps(job.get('body')).encode(), {'Content-Type': 'application/json'}), timeout=900)
            except urllib.error.HTTPError as e:
                return self.part(number, b'', e.code, True)
            with r:
                if not self.part(number, b''):
                    return None
                hold, sent = b'', time.monotonic()
                while data := r.read1(65536):
                    hold += data
                    if time.monotonic() - sent > 0.3 or len(hold) > 500_000:
                        if not self.part(number, hold):
                            return None                  # stopped by the visitor
                        hold, sent = b'', time.monotonic()
                if not quiet:
                    self.speed = home.reading_speed(self.ai)      # a slow AI gets less to read next time
                self.part(number, hold, done=True)
            if not quiet:
                say(f'  {time.strftime("%H:%M")}  worked on a question for {time.monotonic() - t:.0f} s')
        except Refused:
            pass
        except (OSError, ValueError):
            try:
                self.part(number, b'', 502, True)
            except Refused:
                pass
        finally:
            self.busy.discard(number)
            self.jobs.release()
        return None

    def serve(self):
        """Returns when the website does not know us any more."""
        state = ''

        def tell(s):
            nonlocal state
            if s != state:
                state = s
                say(f'{time.strftime("%H:%M")}  {s}')
        while True:
            ready = self.ai_ready()
            try:
                job = post(self.url, '/link/next', {'ai': ready, 'busy': list(self.busy)}, self.key, 40)
                tell('Ready. Questions from the library are answered on this computer. Ctrl+C stops it.' if ready else 'Connected, but the AI does not answer yet. Waiting for it.')
                if job.get('id'):
                    self.jobs.acquire()
                    self.busy.add(str(job['id']))
                    threading.Thread(target=self.work, args=(job,), daemon=True).start()
            except Refused:
                tell('The library does not know this computer any more. Start again to connect it with a new code.')
                return 3
            except OSError:
                tell(f'The library at {self.url} does not answer. Trying again until it does.')
                time.sleep(4)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('do', choices=('connect', 'serve', 'status', 'forget'))
    a.add_argument('--url', default='')
    a.add_argument('--code', default='')
    a.add_argument('--ai', default='http://127.0.0.1:5001')
    o = a.parse_args()
    d = load()
    if o.do == 'connect':
        return 0 if connect(o.url, o.code) else 1
    if not d:
        say('This computer is not connected to a library website.')
        return 1
    if o.do == 'status':
        say(d['url'])
        return 0
    if o.do == 'forget':
        try:
            post(d['url'], '/link/forget', {}, d['key'], 6)
        except (OSError, Refused):
            say('The website did not answer. If it still names this computer, its page "Ask the AI" says what to do.')
        (home.own_folder() / FILE).unlink(missing_ok=True)
        say('This computer no longer lends its AI.')
        return 0
    for s in ('SIGTERM', 'SIGHUP'):          # stopped, or its window was closed: say goodbye too
        if hasattr(signal, s):
            signal.signal(getattr(signal, s), signal.default_int_handler)
    try:
        return Lender(d['url'], d['key'], o.ai).serve()
    finally:
        try:
            post(d['url'], '/link/bye', {}, d['key'], 3)
        except (OSError, Refused):
            pass


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        say()
        sys.exit(130)
