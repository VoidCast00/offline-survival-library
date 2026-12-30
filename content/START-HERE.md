# START HERE

An offline library for when there is no internet, power, water or doctor. Built for {{country}}. Everything here works without the internet.

## Something is happening right now

Open the folder `1-emergency`. Each page is short and starts with what to do.
Emergency numbers in {{country}}: {{numbers_line}}.

## Open it on a computer

**Linux:** open a terminal in this folder and type `bash start.sh`. It asks once what this computer should do, and remembers it:

1. **Everything here.** The library opens in the browser. If this copy has an AI, it starts too.
2. **The library for everyone at home.** The same, and it shows the address to type on a phone in your Wi-Fi.
3. **Lend its AI.** The website runs on another computer at home, and this one answers its questions.

**Mac:** open Terminal, type `bash `, drag `start.sh` into the window, press Enter. Not tested on a real Mac.

**Windows:** double-click `start-ai.bat` and choose "Library website" in its menu. It works without an AI too. Not tested on real Windows. Windows cannot read a disk in a Linux format (ext4). Use exFAT for a disk that all computers can read.

**No program works?** Open the folders by hand. The emergency pages are plain text: any text program opens a file that ends in `.md`. The books are PDFs: any browser opens them.

{{notes}}## Blackout

1. Put the disk with this library into a laptop that works.
2. Start it as above. It needs no internet and no other computer.
3. Laptop battery low? See `1-emergency/charge-laptop-no-power.md`.

## Before you trust something

- **No doctor has checked the emergency pages.** They are short versions of the books named at the bottom of each page. In an emergency, call for help first if you can.
- Files marked OUTDATED or OLD contain advice that is wrong today. Each `INDEX.md` says what a file is good for.
- When sources disagree: IFRC 2025, TCCC 2026, WHO, MSF and FEMA 2022 come first.
- Never eat a wild plant or mushroom because of a book, picture or AI alone.
- **An AI can be wrong and sound sure, also with doses.** Read amounts only from the emergency page or the book itself.
- Numbers and siren rules change. Check `1-emergency/numbers-and-sirens.md` once a year.

## Look after it

- **Keep two copies** in two places.
- **Print the pages in `1-emergency`.** The website has a page for that. Paper needs no power.
- **Check the files** every few months. On Linux, in this folder: `sha256sum --quiet -c CHECKSUMS.sha256`. No output means all is well. Does it name a file? Delete that file and run the builder as below. It downloads the file again.
- **Add or repair something** while there is internet: `bash 5-software/builder/build.sh`. Tick what you want. What you have stays. `BUILD-REPORT.md`, if it is there, says what could not be downloaded.
- If this copy has phone apps for maps: download the map regions in the app while there is still internet.

## Your own notes

Where is the second copy? Which disk do you take with you? Write it in a file named `MY-NOTES.md` in this folder. Then run `bash 5-software/builder/build.sh --update`. It needs no internet, puts your notes on this page and never changes your file.

**Everyone who can open the website can read your notes.** Write no passwords there, and nothing that a guest should not know.

## Your own documents

Copy a PDF into the folder that fits, for example `2-survival/water`. Say what it is in a file named `MY-BOOKS.md` in this folder. Then run the same command. The lists and the search are renewed by themselves. The whole guide is a text file: `5-software/builder/docs/add-documents.md`.

## What is where

- `1-emergency`: short pages for right now
- `2-survival`: manuals and books by topic
- `3-knowledge`: big archives, if this copy has them
- `4-global`: official advice for {{country}}, and maps if this copy has them
- `5-software`: programs that work without internet

`FILES.md` lists every single file and says what it is.
