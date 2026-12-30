# Use it

[Back to the front page](../README.md)

`START-HERE.md` in your library explains everything. This is the short version.

## Start

In the library folder:

```
bash start.sh
```

It asks once what this computer should do, and remembers it. `bash start.sh --ask` asks again.

1. **Everything here.** The website opens in the browser: emergency pages, manuals, search, and a page that prints everything. If the computer has an AI, it starts one that fits.
2. **The library for everyone at home.** The same, and phones and computers in your Wi-Fi can read too. It shows the address to type.
3. **Lend its AI.** The website runs on another computer, for example a small home server, and this stronger PC answers its questions. You connect them once: the website shows a code and you type it here. No address to set and no port to open on this PC.

**No program at all?** Open the folder `1-emergency`. The pages are plain text, the books are PDFs.

**A server that is always on?** See [website/README.md](../website/README.md).

## The AI

It is optional. You chat with it on the website or in the terminal.

- It searches the library first, answers from what it found, and names the page.
- **Helper** talks like a person and marks what does not come from the library. **Strict** only uses the library.
- **Plain AI** is a button for everything else: just the AI, without the library and without instructions. Nothing is checked.
- The program checks every dose and other dangerous amount against the opened pages.
- `start.sh` looks for an AI in the library, and also for KoboldCpp and model files that you already have in your home folder or on other disks. Type `n` for no AI.
- The builder can get Qwen3.5 2B (small) and 4B (medium). The default is a version whose refusals were removed by third parties. `--ai standard` gets the makers' original, `--ai none` gets no AI.

**An AI can be wrong and sound sure, also with doses.** In our tests a small one gave the wrong amount of bleach for drinking water. The uncensored models are not more accurate, and they never warn you. Never act on an AI answer alone for medicine, water, wounds, gas, electricity or wild food.

## Your own documents

Copy them into the library, describe them in one file, run one command. [How to do it](add-documents.md), also for coding agents.

## Private by default

- The builder only talks to the sites it downloads from.
- The website and the AI run on your own computer, and only that computer can open them. Nothing goes to the internet.
- If you choose 2, everyone in your home network can read the library, also your notes and your chats with the AI.
- A **temporary chat** is not saved, and is deleted when you leave its page.
- Other chats are saved on the computer with the website until you delete them. `{"chats": "off"}` in `settings.json` turns saving off.
