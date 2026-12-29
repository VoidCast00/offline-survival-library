# Offline Survival Library

Build your own library for the day the internet, the power, the water or the doctor is gone. One command downloads manuals, medical books, maps, Wikipedia and a small website onto a disk. After that, **nothing needs the internet**.

You choose the **country** and the **size**. The pages and books are in English.

> **Read this first.** This is not medical advice. No doctor has checked the emergency pages. They are short versions of guides from the Red Cross, WHO, MSF, FEMA and others, with page numbers so you can check them. If you can call for help, call for help.

## Build it

You need Linux, a Mac, or Windows with [WSL](https://learn.microsoft.com/windows/wsl/install), Python 3.10 or newer, and `poppler` (Debian and Ubuntu: `sudo apt install poppler-utils`). Tested on Linux only.

```
git clone https://github.com/VoidCast00/offline-survival-library
cd offline-survival-library
./build.sh
```

No `git`? Press the green button **Code** on this page, then **Download ZIP**, and unpack it. Start it with `bash build.sh`.

It asks for your country (a number or its name) and the folder. Then it shows **a list to tick, with the size of every part and the total**. The choice `small` is already ticked. Nothing is downloaded before you say yes:

```
More books (the most important ones always come along)
   1  [x]    26 MB  Dentist and women's health: teeth, abscess, health of women
   ...
Making and repairing
  14  [x]   1.4 GB  Survival and how-to collections: low-cost technology, knots, water, ...
  16  [ ]   4.3 GB  Repair guides: iFixit: phones, computers, household, step by step ...

Total: 8.5 GB
To download: 8.5 GB, about 23 minutes at 50 Mbit/s. Free on this disk: 134 GB.
```

Type numbers to tick or untick. Type `c` to **customize**: then every single book, archive and program has its own box, the biggest first, so you can leave out what you will not use. `c 18` opens only part 18.

Or type one of these ready-made choices:

| Choice | Download | What is in it |
|---|---|---|
| `pocket` | about 0.5 GB | 25 emergency pages, 63 manuals and books, the website with search |
| `small` | 7 to 10 GB, depending on the map | + medical encyclopedia, how-to and energy guides, map of your country, phone apps |
| `medium` | 34 to 40 GB | + repair guides, most-read Wikipedia articles, more medicine, questions and answers, Linux on USB |
| `full` | 87 to 105 GB | + all of English Wikipedia (text) |

The emergency pages, the books they name and the website always come along, about 260 MB.

**How long does it take?** The download, and then 5 to 20 minutes to make everything searchable. The line with the percent says how much is left.

**Stop and go on:** Ctrl+C stops it at once. Run it again and choose the same folder: it knows what you ticked, keeps what you have, also half files, and only fetches the rest. Adding something later works the same way.

**After that you do not need this folder any more.** The library has its own copy of the builder. To add or repair something, open a terminal in the library folder:

```
bash 5-software/builder/build.sh
```

**A newer version of this project?** Get it (`git pull`, or a new ZIP) and run this. It renews the pages, the website and the tools of your library, downloads no books or archives and deletes nothing. Your settings (`settings.json`) and notes (`MY-NOTES.md`) stay as they are:

```
./build.sh --update --out /media/me/usb-disk/library
```

**All of Wikipedia is too much?** It is more than half of `full`. Leave it out and tick "Wikipedia, introductions only" (14 GB): the first lines of every article, and whole articles with pictures for the most-read ones.

Maps differ: Slovakia is 0.5 GB, Germany 3.9 GB, the USA 16.6 GB. A map above 5 GB is not ticked by itself, except in `full`. An AI adds 2.2 GB (small) or 4.9 GB (small and medium), with a small extra model that finds pages by their meaning, and can be ticked with any choice.

Without questions:

```
./build.sh --list --files --country PL
./build.sh --country PL --size small --add repair --skip phone,appropedia_en_all_maxi --out /media/me/usb-disk/library --yes
```

`--dry-run` only shows the files. `--help` shows everything.

## Countries

Austria, Czechia, Germany, Hungary, Poland, Slovakia, Ukraine, United Kingdom, United States.

The country sets the emergency numbers on the emergency pages, the siren signals, key words in the local language, the map, and official guides where there is an English one. **Your country is missing?** It is one small file. See [CONTRIBUTING.md](CONTRIBUTING.md).

The numbers and sirens come from official sources, named on the page and checked in December 2026. Some of those sites were only seen as search extracts, not opened. The local words were not checked by native speakers. **Check your country's page once before you print it**, and please report mistakes.

## Use it

Everything is explained in `START-HERE.md` in the library. In short:

In the library folder, run:

```
bash start.sh
```

It asks once what this computer should do, and remembers it:

1. **Everything here.** The website opens in the browser: emergency pages, manuals, search, and a page that prints everything. If the computer has an AI, it starts one that fits. It looks in the library, and also for KoboldCpp and model files that you already have in your home folder or on other disks. Type `n` for no AI.
2. **The library for everyone at home.** The same, and phones and computers in your Wi-Fi can read too. It shows the address to type.
3. **Lend its AI.** The website runs on another computer, for example a small home server, and this stronger PC answers its questions. You connect them once: the website shows a code and you type it here. No address to set and no port to open on this PC.

**No program at all?** Open the folder `1-emergency`. The pages are plain text, the books are PDFs.

**Private by default.** The builder only talks to the sites it downloads from. The website and the AI run on your own computer, and only that computer can open them. If you choose 2, everyone in your home network can read the library, also your notes. Nothing goes to the internet. For a server that is always on, see [website/README.md](website/README.md).

## About the AI

It is optional. You chat with it on the website or in the terminal. It searches the library first, answers from what it found, and names the page. As a **helper** it talks like a person and marks what does not come from the library. In **strict** mode it only uses the library. The program checks every dose and other dangerous amount against the opened pages.

Chats are saved on the computer with the website until you delete them. If the website is open to your home network, everyone there can read them. `{"chats": "off"}` in `settings.json` turns saving off.

**An AI can be wrong and sound sure, also with doses.** In our tests a small one gave the wrong amount of bleach for drinking water. Never act on an AI answer alone for medicine, water, wounds, gas, electricity or wild food.

| Choice | What you get |
|---|---|
| `none` | No AI. A good choice. |
| `standard` | Qwen3.5 2B (small) and 4B (medium). They may refuse some questions. |
| `uncensored` | The same models with refusals removed by third parties. They never refuse **and never warn**. They are not more accurate. For adults who know what that means. |

## What is and is not checked

- Kiwix archives, programs and AI models are checked against known checksums. A wrong file is thrown away.
- Documents are compared with the copy we read. If the publisher has replaced one, you still get it, and `BUILD-REPORT.md` says that page numbers may be off.
- A few sites refuse automatic downloads. `BUILD-REPORT.md` lists those files so you can save them in your browser.
- **Never tested:** real Windows, a real Mac, NVIDIA and Intel graphics cards.

## Licences

- Programs: [MIT](LICENSE)
- Our own pages in `content/` and `countries/`: [CC BY-SA 4.0](LICENSE-CONTENT.md)
- **The books, archives and programs that get downloaded belong to their makers** and have their own terms. They are not in this repository. Building a copy for yourself is what this is for. Before you hand out or sell copies, read [SOURCES.md](SOURCES.md).

## Who made this

Made by [VoidCast00](https://github.com/VoidCast00) together with Claude, an AI by Anthropic. Claude wrote most of the code and pages, under VoidCast00's direction. That is one more reason to check the sources.

Thanks to Kiwix, Hesperian, MSF, WHO, IFRC, the Internet Archive, KoboldCpp, CoMaps, Low-tech Magazine, Appropedia, iFixit and everyone who shares knowledge freely.
