@echo off
rem Starts the offline library's AI on Windows 10 or 11. Just double-click it.
rem No installing, no administrator rights, no internet. Same decisions as start-ai.sh.
rem Options: --yes  --dry-run  --no-ai  --model "FILE.gguf"
title Offline library AI
setlocal DisableDelayedExpansion
set "LIBRARY_BAT=%~f0"
set LIBRARY_ARGS=%*
if not defined LIBRARY_PS set "LIBRARY_PS=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not exist "%LIBRARY_PS%" set "LIBRARY_PS=powershell.exe"
"%LIBRARY_PS%" -NoProfile -ExecutionPolicy Bypass -Command "$t=[IO.File]::ReadAllText($env:LIBRARY_BAT); iex $t.Substring($t.IndexOf('#POWER'+'SHELL'))"
if not errorlevel 1 exit /b 0
echo.
echo This program stopped with an error. The library works without it:
echo open the folder 1-emergency, or the file START-HERE.md.
pause
exit /b 1

#POWERSHELL  (everything below is run by Windows PowerShell 5.1, which every Windows 10/11 has)
$ErrorActionPreference = 'SilentlyContinue'; $ProgressPreference = 'SilentlyContinue'
$HERE = Split-Path -Parent $env:LIBRARY_BAT; $FAKE = [bool]$env:FAKE_RAM
$DRY = $false; $YES = $false; $NOAI = $false; $USERMODEL = ''
$a = @([regex]::Matches([string]$env:LIBRARY_ARGS, '"([^"]*)"|(\S+)') | ForEach-Object { if ($_.Groups[1].Success) { $_.Groups[1].Value } else { $_.Groups[2].Value } })
for ($i = 0; $i -lt $a.Count; $i++) { switch ($a[$i]) { '--dry-run' { $DRY = $true } '--yes' { $YES = $true } '--no-ai' { $NOAI = $true } '--model' { $i++; $USERMODEL = $a[$i] } } }

function Say($s = '') { [Console]::Out.WriteLine([string]$s) }
function Div($x, $y) { [long][math]::Floor([double]$x / [double]$y) }
function Gb($m) { $t = Div ($m * 10 + 512) 1024; '{0}.{1} GB' -f (Div $t 10), ($t % 10) }
function Num($s, $d = 0) { if ("$s" -match '^\s*(\d+)\s*$') { [long]$Matches[1] } else { $d } }
function First($list) { foreach ($f in $list) { if ($f -and (Test-Path -LiteralPath $f)) { return $f } } }
function P2 { $r = $args[0]; foreach ($x in $args[1..9]) { if ($x) { $r = [IO.Path]::Combine($r, $x) } }; $r }
function Q($s) { '"' + ($s -replace '(\\+)$', '$1$1') + '"' }

# ---------- where things are ----------
$ROOT = ''
foreach ($d in @($env:LIBRARY_DIR, $HERE, (P2 $HERE '..'), (P2 $HERE '..' '..'), (P2 $HERE '..' '..' '..'))) { if ($d -and (Test-Path -LiteralPath (P2 $d '1-emergency'))) { $ROOT = [IO.Path]::GetFullPath($d); break } }
$AI = if ($ROOT) { P2 $ROOT '5-software' 'ai' } else { P2 $HERE 'ai' }
$TABLE = First @((P2 $AI 'models.json'), (P2 $HERE 'models.json'), (P2 $HERE 'models' 'models.json'))
$ASK = First @((P2 $AI 'tools' 'ask.py'), (P2 $HERE 'tools' 'ask.py'))
$WEB = if ($ROOT) { First @((P2 $ROOT '5-software' 'website' 'server.py')) }
$PORT0 = Num $env:LIBRARY_AI_PORT 5001
$KIWIX_SERVER = if ($env:LIBRARY_KIWIX) { $env:LIBRARY_KIWIX } else { '127.0.0.1:8090' }

# ---------- look at this computer (every check may fail; then a careful guess is used) ----------
$OS = 'Windows'; $ARCH = 'x64'; $CORES = 2; $AVX = 1; $AVX2 = 1; $RAM = 4096; $FREE = 2048; $DISK = 0; $POWER = 'mains'; $VULKAN = 0
$script:G_NAME = ''; $script:G_MB = 0; $script:G_FREE = 0; $script:GPUS = @(); $UNIFIED = 0
function Gpu($n, $mb, $fr) { # remember every card, keep the biggest separate one
  $l = "$n".ToLower(); $kind = 'separate'; $mb = [long]$mb
  if ($l -like '*arc*a[3-7][0-9]0*' -or $l -like '*arc*b[5-7][0-9]0*' -or $l -like '*arc*pro*') { }
  elseif ($l -like '*intel*' -or $l -like '*radeon graphics*' -or $l -like '*radeon(tm) graphics*' -or $l -like '*vega* graphics*' -or $l -like '*radeon [678][0-9]0m*') { $kind = 'built-in' }
  elseif ($l -like '*basic*' -or $l -like '*virtual*' -or $l -like '*llvmpipe*') { return }
  if ($mb -lt 3000) { $kind = 'built-in' }
  if ($l -like '*gtx 970*' -and $mb -gt 3500) { $mb = 3500 }   # its last 0.5 GB is very slow
  $script:GPUS += "$n, " + $(if ($kind -eq 'separate') { Gb $mb } else { 'built in' })
  if ($kind -eq 'separate' -and $mb -gt $script:G_MB) { $script:G_NAME = $n; $script:G_MB = $mb; $script:G_FREE = [long]$fr } }
function Specs {
  $script:ARCH = switch -regex ("$env:PROCESSOR_ARCHITEW6432 $env:PROCESSOR_ARCHITECTURE") { 'ARM64' { 'arm64'; break } 'AMD64' { 'x64'; break } default { 'x86' } }
  $c = 0; Get-CimInstance Win32_Processor | ForEach-Object { $c += [int]$_.NumberOfCores; if ("$($_.Name)" -match 'ARM|Snapdragon') { $script:ARCH = 'arm64' } }
  $script:CORES = if ($c -gt 0) { $c } else { [math]::Max(1, (Div ([Environment]::ProcessorCount) 2)) }
  $o = Get-CimInstance Win32_OperatingSystem
  if ($o.TotalVisibleMemorySize) { $script:RAM = Div $o.TotalVisibleMemorySize 1024; $script:FREE = Div $o.FreePhysicalMemory 1024 }
  # Windows 10 before 2004 does not report AVX, so "no" is only believed on newer versions; KoboldCpp checks again itself
  try { $k = Add-Type -PassThru -Name Cpu -Namespace Lib -MemberDefinition '[DllImport("kernel32.dll")] public static extern bool IsProcessorFeaturePresent(uint f);'
    if ([Environment]::OSVersion.Version.Build -ge 19041) { if (-not $k::IsProcessorFeaturePresent(40)) { $script:AVX2 = 0 }; if (-not $k::IsProcessorFeaturePresent(39)) { $script:AVX = 0 } } } catch { }
  if ($script:ARCH -eq 'arm64') { $script:AVX2 = 0; $script:AVX = 0 }
  $b = Get-CimInstance Win32_Battery; if ($b -and @($b)[0].BatteryStatus -eq 1) { $script:POWER = 'battery' }
  # Win32_VideoController.AdapterRAM stops at 4 GB, so the real size comes from the registry
  $now = @(Get-CimInstance Win32_VideoController | ForEach-Object { $_.Name }); $seen = @()
  foreach ($r in Get-ChildItem 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}') { if ($r.PSChildName -notmatch '^\d{4}$') { continue }
    $v = Get-ItemProperty -LiteralPath $r.PSPath; $n = "$($v.DriverDesc)"; if (-not $n -or ($now.Count -and $now -notcontains $n)) { continue }
    $m = $v.'HardwareInformation.qwMemorySize'; if (-not $m) { $m = $v.'HardwareInformation.MemorySize' }
    if ($m -is [byte[]]) { $m = if ($m.Length -ge 8) { [BitConverter]::ToUInt64($m, 0) } elseif ($m.Length -ge 4) { [BitConverter]::ToUInt32($m, 0) } else { 0 } }
    $m = Div ([double]$m) 1048576; $seen += $n; Gpu $n $m $m }
  foreach ($n in $now) { if ($n -and $seen -notcontains $n) { Gpu $n 0 0 } }
  if (Test-Path "$env:SystemRoot\System32\vulkan-1.dll") { $script:VULKAN = 1 } }
function FakeSpecs { $e = { param($n, $d) $v = [Environment]::GetEnvironmentVariable($n); if ($v) { $v } else { $d } }
  $script:OS = & $e FAKE_OS Linux; $script:ARCH = & $e FAKE_ARCH x64; $script:CORES = [long](& $e FAKE_CORES 4); $script:AVX2 = [int](& $e FAKE_AVX2 1); $script:AVX = [int](& $e FAKE_AVX 1); $script:RAM = [long]$env:FAKE_RAM
  $script:FREE = [long](& $e FAKE_FREE (Div ($script:RAM * 3) 4)); $script:VULKAN = [int](& $e FAKE_VULKAN 1); $script:DISK = [long](& $e FAKE_DISK 50000); $script:POWER = & $e FAKE_POWER mains
  foreach ($g in "$env:FAKE_GPU".Split(';')) { if ($g) { $x = $g.Split(':'); Gpu $x[0] $x[1] $x[1] } }
  if ("$OS$ARCH" -eq 'macOSarm64') { $script:UNIFIED = 1; $script:GPUS += 'Apple graphics, shares the memory' } }
if ($FAKE) { FakeSpecs } else { Specs }

# ---------- a folder for unpacked programs ----------
$WORK = ''
if (-not $FAKE) { foreach ($d in @($env:TEMP, $env:LOCALAPPDATA, $env:USERPROFILE)) { if (-not $d) { continue }; $t = P2 $d 'offline-library-ai'
    try { [void][IO.Directory]::CreateDirectory($t); [IO.File]::WriteAllText((P2 $t 'x.tmp'), 'x'); [IO.File]::Delete((P2 $t 'x.tmp')) } catch { continue }
    $WORK = $t; try { $DISK = Div ((New-Object IO.DriveInfo ([IO.Path]::GetPathRoot($t))).AvailableFreeSpace) 1048576 } catch { $DISK = 1000 }; if ($DISK -ge 1000) { break } } }

# ---------- the AI program ----------
$BIN = ''; $script:BINWHY = "There is no AI program (KoboldCpp) here for $OS on $ARCH."; if ($ARCH -eq 'x64') { $script:BINWHY += ' To add one, open a terminal in the library folder while there is internet, run: bash 5-software/builder/build.sh   and tick an AI.' }
$pat = switch ("$OS-$ARCH") { 'Linux-x64' { 'koboldcpp*linux*x64*' } 'Linux-arm64' { 'koboldcpp*linux*arm64*' } 'macOS-arm64' { 'koboldcpp*mac*arm64*' } default { if ($OS -eq 'Windows' -and $ARCH -ne 'x86') { 'koboldcpp*.exe' } } }
if ($pat) { foreach ($d in @($AI, $HERE, (P2 $HERE 'runtime'))) { $f = Get-ChildItem -LiteralPath $d -Filter $pat -File | Where-Object { $_.Extension -notin '.txt', '.json' } | Select-Object -First 1; if ($f) { $BIN = $f.FullName; break } } }

# ---------- models ----------
$script:MODELS = @(); $ROWS = @(); if ($TABLE) { try { $ROWS = @([IO.File]::ReadAllText($TABLE) | ConvertFrom-Json | ForEach-Object { $_ }) } catch { } }
function FileMb($f) { $t = 0; if ($f -like '*-00001-of-*') { $b = $f.Substring(0, $f.IndexOf('-00001-of-')); Get-ChildItem -LiteralPath (Split-Path $f) -Filter '*.gguf' | Where-Object { $_.FullName -like ([WildcardPattern]::Escape($b) + '-*-of-*.gguf') } | ForEach-Object { $t += $_.Length } } else { $t = (Get-Item -LiteralPath $f).Length }; Div $t 1048576 }
function IsGguf($f) { try { $s = [IO.File]::Open($f, 'Open', 'Read', 'ReadWrite'); $b = New-Object byte[] 4; [void]$s.Read($b, 0, 4); $s.Close(); [Text.Encoding]::ASCII.GetString($b) -ceq 'GGUF' } catch { $false } }
function AddModel($f) {
  $b = Split-Path -Leaf $f; $l = $b.ToLower()
  foreach ($x in '*mmproj*', '*embed*', '*whisper*', '*draft*', 'mtp-*', '*-mtp-*', '*vae*', '*tts*', '*rerank*', '*bge-*', '*clip*', '*flux*', '*diffusion*') { if ($l -like $x) { return $false } }
  if ($l -like '*-of-*.gguf' -and $l -notlike '*-00001-of-*') { return $false }
  if (-not (IsGguf $f)) { return $false }; $mb = FileMb $f; if ($mb -le 250) { return $false }
  foreach ($m in $script:MODELS) { if ((Split-Path -Leaf $m.path) -eq $b -and $m.mb -eq $mb) { $script:ADDED = $m.id; return $true } }
  $script:ADDED = $script:MODELS.Count
  $o = [pscustomobject]@{ id = $script:MODELS.Count; path = $f; name = [IO.Path]::GetFileNameWithoutExtension($b); mb = $mb; kind = 'dense'; q = [math]::Min(70, 20 + (Div ($mb * 15) 10240)) * 10; layers = 0; lmb = 0; fix = 0; ctx = [math]::Max(1000, (Div ($mb * 3) 4)); disk = 0; think = 'low' }
  foreach ($r in $ROWS) { if ($r.match -and $l -like $r.match) { $ref = $r.file_mb; $o.name = $r.name; $o.kind = $r.kind; $o.q = $r.quality * 10; $o.layers = $r.layers; $o.lmb = Div ($r.layer_mb * $mb) $ref; $o.fix = Div ($r.fixed_mb * $mb) $ref; $o.disk = Div ($r.disk_mb * $mb) $ref; $o.ctx = $r.ctx_mb; $o.think = $r.think; break } }
  if ($l -like '*abliterat*' -or $l -like '*heretic*' -or $l -like '*uncensored*') { $o.q += 5; $o.name += ' (no refusals)' }
  $script:MODELS += $o; $true }
function FindModels { # folders level by level, at most 25 seconds
  $watch = [Diagnostics.Stopwatch]::StartNew(); $skip = '$Recycle.Bin', 'Windows', 'Program Files', 'Program Files (x86)', 'ProgramData', 'System Volume Information', 'node_modules', 'proc'
  if ($env:LIBRARY_SEARCH) { $start = @($env:LIBRARY_SEARCH) } else { $start = @((P2 $AI 'models'), (P2 $HERE 'models'), $HERE); $h = $env:USERPROFILE; if (-not $h) { $h = $env:HOME }
    foreach ($x in 'SillyTavern/Models', 'models', 'AI', 'llm', 'koboldcpp', 'Downloads', 'Documents', 'Desktop', '.lmstudio/models', '.cache/lm-studio/models', '.cache/huggingface/hub') { $start += (P2 $h $x) }
    if (-not $FAKE) { foreach ($d in [IO.DriveInfo]::GetDrives()) { if ($d.DriveType -in 'Fixed', 'Removable' -and $d.IsReady) { $start += $d.RootDirectory.FullName } } } }
  foreach ($s in $start) { if (-not (Test-Path -LiteralPath $s)) { continue }; $level = @($s)
    for ($n = 0; $n -lt 4 -and $level.Count; $n++) { $next = @()
      foreach ($d in $level) { if ($watch.Elapsed.TotalSeconds -gt 25) { return }
        try { foreach ($f in [IO.Directory]::GetFiles($d, '*.gguf')) { if ((New-Object IO.FileInfo $f).Length -gt 256000000) { $f } } } catch { }
        try { foreach ($x in [IO.Directory]::GetDirectories($d)) { $leaf = Split-Path -Leaf $x; if ($skip -notcontains $leaf -and ($leaf -notlike '.*' -or $leaf -in '.lmstudio', '.cache')) { $next += $x } } } catch { } }
      $level = $next } } }
function SortModels { $script:MODELS = @($script:MODELS | Sort-Object @{e = { $_.q }; Descending = $true }, @{e = { $_.mb }; Descending = $true }, id) }

# ---------- what fits ----------
function Limits { $m = [math]::Min(2048, [math]::Max(256, (Div ($RAM * 6) 100))); $script:U = [math]::Max(0, $FREE - $m); $script:G = 0; $script:GM = 0
  if ($G_MB -gt 0 -and $VULKAN -eq 1 -and $AVX -eq 1) { $script:G = [math]::Min((Div ($G_MB * 92) 100) - 250, $G_FREE - 300); if ($script:G -lt 1500) { $script:G = 0 } }
  if ($script:G -gt 0) { $script:GM = [math]::Min($G_MB - 2048, $G_FREE - 300) }
  $script:THREADS = [math]::Min(8, $CORES); $script:BTHREADS = [math]::Min(16, $CORES)
  $script:SPEED = $CORES * $(if ($AVX2) { 800 } else { 400 }) * $(if ($UNIFIED) { 4 } else { 1 }) }
function Plan($o, $gl, $moe, $c, $ram, $gpu, $cost) { [pscustomobject]@{ m = $o; gl = $gl; moe = $moe; c = $c; ram = $ram; gpu = $gpu; slow = [int]($cost -gt $SPEED); safe = $false } }
function PlanGpu($o) { if ($G -le 0) { return }
  if ($o.kind -eq 'moe') { foreach ($c in 32768, 16384) { $on = $GM - $o.fix - (Div ($o.ctx * $c) 32768); if ($on -lt 0) { continue }
      $on = [math]::Min($o.layers, (Div $on $o.lmb)); $m = $o.layers - $on; $r = $m * $o.lmb + 1300; if ($r -le $U) { return Plan $o 999 $m $c $r 1 (Div ($m * $o.lmb) 5) } }; return }
  foreach ($c in 32768, 16384) { $kv = Div ($o.ctx * $c) 32768; if ($o.mb + $kv + 500 -le $G -and $U -ge 900) { return Plan $o 999 0 $c 900 1 0 } }
  foreach ($c in 16384, 8192) { $kv = Div ($o.ctx * $c) 32768
    if ($o.layers -gt 0) { $per = Div ($o.mb + $kv) ($o.layers + 1); $n = Div ($G - 500) $per; if ($n -lt (Div $o.layers 4) -or $n -le 0) { continue }; $r = $o.mb + $kv - $n * $per + 600 }
    else { $r = [math]::Max(900, $o.mb + $kv + 900 - $G); $n = -1 }
    if ($r -le $U) { return Plan $o $n 0 $c $r 1 ($r - 600) } } }
function PlanCpu($o, $ctxs = @(16384, 8192)) { $gl = if ($UNIFIED) { 999 } else { 0 }
  foreach ($c in $ctxs) { $kv = Div ($o.ctx * $c) 32768
    if ($o.kind -eq 'moe') { $r = $o.layers * $o.lmb + $o.fix + $kv + 900; if ($r -le $U) { return Plan $o $gl 0 $c $r 0 ((Div ($o.layers * $o.lmb) 5) + $o.fix) } }
    else { $r = $o.mb + $kv + 450; if ($r -le $U) { return Plan $o $gl 0 $c $r 0 $o.mb } } } }
function Choose { $script:OPTS = @(); $script:NOFIT = @(); Limits
  foreach ($o in $MODELS) { $g1 = PlanGpu $o; $c1 = PlanCpu $o; if ($g1) { $script:OPTS += $g1 }; if ($c1 -and (-not $g1 -or $o.kind -eq 'dense')) { $script:OPTS += $c1 }; if (-not $g1 -and -not $c1) { $script:NOFIT += $o.name } }
  $script:BEST = $OPTS.Count - 1; for ($i = 0; $i -lt $OPTS.Count; $i++) { if (-not $OPTS[$i].slow) { $script:BEST = $i; break } } }
function Describe($p) { if (-not $p.gpu) { $t = if ($UNIFIED) { 'Apple graphics' } else { 'processor only' } } elseif ($p.gl -eq 999 -and $p.moe -eq 0) { $t = 'all on the graphics card' } else { $t = 'graphics card and memory together' }
  "$($p.m.name), $t" + $(if ($p.slow) { ', SLOW' }) }
function ArgsOf($p) { $b = 512; if (-not $p.gpu -and $U -lt 3000) { $b = 256 }; if ($p.safe) { $b = 128 }; $old = $p.safe -and $ARCH -eq 'x64'
  $r = @('--contextsize', $p.c, '--gpulayers', $p.gl, '--threads', $THREADS, '--blasthreads', $BTHREADS, '--batchsize', $b)
  if ($p.moe -gt 0) { $r += '--moecpu', $p.moe }; if ($p.gpu) { $r += '--usevulkan' } elseif (-not $UNIFIED) { $r += '--usecpu' }
  if (-not $AVX2 -or $old) { $r += '--noavx2' }; if (-not $AVX -or $old) { $r += '--failsafe' }
  if ($p.m.kind -eq 'moe') { $r += '--quantkv', 'q8_0' }; if ($p.m.disk -gt 0) { $r += '--lazy-mode', 'on', '--overridetensors', 'per_layer_token_embd=CPU' }
  $r + @('--usemmap', '--jinja', '--skiplauncher', '--quiet') }
function Ladder($p) { $o = $p.m; $p   # the chosen setup, then safer and safer ones
  if ($p.gpu) {
    if ($o.kind -eq 'moe') { $m = [math]::Min($o.layers, $p.moe + 4); $r = $m * $o.lmb + 1300; if ($r -le $U) { Plan $o 999 $m 16384 $r 1 0 } }
    elseif ($o.layers -gt 0) { $g = if ($p.gl -eq 999) { $o.layers } else { $p.gl }; Plan $o (Div $g 2) 0 8192 $p.ram 1 0 }
    $c = PlanCpu $o; if ($c -and -not $c.slow) { $c } }
  $seen = $false; foreach ($x in $MODELS) { if ($x.id -eq $o.id) { $seen = $true; continue }; if ($seen) { $c = PlanCpu $x; if ($c -and -not $c.slow) { $c } } }
  if ($MODELS.Count) { $c = PlanCpu $MODELS[-1] @(4096); if ($c) { $c.safe = $true; $c } } }

# ---------- web requests ----------
function Http($sec, $at, $path, $body) { try { $q = [Net.WebRequest]::Create("http://$at$path"); $q.Timeout = $sec * 1000; $q.ReadWriteTimeout = $sec * 1000; $q.Proxy = $null
    if ($body) { $q.Method = 'POST'; $q.ContentType = 'application/json'; $d = [Text.Encoding]::UTF8.GetBytes($body); $q.ContentLength = $d.Length; $s = $q.GetRequestStream(); $s.Write($d, 0, $d.Length); $s.Close() }
    $r = $q.GetResponse(); $t = (New-Object IO.StreamReader $r.GetResponseStream()).ReadToEnd(); $r.Close(); $t } catch { '' } }
function PortState($p) { if ($FAKE) { if (" $env:FAKE_KOBOLD " -like "* $p *") { return 'kobold' }; if (" $env:FAKE_BUSY " -like "* $p *") { return 'busy' }; return 'free' }
  $c = New-Object Net.Sockets.TcpClient; try { $w = $c.BeginConnect('127.0.0.1', $p, $null, $null); $up = $w.AsyncWaitHandle.WaitOne(1500) -and $c.Connected } catch { $up = $false } finally { $c.Close() }
  if ($up) { $r = Http 4 "127.0.0.1:$p" '/api/extra/version'; if ($r -match 'KoboldCpp' -and $r -match '"llm": ?true') { return 'kobold' }; return 'busy' }
  try { $l = New-Object Net.Sockets.TcpListener ([Net.IPAddress]::Loopback), $p; $l.Start(); $l.Stop(); 'free' } catch { 'busy' } }   # some ports are reserved by Windows
function FreePort($p) { for ($n = 0; $n -lt 30; $n++) { if ((PortState $p) -eq 'free') { return $p }; $p++ } }

# ---------- programs we start; only these are ever stopped ----------
$script:PROCS = @(); $script:JOB = $null
function MakeJob { # closing this window with the X also stops the AI
  try { Add-Type -TypeDefinition @'
using System; using System.Runtime.InteropServices;
public static class LibJob {
  [DllImport("kernel32.dll", CharSet=CharSet.Unicode)] static extern IntPtr CreateJobObject(IntPtr a, string n);
  [DllImport("kernel32.dll")] static extern bool SetInformationJobObject(IntPtr j, int c, IntPtr i, uint l);
  [DllImport("kernel32.dll")] static extern bool AssignProcessToJobObject(IntPtr j, IntPtr p);
  static IntPtr job;
  public static bool Add(IntPtr p) {
    if (job == IntPtr.Zero) { job = CreateJobObject(IntPtr.Zero, null); int n = IntPtr.Size == 8 ? 144 : 112; IntPtr b = Marshal.AllocHGlobal(n);
      for (int i = 0; i < n; i++) Marshal.WriteByte(b, i, 0); Marshal.WriteInt32(b, 16, 0x2000); SetInformationJobObject(job, 9, b, (uint)n); }
    return AssignProcessToJobObject(job, p); } }
'@; $script:JOB = $true } catch { } }
function StartOwn($log, $exe, $list) { if ($null -eq $script:JOB) { $script:JOB = $false; MakeJob }
  $line = (@($list) | ForEach-Object { $x = "$_"; if ($x -match '[\s&()^]' -or $x -eq '') { Q $x } else { $x } }) -join ' '
  try { $p = Start-Process -FilePath $exe -ArgumentList $line -PassThru -WindowStyle Hidden -RedirectStandardOutput $log -RedirectStandardError "$log.err" -ErrorAction Stop } catch { return $null }
  $null = $p.Handle; if ($script:JOB) { [void][LibJob]::Add($p.Handle) }; $script:PROCS += $p; $p }
function StopOwn($p) { if ($p -and -not $p.HasExited) { & "$env:SystemRoot\System32\taskkill.exe" /PID $p.Id /T /F 2>&1 | Out-Null; [void]$p.WaitForExit(5000) } }
function Finish($code = 0) { if ($script:PROCS.Count) { Say 'Stopping what this program started...'; foreach ($p in $script:PROCS) { StopOwn $p }; $script:PROCS = @() }; if ($env:LIBRARY_DEBUG) { $Error | ForEach-Object { Say "$_ $($_.InvocationInfo.PositionMessage)" } }; exit $code }

$script:PY = ''
function Unzip($zip, $name) { $to = P2 $WORK $name; if (Test-Path -LiteralPath (P2 $to 'done.txt')) { return $to }
  try { Add-Type -AssemblyName System.IO.Compression.FileSystem; if (Test-Path -LiteralPath $to) { Remove-Item -LiteralPath $to -Recurse -Force }; [IO.Compression.ZipFile]::ExtractToDirectory($zip, $to); [IO.File]::WriteAllText((P2 $to 'done.txt'), 'ok'); $to } catch { } }
function FindZip($filter, $dirs) { foreach ($d in $dirs) { $f = Get-ChildItem -LiteralPath $d -Filter $filter -File | Sort-Object Name -Descending | Select-Object -First 1; if ($f) { return $f.FullName } } }
function PyOk($p) { try { $r = & $p -c 'import sys,sqlite3; print(sys.version_info >= (3,9))' 2>$null; "$r" -match 'True' } catch { $false } }
function FindPython { $z = FindZip 'python-3*-embed-amd64.zip' @((P2 $AI 'runtime'), (P2 $HERE 'runtime'))
  if ($z) { $d = Unzip $z ([IO.Path]::GetFileNameWithoutExtension($z)); if ($d) { Get-ChildItem -LiteralPath $d -Filter 'python*._pth' | Remove-Item -Force; $p = P2 $d 'python.exe'; if (PyOk $p) { $script:PY = $p; return } } }   # without the ._pth file Python finds ask.py's helpers
  foreach ($n in 'py', 'python', 'python3') { $c = Get-Command $n -CommandType Application | Select-Object -First 1; if ($c -and (PyOk $c.Source)) { $script:PY = $c.Source; return } } }
function SetupEnv { if ($ROOT) { $env:LIBRARY_DIR = $ROOT }; $env:PYTHONUTF8 = '1'; $env:PYTHONDONTWRITEBYTECODE = '1'; if ($ASK) { $v = P2 (Split-Path $ASK) 'vendor'; if (Test-Path -LiteralPath $v) { $env:PYTHONPATH = $v } } }
function StartKiwix { if (-not $ROOT) { return }
  if ((Http 4 $KIWIX_SERVER '/catalog/v2/root.xml') -match '<feed') { $env:KIWIX_URL = "http://$KIWIX_SERVER"; Say "Archives (Wikipedia and others): using the server $KIWIX_SERVER."; return }
  $z = FindZip 'kiwix-tools_win*.zip' @((P2 $ROOT '5-software' 'kiwix-readers'), (P2 $HERE 'runtime')); $exe = $null
  if ($z) { $d = Unzip $z ([IO.Path]::GetFileNameWithoutExtension($z)); if ($d) { $exe = Get-ChildItem -LiteralPath $d -Recurse -Filter 'kiwix-serve.exe' | Select-Object -First 1 } }
  $zims = @(Get-ChildItem -LiteralPath (P2 $ROOT '3-knowledge'), (P2 $ROOT '4-global') -Directory | ForEach-Object { Get-ChildItem -LiteralPath $_.FullName -Filter '*.zim' -File } | ForEach-Object { $_.FullName }); $port = FreePort 8091
  if (-not $exe -or -not $zims.Count -or -not $port) { Say 'Archives (Wikipedia and others): not available here. The documents still work.'; return }
  $p = StartOwn (P2 $WORK 'kiwix.log') $exe.FullName (@('--address=127.0.0.1', "--port=$port", '--nodatealiases', '--blockexternal', '--skipInvalid', "--attachToProcess=$PID") + $zims)
  for ($n = 0; $n -lt 40 -and $p -and -not $p.HasExited; $n++) { if ((Http 3 "127.0.0.1:$port" '/catalog/v2/root.xml') -match '<feed') { $env:KIWIX_URL = "http://127.0.0.1:$port"; Say "Archives (Wikipedia and others): started from this disk, $($zims.Count) files."; return }; Start-Sleep 1 }
  Say "Archives (Wikipedia and others): could not start, see $(P2 $WORK 'kiwix.log'). The documents still work." }

function MeaningModel($ram) { # the small extra model for the search by meaning, when it is there and memory is left
  if (-not $ROOT -or -not (Test-Path -LiteralPath (P2 $ROOT '.index' 'meaning.db')) -or -not (Test-Path -LiteralPath (P2 $AI 'models'))) { return }
  foreach ($n in 'bge-small-en-v1.5*.gguf', 'Qwen3-Embedding-0.6B*.gguf') { $f = Get-ChildItem -LiteralPath (P2 $AI 'models') -Filter $n -File | Select-Object -First 1; if ($f -and ($script:U - $ram) -gt ((Div ($f.Length * 13) 10485760) + 250)) { return $f.FullName } } }

function StartKobold($p) { # true when the AI really answers
  $script:PORT = FreePort $PORT0; if (-not $script:PORT) { return $false }; $log = P2 $WORK 'koboldcpp.log'; $mcp = @(); $emb = @(); if (-not $p.safe) { $f = MeaningModel $p.ram; if ($f) { $emb = @('--embeddingsmodel', $f) } }
  if ($PY -and (Test-Path -LiteralPath (P2 (Split-Path $ASK) 'mcp_server.py'))) { $j = @{ mcpServers = @{ library = @{ command = $PY; args = @((P2 (Split-Path $ASK) 'mcp_server.py')) } } } | ConvertTo-Json -Depth 5; [IO.File]::WriteAllText((P2 $WORK 'mcp.json'), $j); $mcp = @('--mcpfile', (P2 $WORK 'mcp.json')) }
  Say; Say ("Starting: $(Describe $p)" + $(if ($p.safe) { ', safest settings' })); Say "Loading $(Gb ($p.m.mb - $p.m.disk)) from disk. This can take from half a minute to 15 minutes. Ctrl+C cancels."
  $k = StartOwn $log $BIN (@('--model', $p.m.path, '--host', '127.0.0.1', '--port', $PORT) + (ArgsOf $p) + $mcp + $emb)
  for ($n = 1; $n -le 900 -and $k -and -not $k.HasExited; $n++) { Start-Sleep 2; if ($n % 5 -eq 0) { [Console]::Out.Write('.') }
    $r = Http 4 "127.0.0.1:$PORT" '/api/extra/version'
    if ($r -match 'KoboldCpp' -and $r -match '"llm": ?true') { # one tiny answer proves that the model and the graphics driver work
      if ((Http 300 "127.0.0.1:$PORT" '/api/v1/generate' '{"prompt":"Water is","max_length":4,"max_context_length":512}') -match '"text"') { Say ' ready.'; return $true }; break } }
  Say ' failed.'; foreach ($f in $log, "$log.err") { Get-Content -LiteralPath $f -Tail 3 | ForEach-Object { Say ('   ' + $_.Substring(0, [math]::Min(200, $_.Length))) } }; StopOwn $k; $false }

$script:EMPTY = 0
function Ask($prompt) { [Console]::Out.Write($prompt); $k = [Console]::In.ReadLine(); if ($null -eq $k) { Finish 0 }; $k.Trim() }
function OpenIt($x) { try { Start-Process $x -ErrorAction Stop } catch { Say "Open this in a web browser: $x" } }
function Pages { if (-not $ROOT) { Say 'The library folder was not found next to this program.'; return }
  while ($true) { $L = @(Get-ChildItem -LiteralPath (P2 $ROOT '1-emergency') -Filter '*.md' | Where-Object { $_.Name -ne 'INDEX.md' } | Sort-Object Name); $n = 0; Say; Say 'Emergency pages'
    foreach ($f in $L) { $n++; Say (' {0,2}) {1}' -f $n, ((Get-Content -LiteralPath $f.FullName -Encoding UTF8 -TotalCount 5 | Where-Object { $_ -like '# *' } | Select-Object -First 1) -replace '^# ')) }
    $k = Num (Ask 'Number to read, Enter to go back: '); if ($k -lt 1 -or $k -gt $L.Count) { return }
    $n = 0; $h = 25; try { $h = [Console]::WindowHeight } catch { }; if ($h -lt 10) { $h = 25 }; $w = 80; try { $w = [math]::Max(40, [Console]::WindowWidth) } catch { }
    foreach ($x in [IO.File]::ReadAllLines($L[$k - 1].FullName)) { Say $x; $n += 1 + (Div $x.Length $w); if ($n -ge $h - 2) { if ((Ask '--- Enter for more, q to stop: ') -eq 'q') { break }; $n = 0 } }
    [void](Ask 'Enter to go back: ') } }
$script:WEBPORT = 0
function Website { if (-not $WEB) { Say 'The library website is not on this disk. Use the emergency pages, or open START-HERE.md.'; return }; if (-not $PY) { Say 'The library website needs Python 3, which this computer does not have.'; return }
  if ($script:WEBPORT) { OpenIt "http://127.0.0.1:$WEBPORT"; return }; $script:WEBPORT = FreePort 8092
  $p = StartOwn (P2 $WORK 'website.log') $PY (@($WEB, '--library', $ROOT, '--port', $WEBPORT, '--open') + $(if ($env:KOBOLD_URL -and $PORT -ne 5001) { '--ai-url', $env:KOBOLD_URL } else { @() })); Start-Sleep 2
  if ($p -and -not $p.HasExited) { Say "Library website: http://127.0.0.1:$WEBPORT" } else { Say "The website did not start, see $(P2 $WORK 'website.log.err')"; $script:WEBPORT = 0 } }
function Chat { if (-not $PY -or -not $ASK) { Say 'The terminal chat needs Python 3 and ask.py. Opening the web page of the AI instead.'; Say 'That page does not look things up in the library by itself: paste text into it.'; OpenIt $env:KOBOLD_URL; return }
  # its own window, so that Ctrl+C there stops an answer and not this program
  Say 'The chat opens in a new window. Close that window when you are done.'; try { Start-Process -FilePath $PY -ArgumentList "$(Q $ASK) --think $THINK --mode $MODE" -ErrorAction Stop } catch { & $PY $ASK --think $THINK --mode $MODE } }
function NoAi($why) { Say; Say "No AI: $why"; Say 'The library works without it: the emergency pages, the books and their search are here.'
  if ($DRY) { exit 0 }; if (-not $PY) { FindPython }; SetupEnv; StartKiwix
  while ($true) { Say; Say '1) Emergency pages  2) Library website  3) Search the documents  5) Quit'
    switch (Ask '> ') { { $_ -in '1', '' } { Pages } '2' { Website } '3' { if ($PY -and $ASK) { $s = (Ask 'Search for: ') -replace '"'; if ($s) { & $PY $ASK --no-ai -- $s | ForEach-Object { Say $_ } } } else { Say 'Searching needs Python 3.' } } { $_ -in '5', 'q' } { Finish 0 } } } }
function AskStyle($p) { $script:THINK = $p.m.think; $script:MODE = 'auto'; $script:SRC = 34000; $script:NSRC = 6   # how ask.py should work with this setup
  if (-not (($p.gpu -and -not $p.slow) -or $UNIFIED)) { $script:THINK = 'off'; $script:MODE = 'plain'; $script:SRC = 12000; $script:NSRC = 3 }
  if ($p.c -lt 16384 -and $script:SRC -gt 12000) { $script:SRC = 12000; $script:NSRC = 3; if ($script:THINK -ne 'off') { $script:THINK = 'low' } }; if ($p.c -lt 8192) { $script:SRC = 5000; $script:NSRC = 1 }
  if ($p.m.q -lt 500) { $script:MODE = 'plain' } }

# ---------- main ----------
Say 'OFFLINE LIBRARY AI'; Say; Say 'This computer'
Say ("  System     $OS, $ARCH processor, $CORES cores" + $(if ($ARCH -eq 'x64' -and -not $AVX2) { ' (old: no AVX2)' }))
Say "  Memory     $(Gb $RAM), $(Gb $FREE) free now"
if (-not $GPUS.Count) { Say '  Graphics   no separate card found' } else { foreach ($g in $GPUS) { Say "  Graphics   $g" } }
if ($G_MB -gt 0 -and -not $VULKAN) { Say '             (its Vulkan driver is missing, so the AI cannot use it)' }
Say "  Temp disk  $(Gb $DISK) free"
if ($POWER -eq 'battery') { Say '  Power      on battery. The AI drains it fast; plug in if you can.' }
if ($NOAI) { NoAi 'you asked for that.' }
$REUSE = $false
switch (PortState $PORT0) { 'kobold' { Say; Say "An AI is already running here on port $PORT0. Using it; this program will not stop it."; $REUSE = $true } 'busy' { Say; Say "Port $PORT0 is used by another program, so the AI will use the next free one." } }
if ($REUSE) { $PORT = $PORT0; $THINK = 'low'; $MODE = 'auto'; $SRC = 34000; $NSRC = 6; if ($DRY) { exit 0 } } else {
  if (-not $BIN) { NoAi $BINWHY }
  if ($DISK -lt 700) { NoAi "the temporary disk has only $(Gb $DISK) free and the AI program needs 0.7 GB to unpack." }
  if (-not $DRY) { Say 'Looking for AI models...' }
  foreach ($f in FindModels) { [void](AddModel $f) }; $USER1 = $null
  if ($USERMODEL) { if ((Test-Path -LiteralPath $USERMODEL) -and (AddModel $USERMODEL)) { $USER1 = $script:ADDED } else { Say "Not a usable model file: $USERMODEL" } }
  SortModels; Choose
  while ($true) { Say
    if ($BEST -lt 0) { if (-not $MODELS.Count) { $WHY = 'no AI model file (.gguf) was found. To add one, open a terminal in the library folder while there is internet, run: bash 5-software/builder/build.sh   and tick an AI.' } else { $WHY = "$(Gb $FREE) of free memory is too little for the smallest model."; if ((Div $RAM 2) -gt $FREE) { $WHY += ' Close other programs and start again.' } }
      if ($DRY -or $YES) { NoAi $WHY }; Say "No AI: $WHY"; Say 'p) type the path of a model   n) go on without AI'; if ((Ask '> ') -ne 'p') { NoAi $WHY } }
    else {
      if ($null -ne $USER1) { for ($i = 0; $i -lt $OPTS.Count; $i++) { if ($OPTS[$i].m.id -eq $USER1) { $BEST = $i; break } }; $USER1 = $null }
      Say 'What fits on this computer'; for ($i = 0; $i -lt $OPTS.Count; $i++) { Say ("  $($i + 1)) $(Describe $OPTS[$i])" + $(if ($i -eq $BEST) { '   <- recommended' })) }
      foreach ($n in $NOFIT) { Say "  -  $n needs more free memory" }
      $C = $OPTS[$BEST]; $LADDER = @(Ladder $C); AskStyle $C
      Say; Say "Choice: $(Describe $C)"
      if ($C.slow) { Say 'Why: it is the smallest that fits, but answers will be slow on this computer.' } else { Say 'Why: it is the best model here that fits in memory and is quick enough.' }
      Say ("Needs about $(Gb $C.ram) of memory" + $(if ($C.gpu) { " and the card $G_NAME" }) + ". Settings: $((ArgsOf $C) -join ' ')")
      if ($DRY) { Say "File: $($C.m.path)"; Say "Port: $(FreePort $PORT0)"; Say "Questions: think $THINK, mode $MODE, $NSRC sources"; foreach ($p in $LADDER | Select-Object -Skip 1) { Say ("If it fails: $(Describe $p), context $($p.c)" + $(if ($p.safe) { ', safest settings' })) }; exit 0 }
      if ($YES) { break }
      Say; Say 'Enter = start now. Or type a number from the list, p = path of another model, n = no AI, q = quit.'; $k = ''
      try { for ($n = 15; $n -gt 0; $n--) { [Console]::Out.Write(("`rStarting by itself in {0,2} seconds > " -f $n)); $w = [Diagnostics.Stopwatch]::StartNew(); while ($w.ElapsedMilliseconds -lt 1000 -and -not [Console]::KeyAvailable) { Start-Sleep -Milliseconds 50 }; if ([Console]::KeyAvailable) { $k = Ask ''; break } } } catch { $k = Ask '> ' }; Say
      if ($k -eq '') { break } elseif ($k -eq 'q') { Finish 0 } elseif ($k -eq 'n') { NoAi 'you asked for that.' } elseif ($k -ne 'p') { $k = Num $k; if ($k -ge 1 -and $k -le $OPTS.Count) { $C = $OPTS[$k - 1]; $LADDER = @(Ladder $C); AskStyle $C; break }; continue } }
    $f = (Ask 'Full path of the .gguf file: ').Trim('"', "'", ' ')
    if ($f -and (Test-Path -LiteralPath $f) -and (AddModel $f)) { $USER1 = $script:ADDED; SortModels; Choose } else { Say 'That is not a usable model file.' } } }
FindPython; SetupEnv; StartKiwix
if (-not $REUSE) { $ok = $false; for ($i = 0; $i -lt $LADDER.Count; $i++) { AskStyle $LADDER[$i]; if (StartKobold $LADDER[$i]) { $ok = $true; break }; if ($i -lt $LADDER.Count - 1) { Say 'Trying a safer setup.' } }
  if (-not $ok) { NoAi "no setup worked. Details: $(P2 $WORK 'koboldcpp.log')" } }
$env:KOBOLD_URL = "http://127.0.0.1:$PORT"; $env:LIBRARY_SRC_CHARS = "$SRC"; $env:LIBRARY_MAX_SOURCES = "$NSRC"
try { while ($true) { Say; Say 'MENU'; Say '1) Ask the AI (answers with sources)'; Say '2) Library website'; Say '3) Both'; Say "4) The AI's own web page ($env:KOBOLD_URL)"; Say '5) Quit and stop what was started'; Say '6) Emergency pages (no AI needed)'
    switch (Ask '> ') { '1' { Chat } '2' { Website } '3' { Website; Chat } '4' { OpenIt $env:KOBOLD_URL } { $_ -in '5', 'q' } { Finish 0 } '6' { Pages } } } } finally { Finish 0 }
