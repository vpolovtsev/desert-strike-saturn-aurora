# Solstice source paintings

These four original sheets were produced for this project with OpenAI image generation. They are the raw art sources. The formulas and object models used by the battlefield, charts and approach camera are separate work in `tools/solstice_*.py`. The production pipeline uses no external game art, licensed character packs or purchased stock.

Run `python tools/solstice_mattes.py` from the project root to sample the native rectangles with FFmpeg. It exports big-endian RGB555 palettes and 16-bit rANS streams to `assets/solstice-decks.bin` and `assets/solstice-orbit.bin` and writes `assets/solstice-pilots.bin`. The first and last banks link into the program. The four orbital skies share low work RAM with the charts. The original PNGs stay off the disc. Open `build/qa/solstice/cinema` to inspect the palette proofs.

Use the checked-in PNGs when rebuilding. A fresh generation with the production description below would be a new painting. The source crop coordinates and art-dependent animation anchors need review after any change.

The [screens folder](screens/) holds the small gameplay previews in the main README. They are recorded from Mednafen and cropped to 320 × 224. Rebuild them from the matching disc using the [flight guide commands](../../tools/SOLSTICE.md#footage-and-flight-guide).

## Dawn at the observatory

[iris-sky.png](iris-sky.png)

<details><summary>Original production prompt</summary>

Create an original masterpiece background matte painting for the main menu of a 1990s Japanese sci-fi strategy game. Landscape 10:7 aspect ratio. Pixel-art background illustration like painstaking hand-painted premium 32-bit console key art, clean deliberate shapes, dramatic cel shaded masses, immaculate thin highlights, rich but restricted colors and subtle pixel clusters. Completely edge to edge. NO text, typography, logos, UI elements, border, or people. View from high above a limitless majestic ochre sandstone canyon on an alien desert, snaking glowing pale turquoise river reflecting light leads the eye into a distant luminous horizontal band of mist, stepped mesas recede into peach haze. In the RIGHT THIRD ONLY a gigantic ancient black iris in the sky, a precise dead black circular eclipse occupying 27% of image width, suspended just above the horizon and framed by a thin fragmented antique-gold mechanical orbital ring with beautiful glints, coronal plasma and an amber diamond of light on the rim. A tiny delicate futuristic pale ivory radio observatory with one towering spire with cyan pin lights perches in deep navy silhouette on an outcrop on far right foreground. Upper left HALF should be mostly deep dark midnight indigo starry open sky, very little detail, reserved as negative space for a title to be added separately. Horizon around 56% down. Brilliant golden side-light, deep blue-violet cast shadows, layered depth in the lower half, near foreground cliffs very dark along bottom, dust glows on far ridges. A feeling of epic distance and early morning stillness. Strong shapes readable at 320 by 224. Single full-bleed painting. No spacecraft, no city skyline, no text of any kind.

</details>

## Three berths

[berths.png](berths.png)

<details><summary>Original production prompt</summary>

Produce a square production background sprite sheet for a premium 32-bit Japanese console sci-fi strategy game. EXACTLY THREE different panoramic environment paintings stacked vertically in THREE EQUAL HORIZONTAL STRIPS one above another, each strip 3:1 landscape, flush touching, perfectly straight horizontal cuts at one third and two thirds, no margins, frames or text. Hand painted retro anime sci-fi pixel art game scenery, deliberate large clusters of saturated color, precise luminous rim lights on dark edges with beautiful layered sense of physical scale. Every strip is an empty vista viewed from the side over a landing platform. Leave the center of EACH strip OPEN in a DARK shade for a large ship model to be inserted later, keep most architectural details close to far left and far right edges. NO vehicles, ships, people, typography, logos, buttons or UI.
TOP THIRD: Meridian Union industrial high frontier. Inky dark teal overcast turbulent sky with a soft glow of last amber sunlight only at the extreme left, layered silhouettes of industrial vapor stacks, satellite dishes, relay towers. Angled truss of a heavy loading crane with hazard lights at extreme left, orange and ivory scaffold and gantry cables at far right. Amber lights reflected in steel landing deck across very bottom.
MIDDLE THIRD: Aurelian Court palace of suspended glass. A distant dark cobalt starlit sky over a great floating palace city, curling wisps of periwinkle-blue cloud banks. Opulent tall slender fluted spires of blue enamel with bright gilded capstones, illuminated curved arches with golden sunburst ornaments at far sides. A thin polished obsidian landing dais with delicate gold edges along very bottom.
BOTTOM THIRD: Marrow Choir, a lush bioluminescent mangrove cavern in deep nocturnal emerald green. Faded translucent distant jellyfish, hollow ribbed organic nautilus towers and shimmering mist. Arching twisted ancient roots with luminous magenta-pink bell-shaped flowers and little chartreuse seed lamps at far edges. A still, dark navy tidal pool with reflections along bottom. Three DIFFERENT worlds, same art director. Keep every center calm and dark. No gaps or gutters.

</details>

## Bridge crews

[voices.png](voices.png)

<details><summary>Original production prompt</summary>

A vertically oriented 2:3 production background sheet of THREE DIFFERENT sci-fi anime scenes. Exactly THREE wide 2:1 panoramic illustrations stacked VERTICALLY, each takes exactly one third of height, with clean straight horizontal cuts. No gutters, no frames. These are three original stills from an intricately hand drawn 1990s Japanese science-fiction anime, stunning cel shading designed for a 32-bit console intro cutscene, bold value masses, selective rim light, sharp expressive eyes, clean silhouette, limited palette and controlled linework legible when small. Look from inside three very different spaceship cockpits. Each panorama shows EXACTLY TWO very large adult crew members, bust portraits in inward facing side or 3/4 profile at opposing edges looking across a broad empty center at each other. Left head centered at x=17%, right head x=83%, leave the middle 34% width of every shot open as a deep dark blue-black window full of stars, dim teal glow at bottom over control console. Animation and navigation will be overlaid here. Dramatic focused expressions, bold close-up. Fully clothed. Original characters.
Top third. Meridian Union. Heroic young adult woman pilot Sen with warm tan skin, short windswept black hair, ivory flight jacket with bright orange shoulder plate and a mechanical radio headset on far LEFT facing RIGHT. Grizzled elder bearded man in a dark navy engineer's suit, orange console reflections on his flight goggles, on far RIGHT facing LEFT. Industrial cockpit, teal and orange.
Middle third. Aurelian Court. Cantor Eshe, an elegant adult dark-skinned woman with white braided hair, a delicate elaborate gold solar tiara and royal ultramarine high collar on far LEFT. A knight wearing a closed, sculpted, polished ivory and gold sunbird mask with a single thin blue eye slit on far RIGHT. Arched gold filigree window edges in an indigo and violet cockpit.
Bottom third. The Marrow Choir. Two NONHUMAN intelligent aquatic alien pilots facing each other. A striking turquoise skinned amphibian humanoid with iridescent plum fin crests, bioluminescent dots and a deep black eye with a glowing turquoise iris on far LEFT, and a smaller pale nacre, salmon and dark-violet nautilus-like being with an elegant spiraled crest and big luminous golden eyes on far RIGHT. Shell chitin armor. A living control room of emerald tendrils with warm pink bio-lights.
No writing anywhere, no letters, captions, HUD, no border. All panels full bleed. Three very distinct color schemes. Keep the central window CLEAR in every panel.

</details>

## The orbital exteriors

[orbits.png](orbits.png)

<details><summary>Original production prompt</summary>

Asset sheet of four different panoramic paintings of SPACE for the animated cinematics of a premium 32bit Japanese console game. Landscape 16:9 sheet divided in an EXACT 2 by 2 grid, each quarter 16:9. Four uninterrupted paintings touch at the horizontal and vertical centerlines, no gutters, no frames, no text or interface. Like striking hand painted 90s science fiction anime on cels, luminous precise highlights, gorgeous gradation in sweeping confident shapes, foregrounds and distance, fine clusters of stars, dark velvety core shadows. Backgrounds only. No ships, no vehicles, no people. Large dark space in the center of each view to show our light-colored ship added later.
TOP LEFT. Orbital panorama of massive rust-colored canyon planet at sunrise, dark side with scattered amber city lights and a fine electric teal atmospheric rim curves from upper LEFT corner toward bottom right of this panel. Bright point of sunrise on rim at left, misty slivers of industrial orbital cranes, luminous starfield in space.
TOP RIGHT. Majestic blue gas giant above distant twin small moons. The enormous indigo limb curves down close to RIGHT edge, with pale iridescent golden Saturn-like rings sweeping upward across top and dissolving in violet nebula and stars. Tiny illuminated gold fragments of a shattered space cathedral float along right edge.
BOTTOM LEFT. A haunting deep jade and indigo gaseous nebula. At left a partial crescent sea planet in luminous viridian, spangled ridges and clouds. Faint pink sinuous clouds and shards of organic luminescent pink nacre shell or seed pods float in a shoal at bottom right. Scattered distant stars.
BOTTOM RIGHT. Adventure climax, the Black Iris. At 68% across and 40% down within this bottom-right panel an epic perfect inky black hole of diameter 34% of the panel width, a bright slender ring of molten orange-white light, an inclined accretion disc whipping diagonally across deep violet space, sharp split fragments of rock scattered along outer edges. Keep the center of the hole completely black. Spectacular high contrast, like a cosmic storm seen very close.
Do not add spaceships, words or logos. Single four shot sheet.

</details>
