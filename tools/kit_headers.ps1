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

# Stage immutable ground first, then its four-byte-aligned campaign atlas.
$ground=[IO.File]::ReadAllBytes('assets/groundglass-ground.bin')
$atlas=[IO.File]::ReadAllBytes('assets/route-atlas.bin')
$atlasOffset=($ground.Length+3) -band -4
$terrainBytes=$atlasOffset+$atlas.Length
if($ground.Length -le 0 -or $atlas.Length -lt (12+3*(36+512+1)) -or $terrainBytes -gt 0x3e000){
    throw 'Terrain and route atlas exceed their low-RAM reservation (or are incomplete)'
}
if($atlas.Length -ne 112716){ throw 'Unexpected route atlas size' }
if(($atlasOffset -band 3) -ne 0){ throw 'Unaligned route atlas placement' }
$offsets=@()
for($i=0;$i -lt 3;$i++){
    $p=4*$i
    $offset=[uint32](([uint32]$atlas[$p] -shl 24) -bor ([uint32]$atlas[$p+1] -shl 16) -bor ([uint32]$atlas[$p+2] -shl 8) -bor [uint32]$atlas[$p+3])
    if(($offset -band 3) -ne 0 -or $offset -lt 12 -or $offset -gt ($atlas.Length-(36+512+1)) -or ($i -eq 0 -and $offset -ne 12) -or ($i -gt 0 -and $offset -le $offsets[$i-1])){
        throw 'Invalid route atlas directory'
    }
    if($i -gt 0 -and $offset-$offsets[$i-1] -lt (36+512+1)){
        throw 'Overlapping route atlas records'
    }
    $offsets+= $offset
}
$staged=[byte[]]::new($terrainBytes)
[Array]::Copy($ground,0,$staged,0,$ground.Length)
[Array]::Copy($atlas,0,$staged,$atlasOffset,$atlas.Length)
[IO.File]::WriteAllBytes('build/disc/TERRAIN.BIN',$staged)
$header="#define TERRAIN_GROUND_BYTES {0}`n#define TERRAIN_ATLAS_OFFSET {1}`n#define TERRAIN_ATLAS_BYTES {2}`n#define TERRAIN_BYTES {3}`n" -f $ground.Length,$atlasOffset,$atlas.Length,$terrainBytes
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
