# Library website

A website for reading the library in a browser. It works without internet. It only reads files and never changes them.

It needs Python 3.10 or newer and nothing else.

## Start it

**Linux:** open a terminal in this folder and run `sh start-website.sh`.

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
- It stops cleanly on SIGTERM.

## Files

The builder copies these to `5-software/website/` in the library:

| File | What it is |
|---|---|
| `server.py` | The website |
| `fieldmd.py` | Turns the page files into web pages |
| `static/` | Style, icon and a small script |
| `start-website.sh`, `start-website.bat` | Starters for Linux and Windows |
| `README.md` | This file |
| `tests/test_site.py` | Tests: `python3 tests/test_site.py LIBRARY` |

## Good to know

- New pages in `1-emergency` appear by themselves. Their place on the front page is set in `GROUPS` near the top of `server.py`.
- Restart the program after the indexes or cautions change. It reads them once at the start.
- On a PC, page links open the PDF with `#page=N`. Most phones ignore that, so phones get the text of the page, with a link to the PDF.

## Archives on a phone

`reader.py` shows pages from the Kiwix archives (Wikipedia, iFixit, Q&A sites and others) in the style of this site, at `/a/ARCHIVE/PAGE`.
It keeps text, pictures, tables, formulas and repair steps. It drops scripts, styles, menus, forms and links to the internet.
Maps, and pages with something missing, can be opened in the archive server itself.

## Questions to the AI

"Ask the AI" sends questions to KoboldCpp. It may run on this computer or on another one in your home network. The website searches the library, gives the pages it found to the AI, checks the quotes in the answer and links the sources.

For an AI on another computer:

1. Make a text file named `settings.json` in the top folder of the library with this line, then restart the website. The builder never changes this file. If there is a mistake in it, the website says so on its Help page.

```
{"ai": ["http://ADDRESS-OF-THAT-PC:5001"]}
```

Then, on the PC with the AI:

1. It needs a copy of the library with an AI in it. Start it with `bash start-ai.sh --share`. This works on Linux, not on Windows yet.
2. To find its address, run `ip -4 addr` there. It often starts with `192.168.`
3. If that computer has a firewall, let only the server in. With ufw: `sudo ufw allow from ADDRESS-OF-THE-SERVER to any port 5001 proto tcp`.

Everyone who can open the website can then ask. KoboldCpp has no password here, so never open its port to the internet.
