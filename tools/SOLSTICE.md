# Solstice on Saturn

Pick Campaign, choose a fleet and press **A** on an open chart marker. The camera tracks the selected miniature, then closes on a turning world, station or living structure. **B** returns to that marker during the approach. **Start** skips a shot. The bridge crew see the same destination before the descent. At the briefing, **C** opens the manual and **A** deploys.

## Where the picture comes from

| Scene | Runtime | Source |
| --- | --- | --- |
| Title, fleet and bridge | VDP2 plates behind the logo, carriers, crew, manual controls and moving sky traffic. The paintings use row compression or rANS with RGB555 palettes. | [Source sheets](../art/solstice/README.md), [matte packer](solstice_mattes.py), [wordmark](solstice_logo.py), [traffic](solstice_traffic.py) |
| Campaign | Nine chart coordinates per fleet include a home anchorage. A shared coordinate drives the cursor, navigation, course endpoints and the camera. VDP2 zooms the chart while a GFS read brings in the selected model's angles. VDP1 draws the sky and scales the object. | [Chart](solstice_atlas.py), [24 model recipes](solstice_objects.py), [streaming](../scene_stream.inc) |
| Local and Prism Front flights | A textured globe turns under Gouraud lighting. Each theater has its own surface, materials and sky. | [Worlds](solstice_worlds.py) |
| Launch, jump and descent | The carrier flies past the camera. The bridge leads into one of three 112-step tunnels. Landfall reveals the actual destination. | [Projection and color fields](../phase_field.c), [paint](solstice_phase.py), [geometry test](../tests/geometry.c) |
| Battle | NBG1 scrolls a 1024 × 256 indexed relief using a per-line offset. A height grid, channel mask, animated water and prop footings share its coordinates. Weather, contact shadows and the grid use separate mix weights. | [Terrain](solstice_terrain.py), [surface transform](../solstice_surface.inc), [props](solstice_ecology.py), [atmosphere](solstice_air.py) |
| Flight desk | A 288 × 64 survey strip samples each of the nine sortie fields. One shared 2 KiB dictionary holds the 4 × 4 relief blocks. The movement gates drive the red hatching and the tactical routes drive the arrows. | [Survey encoder](solstice_routes.py), [marching orders](../tactics.c) |

### Disc and memory

- `TERRAIN.BIN` holds all three charts, four space paintings and three textured globes. It stays resident so a cancelled approach can return to its chart.
- `FIELDS.BIN` has 36 records in order, comprising 24 campaign sites, nine sortie maps and three local fields. `OBJECTS.BIN` has 24 campaign records. Each contains 16 offline-rendered 128 × 128 views with one shared 256-entry palette. The camera and moving fittings are rendered from the models. The chart icon supplies the composition.
- Each record occupies 132 sectors, comprising an 8 KiB header and a 256 KiB image bank. The two kinds of record take turns in low work RAM at `[0x00280000, 0x002c2000)`. During the approach the angles can occupy the chassis area in VDP1 VRAM. The game restores the combat bank before fighting.
- [The layout checker](solstice_layout.py) reads the ISO directory, verifies both streamed banks against the source, checks palette and record boundaries, and checks the campaign chart geometry. [The hardware map](../saturn-dev.json) defines the VDP1 ranges. Save and simulation structures remain compatible with Lantern.

## Building a play copy

Use PowerShell from the project root with the [local tools](../README.md#build). For the packaging and analysis commands use Python 3.11 or newer. The visual checks use NumPy, Pillow, OpenCV and FFmpeg with H.264, FFV1 and WebP support. The game builds from the checked-in banks without those visual tools.

```powershell
.\dev.cmd test
.\dev.cmd build
python -m unittest discover -s tests -p "test_*.py"
$qa = "build/qa/solstice"
python tools/package_disc.py build/game.cue build/Desert-Strike-Solstice.zip --stage $qa
```

The player gets the CUE, ISO and seven WAVs in one ZIP. Extract all nine together and open `game.cue`. The staging step checks each extracted hash against the build, leaves a manifest in `$qa/release.json` and copies analysis symbols beside the QA disc only. Finish a capture series before rebuilding in place.

## Headless controller tours

[The isolated runner](isolated_qa.py) starts Mednafen silently on a private Windows desktop. Run one tour at a time. No controller input is sent to the normal desktop. Use the following helper in the same PowerShell session. The run summaries point to captures and disposable save copies inside `build/qa/emulator`.

```powershell
function Invoke-SolsticeScene([string]$Name, [string]$Scenario, [string]$Seed, [switch]$Video) {
    $options = @("-Cue", "$qa/disc/game.cue", "-Scenario", $Scenario)
    if ($Seed) { $options += @("-SeedSave", $Seed) }
    if ($Video) { $options += "-VideoCapture" }
    python tools/isolated_qa.py @options | Set-Content -Encoding UTF8 "$qa/disc-$Name.json"
    if ($LASTEXITCODE) { throw "Capture failed for $Name" }
}
function Get-SolsticeRun([string]$Name) {
    (Get-Content -Raw "$qa/disc-$Name.json" | ConvertFrom-Json).run
}

Invoke-SolsticeScene brief tools/scenarios/solstice-brief.json -Video
python tools/solstice_proof.py brief "$qa/disc-brief.json"
```

This first tour checks locked routes, early and late cancellation, arrival, the field manual, return to orbit and deployment. It writes a pilot preference. Make the navigation fixture from this stopped run. Both fixture tools require a new destination directory. Only the navigation, cinema and campaign sweeps need an unlocked chart. A fixture grants access for inspection and provides no evidence of a campaign win.

```powershell
$pilot = "$(Get-SolsticeRun brief)/sav"
$open = "$qa/sol-pilot"
python tools/groundglass_tour.py seed $pilot $pilot $open
Invoke-SolsticeScene film tools/scenarios/solstice-film.json $open -Video
Invoke-SolsticeScene orbits tools/scenarios/solstice-orbits.json $open -Video
Invoke-SolsticeScene worlds tools/scenarios/solstice-worlds.json -Video
python tools/groundglass_tour.py scenario | Set-Content -Encoding ASCII "$qa/fields-steps.json"
Invoke-SolsticeScene fields "$qa/fields-steps.json" $open
python tools/flight_tour.py all | Set-Content -Encoding ASCII "$qa/wing-all.json"
Invoke-SolsticeScene wings "$qa/wing-all.json"
Invoke-SolsticeScene menu tools/scenarios/solstice-menu.json
foreach ($mode in @("orbits", "worlds", "fields", "wings", "menu")) {
    python tools/solstice_proof.py $mode "$qa/disc-$mode.json"
    if ($LASTEXITCODE) { throw "Proof failed for $mode" }
}
python tools/flight_proof.py (Get-SolsticeRun wings) --map "$qa/disc/game.map" --output "$qa/flight-proof.json"

python tools/atlas_proof.py prepare
Invoke-SolsticeScene atlas-fresh build/qa/atlas/fresh.json
Invoke-SolsticeScene atlas-cleared build/qa/atlas/cleared.json $open
python tools/atlas_proof.py prove "$qa/disc-atlas-fresh.json" "$qa/disc-atlas-cleared.json" "$qa/disc/game.coff"
```

The sortie pilot starts fresh, issues controller commands and checks all nine extractions and the earned ace colors. The atlas checks locked and cleared navigation separately. Inspect the native contact sheets in `$qa`, including `orbits.png`, `briefings.png`, `fields.png`, `desks.png` and `wings.png`. For moving terrain and lightning the scenario can pair a state and a screenshot in one input poll. The proof reads both video memories and the running program before comparing the native 320 × 224 picture to the requested record.

```powershell
Invoke-SolsticeScene storm tools/scenarios/storm-tour.json -Video
Invoke-SolsticeScene win tools/scenarios/storm-win.json
Invoke-SolsticeScene save tools/scenarios/storm-save.json
$sav = "$(Get-SolsticeRun save)/sav"
python tools/qa_crowd.py $sav "$qa/center" --storm
Invoke-SolsticeScene dense tools/scenarios/crowd.json "$qa/center" -Video
python tools/formation_proof.py (Get-SolsticeRun dense)
python tools/solstice_proof.py win "$qa/disc-win.json"
python tools/qa_backup.py check $sav --journal match
python tools/qa_backup.py prepare $sav "$qa/sol-bad" --journal match
Invoke-SolsticeScene mid tools/scenarios/solstice-restore.json $sav
Invoke-SolsticeScene corrupt tools/scenarios/solstice-restore.json "$qa/sol-bad"
python tools/solstice_proof.py mid "$qa/disc-mid.json"
python tools/solstice_proof.py corrupt "$qa/disc-corrupt.json"
```

The crowded formation is a stress fixture with 40 units on each side. The Stormfront victory run uses normal purchases and play. The restore tours check the field after resuming in combat and after falling back to deployment. Only the test copy in `$qa/sol-bad` has a damaged checksum.

## Footage and flight guide

Use an MSVC Developer PowerShell for the native projection reference. These commands assume the reports above are in `build/qa/solstice`. The film proof matches PNGs to movie frames and compares each possible transit step to the C implementation. Clip times come from the recorded frames. The visuals and captions are from the running Saturn game.

```powershell
cl /nologo /LD /O2 /std:c11 phase_field.c /Fobuild\qa\solstice\phase_reference.obj /Fe:build\qa\solstice\phase_reference.dll /link /EXPORT:phaseMap /EXPORT:phaseColors
python tools/solstice_film.py "$qa/disc-film.json" --clips
foreach ($group in @("orbits", "worlds", "storm", "dense")) {
    python tools/solstice_clips.py $group "$qa/disc-$group.json"
    if ($LASTEXITCODE) { throw "Clip failed for $group" }
}
python tools/solstice_guide.py
```

- `build/Solstice-Approach.mp4` is a short silent reel of one flight per fleet.
- `build/Solstice-Flight-Guide.html` works offline. Choose a chart marker to play its approach or inspect the briefing and field. **Play all 24** visits the three fleets in order. The cinema page has chapters. The theater and sortie pages include actual flyovers and flight plans. The comparison page appears when the corresponding [Lantern captures](LANTERN.md) are available.
- `python tools/solstice_guide.py --screens art/solstice/screens` also refreshes the nine README stills and one animated WebP. The WebP samples every fourth frame of four courses. It retains the native pixels and interface.
- `build/qa/solstice/optics-aligned.json` checks the three local fields. The proof aligns the recorded movie with opaque sprite pixels, then checks bare ground and the blended grid, shadows and atmosphere separately. NBG1 color offset applies to exposed ground. Where VDP1 wins, its mix takes the underlying ground color before that offset.

The emulator checks these particular runs. Console timing, real CD seeking and looping, controller feel, CRT readability, backup power cycles, low-space handling and listening still need separate review.

## Rebuilding the art

Only run the relevant packers when editing the art. They write the checked-in banks or `phase_paint.inc`. Review the changes and rebuild the disc before recording again. The PNG source sheets have [crop and production notes](../art/solstice/README.md).

| Edit | Command from the repository root |
| --- | --- |
| Title lettering | `python tools/solstice_logo.py` |
| Title sky, berths, bridges, orbital skies and portraits | `python tools/solstice_mattes.py` |
| Background traffic | `python tools/solstice_traffic.py` |
| Chart positions, miniatures and approach frames | `python tools/solstice_atlas.py` then `python tools/solstice_objects.py` |
| Three textured globes and their skies | `python tools/solstice_worlds.py` |
| Transit walls and preview | `python tools/solstice_phase.py --proof` |
| Props and weather textures | `python tools/solstice_ecology.py` and `python tools/solstice_air.py` |
| Selected field previews with no change to the packed bank | `python tools/solstice_terrain.py 33 34 35` |
| All sites and the nine matching relief charts | `python tools/solstice_terrain.py` then `python tools/solstice_routes.py` |

For a model change, use the geometry test in the [build notes](../README.md#build) and watch a real launch. For a map change, check the field at both bases and at the relay, then run the dense fixture. Check the control and glyph proofs whenever a place name, dispatch or objective changes.
