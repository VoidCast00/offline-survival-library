#!/usr/bin/env bash
# The engine behind start.sh, for Linux and macOS. No installing, no root, no internet.
# Looks at this computer, picks an AI model that fits, starts it, and shows a menu.
#   start-ai.sh             AI and a menu
#   --role all | website | lend   what this computer does, see start.sh
#   start-ai.sh --yes       no countdown      --dry-run  only show the decision
#   start-ai.sh --no-ai     emergency pages   --model FILE.gguf  use this model
# start-ai.bat is the Windows version, without the roles. Change the decisions in both together.
# shellcheck disable=SC2155,SC2015,SC2086
VER=1
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P) || exit 1
DRY=0 YES=0 NOAI=0 USERMODEL='' ROLE=''
while [ $# -gt 0 ]; do case $1 in
  --dry-run) DRY=1;; --yes|-y) YES=1;; --no-ai) NOAI=1;; --role) ROLE=$2; shift;; --model) USERMODEL=$2; shift;;
  --version) echo "$VER"; exit 0;;
  *) sed -n '2,8p' "${BASH_SOURCE[0]}" | cut -c3-; exit 0;; esac; shift; done

say(){ printf '%s\n' "$*"; }
gb(){ local t=$(( ($1*10+512)/1024 )); printf '%d.%d GB' $((t/10)) $((t%10)); }
num(){ case $1 in ''|*[!0-9]*) echo "${2:-0}";; *) echo "$((10#$1))";; esac; }
lower(){ printf '%s' "$1" | tr '[:upper:]' '[:lower:]'; }
have(){ command -v "$1" >/dev/null 2>&1; }
# run a command for at most N seconds (macOS has no "timeout")
# each job gets its own process group, so nothing is left behind when time is up
bounded(){ local s=$1 p w r; shift; set -m; "$@" & p=$!; ( sleep "$s"; kill -- "-$p" ) >/dev/null 2>&1 & w=$!; set +m
  wait "$p" 2>/dev/null; r=$?; kill -- "-$w" 2>/dev/null; wait "$w" 2>/dev/null; return $r; }

# ---------- where things are ----------
ROOT=''
for d in "$LIBRARY_DIR" "$HERE" "$HERE/.." "$HERE/../.." "$HERE/../../.."; do
  [ -n "$d" ] && [ -d "$d/1-emergency" ] && { ROOT=$(cd "$d" && pwd -P); break; }; done
AI="$ROOT/5-software/ai"
first(){ local f; for f in "$@"; do [ -e "$f" ] && { printf '%s' "$f"; return 0; }; done; return 1; }
TABLE=$(first "$AI/models.json" "$HERE/models.json" "$HERE/models/models.json")
ASK=$(first "$AI/tools/ask.py" "$HERE/tools/ask.py")
WEB=$(first "$ROOT/5-software/website/server.py")
LEND=$(first "$ROOT/5-software/website/lend.py" "$HERE/../website/lend.py")
PORT0=$(num "$LIBRARY_AI_PORT" 5001)
KIWIX_SERVER=${LIBRARY_KIWIX:-127.0.0.1:8090}

# ---------- look at this computer (every check may fail; then a careful guess is used) ----------
OS=Linux ARCH=x64 CORES=2 AVX=1 AVX2=1 RAM=4096 FREE=2048 DISK=0 POWER=mains VULKAN=0
G_NAME='' G_MB=0 G_FREE=0 G_KIND=none GPUS=() UNIFIED=0
gpu(){ # name, MB, free MB : remember every card, keep the biggest separate one
  local n=$1 mb=$2 fr=$3 l; l=$(lower "$n"); local kind=separate
  case $l in *arc*a[3-7][0-9]0*|*arc*b[5-7][0-9]0*|*arc*pro*) ;; *intel*) kind=built-in;; *"radeon graphics"*|*"radeon(tm) graphics"*|*vega*" graphics"*|*"radeon "[678][0-9]0m*) kind=built-in;; *basic*|*virtual*|*llvmpipe*) return;; esac
  [ "$mb" -lt 3000 ] && kind=built-in
  case $l in *"gtx 970"*) [ "$mb" -gt 3500 ] && mb=3500;; esac    # its last 0.5 GB is very slow
  GPUS+=("$n, $([ $kind = separate ] && gb "$mb" || echo 'built in')")
  if [ $kind = separate ] && [ "$mb" -gt "$G_MB" ]; then G_NAME=$n G_MB=$mb G_FREE=$fr G_KIND=separate; fi; }

specs_linux(){ local v m u d n x
  ARCH=$(uname -m); case $ARCH in x86_64|amd64) ARCH=x64;; aarch64|arm64) ARCH=arm64;; esac
  CORES=$(num "$(grep -E '^(physical id|core id)' /proc/cpuinfo 2>/dev/null | paste - - | sort -u | wc -l)")
  [ "$CORES" -gt 0 ] || CORES=$(num "$(nproc 2>/dev/null)" 2)
  if [ $ARCH = x64 ] && [ -r /proc/cpuinfo ]; then grep -qw avx2 /proc/cpuinfo || AVX2=0; grep -qw avx /proc/cpuinfo || AVX=0; fi
  RAM=$(( $(num "$(awk '/^MemTotal/{print $2}' /proc/meminfo)" 4194304)/1024 ))
  FREE=$(( $(num "$(awk '/^MemAvailable/{print $2}' /proc/meminfo)" $((RAM*512)))/1024 ))
  for d in /sys/class/power_supply/*; do [ "$(cat "$d/type" 2>/dev/null)" = Battery ] && [ "$(cat "$d/status" 2>/dev/null)" = Discharging ] && [ "$(cat "$d/scope" 2>/dev/null)" != Device ] && POWER=battery; done
  if have nvidia-smi; then while IFS=, read -r n m u; do m=$(num "${m// /}"); [ "$m" -gt 0 ] && gpu "NVIDIA ${n#NVIDIA }" "$m" "$(num "${u// /}" "$m")"
    done < <(bounded 10 nvidia-smi --query-gpu=name,memory.total,memory.free --format=csv,noheader,nounits 2>/dev/null); fi
  for d in /sys/class/drm/card[0-9] /sys/class/drm/card[0-9][0-9]; do [ -r "$d/device/vendor" ] || continue
    v=$(cat "$d/device/vendor"); n=''; have lspci && n=$(lspci -s "$(basename "$(readlink -f "$d/device")")" 2>/dev/null | sed 's/^[^:]*:[^:]*: *//; s/.*\[\(.*\)\].*/\1/')
    case $v in
      0x1002) m=$(( $(num "$(cat "$d/device/mem_info_vram_total" 2>/dev/null)")/1048576 )); u=$(( $(num "$(cat "$d/device/mem_info_vram_used" 2>/dev/null)")/1048576 )); gpu "AMD ${n:-Radeon}" "$m" $((m-u));;
      0x8086) m=0; while read -r x u _; do [ "$x" = 0x0000000000000000 ] && continue; x=$(( (u-x+1)/1048576 )); [ $x -gt "$m" ] && m=$x; done < <(head -6 "$d/device/resource" 2>/dev/null)
        case $n in *Arc*) gpu "Intel $n" "$m" "$m";; *) gpu "Intel ${n:-graphics}" 0 0;; esac;;
      0x10de) have nvidia-smi || gpu "NVIDIA ${n:-card} (no NVIDIA driver)" 0 0;; esac; done
  local icd=0 lib=0; for d in /usr/share/vulkan/icd.d/*.json /etc/vulkan/icd.d/*.json /usr/local/share/vulkan/icd.d/*.json; do case $d in *lvp*) ;; *) [ -e "$d" ] && icd=1;; esac; done
  for d in /usr/lib*/libvulkan.so.1 /usr/lib/*/libvulkan.so.1 /lib/*/libvulkan.so.1 /usr/local/lib/libvulkan.so.1; do [ -e "$d" ] && lib=1; done
  [ $icd = 1 ] && [ $lib = 1 ] && VULKAN=1; }

specs_mac(){ OS=macOS; ARCH=$(uname -m); [ "$ARCH" = x86_64 ] && ARCH=x64; [ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = 1 ] && ARCH=arm64
  CORES=$(num "$(sysctl -n hw.perflevel0.physicalcpu 2>/dev/null || sysctl -n hw.physicalcpu 2>/dev/null)" 4)
  RAM=$(( $(num "$(sysctl -n hw.memsize 2>/dev/null)" 8589934592)/1048576 ))
  local pg; pg=$(num "$(sysctl -n hw.pagesize 2>/dev/null)" 16384)
  FREE=$(( $(num "$(vm_stat 2>/dev/null | awk '/Pages (free|inactive|speculative|purgeable)/{gsub("[.]","",$NF); s+=$NF} END{printf "%d",s}')" $((RAM*1048576/pg/2)))*pg/1048576 ))
  pmset -g batt 2>/dev/null | grep -q 'Battery Power' && POWER=battery
  [ $ARCH = arm64 ] && { UNIFIED=1; GPUS+=("Apple graphics, shares the memory"); }; }

specs_fake(){ local n m u; OS=${FAKE_OS:-Linux} ARCH=${FAKE_ARCH:-x64} CORES=${FAKE_CORES:-4} AVX2=${FAKE_AVX2:-1} AVX=${FAKE_AVX:-1} RAM=$FAKE_RAM
  FREE=${FAKE_FREE:-$((FAKE_RAM*3/4))} VULKAN=${FAKE_VULKAN:-1} DISK=${FAKE_DISK:-50000} POWER=${FAKE_POWER:-mains}
  while IFS=: read -r n m u; do [ -n "$n" ] && gpu "$n" "$m" "${u:-$m}"; done < <(printf '%s\n' "$FAKE_GPU" | tr ';' '\n')
  [ "$OS$ARCH" = macOSarm64 ] && { UNIFIED=1; GPUS+=("Apple graphics, shares the memory"); }; }

if [ -n "$FAKE_RAM" ]; then specs_fake; elif [ "$(uname -s)" = Darwin ]; then specs_mac; else specs_linux; fi
CORES=${FAKE_CORES:-$CORES} FREE=${FAKE_FREE:-$FREE}        # for the tests

# ---------- a folder for unpacked programs: writable, may run programs, enough room ----------
WORK=''
pick_work(){ local d t; for d in "$TMPDIR" /tmp /var/tmp "$HOME/.cache" "$HOME"; do [ -d "$d" ] && [ -w "$d" ] || continue
    t="$d/offline-library-ai-$(id -u)"; mkdir -p "$t" 2>/dev/null && chmod 700 "$t" 2>/dev/null && [ -O "$t" ] && [ ! -L "$t" ] || continue
    printf '#!/bin/sh\nexit 0\n' > "$t/x.$$" && chmod +x "$t/x.$$" && "$t/x.$$" 2>/dev/null || { rm -f "$t/x.$$"; continue; }; rm -f "$t/x.$$"
    DISK=$(( $(num "$(df -Pk "$d" 2>/dev/null | awk 'NR==2{print $4}')")/1024 )); WORK=$t; [ "$DISK" -ge 1000 ] && return 0; done; }
[ -z "$FAKE_RAM" ] && pick_work

# ---------- the AI program ----------
BIN='' BINWHY=''
find_bin(){ local pat f; case $OS-$ARCH in
    Linux-x64) pat='koboldcpp*linux*x64*';; Linux-arm64) pat='koboldcpp*linux*arm64*';; macOS-arm64) pat='koboldcpp*mac*arm64*';; Windows-*) pat='koboldcpp*.exe';; *) pat='';; esac
  if [ -n "$pat" ]; then for f in "$AI"/$pat "$HERE"/$pat "$HERE"/runtime/$pat; do case $f in *.txt|*.json) continue;; esac; [ -f "$f" ] && { BIN=$f; return 0; }; done; fi
  [ -z "$FAKE_RAM" ] && f=$(command -v koboldcpp) && { BIN=$f; return 0; }
  BINWHY="There is no AI program (KoboldCpp) here for $OS on $ARCH."; case $ARCH in x64) BINWHY="$BINWHY To add one, open a terminal in the library folder while there is internet, run: bash 5-software/builder/build.sh   and tick an AI.";; esac; return 1; }
find_bin

# ---------- models ----------
M_PATH=() M_NAME=() M_MB=() M_KIND=() M_Q=() M_LAY=() M_LMB=() M_FIX=() M_CTX=() M_DISK=() M_THINK=()
jget(){ local r="\"$2\": *\"?([^\",}]*)"; [[ $1 =~ $r ]] && printf '%s' "${BASH_REMATCH[1]}"; }
file_mb(){ local f t=0 s; case $1 in *-00001-of-*) for f in "${1%-00001-of-*}"-*-of-*.gguf; do s=$(num "$(wc -c < "$f" 2>/dev/null | tr -d ' ')"); t=$((t+s)); done;;
  *) t=$(num "$(wc -c < "$1" 2>/dev/null | tr -d ' ')");; esac; echo $((t/1048576)); }
is_gguf(){ [ "$(head -c 4 "$1" 2>/dev/null | tr -d '\0')" = GGUF ]; }
SEARCH=()
if [ -n "$LIBRARY_SEARCH" ]; then SEARCH=("$LIBRARY_SEARCH"); else
  SEARCH=("$AI/models" "$HERE/models" "$HERE")
  for d in SillyTavern/Models models Models AI ai llm koboldcpp KoboldCpp Downloads Documents Desktop .lmstudio/models .cache/lm-studio/models .cache/huggingface/hub; do SEARCH+=("$HOME/$d"); done
  for d in /run/media/*/* /media/*/* /media/* /mnt/* /Volumes/*; do SEARCH+=("$d"); done; fi
list_models(){ local d; for d in "${SEARCH[@]}"; do [ -d "$d" ] || continue; [ -n "$ROOT" ] && [ "$d" -ef "$ROOT" ] && continue
    find -L "$d" -maxdepth 4 \( -name '.?*' ! -name '.lmstudio' ! -name '.cache' -o -name node_modules -o -name proc \) -prune -o -type f -iname '*.gguf' -size +250000k -print 2>/dev/null; done; }
add_model(){ local f=$1 b l mb line pat q ref i; b=$(basename "$f"); l=$(lower "$b")
  case $l in *mmproj*|*embed*|*whisper*|*draft*|mtp-*|*-mtp-*|*vae*|*tts*|*rerank*|*bge-*|*clip*|*flux*|*diffusion*) return 1;; *-of-*.gguf) case $l in *-00001-of-*) ;; *) return 1;; esac;; esac
  is_gguf "$f" || return 1; mb=$(file_mb "$f"); [ "$mb" -gt 250 ] || return 1
  for i in "${!M_PATH[@]}"; do [ "$(basename "${M_PATH[$i]}")" = "$b" ] && [ "${M_MB[$i]}" = "$mb" ] && { ADDED=$i; return 0; }; done
  local name=${b%.*} kind=dense lay=0 lmb=0 fix=0 ctx=$((mb*3/4)) disk=0 think=low; [ $ctx -lt 1000 ] && ctx=1000
  q=$((20+mb*15/10240)); [ $q -gt 70 ] && q=70; q=$((q*10))
  if [ -n "$TABLE" ]; then while IFS= read -r line; do pat=$(jget "$line" match); [ -n "$pat" ] || continue
      # shellcheck disable=SC2254
      case $l in $pat) ref=$(num "$(jget "$line" file_mb)" "$mb"); name=$(jget "$line" name); kind=$(jget "$line" kind); q=$(($(num "$(jget "$line" quality)")*10)); lay=$(num "$(jget "$line" layers)")
        lmb=$(( $(num "$(jget "$line" layer_mb)")*mb/ref )); fix=$(( $(num "$(jget "$line" fixed_mb)")*mb/ref )); disk=$(( $(num "$(jget "$line" disk_mb)")*mb/ref )); ctx=$(num "$(jget "$line" ctx_mb)" 1000); think=$(jget "$line" think); break;; esac
    done < "$TABLE"; fi
  case $l in *abliterat*|*heretic*|*uncensored*) q=$((q+5)); name="$name (no refusals)";; esac
  M_PATH+=("$f"); M_NAME+=("$name"); M_MB+=("$mb"); M_KIND+=("$kind"); M_Q+=("$q"); M_LAY+=("$lay"); M_LMB+=("$lmb"); M_FIX+=("$fix"); M_CTX+=("$ctx"); M_DISK+=("$disk"); M_THINK+=("$think"); ADDED=$((${#M_PATH[@]}-1)); }
ORDER=()
sort_models(){ local i; ORDER=(); while read -r _ _ i; do ORDER+=("$i"); done < <(for i in "${!M_PATH[@]}"; do echo "${M_Q[$i]} ${M_MB[$i]} $i"; done | LC_ALL=C sort -k1,1nr -k2,2nr -k3,3n); }

# ---------- what fits: P = "model|gpulayers|moecpu|context|ram|gpu|slow" ----------
limits(){ local m=$((RAM*6/100)); [ $m -lt 256 ] && m=256; [ $m -gt 2048 ] && m=2048; U=$((FREE-m)); [ $U -lt 0 ] && U=0
  G=0; [ $G_KIND = separate ] && [ $VULKAN = 1 ] && [ $AVX = 1 ] && { G=$((G_MB*92/100-250)); [ $G -gt $((G_FREE-300)) ] && G=$((G_FREE-300)); [ $G -lt 1500 ] && G=0; }
  GM=0; [ $G -gt 0 ] && { GM=$((G_MB-2048)); [ $GM -gt $((G_FREE-300)) ] && GM=$((G_FREE-300)); }
  THREADS=$CORES; [ $THREADS -gt 8 ] && THREADS=8; BTHREADS=$CORES; [ $BTHREADS -gt 16 ] && BTHREADS=16
  SPEED=800; [ $AVX2 = 0 ] && SPEED=400; SPEED=$((SPEED*CORES)); [ $UNIFIED = 1 ] && SPEED=$((SPEED*4)); }
slow(){ [ "$1" -gt $SPEED ] && echo 1 || echo 0; }
plan_gpu(){ local i=$1 c kv per n on m ram s=${M_MB[$1]} lay=${M_LAY[$1]}; P=''; [ $G -gt 0 ] || return 1
  if [ "${M_KIND[$i]}" = moe ]; then for c in 32768 16384; do kv=$((M_CTX[i]*c/32768)); on=$((GM-M_FIX[i]-kv)); [ $on -ge 0 ] || continue
      on=$((on/M_LMB[i])); [ $on -gt "$lay" ] && on=$lay; m=$((lay-on)); ram=$((m*M_LMB[i]+1300))
      [ $ram -le $U ] && { P="$i|999|$m|$c|$ram|1|$(slow $((m*M_LMB[i]/5)))"; return 0; }; done; return 1; fi
  for c in 32768 16384; do kv=$((M_CTX[i]*c/32768)); [ $((s+kv+500)) -le $G ] && [ $U -ge 900 ] && { P="$i|999|0|$c|900|1|0"; return 0; }; done
  for c in 16384 8192; do kv=$((M_CTX[i]*c/32768))
    if [ "$lay" -gt 0 ]; then per=$(((s+kv)/(lay+1))); n=$(((G-500)/per)); [ $n -ge $((lay/4)) ] && [ $n -gt 0 ] || continue; ram=$((s+kv-n*per+600)); on=$n
    else ram=$((s+kv+900-G)); on=-1; [ $ram -lt 900 ] && ram=900; fi
    [ $ram -le $U ] && { P="$i|$on|0|$c|$ram|1|$(slow $((ram-600)))"; return 0; }; done; return 1; }
plan_cpu(){ local i=$1 c kv ram gl=0 s=${M_MB[$1]}; P=''; [ $UNIFIED = 1 ] && gl=999
  for c in ${2:-16384 8192}; do kv=$((M_CTX[i]*c/32768))
    if [ "${M_KIND[$i]}" = moe ]; then ram=$((M_LAY[i]*M_LMB[i]+M_FIX[i]+kv+900)); [ $ram -le $U ] && { P="$i|$gl|0|$c|$ram|0|$(slow $((M_LAY[i]*M_LMB[i]/5+M_FIX[i])))"; return 0; }
    else ram=$((s+kv+450)); [ $ram -le $U ] && { P="$i|$gl|0|$c|$ram|0|$(slow "$s")"; return 0; }; fi; done; return 1; }
OPTS=() NOFIT=()
choose(){ local i p slowest=''; OPTS=() NOFIT=(); limits
  for i in "${ORDER[@]}"; do local got=0
    if plan_gpu "$i"; then got=1; OPTS+=("$P"); fi
    if plan_cpu "$i"; then [ $got = 0 ] || [ "${M_KIND[$i]}" = dense ] && OPTS+=("$P"); got=1; fi
    [ $got = 1 ] || NOFIT+=("${M_NAME[$i]}"); done
  BEST=-1; for i in "${!OPTS[@]}"; do [ "${OPTS[$i]##*|}" = 0 ] && { BEST=$i; break; }; slowest=$i; done
  [ $BEST = -1 ] && [ -n "$slowest" ] && BEST=$slowest; [ $BEST -ge 0 ]; }
extra=''
part(){ printf '%s' "$1" | cut -d'|' -f"$2"; }
describe(){ local i=$(part "$1" 1) gl=$(part "$1" 2) m=$(part "$1" 3) g=$(part "$1" 6) t
  if [ "$g" = 0 ]; then t='processor only'; [ $UNIFIED = 1 ] && t='Apple graphics'
  elif [ "$gl" = 999 ] && [ "$m" = 0 ]; then t='all on the graphics card'; else t='graphics card and memory together'; fi
  printf '%s, %s%s' "${M_NAME[$i]}" "$t" "$([ "$(part "$1" 7)" = 1 ] && echo ', SLOW')"; }
args_of(){ # fills ARGS from a plan; extra=safe adds old-processor settings
  local gl=$(part "$1" 2) m=$(part "$1" 3) c=$(part "$1" 4) g=$(part "$1" 6) b=512 i=$(part "$1" 1); [ "$g" = 0 ] && [ $U -lt 3000 ] && b=256; [ "$extra" = safe ] && b=128
  ARGS=(--contextsize "$c" --gpulayers "$gl" --threads "$THREADS" --blasthreads "$BTHREADS" --batchsize "$b")
  [ "$m" -gt 0 ] && ARGS+=(--moecpu "$m")
  if [ "$g" = 1 ]; then ARGS+=(--usevulkan); elif [ $UNIFIED = 0 ]; then ARGS+=(--usecpu); fi
  if [ $AVX2 = 0 ] || [ "$extra$ARCH" = safex64 ]; then ARGS+=(--noavx2); fi
  if [ $AVX = 0 ] || [ "$extra$ARCH" = safex64 ]; then ARGS+=(--failsafe); fi
  [ "${M_KIND[$i]}" = moe ] && ARGS+=(--quantkv q8_0)
  [ "${M_DISK[$i]}" -gt 0 ] && ARGS+=(--lazy-mode on --overridetensors per_layer_token_embd=CPU)
  ARGS+=(--usemmap --jinja --skiplauncher --quiet); }
# the chosen setup, then safer and safer ones
ladder(){ local p=$1 i gl m c r g j seen=0; LADDER=("$p"); i=$(part "$p" 1) gl=$(part "$p" 2) m=$(part "$p" 3) r=$(part "$p" 5) g=$(part "$p" 6)
  if [ "$g" = 1 ]; then
    if [ "${M_KIND[$i]}" = moe ]; then m=$((m+4)); [ $m -gt "${M_LAY[$i]}" ] && m=${M_LAY[$i]}; r=$((m*M_LMB[i]+1300)); [ $r -le $U ] && LADDER+=("$i|999|$m|16384|$r|1|0")
    elif [ "${M_LAY[$i]}" -gt 0 ]; then [ "$gl" = 999 ] && gl=${M_LAY[$i]}; LADDER+=("$i|$((gl/2))|0|8192|$r|1|0"); fi
    plan_cpu "$i" && [ "${P##*|}" = 0 ] && LADDER+=("$P"); fi
  for j in "${ORDER[@]}"; do [ "$j" = "$i" ] && { seen=1; continue; }; [ $seen = 1 ] && plan_cpu "$j" && [ "${P##*|}" = 0 ] && LADDER+=("$P"); done
  [ ${#ORDER[@]} -gt 0 ] && plan_cpu "${ORDER[${#ORDER[@]}-1]}" 4096 && LADDER+=("$P safe"); }

# ---------- web requests without curl ----------
raw_http(){ local h=${1%%:*} p=${1##*:} line; exec 3<>"/dev/tcp/$h/$p" || return 1
  printf '%s %s HTTP/1.0\r\nHost: %s\r\nContent-Type: application/json\r\nContent-Length: %d\r\nConnection: close\r\n\r\n%s' "$3" "$2" "$1" "${#4}" "$4" >&3; cat <&3; }
http(){ bounded "$1" raw_http "$2" "$3" "${4:-GET}" "$5" 2>/dev/null; }   # seconds host:port path method body
port_state(){ [ -n "$FAKE_RAM" ] && { case " $FAKE_KOBOLD " in *" $1 "*) echo kobold; return;; esac; case " $FAKE_BUSY " in *" $1 "*) echo busy;; *) echo free;; esac; return; }
  local r; r=$(http 4 "127.0.0.1:$1" /api/extra/version | tr -d '\0'); case $r in *KoboldCpp*'"llm": true'*|*KoboldCpp*'"llm":true'*) echo kobold; return;; ?*) echo busy; return;; esac
  if (bounded 2 bash -c "exec 3<>/dev/tcp/127.0.0.1/$1") 2>/dev/null; then echo busy; else echo free; fi; }
free_port(){ local p=$1 n=0; while [ $n -lt 30 ]; do [ "$(port_state "$p")" = free ] && { echo "$p"; return 0; }; p=$((p+1)); n=$((n+1)); done; return 1; }

# ---------- programs we start; only these are ever stopped ----------
PIDS=() KPID=''
start(){ local log=$1; shift; set -m; "$@" > "$log" 2>&1 < /dev/null & LASTPID=$!; set +m; PIDS+=("$LASTPID"); }
stop_pid(){ local n=0; kill -TERM -- "-$1" 2>/dev/null; while kill -0 -- "-$1" 2>/dev/null && [ $n -lt 20 ]; do sleep 0.5; n=$((n+1)); done; kill -KILL -- "-$1" 2>/dev/null; wait "$1" 2>/dev/null; }
finish(){ trap - EXIT; trap '' INT TERM HUP; [ ${#PIDS[@]} -gt 0 ] && { say 'Stopping what this program started...'; for p in "${PIDS[@]}"; do stop_pid "$p"; done; }; exit "${1:-0}"; }

PY=''
find_python(){ local p; for p in python3 python; do have $p || continue; [ "$OS" = macOS ] && [ "$(command -v $p)" = /usr/bin/python3 ] && ! xcode-select -p >/dev/null 2>&1 && continue
    bounded 30 $p -c 'import sys,sqlite3; sys.exit(sys.version_info < (3,9))' >/dev/null 2>&1 && { PY=$(command -v $p); return 0; }; done; return 1; }
setup_env(){ [ -n "$ROOT" ] && export LIBRARY_DIR="$ROOT"; export PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1
  [ -n "$ASK" ] && [ -d "$(dirname "$ASK")/vendor" ] && export PYTHONPATH="$(dirname "$ASK")/vendor${PYTHONPATH:+:$PYTHONPATH}"; }
start_kiwix(){ local t exe port zims=() z pat; [ -n "$ROOT" ] || return
  case $(http 4 "$KIWIX_SERVER" /catalog/v2/root.xml | tr -d '\0' | head -c 3000) in *'<feed'*) export KIWIX_URL="http://$KIWIX_SERVER"; say "Archives (Wikipedia and others): using the server $KIWIX_SERVER."; return;; esac
  case $OS-$ARCH in Linux-x64) pat=linux-x86_64;; Linux-arm64) pat=linux-aarch64;; macOS-arm64) pat=macos-arm64;; *) pat=none;; esac
  exe=$(first "$WORK"/kiwix-tools_"$pat"*/kiwix-serve)
  if [ -z "$exe" ] && t=$(first "$ROOT"/5-software/kiwix-readers/kiwix-tools_"$pat"*.tar.gz "$HERE"/runtime/kiwix-tools_"$pat"*.tar.gz); then tar -xzf "$t" -C "$WORK" 2>/dev/null; exe=$(first "$WORK"/kiwix-tools_"$pat"*/kiwix-serve); fi
  [ -z "$exe" ] && exe=$(command -v kiwix-serve)
  for z in "$ROOT"/3-knowledge/*/*.zim "$ROOT"/4-global/*/*.zim; do [ -f "$z" ] && zims+=("$z"); done
  [ -n "$exe" ] && [ ${#zims[@]} -gt 0 ] && port=$(free_port 8091) && KIWIX_PORT=$port || { say 'Archives (Wikipedia and others): not available here. The documents still work.'; return; }
  # The archive server refuses to search an archive with many languages, and every group with it. A list that names only the first language helps.
  local mg list="$WORK/archives.xml" at=() what=("${zims[@]}"); mg=$(dirname "$exe")/kiwix-manage; rm -f "$list" "$list.new"
  if [ -x "$mg" ]; then for z in "${zims[@]}"; do "$mg" "$list.new" add "$z" >/dev/null 2>&1; done      # one by one: a damaged file stops only itself
    sed 's/\(language="[a-z]*\),[a-z,]*"/\1"/' "$list.new" > "$list" 2>/dev/null && [ -s "$list" ] && what=(--library "$list"); fi
  [ "$ROLE" = website ] || at=(--address=127.0.0.1)       # without an address it answers the whole home network
  start "$WORK/kiwix.log" "$exe" "${at[@]}" --port="$port" --nodatealiases --blockexternal --skipInvalid --attachToProcess=$$ "${what[@]}"; local n=0
  say "Opening ${#zims[@]} archives..."; while [ $n -lt 180 ] && kill -0 "$LASTPID" 2>/dev/null; do case $(http 3 "127.0.0.1:$port" /catalog/v2/root.xml | tr -d '\0' | head -c 3000) in *'<feed'*) export KIWIX_URL="http://127.0.0.1:$port"; say "Archives (Wikipedia and others): started from this disk, ${#zims[@]} files."; return;; esac; sleep 1; n=$((n+1)); done
  say "Archives (Wikipedia and others): could not start, see $WORK/kiwix.log. The documents still work."; }

prepare_bin(){ local c; export TMPDIR="$WORK"; if [ -x "$BIN" ] && bounded 180 "$BIN" --version >/dev/null 2>&1; then return 0; fi
  c="$WORK/$(basename "$BIN")"; if [ "$(num "$( { wc -c < "$c"; } 2>/dev/null | tr -d ' ')")" != "$(num "$(wc -c < "$BIN" | tr -d ' ')")" ]; then say 'Copying the AI program to this computer...'; cp "$BIN" "$c" || { BINWHY='There is no room to unpack the AI program.'; return 1; }; fi
  chmod 700 "$c"; [ "$OS" = macOS ] && xattr -d com.apple.quarantine "$c" 2>/dev/null; bounded 180 "$c" --version >/dev/null 2>&1 || { BINWHY='The AI program does not run on this system.'; return 1; }; BIN=$c; }
json_str(){ printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g'; }
# seconds since the start, and on Linux how much was read from the disk
tick(){ local b=0 v f; for f in $(pgrep -g "$1" 2>/dev/null); do v=$(awk '/^read_bytes/{print $2}' "/proc/$f/io" 2>/dev/null); b=$((b+$(num "$v"))); done
  if [ $b -gt 1048576 ]; then printf '\r  %d s, %s read from disk   ' $((SECONDS-T0)) "$(gb $((b/1048576)))"; else printf '\r  %d s   ' $((SECONDS-T0)); fi; }
# the small extra model for the search by meaning, when it is in the library and there is memory left for it
meaning_model(){ local f r=$1; [ -f "$ROOT/.index/meaning.db" ] || return 1
  for f in "$AI"/models/[Bb][Gg][Ee]-small-en-v1.5*.gguf "$AI"/models/[Qq]wen3-[Ee]mbedding-0.6[Bb]*.gguf; do [ -f "$f" ] && [ $((U-r)) -gt $(( $(file_mb "$f")*13/10+250 )) ] && { printf '%s' "$f"; return 0; }; done; return 1; }
start_kobold(){ # plan : 0 when the AI really answers
  local p=$1 i n=0 r w mcp=() emb=() f; extra=''; case $p in *' safe') extra=safe; p=${p% safe};; esac; i=$(part "$p" 1); args_of "$p"
  PORT=$(free_port "$PORT0") || return 1
  if [ -n "$PY" ] && [ -f "$(dirname "$ASK")/mcp_server.py" ]; then printf '{"mcpServers": {"library": {"command": "%s", "args": ["%s"]}}}' "$(json_str "$PY")" "$(json_str "$(dirname "$ASK")/mcp_server.py")" > "$WORK/mcp.json"; mcp=(--mcpfile "$WORK/mcp.json"); fi
  say ''; say "Starting: $(describe "$p")$([ -n "$extra" ] && echo ', safest settings')"; say "Loading $(gb $((M_MB[i]-M_DISK[i]))) from disk. From a USB or slow disk this can take 10 minutes or more. Ctrl+C cancels."
  [ -z "$extra" ] && f=$(meaning_model "$(part "$p" 5)") && emb=(--embeddingsmodel "$f")
  start "$WORK/koboldcpp.log" "$BIN" --model "${M_PATH[$i]}" --host 127.0.0.1 --port "$PORT" "${ARGS[@]}" "${mcp[@]}" "${emb[@]}"; KPID=$LASTPID; T0=$SECONDS
  while kill -0 "$KPID" 2>/dev/null && [ $n -lt 900 ]; do sleep 2; n=$((n+1)); tick $KPID
    r=$(http 4 "127.0.0.1:$PORT" /api/extra/version | tr -d '\0'); case $r in *KoboldCpp*'"llm": true'*|*KoboldCpp*'"llm":true'*)
      # one tiny answer proves that the model and the graphics driver work
      http 2400 "127.0.0.1:$PORT" /api/v1/generate POST '{"prompt":"Water is","max_length":4,"max_context_length":512}' > "$WORK/first.json" & w=$!
      while kill -0 $w 2>/dev/null; do sleep 1; tick $KPID; done; r=$(tr -d '\0' < "$WORK/first.json"); case $r in *'"text"'*) say ' ready.'; return 0;; esac; break;; esac; done
  say ' failed.'; tail -n 4 "$WORK/koboldcpp.log" 2>/dev/null | cut -c1-200 | sed 's/^/   /'; stop_pid "$KPID"; KPID=''; return 1; }

open_url(){ if [ "$OS" = macOS ]; then open "$1"; elif have xdg-open; then (xdg-open "$1" >/dev/null 2>&1 &); else say "Open this address in a web browser: $1"; fi; }
pages(){ local f k n; [ -n "$ROOT" ] || { say 'The library folder was not found next to this program.'; return; }
  while :; do local L=(); n=0; say ''; say 'Emergency pages'; for f in "$ROOT"/1-emergency/*.md; do case $f in */INDEX.md) continue;; esac; n=$((n+1)); L+=("$f"); printf ' %2d) %s\n' $n "$(sed -n 's/^# //p' "$f" | head -1)"; done
    printf 'Number to read, Enter to go back: '; read -r k || return; k=$(num "$k"); [ "$k" -ge 1 ] && [ "$k" -le $n ] || return
    if have less; then less "${L[$k-1]}"; else more "${L[$k-1]}"; fi; done; }
WEBPORT=''
website(){ [ -n "$WEB" ] || { say 'The library website is not on this disk. Use the emergency pages, or open START-HERE.md.'; return; }; [ -n "$PY" ] || { say 'The library website needs Python 3, which this computer does not have.'; return; }
  if [ -n "$WEBPORT" ]; then open_url "http://127.0.0.1:$WEBPORT"; return; fi
  WEBPORT=$(free_port 8092) || return; local at=(); [ -n "$PORT" ] && [ "$PORT" != 5001 ] && at=(--ai-url "http://127.0.0.1:$PORT")
  [ "$ROLE" = website ] && { at+=(--share); [ -n "$KIWIX_PORT" ] && at+=(--kiwix-port "$KIWIX_PORT"); }; [ -z "$NOBROWSER" ] && at+=(--open)
  start "$WORK/website.log" "$PY" "$WEB" --library "$ROOT" --port "$WEBPORT" "${at[@]}"; local n=0
  while kill -0 "$LASTPID" 2>/dev/null && ! grep -q '^The library is at' "$WORK/website.log" 2>/dev/null && [ $n -lt 120 ]; do sleep 0.5; n=$((n+1)); done; sleep 0.5          # an old computer or a USB disk needs its time
  kill -0 "$LASTPID" 2>/dev/null && { say ''; sed -n '/^The library is at/,$p' "$WORK/website.log" | grep -v 'Ctrl+C'; } || { say "The website did not start, see $WORK/website.log"; WEBPORT=''; }; }
chat(){ if [ -z "$PY" ] || [ -z "$ASK" ]; then say 'The terminal chat needs Python 3 and ask.py. Opening the web page of the AI instead.'; say 'That page does not look things up in the library by itself: paste text into it.'; open_url "$KOBOLD_URL"; return; fi
  trap : INT; "$PY" "$ASK" --think "$THINK" --mode "$MODE"; trap 'finish 130' INT; }

# Python, the archives, and for start.sh the website: it opens first, because the AI can take minutes
READY=0
basics(){ [ $READY = 1 ] && return; READY=1; find_python; setup_env; [ "$ROLE" = lend ] || start_kiwix; }
no_ai(){ # reason
  say ''; say "No AI: $1"; [ "$ROLE" = lend ] && { say 'So this computer has no AI to lend.'; finish 1; }
  say 'The library works without it: the emergency pages, the books and their search are here.'
  [ "$ROLE" = website ] && say 'A stronger PC at home can lend its AI: on the website, open "Ask the AI".'
  [ $DRY = 1 ] && exit 0
  PORT=''; basics; [ -n "$ROLE" ] && [ -z "$WEBPORT" ] && website
  while :; do say ''; say '1) Emergency pages  2) Library website  3) Search the documents  4) Quit'; printf '> '; read -r k || finish 0
    case $k in 1|'') pages;; 2) website;; 3) if [ -n "$PY" ] && [ -n "$ASK" ]; then printf 'Search for: '; read -r q; [ -n "$q" ] && "$PY" "$ASK" --no-ai -- "$q"; else say 'Searching needs Python 3.'; fi;; 4|5|q) finish 0;; esac; done; }
# how ask.py should work with this setup
ask_style(){ local i=$(part "$1" 1) c=$(part "$1" 4) fast=0; THINK=${M_THINK[$i]} MODE=auto SRC=34000 NSRC=6
  { [ "$(part "$1" 6)" = 1 ] && [ "$(part "$1" 7)" = 0 ]; } || [ $UNIFIED = 1 ] && fast=1
  [ $fast = 0 ] && { THINK=off MODE=plain SRC=12000 NSRC=3; }   # plain: opens the best pages without asking the AI, minutes faster on a processor
  [ "$c" -lt 16384 ] && [ $SRC -gt 12000 ] && { SRC=12000 NSRC=3; [ "$THINK" = off ] || THINK=low; }; [ "$c" -lt 8192 ] && { SRC=5000 NSRC=1; }
  [ "${M_Q[$i]}" -lt 500 ] && MODE=plain; :; }

# ---------- main ----------
if [ ! -t 0 ] && [ $DRY = 0 ] && [ $YES = 0 ] && [ $NOAI = 0 ] && [ -z "$LIBRARY_NO_TERMINAL" ] && [ -n "$DISPLAY$WAYLAND_DISPLAY" ]; then   # double-clicked: open a window, when there is a screen
  for t in x-terminal-emulator konsole xfce4-terminal kitty alacritty xterm; do have $t && LIBRARY_NO_TERMINAL=1 exec $t -e bash "${BASH_SOURCE[0]}"; done; have gnome-terminal && LIBRARY_NO_TERMINAL=1 exec gnome-terminal -- bash "${BASH_SOURCE[0]}"; fi
trap 'finish 0' EXIT; trap 'finish 130' INT TERM HUP
[ -n "$ROLE" ] || { say 'OFFLINE SURVIVAL LIBRARY'; say ''; }; say 'This computer'
say "  System     $OS, $ARCH processor, $CORES cores$([ $ARCH = x64 ] && { [ $AVX2 = 1 ] && echo '' || echo ' (old: no AVX2)'; })"
say "  Memory     $(gb "$RAM"), $(gb "$FREE") free now"
if [ ${#GPUS[@]} = 0 ]; then say '  Graphics   no separate card found'; else for g in "${GPUS[@]}"; do say "  Graphics   $g"; done; fi
[ $G_KIND = separate ] && [ $VULKAN = 0 ] && say '             (its Vulkan driver is missing, so the AI cannot use it)'
[ $G_KIND = separate ] && [ $VULKAN = 1 ] && [ $((G_FREE-300)) -lt 1500 ] && say "             (only $(gb "$G_FREE") of it is free: another program is using it)"
say "  Temp disk  $(gb "$DISK") free"
[ $POWER = battery ] && say '  Power      on battery. The AI drains it fast; plug in if you can.'
[ $NOAI = 1 ] && no_ai 'you asked for that.'
if [ "$ROLE" = lend ] && [ $DRY = 0 ]; then basics; { [ -n "$PY" ] && [ -n "$LEND" ]; } || { say ''; say 'Lending the AI needs Python 3 and the folder 5-software/website.'; finish 1; }
  say ''; "$PY" "$LEND" connect || finish 1; fi

case $(port_state "$PORT0") in kobold) say ''; say "An AI is already running here on port $PORT0. Using it; this program will not stop it."; REUSE=1;; busy) say ''; say "Port $PORT0 is used by another program, so the AI will use the next free one."; REUSE=0;; *) REUSE=0;; esac
if [ $REUSE = 0 ] && [ $DRY = 0 ]; then PORT=$(free_port "$PORT0"); PORT0=${PORT:-$PORT0}; else PORT=$PORT0; fi
{ [ "$ROLE" = all ] || [ "$ROLE" = website ]; } && [ $DRY = 0 ] && { basics; website; }
if [ $REUSE = 1 ]; then PORT=$PORT0; THINK=low MODE=auto SRC=34000 NSRC=6; [ $DRY = 1 ] && exit 0; else
  [ -n "$BIN" ] || no_ai "$BINWHY"
  [ "$DISK" -lt 700 ] && no_ai "the temporary disk has only $(gb "$DISK") free and the AI program needs 0.7 GB to unpack."
  [ $DRY = 1 ] || say 'Looking for AI models...'
  LIST=$(bounded 25 list_models)
  while IFS= read -r f; do [ -n "$f" ] && add_model "$f"; done <<EOF
$LIST
EOF
  [ -n "$USERMODEL" ] && { [ -f "$USERMODEL" ] && add_model "$USERMODEL" && USERIDX=$ADDED || say "Not a usable model file: $USERMODEL"; }
  sort_models; choose
  while :; do say ''
    if [ $BEST -lt 0 ]; then if [ ${#M_PATH[@]} = 0 ]; then WHY='no AI model file (.gguf) was found. To add one, open a terminal in the library folder while there is internet, run: bash 5-software/builder/build.sh   and tick an AI.'; else WHY="$(gb "$FREE") of free memory is too little for the smallest model."; [ $((RAM/2)) -gt "$FREE" ] && WHY="$WHY Close other programs and start again."; fi
      { [ $DRY = 1 ] || [ $YES = 1 ]; } && no_ai "$WHY"; say "No AI: $WHY"; say 'p) type the path of a model   n) go on without AI'; printf '> '; read -r k || finish 0; [ "$k" = p ] || no_ai "$WHY"
    else
      [ -n "$USERIDX" ] && for i in "${!OPTS[@]}"; do [ "$(part "${OPTS[$i]}" 1)" = "$USERIDX" ] && { BEST=$i; break; }; done; USERIDX=''
      say 'What fits on this computer'; for i in "${!OPTS[@]}"; do say "  $((i+1))) $(describe "${OPTS[$i]}")$([ "$i" = $BEST ] && echo '   <- recommended')"; done
      for n in "${NOFIT[@]}"; do say "  -  $n needs more free memory"; done
      C=${OPTS[$BEST]}; ladder "$C"; args_of "$C"; ask_style "$C"; i=$(part "$C" 1)
      say ''; say "Choice: $(describe "$C")"
      if [ "$(part "$C" 7)" = 1 ]; then say 'Why: it is the smallest that fits, but answers will be slow on this computer.'; else say 'Why: it is the best model here that fits in memory and is quick enough.'; fi
      say "Needs about $(gb "$(part "$C" 5)") of memory$([ "$(part "$C" 6)" = 1 ] && echo " and the card $G_NAME"). Settings: ${ARGS[*]}"
      if [ $DRY = 1 ]; then say "File: ${M_PATH[$i]}"; say "Port: $(free_port "$PORT0")"; say "Questions: think $THINK, mode $MODE, $NSRC sources"; for p in "${LADDER[@]}"; do case $p in *' safe') p="${p% safe}"; say "If it fails: $(describe "$p"), context $(part "$p" 4), safest settings";; "$C") ;; *) say "If it fails: $(describe "$p"), context $(part "$p" 4)";; esac; done; exit 0; fi
      [ $YES = 1 ] && break
      say ''; say 'Enter = start now. Or type a number from the list, p = path of another model, n = no AI, q = quit.'; k=''; n=15
      while [ $n -gt 0 ]; do printf '\rStarting by itself in %2d seconds > ' $n; read -r -t 1 k && break; [ -n "$k" ] && { read -r r; k=$k$r; break; }; n=$((n-1)); [ -t 0 ] || break; done; say ''
      case $k in '') break;; q) finish 0;; n) no_ai 'you asked for that.';; p) ;; *) k=$(num "$k"); [ "$k" -ge 1 ] && [ "$k" -le ${#OPTS[@]} ] && { C=${OPTS[$k-1]}; ladder "$C"; ask_style "$C"; break; }; continue;; esac; fi
    printf 'Full path of the .gguf file: '; read -r f || finish 0; f=${f#[\"\']}; f=${f%[\"\']}
    if [ -f "$f" ] && add_model "$f"; then USERIDX=$ADDED; sort_models; choose; else say 'That is not a usable model file.'; fi; done
  prepare_bin || no_ai "$BINWHY"
fi
basics; export LIBRARY_DIR
if [ $REUSE = 0 ]; then ok=0; for p in "${LADDER[@]}"; do ask_style "${p% safe}"; if start_kobold "$p"; then ok=1; break; fi; [ "$p" = "${LADDER[${#LADDER[@]}-1]}" ] || say 'Trying a safer setup.'; done
  [ $ok = 1 ] || no_ai "no setup worked. Details: $WORK/koboldcpp.log"; fi
export KOBOLD_URL="http://127.0.0.1:$PORT" LIBRARY_SRC_CHARS=$SRC LIBRARY_MAX_SOURCES=$NSRC
if [ "$ROLE" = lend ]; then say ''; set -m; "$PY" "$LEND" serve --ai "$KOBOLD_URL" < /dev/null & w=$!; set +m; PIDS=("$w" "${PIDS[@]}"); wait "$w"; finish $?; fi
[ -n "$ROLE" ] && { say ''; say 'The AI is ready. On the website, open "Ask the AI".'; }
while :; do say ''; say 'MENU'; say '1) Ask the AI (answers with sources)'; say '2) Library website'; say '3) Both'; say "4) The AI's own web page ($KOBOLD_URL)"; say '5) Quit and stop what was started'; say '6) Emergency pages (no AI needed)'; printf '> '
  read -r k || finish 0; case $k in 1) chat;; 2) website;; 3) website; chat;; 4) open_url "$KOBOLD_URL";; 5|q) finish 0;; 6) pages;; esac; done
