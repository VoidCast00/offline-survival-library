# Start the library and its AI

- **Linux:** open a terminal in the top folder of the library and type `bash start.sh`, or double-click it and choose "Run".
- **Mac (M1 or newer):** open Terminal, type `bash `, drag `start.sh` into the window, press Enter. Not tested on a real Mac.
- **Windows:** double-click `start-ai.bat`. **This file has never been run on Windows.** It was checked by reading, and only its decision part was tried outside Windows. If it fails, see "When it does not work". It cannot lend its AI to another computer yet.

`start.sh` asks once what this computer should do, and remembers it. `bash start.sh --ask` asks again. The three choices are explained in `START-HERE.md`.

Nothing is installed and no internet is needed. Programs are unpacked to the computer's temporary folder.

## What happens with an AI

1. It looks at the computer: memory, processor, graphics card, free space.
2. It looks for AI models in the library, and also in your home folder and on other disks. A KoboldCpp that is already installed is used too. It lists what fits, picks the best one and says why.
3. It starts after 15 seconds. Press Enter to start now, type a number for another choice, or `n` for no AI.
4. If the library has the small extra model for the search by meaning and there is enough memory, that is loaded too.
5. If loading fails, it tries safer settings, then a smaller model, then goes on without AI.

| Computer | What it picks |
|---|---|
| 4 GB memory, or an old processor | small model (Qwen3.5 2B) |
| 8 GB memory or more | medium model (Qwen3.5 4B) |
| 32 GB memory and an 8 GB graphics card | the big model Qwen4 35B, if you have that file yourself. The builder does not offer it |
| Too little memory, or an unknown kind of computer | no AI, straight to the emergency pages |

**No AI in this copy?** Then the archives and the website start at once, and the menu is shorter: emergency pages, website, search, quit.

## The menu with an AI

1. **Ask the AI**: answers from the library and shows the sources. Best choice.
2. **Library website**: read and search without the AI.
3. **Both**
4. **The AI's own web page**: a plain chat.
5. **Quit**: stops only what this program started.
6. **Emergency pages**: no AI needed.

**An AI can be wrong and sound sure.** Read the danger list in `AI-GUIDE.md` once.

## When it does not work

- **Not enough memory:** close other programs, above all web browsers, and start again.
- **Very slow:** choose the 2B model, or use the emergency pages and the website.
- **Windows says "Windows protected your PC":** click "More info", then "Run anyway".
- **Windows cannot see the disk:** the library disk may use a Linux format. If this copy has `5-software/bootable-linux`: start the PC from a USB stick with it.
- **The archives do not start:** the window names a file with the reason. The rest works without them.
- **A window opens and closes at once:** open `1-emergency` and `START-HERE.md` by hand. They need no program.
- **You have another model file (.gguf):** put it in `5-software/ai/models`, or press `p` and type its path.
- **Computers with an ARM processor that are not Macs:** the AI program does not exist for them. The library still works.

## For testing

`bash start.sh all --dry-run` shows the decision and starts nothing. In the builder, `test-decisions.sh` and `test-flow.sh` test it with pretend computers and a pretend AI.
