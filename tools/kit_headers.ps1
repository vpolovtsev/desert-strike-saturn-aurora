# The vintage SDK ships DOS text files. GCC rejects the trailing control-Z markers.
$ErrorActionPreference='Stop'
foreach($name in 'bup','cdc','gfs'){
    $bytes=[IO.File]::ReadAllBytes("../../Compiler/SGL_302j/INC/SEGA_$name.H")
    $length=$bytes.Length
    while($length -gt 0 -and $bytes[$length-1] -in 0,10,13,26){$length--}
    $source=[Text.Encoding]::GetEncoding(28591).GetString($bytes,0,$length)
    if($name -eq 'gfs'){$source=$source.Replace('"sega_cdc.h"','"cdc.h"')}
    [IO.File]::WriteAllText("build/$name.h",$source+[Environment]::NewLine,[Text.Encoding]::GetEncoding(28591))
}

# Menus remain resident. Each aligned field is fetched once at planetfall.
$atlas=[IO.File]::ReadAllBytes('assets/route-atlas.bin')
if($atlas.Length -lt (12+3*(36+512+1)) -or $atlas.Length -gt 0x3e000) {
    throw 'Campaign atlas outside the low-RAM reservation'
}
$orbit=[IO.File]::ReadAllBytes('assets/solstice-orbit.bin')
$worlds=[IO.File]::ReadAllBytes('assets/solstice-worlds.bin')
if($worlds.Length -ne 3*11040) { throw 'Missing deployment world texture' }
$resident=[byte[]]($atlas+$orbit+$worlds)
if(($atlas.Length -band 3) -ne 0 -or $resident.Length -gt 0x3e000) { throw 'Atlas, orbit and quick deployment bank placement' }
[IO.File]::WriteAllBytes('build/disc/TERRAIN.BIN',$resident)
$header="#define TERRAIN_ATLAS_OFFSET 0`n#define TERRAIN_ATLAS_BYTES $($atlas.Length)`n#define TERRAIN_BYTES $($resident.Length)`n"
$fields=Get-Item -LiteralPath 'assets/solstice-fields.bin'
if($fields.Length -ne 36*132*2048){ throw 'Incomplete surface bank' }
Copy-Item -LiteralPath $fields.FullName -Destination 'build/disc/FIELDS.BIN' -Force
$objects=Get-Item -LiteralPath 'assets/solstice-objects.bin'
if($objects.Length -ne 24*132*2048){ throw 'Incomplete destination bank' }
Copy-Item -LiteralPath $objects.FullName -Destination 'build/disc/OBJECTS.BIN' -Force
# Motion banks share the gap between the menu shutter and relief staging.
$fort = Get-Item -LiteralPath 'assets/fort-motion.bin'
if($fort.Length -lt 72 -or $fort.Length -gt 0x1a000) { throw 'Fort animation exceeds its low-RAM reservation' }
$neutral = Get-Item -LiteralPath 'assets/neutral-motion.bin'
if($neutral.Length -lt 48 -or $neutral.Length -gt 0x16000) { throw 'Neutral animation exceeds its low-RAM reservation' }
Copy-Item -LiteralPath $fort.FullName -Destination 'build/disc/FORTS.BIN' -Force
Copy-Item -LiteralPath $neutral.FullName -Destination 'build/disc/NEUTRAL.BIN' -Force
$header += "#define FORT_MOTION_BYTES $($fort.Length)`n#define NEUTRAL_MOTION_BYTES $($neutral.Length)`n"
$turns = Get-Item -LiteralPath 'assets/bearings.bin'
if($turns.Length -le 244 -or $turns.Length -gt 0x1e000) { throw 'Turn clips exceed low-RAM reservation' }
Copy-Item -LiteralPath $turns.FullName -Destination 'build/disc/TURNS.BIN' -Force
$header += "#define BEARING_BYTES $($turns.Length)`n"
[IO.File]::WriteAllText('build/terrain_size.h',$header,[Text.Encoding]::ASCII)
