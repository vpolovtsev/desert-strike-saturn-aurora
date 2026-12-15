param(
    [string]$Project = (Split-Path $PSScriptRoot -Parent),
    [string]$Scenario = (Join-Path $PSScriptRoot 'scenarios\smoke.json'),
    [string]$Emulator = '',
    [string]$Cue = '',
    [string]$SeedSave = '',
    [switch]$NoAudioCapture,
    [switch]$VideoCapture
)
$ErrorActionPreference = 'Stop'
$Project = (Resolve-Path -LiteralPath $Project).Path
if (!$Emulator) { $Emulator = Join-Path $Project '..\..\Emulators\mednafen\mednafen.exe' }
if (!$Cue) { $Cue = Join-Path $Project 'build\game.cue' }
$Emulator = (Resolve-Path -LiteralPath $Emulator).Path
$Cue = (Resolve-Path -LiteralPath $Cue).Path
if ($SeedSave) {
    if (!(Test-Path -LiteralPath $SeedSave -PathType Container)) { throw "Seed save directory does not exist: $SeedSave" }
    $SeedSave = (Resolve-Path -LiteralPath $SeedSave).Path
    $seedFiles = @(Get-ChildItem -LiteralPath $SeedSave -File | Where-Object { $_.Extension -in @('.bkr', '.bcr', '.smpc') })
    if (!$seedFiles.Count) { throw "No .bkr, .bcr or .smpc files in seed directory: $SeedSave" }
}
$steps = Get-Content -LiteralPath $Scenario -Raw | ConvertFrom-Json
$run = Join-Path $Project ('build\qa\emulator\' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
New-Item -ItemType Directory -Path $run -Force | Out-Null
$snaps = Join-Path $run 'snaps'
New-Item -ItemType Directory -Path $snaps -Force | Out-Null
if ($SeedSave) {
    $saveDirectory = Join-Path $run 'sav'
    New-Item -ItemType Directory -Path $saveDirectory -Force | Out-Null
    # Every pressing changes the MD5 in Mednafen's default filename. A
    # single explicit seed belongs to this isolated run even across builds.
    if ($env:SATURN_ISOLATED_QA -and @($seedFiles | Group-Object Extension | Where-Object Count -gt 1).Count) {
        throw 'Supply just one set of backup files for the isolated seed.'
    }
    foreach ($file in $seedFiles) {
        $target = if ($env:SATURN_ISOLATED_QA) { 'test' + $file.Extension } else { $file.Name }
        Copy-Item -LiteralPath $file.FullName -Destination (Join-Path $saveDirectory $target)
    }
}
$firmware = Join-Path (Split-Path $Emulator -Parent) 'firmware'
$bios = Join-Path $firmware 'mpr-17933.bin'
if (!(Test-Path -LiteralPath $bios)) { throw "Missing Saturn BIOS: $bios" }
# Isolate configuration, backup RAM, states, captures and logs from the player's emulator.
$oldHome = $env:MEDNAFEN_HOME
if (-not ('SaturnInput' -as [type])) {
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class SaturnInput {
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr w, out uint pid);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern IntPtr FindWindowEx(IntPtr parent,IntPtr after,string cls,string title);
    public static IntPtr GameWindow(uint pid) {
        IntPtr w=IntPtr.Zero;
        while ((w=FindWindowEx(IntPtr.Zero,w,"SDL_app",null))!=IntPtr.Zero) {
            uint owner;
            GetWindowThreadProcessId(w,out owner);
            if (owner==pid) return w;
        }
        return IntPtr.Zero;
    }
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr handle);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern uint MapVirtualKey(uint code, uint type);
    [DllImport("user32.dll", SetLastError=true)] public static extern bool PostMessage(IntPtr handle, uint message, IntPtr key, IntPtr data);
}
'@
}
$previousWindow = [SaturnInput]::GetForegroundWindow()
$keys = @{ START=0x0D; A=0x5A; B=0x58; C=0x43; X=0x56; Y=0x42; Z=0x4E;
    UP=0x26; DOWN=0x28; LEFT=0x25; RIGHT=0x27; L=0x41; R=0x53; FAST=0xC0; SNAP=0x78; STATE=0x74; EXIT=0x1B }
$process = $null
$report = [ordered]@{ status='failed'; run=$run; scenario=(Resolve-Path -LiteralPath $Scenario).Path;
    cue=$Cue; isolatedSaveData=$true; captures=@(); audioRecorded=(!$NoAudioCapture);
    seedSave=$SeedSave;
    visualAcceptance='pending inspection'; hardwareVerified=$false }
function Assert-Running {
    $process.Refresh()
    if ($process.HasExited) { throw "Mednafen exited unexpectedly ($($process.ExitCode)); inspect $run" }
}
function Wait-Emulation([int]$milliseconds) {
    $remaining = $milliseconds
    while ($remaining -gt 0) {
        Assert-Running
        $part = [Math]::Min(200, $remaining)
        Start-Sleep -Milliseconds $part
        $remaining -= $part
    }
}
function Press-Key([string]$name, [int]$duration = 150, [switch]$WithSnapshot) {
    Assert-Running
    if (!$keys.ContainsKey($name)) { throw "Unsupported scenario key: $name" }
    $process.Refresh()
    $gameWindow = [SaturnInput]::GameWindow($process.Id)
    if ($gameWindow -eq [IntPtr]::Zero) { throw 'Emulator window disappeared.' }
    # Target only this SDL window: never inject global OS keyboard state.
    [void][SaturnInput]::PostMessage($gameWindow, 0x6, [IntPtr]::new(1), [IntPtr]::Zero)
    [void][SaturnInput]::PostMessage($gameWindow, 0x7, [IntPtr]::Zero, [IntPtr]::Zero)
    $vk = [byte]$keys[$name]
    $scan = if ($name -eq 'FAST') { [byte]0x29 } else { [byte][SaturnInput]::MapVirtualKey($vk, 0) }
    $bits = [int64]1 -bor ([int64]$scan -shl 16)
    if ($name -in @('UP','DOWN','LEFT','RIGHT')) { $bits = $bits -bor (1 -shl 24) }
    if ($WithSnapshot) {
        # Queue F5 and F9 together, before the next display poll. A
        # separate press can miss a short lightning or animation phase.
        if ($name -ne 'STATE') { throw 'Only F5 can be paired with a snapshot.' }
        $snapKey = [int]$keys.SNAP
        $snapBits = [int64]1 -bor ([int64][SaturnInput]::MapVirtualKey($snapKey,0) -shl 16)
    }
    if (![SaturnInput]::PostMessage($gameWindow, 0x100, [IntPtr]::new([int]$vk), [IntPtr]::new($bits))) {
        throw "Could not post $name to emulator window."
    }
    try {
        if ($WithSnapshot -and ![SaturnInput]::PostMessage($gameWindow,0x100,
                [IntPtr]::new($snapKey),[IntPtr]::new($snapBits))) {
            throw 'Could not post paired snapshot.'
        }
        Wait-Emulation $duration
    } finally {
        if ($WithSnapshot) {
            [void][SaturnInput]::PostMessage($gameWindow,0x101,[IntPtr]::new($snapKey),
                [IntPtr]::new(($snapBits -bor [int64]0xC0000000L)))
        }
        [void][SaturnInput]::PostMessage($gameWindow, 0x101, [IntPtr]::new([int]$vk),
            [IntPtr]::new(($bits -bor [int64]0xC0000000L)))
    }
    if ($name -ne 'EXIT') { Wait-Emulation 150 }
}
# Files appear before their final compressed block. A video capture
# can make this window long enough to copy an empty PNG or partial gzip.
function Test-EmulatorWriteComplete([string]$path) {
    $reader = $null
    try {
        $reader = [IO.File]::Open($path, [IO.FileMode]::Open,
            [IO.FileAccess]::Read, [IO.FileShare]::None)
        return ($reader.Length -gt 0)
    } catch [IO.IOException] {
        return $false
    } finally {
        if ($reader) { $reader.Dispose() }
    }
}
function Save-State([string]$label, [switch]$WithSnapshot) {
    if ($label -notmatch '^[a-zA-Z0-9_-]+$') { throw "Invalid state label: $label" }
    $dir = Join-Path $run 'mcs'
    $previous = Get-ChildItem $dir -Filter '*.mc0' -ErrorAction SilentlyContinue | Select-Object -First 1
    Press-Key 'STATE' -WithSnapshot:$WithSnapshot
    $deadline = (Get-Date).AddSeconds(5)
    do {
        $state = Get-ChildItem $dir -Filter '*.mc0' -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($state -and (!$previous -or $state.LastWriteTimeUtc -gt $previous.LastWriteTimeUtc)) {
            if (Test-EmulatorWriteComplete $state.FullName) { break }
        }
        if ((Get-Date) -gt $deadline) { throw "No new emulator state for $label" }
        Wait-Emulation 100
    } while ($true)
    Copy-Item -LiteralPath $state.FullName -Destination (Join-Path $run ($label+'.mc0'))
}
function Save-Frame([string]$label, [int]$before = -1) {
    if ($label -notmatch '^[a-zA-Z0-9_-]+$') { throw "Invalid capture label: $label" }
    if ($before -lt 0) {
        $before = @(Get-ChildItem -LiteralPath $snaps -Filter '*.png').Count
        Press-Key 'SNAP'
    }
    $deadline = (Get-Date).AddSeconds(5)
    do {
        $images = @(Get-ChildItem -LiteralPath $snaps -Filter '*.png' | Sort-Object LastWriteTimeUtc)
        if ($images.Count -gt $before -and (Test-EmulatorWriteComplete $images[-1].FullName)) { break }
        if ((Get-Date) -gt $deadline) { throw "No emulator snapshot produced for $label" }
        Wait-Emulation 100
    } while ($true)
    $destination = Join-Path $run ($label+'.png')
    Copy-Item -LiteralPath $images[-1].FullName -Destination $destination
    $report.captures += $destination
}
try {
    $env:MEDNAFEN_HOME = $run
    $arguments = @('-filesys.path_firmware', $firmware, '-ss.bios_na_eu', $bios,
        '-ss.bios_sanity', '0', '-filesys.path_snap', $snaps, '-sound.rate', '44100',
        '-command.fast_forward', 'keyboard 0x0 53', '-fftoggle', '0', '-ffspeed', '4',
        '-ss.input.port1', 'gamepad', '-ss.input.port1.gamepad.start', 'keyboard 0x0 40',
        '-ss.input.port1.gamepad.a', 'keyboard 0x0 29', '-ss.input.port1.gamepad.b', 'keyboard 0x0 27',
        '-ss.input.port1.gamepad.c', 'keyboard 0x0 6', '-ss.input.port1.gamepad.x', 'keyboard 0x0 25',
        '-ss.input.port1.gamepad.y', 'keyboard 0x0 5', '-ss.input.port1.gamepad.z', 'keyboard 0x0 17',
        '-ss.input.port1.gamepad.up', 'keyboard 0x0 82', '-ss.input.port1.gamepad.down', 'keyboard 0x0 81',
        '-ss.input.port1.gamepad.left', 'keyboard 0x0 80', '-ss.input.port1.gamepad.right', 'keyboard 0x0 79',
        '-ss.input.port1.gamepad.ls', 'keyboard 0x0 4', '-ss.input.port1.gamepad.rs', 'keyboard 0x0 22')
    if (!$NoAudioCapture) { $arguments += @('-soundrecord', (Join-Path $run 'audio.wav')) }
    if ($env:SATURN_ISOLATED_QA) { $arguments += @('-sound', '0', '-video.driver', 'softfb') }
    if ($env:SATURN_ISOLATED_QA -and $SeedSave) { $arguments += @('-filesys.fname_sav', 'test.%x') }
    $arguments += $Cue
    if ($VideoCapture) {
        # Insert options before the final positional disc path.
        $arguments = @('-qtrecord', (Join-Path $run 'display.mov')) + $arguments
        $report['video'] = Join-Path $run 'display.mov'
    }
    $quoted = ($arguments | ForEach-Object { '"' + $_.Replace('"','\"') + '"' }) -join ' '
    if ($env:SATURN_ISOLATED_QA) {
        $launch = New-Object System.Diagnostics.ProcessStartInfo
        $launch.FileName = $Emulator
        $launch.Arguments = $quoted
        $launch.WorkingDirectory = $run
        $launch.UseShellExecute = $false
        $launch.CreateNoWindow = $true
        $process = [System.Diagnostics.Process]::Start($launch)
    } else {
        $process = Start-Process -FilePath $Emulator -ArgumentList $quoted -WorkingDirectory $run -PassThru
    }
    $deadline = (Get-Date).AddSeconds(20)
    do {
        Assert-Running
        $process.Refresh()
        $gameWindow = [SaturnInput]::GameWindow($process.Id)
        if ($gameWindow -ne [IntPtr]::Zero) { break }
        if ((Get-Date) -gt $deadline) { throw 'Mednafen did not create a window within 20 seconds.' }
        Start-Sleep -Milliseconds 200
    } while ($true)
    if (!$env:SATURN_ISOLATED_QA) { [void][SaturnInput]::SetForegroundWindow($gameWindow) }
    Start-Sleep -Milliseconds 300
    foreach ($step in $steps) {
        if ($step.wait_ms) { Wait-Emulation ([int]$step.wait_ms) }
        if ($step.key) {
            $hold = if ($step.hold_ms) { [int]$step.hold_ms } else { 150 }
            if ($step.key -eq 'FAST' -and (!$step.hold_ms -or [int]$step.hold_ms -lt 1 -or [int]$step.hold_ms -gt 60000)) {
                throw 'FAST requires hold_ms between 1 and 60000.'
            }
            Press-Key ([string]$step.key) $hold
        }
        if ($step.paired) {
            if (!$step.state -or !$step.capture) { throw 'paired requires state and capture labels' }
            $priorFrames = @(Get-ChildItem -LiteralPath $snaps -Filter '*.png').Count
            Save-State $step.state -WithSnapshot
            Save-Frame $step.capture $priorFrames
        } else {
            if ($step.state) { Save-State $step.state }
            if ($step.capture) { Save-Frame $step.capture }
        }
        if ($step.fly) {
            . (Join-Path $Project 'tools/flight_pilot.ps1')
            Invoke-Flight $step.fly
        }
    }
    Press-Key 'EXIT'
    if (!$process.WaitForExit(10000)) { throw 'Emulator did not exit cleanly.' }
    if ($process.ExitCode -ne 0) { throw "Emulator exit code $($process.ExitCode)" }
    if (!$NoAudioCapture -and !(Test-Path -LiteralPath (Join-Path $run 'audio.wav'))) {
        throw 'Requested audio recording was not created.'
    }
    $report.status = 'captured; inspect images/audio before acceptance'
} catch {
    $report.error = $_.Exception.Message
    throw
} finally {
    if ($process -and !$process.HasExited) {
        [void]$process.CloseMainWindow()
        if (!$process.WaitForExit(3000)) { $process.Kill(); $process.WaitForExit() }
    }
    $env:MEDNAFEN_HOME = $oldHome
    if (!$env:SATURN_ISOLATED_QA -and $previousWindow -ne [IntPtr]::Zero) { [void][SaturnInput]::SetForegroundWindow($previousWindow) }
    $report | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $run 'report.json') -Encoding UTF8
    $report | ConvertTo-Json -Depth 6
}
