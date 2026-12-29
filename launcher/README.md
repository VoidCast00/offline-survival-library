# Start the library and its AI

- **Linux:** open a terminal in the top folder of the library and type `bash start.sh`, or double-click it and choose "Run".
- **Mac (M1 or newer):** open Terminal, type `bash `, drag `start.sh` into the window, press Enter. Not tested on a real Mac.
- **Windows:** double-click `start-ai.bat`. **This file has never been run on Windows.** It was checked by reading, and only its decision part was tried outside Windows. If it fails, see "When it does not work". It cannot lend its AI to another computer yet.

`start.sh` asks once what this computer should do: 1) everything here, 2) the library for everyone at home, 3) lend its AI to a library website on another computer. `bash start.sh --ask` asks again.

Nothing is installed and no internet is needed. Programs are unpacked to the computer's temporary folder.

## What happens

1. It looks at the computer: memory, processor, graphics card, free space.
2. It lists what fits, picks the best one and says why.
3. It starts after 15 seconds. Press Enter to start now, type a number for another choice, or `n` for no AI.
4. If loading fails, it tries safer settings, then a smaller model, then goes on without AI.

| Computer | What it picks |
|---|---|
| 4 GB memory, or an old processor | small model (Qwen3.5 2B) |
| 8 GB memory or more | medium model (Qwen3.5 4B) |
| 32 GB memory and an 8 GB graphics card, and the big model file is found | big model (Qwen4 35B) |
| Too little memory, or an unknown kind of computer | no AI, straight to the emergency pages |

## The menu

1. **Ask the AI**: answers from the library and shows the sources. Best choice.
2. **Library website**: read and search without the AI.
3. **Both**
4. **The AI's own web page**: a plain chat.
5. **Quit**: stops only what this program started.
6. **Emergency pages**: no AI needed.

## Trust

**The small models make mistakes, also with doses.** Models with "abliterated" or "heretic" in the name never refuse and never warn you. Do not act on medicine doses, water chemicals, wounds, gas, electricity or wild food from an AI answer alone. Open the source page it names. The emergency pages in `1-emergency` are always better than the AI.

## When it does not work

- **Not enough memory:** close other programs, above all web browsers, and start again.
- **Very slow:** choose the 2B model, or use the emergency pages and the website.
- **Windows says "Windows protected your PC":** click "More info", then "Run anyway".
- **Windows cannot see the disk:** the library disk may use a Linux format. Start the PC from the Debian USB stick in `5-software/bootable-linux`.
- **A window opens and closes at once:** open `1-emergency` and `START-HERE.md` by hand. They need no program.
- **You have another model file (.gguf):** put it in `5-software/ai/models`, or press `p` and type its path.
- **Computers with an ARM processor that are not Macs:** the AI program does not exist for them. The library still works.

## For testing

`bash start.sh all --dry-run` shows the decision and starts nothing. In the builder, `test-decisions.sh` and `test-flow.sh` test it with pretend computers and a pretend AI.
