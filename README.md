# Offline Survival Library

Build your own library for the day the internet, the power, the water or the doctor is gone. One command downloads manuals, medical books, maps, Wikipedia and a small website onto a disk. After that, **nothing needs the internet**.

You choose the **country** and the **size**. Everything is in English.

> **Read this first.** This is not medical advice. No doctor has checked the emergency pages. They are short versions of guides from the Red Cross, WHO, MSF, FEMA and others, with page numbers so you can check them. If you can call for help, call for help.

## Build it

You need Linux, a Mac, or Windows with [WSL](https://learn.microsoft.com/windows/wsl/install), Python 3.10 or newer, and `poppler` (Debian and Ubuntu: `sudo apt install poppler-utils`). Tested on Linux only.

```
git clone https://github.com/VoidCast00/offline-survival-library
cd offline-survival-library
./build.sh
```

It asks for the country, the size and whether you want an AI. Or say it all at once:

```
./build.sh --country PL --size small --ai none --out /media/me/usb-disk/library
```

Stopped halfway? Run it again. It continues, and it can also make a small library bigger. `--dry-run` only shows the list. `--help` shows everything.

| Size | Download | What is in it |
|---|---|---|
| `pocket` | about 0.5 GB | 23 emergency pages, 63 manuals and books, the website with search |
| `small` | about 7 GB | + medical wiki, practical guides, map of your country, reading programs |
| `medium` | about 35 GB | + repair guides, most-read Wikipedia articles, medical archives, questions and answers, bootable Linux |
| `full` | about 90 GB | + all of English Wikipedia (text) |

Maps differ: Slovakia is 0.5 GB, Germany 3.9 GB, the USA 16.6 GB (left out below `full`, unless you add `--big-map`). The AI adds 1.6 GB to `small` and 4.3 GB to `medium` and `full`. Use `--also-maps neighbours` for the countries around you.

## Countries

Austria, Czechia, Germany, Hungary, Poland, Slovakia, Ukraine, United Kingdom, United States.

The country sets the emergency numbers on the emergency pages, the siren signals, key words in the local language, the map, and official guides where there is an English one. **Your country is missing?** It is one small file. See [CONTRIBUTING.md](CONTRIBUTING.md).

The numbers and sirens come from official sources, named on the page and checked in December 2026. Some of those sites were only seen as search extracts, not opened. The local words were not checked by native speakers. **Check your country's page once before you print it**, and please report mistakes.

## Use it

- **Website:** `sh 5-software/website/start-website.sh` in the library. It has the emergency pages, the manuals, search, and a page that prints everything.
- **AI:** `bash start-ai.sh` in the library. It checks the computer and picks what fits.
- **No program at all:** open the folder `1-emergency`. The pages are plain text, the books are PDFs.

**Private by default.** The builder only talks to the sites it downloads from. The website and the AI run on your own computer, and only that computer can open them. No ports are opened and nothing is sent anywhere. To share the website in your home network, see [website/README.md](website/README.md).

## About the AI

It is optional. It searches the library first, answers from what it found, and names the page.

**Small models get things wrong, also doses.** In our tests one gave the wrong amount of bleach for drinking water. Never act on an AI answer alone for medicine, water, wounds, gas, electricity or wild food.

| Choice | What you get |
|---|---|
| `none` | No AI. A good choice. |
| `standard` | Qwen3.5 2B, and 4B from `medium` up. It may refuse some questions. |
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
