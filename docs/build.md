# Build it

[Back to the front page](../README.md)

## What you need

- Linux, a Mac, or Windows with [WSL](https://learn.microsoft.com/windows/wsl/install). Tested on Linux only.
- Python 3.10 or newer.
- `poppler`. Debian and Ubuntu: `sudo apt install poppler-utils`. Mac: `brew install poppler`.

```
git clone https://github.com/VoidCast00/offline-survival-library
cd offline-survival-library
./build.sh
```

**No `git`?** Press the green button **Code** on the front page, then **Download ZIP**, and unpack it. Start it with `bash build.sh`.

## Choose

1. Your country: a number or its name.
2. The folder, for example on a USB disk.
3. The parts. You see a list with the size of every part and the total. `small` is already ticked.

| You type | What happens |
|---|---|
| `3 10 14-16` | Ticks or unticks these parts |
| `c` | Customize: every book, archive and program gets its own box, the biggest first |
| `c 18` | The same, only for part 18 |
| `pocket`, `small`, `medium`, `max`, `xmax` | Ticks a ready-made choice |
| Enter | Go on |
| `q` | Stop |

Nothing is downloaded before you say yes.

## Sizes

| Choice | Download | What is in it |
|---|---|---|
| `pocket` | about 0.5 GB | 28 emergency pages, 63 manuals and books, the website with search |
| `small` | 6 to 10 GB, depending on the map | + medical encyclopedia, how-to and energy guides, map of your country, phone apps |
| `medium` | 34 to 40 GB | + repair guides, most-read Wikipedia articles, more medicine, questions and answers, Linux on USB |
| `max` | 50 to 65 GB | + the introductions of all Wikipedia articles, maps of the countries around you |
| `xmax` | 89 to 105 GB | + every English Wikipedia article in full, without pictures |

- **Always there:** the emergency pages, the books they name and the website, about 260 MB.
- **Maps** differ: Hungary 0.6 GB, Germany 3.9 GB, the USA 16.6 GB. A map above 5 GB is not ticked by itself, except in `max` and `xmax`.
- **Which one?** `max` has everything except the whole of Wikipedia, which alone is 53 GB. It has the first lines of every article, and the most-read articles whole and with pictures. Most people will not need more.
- **An AI** goes with any choice. It adds 2.2 GB (small) or 4.9 GB (small and medium). That includes a small extra model that finds pages by their meaning.

## How long it takes

The download, then 5 to 20 minutes to make everything searchable. A line with the percent says how much is left.

## Stop, go on, add something

Ctrl+C stops it at once. Run it again and choose the same folder. It knows what you ticked, keeps what you have, also half files, and only fetches the rest.

When it is done, you do not need the project folder any more. The library has its own copy of the builder. To add or repair something, open a terminal in the library folder:

```
bash 5-software/builder/build.sh
```

## Get a newer version

Get the new version of this project (`git pull`, or a new ZIP), then:

```
./build.sh --update --out /media/me/usb-disk/library
```

This renews the pages, the website and the tools of your library. It downloads no books or archives and deletes nothing. Your settings (`settings.json`), your notes (`MY-NOTES.md`) and [your own documents](add-documents.md) stay as they are.

## Without questions

```
./build.sh --list --files --country PL
./build.sh --country PL --size small --add repair --skip phone,appropedia_en_all_maxi --out /media/me/usb-disk/library --yes
```

- `--list` shows the names of all parts, with `--files` also of every single file.
- `--ai uncensored` or `--ai standard` adds an AI.
- `--dry-run` only shows the files.
- `--help` shows everything.
