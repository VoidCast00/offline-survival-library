# START HERE

An offline library for when there is no internet, power, water or doctor. Built for {{country}}. Everything here works without the internet.

## Something is happening right now

Open the folder `1-emergency`. Each page is short and starts with what to do.
Emergency numbers in {{country}}: {{numbers_line}}.

## Open it on a computer

**Linux:** open a terminal in this folder and type `bash start.sh`. It asks once what this computer should do, and remembers it:

1. **Everything here.** The library opens in the browser. If you ticked an AI, it starts too.
2. **The library for everyone at home.** The same, and it shows the address to type on a phone in your Wi-Fi.
3. **Lend its AI.** The website runs on another computer at home, and this one answers its questions.

Other computers:

- **Windows:** `start-ai.bat`, or `5-software\website\start-website.bat`. Neither was ever tested on real Windows. Windows cannot read a disk in a Linux format (ext4). Use exFAT for a disk that all computers can read.
- **Mac:** open Terminal, type `bash `, drag `start.sh` into the window, press Enter. Not tested on a real Mac.
- **No program works?** Open `1-emergency` by hand. PDFs open in any browser.

{{notes}}## Blackout

1. Put the disk with this library into a laptop that works.
2. Start it as above. It needs no internet and no other computer.
3. Laptop battery low? See `1-emergency/charge-laptop-no-power.md`.

## Before you trust something

- **No doctor has checked the emergency pages.** They are short versions of the books named at the bottom of each page. In an emergency, call for help first if you can.
- Files marked OUTDATED or OLD contain advice that is wrong today. Each `INDEX.md` says what a file is good for.
- When sources disagree: IFRC 2025, TCCC 2026, WHO, MSF and FEMA 2022 come first.
- Never eat a wild plant or mushroom because of a book, picture or AI alone.
- **An AI can be confidently wrong, and small AI models get doses wrong.** One gave the wrong bleach amount in a test. Read amounts only from the emergency page or the book itself.
- Numbers and siren rules change. Check `1-emergency/numbers-and-sirens.md` once a year.

## Look after it

- **Keep two copies** in two places.
- **Print the pages in `1-emergency`.** The website has a page for that. Paper needs no power.
- Phone maps need their regions downloaded while there is still internet.
- Check the files every few months. On Linux: `sha256sum --quiet -c CHECKSUMS.sha256` in this folder. No output means all is well.
- `BUILD-REPORT.md`, if it is there, says what could not be downloaded. To add something, run the builder again, choose this folder and tick more.
- **Your own notes** go into a file named `MY-NOTES.md` in this folder: where the second copy is, which disk to take, addresses at home. The builder shows them on this page and never changes that file.

## Every file

First line: what it is. Then where it is.

{{files}}
