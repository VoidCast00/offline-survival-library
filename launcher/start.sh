#!/usr/bin/env bash
# The one program to start the offline library. It asks once what this computer should do, and remembers it.
#   bash start.sh              start, or ask the first time
#   bash start.sh --ask        ask again
#   bash start.sh all          read here, with the AI if there is one
#   bash start.sh website      the same, and phones and computers in your Wi-Fi can read too
#   bash start.sh lend         lend the AI of this computer to a library website on another one
#   bash start.sh lend --forget    end that connection, or connect to another website after it
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P) || exit 1
SOFT="$HERE/5-software"; KEEP="${LIBRARY_STATE:-${XDG_CONFIG_HOME:-$HOME/.config}/offline-library}"; ENGINE="$SOFT/ai/start-ai.sh"
say(){ printf '%s\n' "$*"; }
[ -d "$HERE/1-emergency" ] && [ -f "$ENGINE" ] || { say 'This program belongs in the top folder of a library. Open the folder 1-emergency by hand: the pages are plain text.'; exit 1; }
if [ ! -t 0 ] && [ -z "$LIBRARY_NO_TERMINAL" ] && [ -n "$DISPLAY$WAYLAND_DISPLAY" ]; then      # double-clicked: open a window. Without a screen (SSH, started at boot) there is none
  for t in x-terminal-emulator konsole xfce4-terminal kitty alacritty xterm; do command -v $t >/dev/null 2>&1 && LIBRARY_NO_TERMINAL=1 LIBRARY_WINDOW=1 exec $t -e bash "$HERE/start.sh" "$@"; done
  command -v gnome-terminal >/dev/null 2>&1 && LIBRARY_NO_TERMINAL=1 LIBRARY_WINDOW=1 exec gnome-terminal -- bash "$HERE/start.sh" "$@"; fi

ROLE='' ASK=0 FORGET=0 MORE=()
while [ $# -gt 0 ]; do case $1 in all|website|lend) ROLE=$1;; --ask) ASK=1;; --forget) FORGET=1;; -h|--help) sed -n '2,8p' "$HERE/start.sh" | cut -c3-; exit 0;; *) MORE+=("$1");; esac; shift; done
if [ $FORGET = 1 ]; then for p in python3 python; do command -v $p >/dev/null 2>&1 && exec $p "$SOFT/website/lend.py" forget; done; say 'This needs Python 3.'; exit 1; fi

title(){ case $1 in all) say 'Everything here';; website) say 'The library for everyone at home';; lend) say 'Lend the AI of this computer';; esac; }
say 'OFFLINE SURVIVAL LIBRARY'
OLD=$(head -c 20 "$KEEP/role" 2>/dev/null); case $OLD in all|website|lend) ;; *) OLD='';; esac
if [ -z "$ROLE" ] && [ -n "$OLD" ] && [ $ASK = 0 ]; then
  say ''; say "As last time: $(title "$OLD")."; k=''; n=5
  while [ $n -gt 0 ]; do printf '\rStarting in %d seconds. Enter = now, c = change > ' $n; if read -r -t 1 k; then break; fi; [ -n "$k" ] && break; [ -t 0 ] || break; n=$((n-1)); done; say ''
  case $k in c*|C*) ;; q|Q) exit 0;; *) ROLE=$OLD;; esac; fi
while [ -z "$ROLE" ]; do
  say ''; say 'What should this computer do?'; say ''
  say '  1) Everything here. Read the library on this computer, and ask its AI if there is one.'
  say '  2) The library for everyone at home. The same, and phones and computers in your Wi-Fi can read too.'
  say '  3) Lend its AI. The library website runs on another computer at home, and this one answers its questions.'
  say ''; printf 'Number [1], q = stop: '; read -r k || exit 0
  case $k in ''|1) ROLE=all;; 2) ROLE=website;; 3) ROLE=lend;; q|Q) exit 0;; *) say 'Please type 1, 2 or 3.';; esac; done
{ mkdir -p "$KEEP" && printf '%s\n' "$ROLE" > "$KEEP/role"; } 2>/dev/null || say '(This choice could not be saved. You will be asked again next time.)'
say ''; say "$(title "$ROLE"). To change this later: bash start.sh --ask"; say ''
export LIBRARY_NO_TERMINAL=1
[ -n "$LIBRARY_WINDOW" ] || exec bash "$ENGINE" --role "$ROLE" "${MORE[@]}"
trap : INT; bash "$ENGINE" --role "$ROLE" "${MORE[@]}"; r=$?      # its own window: keep it open so that a message can be read
[ $r = 0 ] || [ $r = 130 ] || { say ''; printf 'Press Enter to close this window. '; read -r k; }; exit $r
