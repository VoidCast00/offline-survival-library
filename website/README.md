# Library website

A website for reading the library in a browser. It works without internet. It only reads files and never changes them.

It needs Python 3.10 or newer and nothing else.

## Start it

**Linux:** run `bash start.sh` in the top folder of the library. Only the website, without the questions: `sh start-website.sh` in this folder.

**Windows:** double-click `start-website.bat`. If Python is missing, unpack the "Windows embeddable package" from python.org into a folder named `python` next to `server.py`. That package is not included here.

**By hand:** `python3 server.py --library PATH --port 8092 --open`

Then open `http://127.0.0.1:8092`. If the port is taken, the program uses the next free one and prints the address. Stop it with Ctrl+C.

Without `--library` it uses the folder two levels up. That is right when this folder is `5-software/website` in the library.

## On a phone in the same Wi-Fi

`sh start-website.sh --share` lets other devices in your network read the library. It prints the address to type on the phone. Everyone in that network can then read it and, if an AI is running, ask it. Do not use this in a public Wi-Fi.

## On a home server

```
python3 server.py --library /path/to/library --host 0.0.0.0 --port 8092 \
  --allow-host myserver.local --allow-host 192.168.1.10 \
  --kiwix http://127.0.0.1:8090 --quiet
```

- Visitors must use a name given with `--allow-host`. All other names are refused.
- `--kiwix` is the archive server that this program searches. Links for visitors use the name they typed, with port 8090. Change that with `--kiwix-link URL`.
- There is no password. Everyone on the network can read the library. Do not open the port to the internet.
- At most 32 requests run at the same time (`--max-requests`).
- It writes one line per request to the error output, without search words. `--quiet` turns this off.
- `--state FOLDER` is where it remembers its AI computer. The program must be allowed to write there. The library itself can be read-only.
- It stops cleanly on SIGTERM.

## Files

The builder copies these to `5-software/website/` in the library:

| File | What it is |
|---|---|
| `server.py` | The website |
| `fieldmd.py` | Turns the page files into web pages |
| `askai.py` | Questions to the AI |
| `link.py`, `lend.py`, `home.py` | The AI on another computer: the website's end, the other end, and what both need |
| `reader.py` | Shows archive pages |
| `icons.py` | Small drawings for the menu and sections |
| `static/` | Style, icon and a small script |
| `start-website.sh`, `start-website.bat` | Starters for Linux and Windows |
| `README.md` | This file |
| `tests/test_site.py` | Tests: `python3 tests/test_site.py LIBRARY` |

## Good to know

- New pages in `1-emergency` appear by themselves. Their place on the front page is set in `GROUPS` near the top of `server.py`.
- Restart the program after the indexes or cautions change. It reads them once at the start.
- On a PC, page links open the PDF with `#page=N`. Most phones ignore that, so phones get the text of the page, with a link to the PDF.

- `/status` ("What works") shows what is on, what is off and what to do about it. Look there first when something is wrong.

## The search

There is one search for everything. The emergency pages and manuals come at once, from the index in `.index/pages.db`. The archives are slower, so the page asks for them afterwards, one group after the other. Without JavaScript there is a button for them. Which archives belong to which group stands in `ARCHIVE_TOPICS` near the top of `server.py`.

## Archives on a phone

`reader.py` shows pages from the Kiwix archives (Wikipedia, iFixit, Q&A sites and others) in the style of this site, at `/a/ARCHIVE/PAGE`.
It keeps text, pictures, tables, formulas and repair steps. It drops scripts, styles, menus, forms and links to the internet.
Maps, and pages with something missing, can be opened in the archive server itself.

## Questions to the AI

"Ask the AI" sends questions to KoboldCpp, on this computer or on another one in your home network. The website searches the library, gives the pages it found to the AI, checks the quotes in the answer and links the sources.

**An AI on another computer:**

1. On the website, open "Ask the AI" and press "Connect an AI computer". It shows a code, valid for 10 minutes.
2. On the computer with the AI, run `bash start.sh` and choose 3. It looks for the website by itself. That computer needs its own copy of the library with an AI in it, or a KoboldCpp that is already running on port 5001.
3. Type the code there. Next time, just run `bash start.sh`.

How it works: the AI computer calls the website and asks for questions. The website never calls the AI computer, so nothing has to be opened there and its address may change. The website can only send questions to the AI, nothing else.

What you should know:

- Only one AI computer is connected at a time. To change it, run `bash start.sh lend --forget` on the old one.
- As long as none is connected, anyone who can open the website can connect one. After that nobody can replace it from another computer.
- Your questions, the answers and the key travel through your home network without encryption. Use a Wi-Fi with a password and only people you trust. Never open the website to the internet.
- Everyone who can open the website can ask.

An AI at a fixed address works too: make a text file named `settings.json` in the top folder of the library, for example `{"ai": ["http://192.168.1.10:5001"]}`. KoboldCpp has no password there, so its port must be open for the website only. If there is a mistake in the file, "What works" says so.
