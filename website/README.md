# Library website

A website for reading the library in a browser. It works without internet. It only reads files and never changes them.

**At home you do not need this page.** Run `bash start.sh` in the top folder of the library. It starts the website and the archives, and shows the address for phones. The page "What works" on the website tests everything and says what to do.

This page is for people who run it on a server that is always on, and for people who change the program.

## On a home server

It needs Python 3.10 or newer and nothing else.

```
python3 server.py --library /path/to/library --host 0.0.0.0 --port 8092 \
  --allow-host myserver.local --allow-host 192.168.1.10 \
  --kiwix http://127.0.0.1:8090 --quiet
```

- Visitors must use a name given with `--allow-host`. All other names are refused.
- There is no password. Everyone on the network can read the library, also the notes in START-HERE. Do not open the port to the internet.
- `--state FOLDER` is where it keeps the chats with the AI (`chats.db`) and remembers its AI computer. The program must be allowed to write there. The library itself can be read-only.
- Everyone who can open the website can read, rename and delete the chats. `{"chats": "off"}` in `settings.json`, in the top folder of the library, turns saving off.
- At most 32 requests run at the same time (`--max-requests`).
- It writes one line per request to the error output, without search words. `--quiet` turns this off.
- If the port is taken, it uses the next free one and prints the address. SIGTERM stops it cleanly.
- Restart it after `build.sh --update`. It reads the indexes once at the start. A restart stops an answer that is being written; `/ai/busy` says how many there are. Finished chats stay.

**The archives** (Wikipedia and others) need a second program, `kiwix-serve`. It is in `5-software/kiwix-readers`. `--kiwix` is its address for this website. Links for visitors use the name they typed, with port 8090. Change that with `--kiwix-port` or `--kiwix-link URL`.

If you make a `library.xml` for it, give every archive **one** language. Low-tech Magazine has eleven, and `kiwix-serve` then refuses to search it and every group with it. This website goes around that by searching only its titles:

```
for z in 3-knowledge/*/*.zim 4-global/maps/*.zim; do kiwix-manage library.xml add "$z"; done
sed -i 's/\(language="[a-z]*\),[a-z,]*"/\1"/' library.xml
```

## The AI on another computer

On the website, open "Ask the AI" and press "Connect an AI computer". It shows a code and says what to do on the other computer.

How it works: the AI computer calls the website and asks for questions. The website never calls the AI computer, so nothing has to be opened there and its address may change. The website can only send questions and searches to the AI, nothing else.

- Only one AI computer is connected at a time. To change it, run `bash start.sh lend --forget` on the old one.
- As long as none is connected, anyone who can open the website can connect one. After that nobody can replace it from another computer.
- Your questions, the answers and the key travel through your home network without encryption. Use a Wi-Fi with a password and only people you trust.
- Everyone who can open the website can ask.

An AI at a fixed address works too: make a text file named `settings.json` in the top folder of the library, for example `{"ai": ["http://192.168.1.10:5001"]}`. KoboldCpp has no password there, so its port must be open for the website only.

## For programmers

| File | What it is |
|---|---|
| `server.py` | The website |
| `fieldmd.py` | Turns the page files into web pages |
| `reader.py` | Shows archive pages: keeps text, pictures, tables and formulas, drops scripts, styles and links to the internet |
| `askai.py`, `chats.py` | Questions to the AI, and where the chats are kept |
| `link.py`, `lend.py`, `home.py` | The AI on another computer: the website's end, the other end, and what both need |
| `icons.py`, `static/` | Drawings, style and a small script. Everything works without the script |
| `start-website.sh`, `start-website.bat` | Only the website, without the archives and questions. The Windows one was never tested on real Windows |
| `tests/test_site.py` | Tests: `python3 tests/test_site.py LIBRARY` |

- New pages in `1-emergency` appear by themselves. Their place on the front page is set in `GROUPS` near the top of `server.py`, the groups of archives in `ARCHIVE_TOPICS`.
- The search takes emergency pages and manuals from `.index/pages.db`. The archives are slower, so the page asks for them afterwards, one group after the other. Without the script there is a button for them.
- On a PC, page links open the PDF with `#page=N`. Most phones ignore that, so phones get the text of the page.
- `/status` makes a real search in the index and in every group of archives.
