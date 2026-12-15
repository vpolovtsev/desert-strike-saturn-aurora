# Desert Strike Saturn · Aurora

**The Signal Run: Black Iris** is an isometric auto-battler for Sega Saturn. Build a formation, win the relay and break through the rival fleet's defenses. Three campaigns visit 24 destinations. Nine shorter Prism Front missions put you at the helm.

| Title | Set course | Bridge |
| --- | --- | --- |
| ![The eclipse over Copper Mesa](art/solstice/screens/title.png) | ![Chart to planet and station close-ups](art/solstice/screens/approach.webp) | ![The Court prepares a jump](art/solstice/screens/bridge.png) |

**Solstice** is the current build of [Aurora](https://github.com/vpolovtsev/desert-strike-saturn-aurora), the development fork of [Desert Strike Saturn](https://github.com/vpolovtsev/desert-strike-saturn). These images come from Mednafen running the mixed-mode disc. The middle preview samples every fourth video frame.

## Play

Extract **`build/Desert-Strike-Solstice.zip`** and open **`game.cue`** in a Saturn emulator. Keep all nine files together. The ISO by itself omits the seven music tracks. From source, run `dev.cmd build` first. On Windows, `play.cmd` launches the local build.

Open `build/Solstice-Flight-Guide.html` offline to select a destination on a chart, watch a flight or inspect its briefing and terrain. Choose **Play all 24** to watch every approach in sequence. The guide also includes all nine sortie routes and a comparison page when the older Lantern captures are available. The guide, [approach reel](tools/SOLSTICE.md#footage-and-flight-guide) and disc archive are local build products. The repository carries the source, original art and packed assets.

Choose **Campaign**, **Skirmish**, **Stormfront** or **Prism Front** with the D-pad at the title. Press **Start** or **A** to enter the fleet registry, or **C** to restore a checkpoint. **Left/Right** selects the fleet. **Up/Down** switches between campaign and the two skirmish rulesets. In either skirmish mode, **L/R** selects the battlefield and every chassis and kit is available. **X** toggles faction guidance in Campaign and Free Skirmish.

For a first flight, select **Campaign**, choose the Meridian Union, press **Start** for the chart and **A** on **Last Light**. The camera closes on the ringed planet before the crew launches. Press **B** during the approach to return to that marker, or **Start** to skip a shot. At the briefing, **C** opens the field manual and **A** deploys.

### Stormfront

From the initial registry, press **Up** once. Choose the rival with **B**, the theater with **L/R**, and deploy with **Start**. The first fleet to secure three relays or destroy the opposing core wins. The amber radar ring marks the current objective. Look for the light column and expanding circle on the field.

**R** aims at the active relay and **A** posts your selected unit there. **L** opens a live map at quarter speed. **C** cycles units, **X** switches to whole-flight orders, **B** releases orders and **Z** tracks your selection. Keep some units free to fight. Each fleet automatically sends its nearest free unit toward an open relay.

Units sprint at scout pace until their first volley. The Fen shoals still slow heavier chassis. In both skirmish modes, pursuing units can step around a close teammate. A posted unit holds to its order. Harp arcs and Pod blasts can reach a second rank through the wider formation. In Free Skirmish, Harp jumps lose power, Prism Fangs start with four shield points and Bombards start with two.

Hold the site uncontested for a net 30 ticks to score a point and earn two requisition. The center bar counts down the 120-tick lock. If both fleets have survivors when the lock expires, the relay moves and the fight continues. Otherwise, regroup and spend your income before the next wave. The trailing side gets four extra requisition at muster. Scores carry across waves and checkpoints.

### Carrier and Prism Front

**Z** in the fleet registry replays the selected fleet's own carrier departure. A completed campaign adds the Black Iris escape. **Start** skips each sequence independently.

Enter **Prism Front** at the title, or press **Y** in the fleet registry or star chart. The flight desk draws relief from the actual battlefield. Red hatching marks blocked ground. Follow the moving arrows through the passes to sites **1** and **2**, then the green extraction marker. A plotted order navigates the pass automatically. Steering lets you choose a different branch.

| Fleet selection | Flight desk | Carrier departure |
| --- | --- | --- |
| ![Marrow Choir](art/solstice/screens/choir.png) | ![The westbound Quiet Bell route](art/solstice/screens/route.png) | ![Wayline Seven above the planet](art/solstice/screens/wayline.png) |

| Fleet | First mission | Second mission | Third mission |
| --- | --- | --- | --- |
| Meridian | **Blue Lantern:** bring the wing to each mast and trigger field repair. | **The Water Train:** guide the slow, amber-marked hauler through the aqueduct. It must reach both wells and extraction. | **Aurora Treaty:** flank the broken quarry and destroy the two marked toll guns in order. |
| Court | **Names in Glass:** keep two living allies on each nave seal together. One voice cannot carry the chorus. | **The Quiet Bell:** fly west from the far shore. Hold each altar in its light, or ward through darkness. | **No Crown:** clear each pair of wardens, then occupy their court. Killing them from afar is not victory. |
| Choir | **Small Voices:** collect the lost clutch, double back to the home nest, then extract. | **Pale Ferry:** choose channels around reed islands and hunt two moving packs. | **The Second Mouth:** get the lead close to each buried root and trigger rupture. Gunfire alone cannot open it. |

| Expedition control | Order |
| --- | --- |
| D-pad | Steer the selected unit along or across the corridor; wingmen maintain formation and fire in range. |
| B | Take the helm of the next living wingman. You can drive the hauler yourself. |
| A | Trigger the fleet's local ability: Meridian field repair, Court area shield, or Choir rupture. |
| C | Plot a course to the marked site. Manual steering overrides it. Each new objective needs a fresh order. |
| Start / Y | Suspend the sortie. Resume or abandon it without replacing your normal battle checkpoint. |

The first clear grants **+2 opening requisition** in future campaign operations; the second grants **+2 income per wave**. The third licenses the **Aurora Kite**, **Glass Saint** or **Ember Twins**: the fleet's standard first chassis gains a new livery, **+2 hull** and **+1 shot**. Replaying does not stack these rewards. Existing expedition ranks and battle checkpoints carry over.

| Fleet and campaign | Chassis and counters |
| --- | --- |
| Meridian Union — *The Last Mile* | Survey Kites double-tap light targets. Anchor Rigs screen the long-range Horizon Array. **Patchwing** repairs the most damaged nearby ally when it fires; **Beacon Ram** builds siege power with successive volleys. |
| Aurelian Court — *The Broken Diadem* | Halo Guards absorb the opening barrage. Vesper Harps arc into packed formations; Crown Lances charge every third volley. **Chime Warden** renews nearby shields; **Prism Fang** punishes shields and plating. |
| Marrow Choir — *A Voice for the Deep* | Tick Twins put two bodies in one cell. Briar Eels regenerate; Blister Pods trade themselves for a blast. **Nurse Moth** restores nearby wounded brood on attack; **Rift Stag** charges every third strike. |

Each fleet navigates a different map. Meridian's **Survey Chart** follows a dust shelf past a tanker and a free-band dish. The Court's **Crown Atlas** winds through the fragments of an orrery to an empty throne. The Choir's **Song Map** curls around an egg nursery, a molting moon and the Mouth of Night. A padlock marks a prerequisite. A check marks a cleared destination.

**Left/Right** scans the eight destinations. **Up/Down** jumps across a branch. An open port shows its reward, while a locked port names the mission you need first. **A** or **Start** sets a course. Each approach moves to the selected coordinates and brings that planet or station into view. The same object appears between the crew on the bridge. Returning to your current dock goes from close-up straight to descent. **Start** skips the current shot. The briefing offers **A** to deploy, **B** to return to orbit and **X** to toggle guidance.

Each campaign has **five story operations and three optional contracts**. Break the sentry and battery to license your second and third chassis. Taking the Act I core opens the second sector and the support chassis. Secure two uplinks across waves, or destroy the enemy core, to license the assault chassis. In the finale the midfield grid warns before each 240-tick pulse: units of either side still inside the band take 3 damage before shields. Get fast attackers through it or line up ranged volleys outside it.

Optional contracts unlock the five specialist kits: hold for three waves (first two kits), breach a battery by wave five (third kit), or land three siege hits by wave five (support and assault kits). None is required to win. Victories and per-fleet guidance preferences save automatically. First victory over **Black Iris** mutes only that fleet; **X** can restore instruction, even after completion.

| Midfield | Tactical effect between the two bases |
| --- | --- |
| Copper Mesa | The north berm reduces ranged unit damage. |
| The Gilded Vault | Induction coils down the middle shorten attack cooldowns. |
| Suture Fen | The southern shoals slow all chassis except the first in each roster. |

The amber transponder in each zone is neutral at the start of every wave. Hold it uncontested for a net 30 ticks to bank **2 requisition**; teal or red marks the winner. From wave 12 in skirmish, a mutual wipe costs each side two hull from its first surviving defense. A protected core stays intact.

## Command bar

Deployment has **8 columns × 10 rows**, with room for up to 20 purchased formations. The outlined footprint must fit, even on a refit or swap. Green means a legal position; orange means blocked. The dotted ring shows weapon reach against a light target. Broad chassis can make contact earlier, but are easier to hit. Put a Beacon Ram, Prism Fang or Rift Stag ahead of a vulnerable gun: all three close quickly, punish exposed guns and weaken the return shot at contact.

**Live orders in both skirmish modes.** Move the gold cursor with the D-pad. **A** posts the selected unit to defend that point and fire at targets in reach. **C** selects the next living unit and **X** switches between one unit and the whole flight. **B** releases the selection to resume its attack. **Z** tracks your unit without cancelling its order. Holds survive checkpoint saves and expire on a new wave.

**Field map.** During combat, tap **L** in Free Skirmish or Stormfront and **Z** in Campaign. Tap again to close. The simulation advances one tick in four. Campaign formations fight automatically. In skirmishes, orders work from the map. White corners mark the selected unit. The larger gold mark is the aim point. A dotted path leads to the posted position. Teal marks allies and red marks enemies. The arrow, square, slash, cross and diamond identify screen, line, reach, support and assault units. **Y** pauses the game.

| Control | Action |
| --- | --- |
| D-pad | Choose a deployment cell |
| B | Cycle licensed chassis and show their ability |
| A | Recruit at the selected cell |
| C | Open the armory. Left/Right browses chassis; Up/Down switches standard/specialist. **Z** cycles Hero, Flank, Rear, Action and live field animation. **L/R** enters the live view and rotates through eight headings. A equips for the next purchase; B leaves that selection unchanged. X refits the occupied cursor cell for 2 labor plus any increase in chassis cost. |
| Z | Pick up an occupied cell; move the cursor and press Z again to drop or swap. Moving is free. |
| X | Open Base Works during deployment |
| L / R | Tap through home, midfield and enemy views, or hold to sweep to the far end |
| Start | Deploy, or pause a wave in progress |
| Y | Open the command menu, including save and load |

The portrait shows the selected unit. A cyan outline marks it on the field. Teal crests mark allies and orange darts mark enemies. Opponents in a same-fleet fight also wear amber armor. Look for the shield and hull readouts in the lower bar. After a wipe you can watch the survivors until regroup. On expeditions a light diamond marks your helm, an amber box marks cargo and crossed sights mark prey or a toll gun. The radar shows both sides and the expedition objective. In story waves the shoulders override automatic tracking until the next wave.

**Before spending:** Base Works shows the selected installation or chassis, its current and next stats, price, and balance left or short. Defense hull is its actual condition: an upgrade also repairs it. Fleet-wide doctrines preview their effect on the chassis you were inspecting in deployment. In the armory, **IN CELL / VIEW** compares the installed and proposed chassis, including doctrines; **STOCK / VIEW** on an empty cell compares against the candidate's standard pattern. A shorter cooldown is better. The refit fee appears before you press X.

Before expedition bonuses, each side opens with a 16-requisition budget, including two pre-purchased formations. The timed breach contract adds a 12-requisition offensive reserve. A formation returns every wave. Clearing a wave pays 6 requisition plus 2 per **Requisition Relay** level. The relay costs 6, 9 and 12 to upgrade.

**Hull Mesh** and **Fire Control** are fleet-wide purchases for the current operation, not permanent campaign bonuses. Each has two ranks costing 6 then 10 requisition. Mesh adds 2 hull per unit per rank. Fire Control shortens each attack cycle by 2 ticks per rank (minimum 6). The armory shows the adjusted hull and firing cycle. Spending early on a doctrine means fewer bodies at the relay.

The **outer sentry** and **inner battery** fire independently. Attackers strike the outer defense, then the inner defense, then the core. A siege strike expends that unit for the wave. Structure damage persists. Upgrading a defense increases firepower and restores health. Destroying a sentry pays 4, 6 or 8 requisition according to level; a battery pays 6, 8 or 10. Standard cores start at 24 health; the Iris flagship starts at 48.

## Checkpoints

Use **Y → Save checkpoint** during deployment or battle. **Load checkpoint** restores the live formation, orders, relay, doctrines and mission counters without rewinding the pilot. Battle v4 reads v2/v3: each old purchase receives a dedicated 2×2 bay, with hull, upgrades and economy retained. Pilot v3 continues to read v1/v2. A damaged newest journal falls back to the other valid generation. Prototype v1 *battles* remain incompatible. Stormfront uses the two unused skirmish counters in battle v4. Older builds cannot interpret a Stormfront save as a relay race.

## Graphics and audio

At the title, VDP2 shifts the canyon by scanline under the eclipse. The fleet registry shows a rotating VDP1 ship over each crew's home port. Campaign travel uses VDP2 zoom into the chart and 16 offline-rendered orientations per destination. Local battles and expeditions use textured globes with live Gouraud shading.

| Copper Mesa | The Gilded Vault | Suture Fen |
| --- | --- | --- |
| ![Dust crossing the relay](art/solstice/screens/mesa.png) | ![Shafts of light on the central inlay](art/solstice/screens/vault.png) | ![A flooded causeway](art/solstice/screens/fen.png) |

VDP1 draws the carrier exterior, flight deck, escort and breaking Iris rings as real-time polygons. The 15 playable chassis are original meshes rasterized offline into indexed sprites. Each has a resting pose, ten travel keys and five attack and recovery keys. Five authored angles and VDP1 reflection cover eight headings. All 1,200 field cels use the same models as the 60 studio views. The Saturn loads the alternate strips from `TURNS.BIN` at boot, then installs 800 cels for a fleet pair in VDP1 memory before battle. The Armory can show the same field poses at double size or the four detailed 96×80 portraits.

Each of the 36 sites has a continuous 1024 × 256 indexed ground painting. VDP2 line scroll places it under the camera, with a matching elevation grid for actors, shadows and foundations. Daylight, sunrise, rainfall, dusk, moonlight and eclipse change the appearance of a mission. The north berm, center coils and southern shoals keep the same tactical rules in any light.

Meridian tracers and Court bolts stretch a luminous ribbon from the launch point to the traveling core. Harp discharges jump through the actual affected units. Shield rims react on arrival and short attacks sweep across the contact point. The renderer uses 43 projectile, impact and debris cels, four arcs, three barrier rings, four sweeps and four trail frames. These 58 cels and their palettes occupy 8,032 bytes. Delays affect presentation only. Combat still resolves simultaneous hits on the same simulation tick.

**Wayline Seven** launches from a numbered catapult. The Court's **Corona of Hours** opens the Votive Gate, while **Mother-of-Echoes** unfolds a living brood chamber. Each carrier has its own geometry, orbital painting and launch sounds.

Each destination has a two-part bridge exchange. VDP2 cycles palettes through an induction conduit, a prism gallery or a living passage as VDP1 draws the banking ship. Descent follows the ship over the actual field. A sliding survey rail, Court iris or spreading Choir ribs reveals the briefing.

Copper Mesa carries dust across stepped rocks and wind farms. Beams sweep the Vault's brass inlays. Water, spores and wakes mark the channels through Suture Fen. Impacts tear craters in each surface. Up to 40 scars persist across waves and pans. Scars are cosmetic and clear on checkpoint load.

Each fleet has a sentry, battery and core with a 32-pose cycle and its own wreck. The three theater landmarks and three uplinks also use 32 poses each. Only the moving part is patched into an inactive copy. The foundations stay anchored while machinery turns and shells breathe. Separate masks cover live and ruined structures facing both directions. Relay lenses change from amber to teal or red when a fleet wins the site.

VDP1 marks translucent pixels for VDP2 to composite over the ground. Contact shadows, landing wash, the deployment grid and weather mix with the terrain. Unit colors, team marks and live battle telemetry stay opaque.

![Two full formations with forty units on each side](art/solstice/screens/formation.png)

The fleet seal, color and silhouette identify the commanded side. The top strip pairs core health and segmented gauges with wave and requisition counts. Team marks stay above the units. The lower console combines the selected portrait, shield and hull with a radar, order status and the active button labels. The selection brackets, ratings and candidate costs in Armory and Base Works use the same controls across the three fleets.

VDP2 mixes menu glass at **30 parts interface to 2 parts scene**, including any ship or unit behind the lettering. The title, live HUD and cinematic rails do not use this blend. Open Command mid-volley and the shot, units and scenery hold their positions while you move the menu cursor; the armory view can still animate independently. Between two menus over the same scene, VDP2 displays the outgoing instruments from 8×8 cells in the bitmap’s unused right margin until the next panel is complete.

See [Solstice production and verification](tools/SOLSTICE.md) for the terrain, ships, cinematics, charts and lighting, [source art notes](art/solstice/README.md) for the paintings, and [Lantern art and QA](tools/LANTERN.md) for the combat sprites and effects. Normal builds need no art generation tools or network.

Original interface and weapon sounds play on SCSP voices beneath seven stereo 44.1 kHz CD tracks.

| Track | Cue | Arrangement |
| --- | --- | --- |
| 02 | Last Light | Title and chart, with brass, electric guitar and breakbeat drums |
| 03 | Copperline | Union theme with twang guitar, banjo and alternating bass |
| 04 | Procession | Court theme with harp, vibraphone and choir |
| 05 | The Marrow | Choir theme with clipped percussion and syncopated synth bass |
| 06 | Standard Raised | Victory fanfare |
| 07 | The Long Dark | Defeat lament |
| 08 | Event Horizon | Black Iris flagship: a 16-bar D Phrygian loop for pulse bass, glass bells and synthesized voices |

The first six cues were composed with `tools/score.py`, FluidSynth and S. Christian Collins's [GeneralUser GS](https://www.schristiancollins.com/generaluser.php) instruments. `tools/iris_score.py` renders the new track from oscillators without external samples.

## Build

For silent Windows testing, run `python tools/isolated_qa.py -Scenario tools/scenarios/storm-tour.json`. Mednafen runs on a separate, invisible desktop. The harness keeps captures and copies of any supplied backup RAM under `build/qa/emulator/`. Use `tools/scenarios/storm-save.json` for journal testing and `tools/scenarios/aurora-restore.json` with `-SeedSave PATH` for a prepared recovery or crowd fixture. Use one backup set per seed directory.

Keep the repository in `Homebrew/Projects`, the SH-COFF compiler and SGL libraries in `Homebrew/Compiler`, and Mednafen in `Homebrew/Emulators/mednafen`. Normal builds use the checked-in art and audio. The optional packing and composition scripts are under `tools`. The SGL work-area configuration originates in the local Blank SGL sample.

Run `dev.cmd test` for simulation, expedition routes, native text layout and scene streaming. Run `dev.cmd build` to compile the game and check the linked memory layout, VDP1 ranges, disc files and audio tracks. `dev.cmd check` checks an existing build. Use `dev.cmd doctor` to diagnose a missing toolchain.

Without the local QA harness, use `build.cmd`. From an MSVC developer prompt in `build\`, run `cl /nologo /O2 /std:c11 ..\battle.c ..\tactics.c ..\campaign.c ..\tests\logbook.c ..\tests\expedition_routes.c ..\tests\match.c /Fe:match-test.exe`, then `match-test.exe`.

For the 3D geometry regression, start in the **project root**: `cl /nologo /O2 /std:c11 /Itests tests\geometry.c campaign.c /Fobuild\ /Fe:build\geometry-test.exe`, then `build\geometry-test.exe`. It reads the shipped chart fixes from `assets/route-atlas.bin`. To compare the Saturn draw list, export `build\geometry-test.exe --dump 1 0 build\court.bin` (fleet 0–2; scene 0 launch, 1 extraction), save a Mednafen state during that launch with **F5**, then run `python tools/vdp1_proof.py path\to\game.mc0 build\court.bin`.

The [Solstice guide for developers](tools/SOLSTICE.md) covers the headless controller tours, raw capture checks and asset recipes for the current release.

For full-match balance, run `python tools/lantern_balance.py --aurora` to compare the current game with the local Aurora fork point. The output in `build/qa/lantern/tournaments/` covers 25 layouts, both sides and three theaters. The paired drafts and scripted player against the normal CPU are separate populations. Their results describe those scripts. Human play can differ substantially.

## Run a development goal

Open `team.cmd`, type **`/goal`**, press Enter, and enter your objective. GPT-6.2 Astra directs the game, delegates to the project team and verifies playable milestones until the goal is met or it needs a specific human decision or hardware check. To start directly from a shell, use `team.cmd --goal "your objective"`.

[DEVELOPMENT.md](DEVELOPMENT.md) covers model routing, isolated emulator captures, local image generation, candidate audio/packing, usage accounting and adapting the harness to another Saturn game. [AGENTS.md](AGENTS.md) is the short routine agent contract. Generated media stays under `build/candidates` until separately reviewed and approved.
