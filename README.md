<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/pictures/banner-dark.svg">
    <img src="docs/pictures/banner-light.svg" width="100%" alt="Offline Survival Library. No internet needed. A pile of books: first aid, water, power, repair, maps, Wikipedia. A lantern stands on top.">
  </picture>
</p>

<h3 align="center">One command puts medical books, manuals, maps and Wikipedia on your own disk.<br>After that, nothing needs the internet.</h3>

```
git clone https://github.com/VoidCast00/offline-survival-library
cd offline-survival-library
./build.sh
```

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/pictures/website-dark.png">
    <img src="docs/pictures/website-light.png" width="100%" alt="The website of the library on a computer. At the top are the emergency numbers and one big search box. Below are red buttons for life in danger: not breathing, severe bleeding, poisoning, burns and more.">
  </picture>
</p>

> [!WARNING]
> **This is not medical advice. No doctor has checked the emergency pages.** If you can call for help, call for help.
>
> **The AI can be wrong and sound sure.** Check doses and other dangerous amounts on the page it names.

## What you get

- **28 emergency pages.** Heart attack, bleeding, broken bones, no clean water, blackout, air raid. Short steps, each with its source and page number.
- **Manuals and books** about medicine, water, food, power, shelter and repair.
- **Wikipedia, repair guides and a map of your country**, if you want them.
- **A website with search**, for your PC and for every phone in your Wi-Fi.
- **Your own AI**, if you tick it. It answers from the books and names the page. Uncensored by default. `--ai standard` gets the makers' original model.

<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="docs/pictures/page-dark.png"><img src="docs/pictures/page-light.png" width="365" alt="The emergency page about severe bleeding on a phone. Numbered steps start with calling for help and pressing on the wound. Each step names its source and page."></picture>
  <picture><source media="(prefers-color-scheme: dark)" srcset="docs/pictures/ai-dark.png"><img src="docs/pictures/ai-light.png" width="365" alt="A chat with the AI on a phone. The question is: power is out since this morning, is the food in my fridge still ok? The answer is a short list, with numbers that link to the sources."></picture>
  <br>
  <sub>Real pages from the website. This answer came from a big 35B model. The ones the builder gets are smaller and weaker.</sub>
</p>

## Pick your size

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/pictures/sizes-dark.svg">
    <img src="docs/pictures/sizes-light.svg" width="100%" alt="Pocket, 0.5 GB: 28 emergency pages, 63 books and the website with search. Small, 6 to 10 GB: also a medical encyclopedia, a map, how-to guides and phone apps. Medium, 34 to 40 GB: also repair guides, the most-read Wikipedia articles, more medicine and Linux on USB. Max, 50 to 65 GB: also the introductions of all Wikipedia articles and maps of the countries around you. Xmax, 89 to 105 GB: also every English Wikipedia article in full, without pictures.">
  </picture>
</p>

Or tick every part, even every single book, yourself:

<p align="center">
  <img src="docs/pictures/list.svg" width="560" alt="Part of the list in the terminal. Each line has a box to tick, a size and a name, for example: 10, ticked, 2.4 GB, Medical encyclopedia. At the bottom are the total size and the download time.">
</p>

Nothing is downloaded before you say yes. Ctrl+C stops it. Run it again and it goes on.

**You need** Linux, a Mac, or Windows with WSL, plus Python 3.10 or newer and `poppler`. Tested on Linux only. [How to install and build](docs/build.md)

**Countries:** Austria, Czechia, Germany, Hungary, Poland, Slovakia, Ukraine, United Kingdom, United States. The pages are in English, with your emergency numbers and sirens. [Add your country](CONTRIBUTING.md)

## Open it

```
bash start.sh
```

It asks once what this computer should do: **be the library**, **share it with everyone at home**, or **lend its AI** to a small home server. Nothing you read or ask goes to the internet.

No computer program works? The pages are plain text and the books are PDFs. Print the important ones.

## How it finds the right page

1. **Index.** Every folder has a list that says what each file is good for.
2. **Words.** "bleach" finds every page with "bleach".
3. **Meaning.** A small AI model turned each piece of text into numbers (vectors). So "kid ate cleaning stuff" finds the page about poisoning, although it uses other words.

The AI uses both searches together, opens the best pages and answers from them. [How it works, and how to add your own documents](docs/add-documents.md)

## Something is missing?

> [!TIP]
> **[Open an issue](https://github.com/VoidCast00/offline-survival-library/issues/new/choose).** A link, a file or the name of a book is enough. You do not need to write code. You found a mistake? Tell us the same way.

## Read more

- [Build it](docs/build.md): install, choose, stop and go on, update, all options
- [Use it](docs/use.md): phones, home server, AI, chats, privacy
- [Add your own documents](docs/add-documents.md): for people and for coding agents
- [What is checked](docs/checked.md): sources, downloads, and what was never tested
- [Help](CONTRIBUTING.md): report a mistake, add a country or a document

## Who made this

<table>
  <tr>
    <td><b>Idea and direction</b><br><a href="https://github.com/VoidCast00">VoidCast00</a></td>
    <td><b>Created by</b><br>Claude, an AI by Anthropic</td>
  </tr>
</table>

Thanks to Kiwix, Hesperian, MSF, WHO, IFRC, the Internet Archive, KoboldCpp, CoMaps, Low-tech Magazine, Appropedia, iFixit and everyone who shares knowledge freely.

<sub>Programs: [MIT](LICENSE). Our own pages: [CC BY-SA 4.0](LICENSE-CONTENT.md). The downloaded books, archives and programs belong to their makers. Read [SOURCES.md](SOURCES.md) before you hand out or sell copies.</sub>
