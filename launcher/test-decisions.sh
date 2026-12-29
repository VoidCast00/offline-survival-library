#!/usr/bin/env bash
# Tests the decisions of start-ai.sh with pretend computers. Needs no AI, no GPU and no root.
# V=1 shows the output of failed tests, VV=1 of all. start-ai.bat is not tested here.
HERE=$(cd "$(dirname "$0")" && pwd -P); T=$(mktemp -d) || exit 1; trap 'chmod -R u+w "$T"; rm -rf "$T"' EXIT
LIB="$T/my library disk"; AI="$LIB/5-software/ai"; mkdir -p "$LIB/1-emergency" "$LIB/3-knowledge" "$AI/models" "$T/empty" "$T/none"; echo '# Burns' > "$LIB/1-emergency/burns.md"
cp "$HERE/start-ai.sh" "$LIB/"; cp "$HERE/../ai/models.json" "$AI/"
touch "$AI/koboldcpp-1.127.1-linux-x64-nocuda" "$AI/koboldcpp-1.127.1-windows-nocuda.exe" "$AI/koboldcpp-1.127.1-mac-arm64"
mk(){ mkdir -p "$(dirname "$1")"; printf GGUF > "$1"; truncate -s "$2" "$1"; }   # sparse: takes no space
S4=2707514688 S2=1270809024 S35=37449203072
SMALL="$T/small"; mk "$SMALL/Qwen3.5-4B-heretic-Q4_K_M.gguf" $S4; mk "$SMALL/Huihui-Qwen3.5-2B-abliterated.Q4_K_M.gguf" $S2
BIG="$T/big"; cp -R --sparse=always "$SMALL" "$BIG"; mk "$BIG/Qwen4-35B-A3B-Q4_K_M.gguf" $S35
TWO="$T/two"; cp -R --sparse=always "$SMALL" "$TWO"; mk "$TWO/Qwen3.5-4B-Q4_K_M.gguf" 2740937888
UNK="$T/unk"; mk "$UNK/Mistral-Nemo-12B.Q4_K_M.gguf" 7477206976; mk "$UNK/mmproj-x.gguf" 900000000; echo junk > "$UNK/broken.gguf"; truncate -s 900000000 "$UNK/broken.gguf"
ok=0 bad=0
t(){ # name | expected text (several with &&) | environment...
  local name=$1 want=$2 out w miss=''; shift 2; out=$(env "$@" bash "$LIB/start-ai.sh" --dry-run 2>&1)
  while [ -n "$want" ]; do w=${want%%&&*}; case $want in *'&&'*) want=${want#*&&};; *) want='';; esac; case $out in *"$w"*) ;; *) miss="$miss [$w]";; esac; done
  if [ -z "$miss" ]; then ok=$((ok+1)); echo "ok    $name :: $(echo "$out" | grep -E '^(Choice|No AI)' | head -1)"; else bad=$((bad+1)); echo "FAIL  $name :: missing$miss"; [ -n "$V" ] && echo "$out"; fi
  [ -n "$VV" ] && echo "$out"; :; }
t '4 GB, no GPU'                'Choice: Qwen3.5 2B&&processor only' FAKE_RAM=3900 FAKE_FREE=2500 FAKE_CORES=2 LIBRARY_SEARCH="$BIG"
t '4 GB, almost full'           'No AI: &&Close other programs' FAKE_RAM=3900 FAKE_FREE=1200 FAKE_CORES=2 LIBRARY_SEARCH="$BIG"
t '8 GB laptop, Intel graphics' 'Choice: Qwen3.5 4B&&processor only&&on battery' FAKE_RAM=7900 FAKE_FREE=5200 FAKE_CORES=4 FAKE_GPU='Intel UHD Graphics 620:128' FAKE_POWER=battery LIBRARY_SEARCH="$BIG"
t '16 GB + NVIDIA 6 GB'         'Choice: Qwen3.5 4B&&all on the graphics card&&--gpulayers 999&&--usevulkan' FAKE_RAM=16000 FAKE_FREE=11000 FAKE_CORES=6 FAKE_GPU='NVIDIA GeForce RTX 2060:6144' LIBRARY_SEARCH="$BIG"
t '16 GB + GTX 970 4 GB'        'Choice: Qwen3.5 4B&&graphics card and memory together' FAKE_RAM=16000 FAKE_FREE=11000 FAKE_CORES=4 FAKE_GPU='NVIDIA GeForce GTX 970:4096' LIBRARY_SEARCH="$BIG"
t '32 GB + AMD 8 GB'            'Choice: Qwen4 35B&&--contextsize 32768 --gpulayers 999 --threads 6&&--moecpu 34 --usevulkan&&--quantkv q8_0' FAKE_RAM=31881 FAKE_FREE=25000 FAKE_CORES=6 FAKE_GPU='AMD Radeon RX 6600:8176' LIBRARY_SEARCH="$BIG"
t '64 GB + 24 GB GPU'           'Choice: Qwen4 35B&&all on the graphics card' FAKE_RAM=64000 FAKE_FREE=55000 FAKE_CORES=12 FAKE_GPU='NVIDIA GeForce RTX 4090:24564' LIBRARY_SEARCH="$BIG"
t '64 GB, no GPU, 12 cores'     'Choice: Qwen4 35B&&processor only' FAKE_RAM=64000 FAKE_FREE=55000 FAKE_CORES=12 LIBRARY_SEARCH="$BIG"
t 'two GPUs, uses the big one'  'the card NVIDIA GeForce RTX 3060' FAKE_RAM=16000 FAKE_FREE=11000 FAKE_CORES=6 FAKE_GPU='Intel UHD Graphics 770:128;NVIDIA GeForce RTX 3060:12288' LIBRARY_SEARCH="$BIG"
t 'GPU without Vulkan'          'Vulkan driver is missing&&--usecpu' FAKE_RAM=16000 FAKE_FREE=11000 FAKE_CORES=6 FAKE_VULKAN=0 FAKE_GPU='NVIDIA GeForce RTX 3060:12288' LIBRARY_SEARCH="$BIG"
t 'GPU busy with a game' 'only 0.9 GB of it is free&&--usecpu' FAKE_RAM=31881 FAKE_FREE=25000 FAKE_CORES=6 FAKE_GPU='AMD Radeon RX 6600:8176:900' LIBRARY_SEARCH="$SMALL"
t 'ARM Linux'                   'No AI: There is no AI program' FAKE_RAM=8000 FAKE_ARCH=arm64 LIBRARY_SEARCH="$BIG"
t 'Mac M2 16 GB'                'Choice: Qwen3.5 4B&&Apple graphics' FAKE_OS=macOS FAKE_ARCH=arm64 FAKE_CORES=4 FAKE_RAM=16384 FAKE_FREE=9000 LIBRARY_SEARCH="$BIG"
t 'no AVX2'                     'Choice: Qwen3.5 2B&&--noavx2' FAKE_RAM=8000 FAKE_FREE=6000 FAKE_CORES=4 FAKE_AVX2=0 LIBRARY_SEARCH="$BIG"
t 'no AVX at all'               '--noavx2 --failsafe' FAKE_RAM=8000 FAKE_FREE=6000 FAKE_CORES=4 FAKE_AVX2=0 FAKE_AVX=0 LIBRARY_SEARCH="$BIG"
t 'big model absent'            'Choice: Qwen3.5 4B&&all on the graphics card' FAKE_RAM=31881 FAKE_FREE=25000 FAKE_CORES=6 FAKE_GPU='AMD Radeon RX 6600:8176' LIBRARY_SEARCH="$SMALL"
t 'no models at all'            'No AI: no AI model file' FAKE_RAM=16000 LIBRARY_SEARCH="$T/none"
t 'prefers the no-refusal copy' 'Qwen3.5-4B-heretic' FAKE_RAM=16000 FAKE_FREE=11000 FAKE_CORES=6 LIBRARY_SEARCH="$TWO"
t 'unknown model'               'Choice: Mistral-Nemo-12B.Q4_K_M' FAKE_RAM=32000 FAKE_FREE=25000 FAKE_CORES=8 FAKE_GPU='NVIDIA GeForce RTX 3060:12288' LIBRARY_SEARCH="$UNK"
t 'port taken'                  'Port 5001 is used by another program&&Port: 5003' FAKE_RAM=16000 FAKE_BUSY='5001 5002' LIBRARY_SEARCH="$SMALL"
t 'AI already running'          'An AI is already running here on port 5001' FAKE_RAM=16000 FAKE_KOBOLD=5001 LIBRARY_SEARCH="$SMALL"
t 'temp disk full'              'No AI: the temporary disk' FAKE_RAM=16000 FAKE_DISK=300 LIBRARY_SEARCH="$SMALL"
cp --sparse=always "$SMALL"/*.gguf "$AI/models/"; chmod -R a-w "$LIB"
t 'read-only, spaces in path'   "File: $AI/models/" FAKE_RAM=16000 FAKE_CORES=4 HOME="$T/empty"
echo "$ok passed, $bad failed"; [ $bad = 0 ]
