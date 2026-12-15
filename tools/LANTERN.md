# Lantern art and verification

The checked-in banks build without Python imaging packages. The recipes and image checks use the project's Python environment with NumPy and Pillow. Install OpenCV for the movie checks. Use the local Windows toolchain described in [the main README](../README.md). Run commands from the project root.

## Rebuilding the art

The sources are original code and palettes in this project. No external mesh, image, generator service or additional media license is needed for the Lantern banks. The older carrier, cover, terrain, score and unit ground-contact stamps keep their existing provenance.

| Source | Product |
| --- | --- |
| `tools/lantern_models.py`, `tools/lantern_units.py` | 15 articulated meshes, 16 poses per camera and four larger studies per chassis. Triangle depth tests, a fixed camera scale across a gait, indexed materials and a native outline produce the final pixels. |
| `tools/lantern_layout.py` | Per-pair crops, relocation in the three available VDP1 spans, and the checksum and offsets of the alternate strips on CD. |
| `tools/lantern_forts.py` | Nine 56×48 defenses and their wrecks, animated patches and facing-specific masks. |
| `tools/lantern_neutral.py` | Three shoreline machines, three uplinks with three ownership palettes and the final combined foundation masks. |
| `tools/lantern_fx.py` | 43 projectile and impact cels, four conducting paths, three barrier rings, four sweeps and four trails. |
| `console.c`, `typography.c`, `tactical_map.inc` | Fleet seals, panel drawing, headings, control labels, map symbols and cursors. |

Run `python tools/lantern_units.py` without flags to generate a candidate in `build/qa/lantern/`. Inspect `models.png`, `units.png`, `armory.png` and `bearings.png`. To regenerate the **tracked** banks run the following in order. The fort recipe reads the previous neutral banks. The neutral recipe writes the combined masks last. The previous wing renderer contributes packing routines only. Its own outputs go under `build/candidates/legacy/`.

```powershell
python tools/lantern_units.py --apply
python tools/lantern_forts.py
python tools/lantern_neutral.py
python tools/lantern_fx.py
git diff --stat -- assets foundation_shadows.inc
```

Inspect `forts-native.png`, `neutral-native.png`, `forts.webp`, `neutral.webp`, `ordnance.png`, `charge.png` and `streaks.png` in the same QA directory. A clean reproduction leaves the tracked banks identical.

## Tests and release disc

Use a fresh output directory for each independent release. The snippets below name the current release folder. Preserve previous evidence before rebuilding there. Disc stamps, COFF addresses, movies and backup filenames belong to a specific build.

```powershell
.\dev.cmd test
python -m unittest discover -s tests -p "test_*.py"
python tools/qa_radar.py
.\dev.cmd build
python tools/lantern_balance.py --aurora
python tools/package_disc.py build/game.cue build/Desert-Strike-Lantern.zip
$qa = "build/qa/lantern"
Expand-Archive -LiteralPath build/Desert-Strike-Lantern.zip -DestinationPath "$qa/disc"
Copy-Item -LiteralPath build/game.map,build/game.coff -Destination "$qa/disc"
```

The map and COFF are local analysis inputs. Only the CUE, ISO and seven WAVs belong in the archive. `dev.cmd check` checks existing artifacts. The balance harness compiles the current simulation and optionally the local fork point `9488f67` using the same placement scripts. It rejects duplicate games, incomplete waves and unresolved matches. For each version the equal-budget Free and Stormfront sets include 4,050 matches each. The adaptive CPU sets include 450 Free and 2,025 Stormfront matches. No manual orders are issued. The contact measure samples once per 32 simulation ticks and excludes sprite masks, elevation and draw order.

## Silent, isolated Mednafen checks

`tools/isolated_qa.py` runs the normal emulator harness on a private Windows desktop without activating it. Run one scenario at a time. It makes a per-run copy of the seed data and writes under `build/qa/emulator/`. A run summary locates the evidence. Check the images and run the relevant proof before accepting the result.

```powershell
function Invoke-LanternScene([string]$Name, [string]$Scenario, [string]$Seed, [switch]$Video) {
    $arguments = @("-Cue", "$qa/disc/game.cue", "-Scenario", $Scenario)
    if ($Seed) { $arguments += @("-SeedSave", $Seed) }
    if ($Video) { $arguments += "-VideoCapture" }
    python tools/isolated_qa.py @arguments | Set-Content -Encoding UTF8 "$qa/$Name.json"
    if ($LASTEXITCODE) { throw "Capture failed for $Name" }
}
function Get-LanternRun([string]$Name) {
    (Get-Content -Raw "$qa/$Name.json" | ConvertFrom-Json).run
}

Invoke-LanternScene release-save tools/scenarios/storm-save.json
$sav = "$(Get-LanternRun release-save)/sav"
python tools/qa_backup.py check $sav --journal match
python tools/qa_backup.py prepare $sav "$qa/release-bad" --journal match
Invoke-LanternScene release-mid tools/scenarios/aurora-restore.json $sav
Invoke-LanternScene release-corrupt tools/scenarios/aurora-restore.json "$qa/release-bad"
```

The clean restore resumes a wave. The bad-checksum copy must recover the previous deployment. Use the stopped test run's `sav` folder for the render fixtures below. The fixture generators create new directories and do not modify the source.

```powershell
python tools/qa_crowd.py $sav "$qa/center" --storm
python tools/qa_acting.py $sav "$qa/live" --target-sav $sav
python tools/qa_acting.py $sav "$qa/fire-disc" --target-sav $sav --effects
python tools/qa_acting.py $sav "$qa/ruins" --target-sav $sav --ruins
python tools/qa_acting.py $sav "$qa/patrols" --target-sav $sav --mirror
Invoke-LanternScene release-tour tools/scenarios/storm-tour.json
Invoke-LanternScene release-win tools/scenarios/storm-win.json
Invoke-LanternScene release-story tools/scenarios/aurora-story.json
Invoke-LanternScene release-menu tools/scenarios/menu-glass.json -Video
Invoke-LanternScene release-roster tools/scenarios/lantern-roster.json
Invoke-LanternScene release-turn tools/scenarios/lantern-turntable.json -Video
Invoke-LanternScene release-foundation tools/scenarios/foundation-shadows.json -Video
Invoke-LanternScene release-crowd tools/scenarios/crowd.json "$qa/center" -Video
Invoke-LanternScene release-map tools/scenarios/lantern-map.json "$qa/center"
Invoke-LanternScene release-salvo tools/scenarios/menu-salvo.json "$qa/live/court"
Invoke-LanternScene release-arc tools/scenarios/lantern-crossfire.json "$qa/fire-disc/court"
foreach ($fleet in @("meridian", "court", "choir")) {
    Invoke-LanternScene "played-$fleet" tools/scenarios/lantern-effects.json "$qa/fire-disc/$fleet" -Video
    Invoke-LanternScene "ruins-$fleet" tools/scenarios/lantern-ruins.json "$qa/ruins/$fleet"
    Invoke-LanternScene "patrol-$fleet" tools/scenarios/prism-uniforms.json "$qa/patrols/$fleet" -Video
}
python tools/flight_tour.py all | Set-Content -Encoding UTF8 "$qa/fly.json"
Invoke-LanternScene release-flight "$qa/fly.json"
```

`lantern.json` is a shorter manual-inspection route through deployment, Armory, Works and the first lock. For a targeted check use just the corresponding setup and scenario above. The longer tour plays all nine expeditions by controller input, with read-only telemetry for navigation. It needs the matching COFF and map next to the CUE.

## Inspecting the evidence

```powershell
$world = Get-LanternRun release-foundation
$flight = Get-LanternRun release-flight
$crowd = Get-LanternRun release-crowd
python tools/menu_glass_proof.py (Get-LanternRun release-menu) --coff "$qa/disc/game.coff"
python tools/menu_hold_proof.py (Get-LanternRun release-salvo) "$qa/disc/game.coff"
python tools/sortie_proof.py (Get-LanternRun release-roster)
python tools/sortie_proof.py --turntable (Get-LanternRun release-turn)
python tools/formation_proof.py $crowd
python tools/watchfire_proof.py $world "$qa/structures" --field-only
python tools/neutral_proof.py $world "$qa/structures" "$world/display.mov"
foreach ($fleet in @("meridian", "court", "choir")) {
    python tools/foundation_proof.py $world --ruins (Get-LanternRun "ruins-$fleet") --output "$qa/ruins-check-$fleet.json"
}
python tools/flight_proof.py $flight --map "$qa/disc/game.map"
python tools/prism_proof.py $flight --dense $crowd --output "$qa/expeditions" --mirrors (Get-LanternRun patrol-meridian) (Get-LanternRun patrol-court) (Get-LanternRun patrol-choir)
python tools/lantern_proof.py
python tools/lantern_guide.py
```

The moving-structure proofs can share a native lossless copy of `display.mov` using `--native-movie PATH` on Watchfire and that same path as the final argument to the neutral check. Preserve all scanouts. The sampler is `planetfall_optics.film_frame`.

The `lantern_proof.py` checks compare the disc payload hashes, all three 800-pose installations and the actual submitted effects. A chain must touch three distinct ring centers through a shared middle target. A sweep is projected one pixel below its ring. Snapshots are timed independently of the video. If a snapshot misses a short effect or samples an idle split sprite, inspect the movie and retime that scenario. Keep the same alignment and palette requirements.

`lantern_guide.py` decodes the banks, joins the flight rewards, reads the two simulation reports, and embeds the stills and three 50-frame combat clips in `build/Lantern-Field-Guide.html`. Supply the nine older camera stops with `--before DIRECTORY` or place them in `build/qa/aurora/captures/tour-final/`. They are optional. The HTML opens offline.

Console timing, real controller response, CRT legibility, hardware CD audio and backup power-cycle behavior need separate hardware evidence. The silent run cannot establish listening approval.
