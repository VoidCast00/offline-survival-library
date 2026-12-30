# Helping

## Fix a mistake

A wrong number or a wrong step can hurt someone. [Open an issue](https://github.com/VoidCast00/offline-survival-library/issues/new/choose) and include a link to an official source. This comes before everything else.

## Something is missing

[Open an issue](https://github.com/VoidCast00/offline-survival-library/issues/new/choose). A link, a file or the name of a book is enough. Attach only files that may be shared freely.

## Add a document for everyone

Only for your own library? Then see [Add your own documents](docs/add-documents.md), it is easier.

The project keeps no books, only their addresses. Two lines are needed. Between the columns stands a tab:

1. `lists/documents.tsv`: path in the library, size in bytes, SHA-256, address. The address must be the publisher's own or the Internet Archive.
2. `lists/descriptions.tsv`: the same path, title with publisher and year, what it answers, caution (`-` if none).
3. Put it into a topic folder that is already there, like `2-survival/water`. A new topic also needs a line in `lists/parts.tsv`.
4. Run `python3 tests/test_repo.py`, then open a pull request. Say what the document has that the library lacks, and what its licence is.

## Add a country

1. Copy a file in `countries/`, for example `AT.json`, to `XX.json`. Use the two-letter ISO code.
2. Fill it in. Take numbers and sirens **only from official sources**: government, police, fire service, civil protection. Not Wikipedia, not news, not an AI.
3. Run `python3 tests/test_repo.py`. It says what is missing.
4. Run `./build.sh --country XX --size pocket` and read `1-emergency/numbers-and-sirens.md`.
5. Open a pull request. Say which sources you opened yourself and whether you speak the language.

| Field | What goes in |
|---|---|
| `numbers` | Number, what for, local name. Give 1 to 4 of them a `short` text: those stand at the top of every page. |
| `call` | What the pages say after "Call", for example `155 or 112`. For `ambulance`, `fire`, `police`, `gas`, `poison` (poison centre) and `crisis` (line for suicidal thoughts). |
| `sirens`, `siren_note` | Sound, length, meaning. No national sirens? Say so, and describe phone alerts. |
| `steps` | What the official source says to do, most urgent first. |
| `words` | Words a visitor needs. Add how to say them if the alphabet is not Latin. |
| `sources` | Counted from 2. Source 1 is always the UNMAS handbook. Either `title`, `url` and `checked`, or `file` for a document in the library. |
| `numbers_from`, `sirens_from`, `steps_from` | Which sources, like `[2]` or `[2: p. 12]`. |
| `maps` | Names from https://download.kiwix.org/zim/maps/ without `.zim`. |
| `documents` | Official guides, in English if there is one. |

## Change an emergency page

- Every medical or safety step needs a source and a page number, like `[1: p. 257]`.
- Use the newest source: IFRC 2025, TCCC 2026, WHO, MSF, FEMA 2022.
- Short sentences and plain words. Someone frightened will read it.
- Never write a phone number in a page. Use `{{ambulance}}`, `{{fire}}`, `{{police}}`, `{{gas}}`, `{{poison}}` or `{{crisis}}`.

## Tests

```
python3 tests/test_repo.py                                   # countries, pages, lists, private data
bash launcher/test-decisions.sh ; bash launcher/test-flow.sh ; bash launcher/test-roles.sh # start.sh and start-ai.sh, without a real AI
python3 LIBRARY/5-software/website/tests/test_site.py LIBRARY         # website, needs a built library
LIBRARY_DIR=LIBRARY python3 tests/test_fake_ai.py            # question program, without a real AI
```
