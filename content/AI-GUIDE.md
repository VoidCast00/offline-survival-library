# Asking the AI

You do not need an AI. The emergency pages, the search and the books work without it. Does this copy have one? The page "What works" on the website says so.

## Danger: read this

**The AI can be wrong and sound sure.** Models without refusals ("abliterated", "heretic", "uncensored") also never warn you. They are not more accurate.

Never act on an AI answer alone for:
- medicine and doses: check the leaflet or `2-survival/medical/medicines`, and weight, age, allergy, pregnancy, mg or ml
- bleach and water: use the tables in `1-emergency/no-clean-water.md`
- wild plants and mushrooms: never identify food with AI
- wounds, gas, electricity, generators, canning times

## Ask on the website

Open **Ask the AI** and type a question in normal words. You can ask on in the same chat. It searches the library, answers, and shows its sources. Select a number like [1] to open the page, and read the sentence there.

**Three ways to answer:**
- **Helper:** talks like a person. It may add what it knows itself, under the words "Not from the library, not checked".
- **Strict:** only what is in the library, in short steps.
- **Plain AI** (a button in the question box): just the AI, for anything else. It does not look in the library, it gets no instructions, and nothing is checked. Do not use it for doses or in an emergency.

**Thinking:** off is the fastest. High and extra high can take many minutes, and are not always better.

**The website checks** every dose, drop and other dangerous amount. An amount that is not in the opened pages is written again, or marked in red: do not use it. It also marks quotes and numbers that it did not find. No mark does not prove that the answer is right.

**Temporary chat** (a button in the question box of a new chat): it is not saved, not in the list, and deleted when you leave its page. If the website cannot notice that you left, for example when a phone is switched off, it is deleted after an hour without use. A window of KoboldCpp can still show the text of questions on the AI computer.

**Other chats stay** until somebody deletes them, also after a restart. If the website is open to your home network, everybody there can read, rename and delete them. To keep none, write `"chats": "off"` into `settings.json` in the top folder, for example `{"chats": "off"}`, and restart the website. They are then forgotten after an hour. What was saved before stays in the file `chats.db` in the website's own folder (`~/.config/offline-library`, or the one after `--state`) until you delete that file.

**The AI is on another computer?** Press "Connect an AI computer" on that page. It shows a code and says what to do.

## Ask in the terminal

`bash start.sh` shows a menu when the AI is ready. Choose **1) Ask the AI**. Red lines that start with `!` mean the same as the marks on the website.

You can also type these:

| Type | It does |
|---|---|
| `/new` | Start a new topic |
| `/think off` | Answer faster, without thinking first |
| `/think high`, `/think xhigh` | Think longer. This can take many minutes |
| `/style strict` | Only what is in the library, in short steps |
| `/style plain` | Just the AI: no library, no instructions, nothing is checked |
| `/style helper` | Back to normal: talks like a person |
| `/hide`, `/show` | Hide or show the thinking |
| `/mode plain` | Search without letting the AI choose. For slow computers |
| `/mode auto` | Back to normal |
| Ctrl+C | Stop an answer |

## Search by meaning

The AI can also find pages that use other words than you do: "kid ate cleaning stuff" finds the page about poisoning. This needs a small extra model and the file `.index/meaning.db`. In the builder, tick "Search by meaning". It covers the emergency pages, the manuals and the official advice. The mixed collections and the archives are searched by words only.

## With any other AI

1. Search on the library website, or open a PDF.
2. Copy the useful part into the AI with this text:

> Answer only from the SOURCES below. After each claim give the source number and copy the exact sentence in quotation marks. Copy numbers and units exactly. If the sources do not answer it, say "Not found in the library". Say so if sources disagree.

An AI program that can open files by itself needs only this: "Read `INDEX.md` first, then only the files that fit the question. Name the file and page for every claim."
