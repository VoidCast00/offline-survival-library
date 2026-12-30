"""Small helpers for both ends: which addresses this computer has at home, and where it may keep its own few files."""
import json
import os
import re
import socket
import subprocess
import urllib.request
from pathlib import Path

DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def home_addresses():
    """Addresses of this computer in the home network, the most likely one first."""
    found = []
    for to in ('192.168.1.10', '10.0.0.1', '172.16.0.1', '192.0.2.1'):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:      # sends nothing, only asks which way it would go
            try:
                s.connect((to, 9))
                found.append(s.getsockname()[0])
            except OSError:
                pass
    try:
        text = subprocess.run(['ip', '-4', '-o', 'addr', 'show', 'up', 'scope', 'global'], capture_output=True, text=True, timeout=5).stdout
        cards = [(m[1], m[2]) for m in re.finditer(r'^\d+: (\S+)\s+inet ([\d.]+)', text, re.M)]
        real = [a for n, a in cards if not re.match(r'(docker|br-|veth|virbr|vmnet|vboxnet|tun|tap|wg|tailscale|proton|ppp|nordlynx|zt)', n)]
        found = [a for a in found if a in real] + real if cards else found
    except (OSError, subprocess.SubprocessError):
        pass
    home = re.compile(r'(10|192\.168|172\.(1[6-9]|2\d|3[01]))\.')
    return list(dict.fromkeys(a for a in found if home.match(a)))


def reading_speed(ai):
    """How many tokens per second KoboldCpp read the last time. 0: not known, or the text was too short to say."""
    try:
        with DIRECT.open(ai + '/api/extra/perf', timeout=3) as r:
            d = json.loads(r.read(5000))
        speed = float(d['last_process_speed'])
        return max(1, min(999999, round(speed))) if speed * float(d['last_process_time']) > 200 else 0
    except Exception:                       # noqa: BLE001 - an older version, or busy
        return 0


def own_folder(given=None):
    """The folder for the few things this computer remembers. Never inside the library."""
    if given:
        return Path(given)
    if os.environ.get('LIBRARY_STATE'):
        return Path(os.environ['LIBRARY_STATE'])
    try:
        return Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'offline-library'
    except RuntimeError:                    # a user without a home folder
        return Path('/nonexistent/offline-library')


def save(path, text):
    """Write a small private file in one step. Returns False if this is not possible."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + '.tmp')
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as f:
            f.write(text)
        os.replace(tmp, path)
        return True
    except OSError:
        return False
