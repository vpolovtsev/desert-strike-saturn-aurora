#!/usr/bin/env python3
"""Create three isolated graphics test checkpoints from a stopped run.

The source must contain two valid current-version match journal generations;
create/save a real match twice and exit Mednafen first. No player save is edited.
The target-key run must also be stopped. It is a disposable run of the *final*
CUE with exactly one .bkr in sav; its filename identifies that disc to Mednafen.
For example (PowerShell, after making those two stopped runs):

  python tools/qa_acting.py build/qa/emulator/SOURCE/sav build/qa/acting-seeds --target-sav build/qa/emulator/FINAL/sav
  python tools/isolated_qa.py -Cue build/game.cue -SeedSave build/qa/acting-seeds/meridian -Scenario tools/scenarios/acting.json -VideoCapture

Repeat the second command with court and choir. If the final CUE changes, obtain
its actual key with another disposable stopped run and regenerate the seeds at a
new destination. Do not infer the key from the CUE name or a data hash: Mednafen
may identify the disc by its TOC. A seed is copied by emulator.ps1 into each new
run; its report, labelled PNGs, display.mov and audio.wav are under that run in
build/qa/emulator. Inspect the restore message, captures and movie; neither the
fixture nor wall-clock scenario delays prove a frame rate or physical behavior.
Each fixture has ten roster cells per side, every chassis and both kits, with
two Twin slots expanded to four bodies where applicable. Hull is the ordinary
rank-two doctrine value, and shields match Free Skirmish deployment.
Both sides are alive, unstunned and on real battle ticks; Marrow Pods still
sacrifice themselves. Positions are staged, not a recorded campaign history.
Use --ruins with lantern-ruins.json for stationary views of breached bases.
Use --effects for a separate set of controlled timing and VDP1 texture checks.
Use --mirror for matching fleets. This preserves each chassis's legal hull,
shield and Twin count, but exercises the opposing force's field uniforms.
A posted pilot centers the camera at midfield. The
scenario waits 18 seconds for boot, presses Start then C, and captures over
roughly six seconds thereafter; key and screenshot operations add their own
delays. Timing varies with emulator performance. The movie begins at boot and
includes the whole unpaused approach and engagement; images are sampling points,
not guarantees that a particular shot is present.

"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile

import qa_backup
import qa_crowd

ROOT = Path(__file__).resolve().parents[1]
FLEETS = ("meridian", "court", "choir")
# Base hulls and specialist deltas from battle.c. Rank-two hull doctrine adds 4.
HULL = ((6, 15, 8, 9, 17), (10, 10, 17, 10, 14), (3, 7, 6, 8, 14))
DELTA = ((-2, 5, 0, 0, -4), (-2, 0, -5, -3, 0), (0, -2, -1, 0, -3))


def image_in(directory: Path) -> Path:
    qa_crowd.require(directory.is_dir(), f"stopped-run sav directory not found: {directory}")
    images = sorted(p for p in directory.iterdir() if p.is_file() and p.suffix.lower() == ".bkr")
    qa_crowd.require(len(images) == 1, f"expected exactly one .bkr image in {directory}")
    return images[0]


def fixture_source(fleet: int, mirror: bool = False) -> str:
    races = (fleet, fleet if mirror else (fleet + 1) % 3)
    rosters, fields = [], []
    for side, race in enumerate(races):
        slots, vehicles = [], []
        for row in range(5):
            for column in range(2):
                kind = (row + column * 2) % 5
                variant = column
                slots.append(f"{{{column*2},{row*2},{kind},{variant}}}")
                u = 184 + column * 72 + (row-2)*4 + (row%2)*16
                if mirror:
                    # Leave an approach before the front rank reaches firing
                    # distance. This lets the uniform checker see both kits
                    # in motion before the two-piece idle poses take over.
                    u = 198 + column*37 + (row-2)*6
                if side:
                    u = 600 - u
                v = 8 + row * 16
                copies = 2 if race == 2 and kind == 0 else 1
                hp = HULL[race][kind] + variant * DELTA[race][kind] + 4
                shield = (8 if variant else 4) if race == 1 and kind == 0 else 0
                if race == 1 and kind == 4: shield = 4
                if race == 2 and kind == 2 and variant: shield = 2
                for twin in range(copies):
                    lane = v + (3 if twin else -3) if copies == 2 else v
                    vehicles.append(
                        f"{{.position={{{u},{lane}}},.aim={{{u},{lane}}},"
                        f".kind={kind},.variant={variant},.hp={hp},"
                        f".facing={side * 4},.shield={shield}}}"
                    )
        rosters.append("{" + ",".join(slots) + "}")
        fields.append("{" + ",".join(vehicles) + "}")
    counts = [12 if race == 2 else 10 for race in races]
    return f'''#include "battle.h"
__attribute__((section(".data")))
const struct {{ unsigned int body_bytes; Match state; }} acting_fixture = {{ sizeof(Match), {{
    .race = {{{races[0]},{races[1]}}}, .base = {{24,24}},
    .wave = 3, .fighting = 1, .mission = -1, .locale = {fleet},
    .orderU = {{301}}, .orderV = {{40}},
    .kinds = KINDS, .kits = (1<<KINDS)-1, .relayOwner = -1,
    .slots = {{10,10}}, .count = {{{counts[0]},{counts[1]}}},
    .tech = {{{{2,0}},{{2,0}}}}, .fort = {{{{{{11,1}},{{15,1}}}},{{{{11,1}},{{15,1}}}}}},
    .roster = {{{','.join(rosters)}}}, .field = {{{','.join(fields)}}}
}} }};
'''



def ruins_source(fleet: int) -> str:
    """Stationary deployment with two lost towers under each intact core."""
    rival = (fleet + 1) % 3
    # This synthetic deployment only needs a small, valid line formation
    # and enough room to inspect both sets of damaged installations.
    roster = "{2,4,1,0}"

    def body(race, side):
        u = 505 if side else 95
        return (f"{{.position={{{u},80}},.aim={{{u},80}},.kind=1,"
                f".hp={HULL[race][1]},.facing={4*side}}}")

    return f'''#include "battle.h"
__attribute__((section(".data")))
const struct {{ unsigned int body_bytes; Match state; }} ruins = {{ sizeof(Match), {{
    .race = {{{fleet},{rival}}}, .base = {{16,16}},
    .wave = 8, .mission = -1, .locale = {fleet}, .credits = {{8,8}},
    .kinds = KINDS, .kits = 31, .relayOwner = -1,
    .slots = {{1,1}}, .count = {{1,1}},
    .fort = {{{{{{0,1}},{{0,1}}}},{{{{0,1}},{{0,1}}}}}},
    .roster = {{{{{roster}}},{{{roster}}}}},
    .field = {{{{{body(fleet,0)}}},{{{body(rival,1)}}}}}
}} }};
'''


def effect_source(fleet: int) -> str:
    """Two opposing heavy emitters, a double bounce, or a contact duel.

    Place the targets inside their own reach so they hold their ground.
    The Crown shields represent accumulated Warden cover. Deliberately
    offset the first volleys so single effects can be inspected in a movie.
    """
    k = (2, 1, 4)[fleet]
    opponent = 2 if fleet == 1 else k
    u, v = 230, 88
    x, y = ((267, 56), (266, 88), (243, 82))[fleet]
    targets = [(x, y)]
    if fleet == 1:
        targets += [(x, y-23), (x, y+23)]
    n = len(targets)

    def body(px, py, kind, side, delay, shield):
        hull = HULL[1 if side else fleet][kind] + 4
        return (f"{{.position={{{px},{py}}},.aim={{{px},{py}}},.kind={kind},.hp={hull},"
                f".shield={shield},.cooldown={delay},.facing={4*side}}}")

    ally = body(u, v, k, 0, 65, 0)
    enemies = ",".join(body(tx, ty, opponent, 1, 84+j*12,
                            6 if fleet == 1 else 4 if fleet == 2 else 0)
                       for j, (tx, ty) in enumerate(targets))
    roster = ",".join(f"{{2,{row},{opponent},0}}" for row in (4, 1, 7)[:n])
    return f'''#include "battle.h"
__attribute__((section(".data")))
const struct {{ unsigned int body_bytes; Match state; }} acting_fixture = {{ sizeof(Match), {{
    .race = {{{fleet},1}}, .base = {{24,24}},
    .wave = 3, .fighting = 1, .mission = -1, .locale = {fleet},
    .orderU = {{{u+1}}}, .orderV = {{{v}}},
    .kinds = KINDS, .kits = 31, .relayOwner = -1,
    .slots = {{1,{n}}}, .count = {{1,{n}}},
    .tech = {{{{2,0}},{{2,0}}}}, .fort = {{{{{{11,1}},{{15,1}}}},{{{{11,1}},{{15,1}}}}}},
    .roster = {{{{{{2,4,{k},0}}}},{{{roster}}}}},
    .field = {{{{{ally}}},{{{enemies}}}}}
}} }};
'''


def compile_source(directory: Path, source_text: str) -> bytes:
    config = json.loads((ROOT / "saturn-dev.json").read_text(encoding="utf-8"))
    kit = (ROOT / config["kit"]).resolve()
    compiler = kit / "SH_COFF/sh-coff/bin/sh-coff-gcc.exe"
    objcopy = kit / "SH_COFF/sh-coff/bin/sh-coff-objcopy.exe"
    qa_crowd.require(compiler.is_file() and objcopy.is_file(), f"SH-COFF compiler/objcopy not found under {kit}")
    source, obj, binary = (directory / name for name in ("fixture.c", "fixture.o", "fixture.bin"))
    source.write_text(source_text, encoding="ascii")
    subprocess.run([str(compiler), "-m2", "-Os", "-std=gnu99", "-fno-builtin",
                    "-I../..", "-c", source.name, "-o", obj.name], check=True, cwd=directory,
                   env={**os.environ, "PATH": str(compiler.parent) + os.pathsep + os.environ["PATH"]})
    subprocess.run([str(objcopy), "-O", "binary", "-j", ".data", obj.name, binary.name], check=True, cwd=directory)
    section = binary.read_bytes()
    qa_crowd.require(len(section) >= 4, "fixture section is too short")
    length = struct.unpack_from(">I", section)[0]
    qa_crowd.require(4 + length <= len(section) < 4 + length + 16, "unexpected fixture section layout")
    return section[4:4 + length]


def seed(source: Path, destination: Path, target: Path, recipes: list[str]) -> list[dict]:
    image_path, target_image = image_in(source), image_in(target)
    qa_crowd.require(not destination.exists(), f"destination already exists: {destination}")
    qa_crowd.require(source not in destination.parents and target not in destination.parents,
                     "destination cannot be inside either stopped-run sav directory")
    original = image_path.read_bytes()
    slots, newest = qa_backup.inspect(original, "match")
    version = qa_backup.JOURNALS["match"][0]
    name, serial, positions, size = slots[newest]
    next_serial = (serial + 1) & 0xffffffff
    # Compile all fixtures and validate all records before creating any seed.
    prepared = []
    with tempfile.TemporaryDirectory(prefix="combat-fixture-", dir=ROOT / "build") as temp:
        for source_text in recipes:
            fixture = compile_source(Path(temp), source_text)
            qa_crowd.require(len(fixture) == size - 12,
                             f"compiled Match is {len(fixture)} bytes; newest real save body is {size - 12} bytes (save twice with the current game)")
            checksum = 2166136261 ^ version
            for byte in fixture:
                checksum = ((checksum ^ byte) * 16777619) & 0xffffffff
            checksum ^= next_serial
            record = struct.pack(">III", version, next_serial, checksum) + fixture
            changed = bytearray(original)
            for pos, byte in zip(positions, record):
                changed[pos] = byte
            verified, selected = qa_backup.inspect(bytes(changed), "match")
            qa_crowd.require(selected == newest and verified[newest][1] == next_serial,
                             "replacement did not retain valid generation ordering")
            prepared.append((fixture, bytes(changed), checksum))
    destination.mkdir(parents=True)
    reports = []
    for fleet, (fixture, changed, checksum) in enumerate(prepared):
        out = destination / FLEETS[fleet]
        out.mkdir()
        # The journals live in internal backup RAM. Leave accessory and
        # SMPC files out; they can carry the source disc's unrelated key.
        (out / target_image.name).write_bytes(changed)
        race, opponent = struct.unpack_from(">ii", fixture)
        reports.append({"fleet": FLEETS[race], "opponent": FLEETS[opponent],
                        "seed": str(out), "image": target_image.name,
                        "replaced_generation": name, "preserved_generation": slots[1 - newest][0],
                        "serial": next_serial, "match_bytes": len(fixture),
                        "fixture_sha256": hashlib.sha256(fixture).hexdigest(),
                        "record_checksum": f"0x{checksum:08x}"})
    return reports


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("sav_dir", type=Path, help="stopped run with two valid real match generations")
    parser.add_argument("destination", type=Path, help="new parent for three isolated seeds")
    parser.add_argument("--target-sav", type=Path, required=True, help="stopped disposable final-CUE run's sav directory, for its actual .bkr key")
    setup = parser.add_mutually_exclusive_group()
    setup.add_argument("--ruins", action="store_true", help="inspect both destroyed sentries and batteries at deployment")
    setup.add_argument("--effects", action="store_true", help="isolate heavy trails, chain and shield reactions, and melee sweeps")
    setup.add_argument("--mirror", action="store_true", help="use the same fleet for both formations")
    args = parser.parse_args()
    try:
        if args.ruins or args.effects:
            recipe = ruins_source if args.ruins else effect_source
            recipes = [recipe(i) for i in range(3)]
        else:
            recipes = [fixture_source(i, args.mirror) for i in range(3)]
        reports = seed(args.sav_dir.resolve(), args.destination.resolve(), args.target_sav.resolve(), recipes)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    print(json.dumps(reports, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
