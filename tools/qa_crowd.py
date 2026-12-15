#!/usr/bin/env python3
"""Create an isolated render-stress backup from a stopped Mednafen run.

The fixture is a controlled rendering pressure seed, not a campaign save or a
claim about combat balance or timing. The source run and its other files are
never modified; only the newest match generation in a copied .bkr is replaced.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

import qa_backup

ROOT = Path(__file__).resolve().parents[1]
SAVE_VERSION = qa_backup.JOURNALS["match"][0]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def fixture_source(storm=False) -> str:
    # Twenty occupied cells each. Marrow kind 0 deploys two Twin units per
    # slot; balanced sides therefore yield forty living units apiece.
    slots = []
    fields = []
    for side in range(2):
        for row in range(5):
            for column in range(4):
                variant = (row + column) & 1
                slots.append(f"{{{column}, {row}, 0, {variant}}}")
                u = 199 + column * 18
                if side:
                    u = 600 - u
                v = 8 + row * 16
                # Two Twin units per occupied cell; legal living HP, no
                # delays/cooldowns, and recognizable slightly staggered pairs.
                for twin in range(2):
                    fields.append(
                        "{.position={%d,%d}, .aim={%d,%d}, .kind=0, .variant=%d, "
                        ".hp=3, .facing=%d, .cooldown=0, .shield=0}" %
                        (u, v + (3 if twin else -3), u, v + (3 if twin else -3),
                         variant, side * 4)
                    )
    slot_rows = [", ".join(slots[side * 20:(side + 1) * 20]) for side in range(2)]
    field_rows = [",\n        ".join(fields[side * 40:(side + 1) * 40]) for side in range(2)]
    return '''#include "battle.h"
__attribute__((section(".data")))
const struct { unsigned int body_bytes; Match state; } crowd_fixture = { sizeof(Match), {
    .race = {2, 2}, .credits = {0, 0}, .income = {0, 0},
    .base = {24, 24}, .wave = 12, .fighting = 1,
    .mission = -1, .locale = 2, .kinds = KINDS, .kits = (1<<KINDS)-1,
    .result = 0, .tick = 0, .relayOwner = -1,
    .seals = {''' + ('1,1' if storm else '0,0') + '''},
    .slots = {20, 20}, .count = {40, 40},
    /* One posted pilot restores at the center of the two formations.
       Zero is unposted, so map u=300 is stored as 301. */
    .orderU = {301}, .orderV = {40},
    .fort = {{{11,1},{15,1}},{{11,1},{15,1}}},
    .roster = {
        {''' + slot_rows[0] + "},\n        {" + slot_rows[1] + "}\n    },\n    .field = {\n        {" + field_rows[0] + "},\n        {" + field_rows[1] + "}\n    }\n}};\n"


def compile_fixture(directory: Path, storm=False) -> bytes:
    config = json.loads((ROOT / "saturn-dev.json").read_text(encoding="utf-8"))
    kit = (ROOT / config["kit"]).resolve()
    compiler = kit / "SH_COFF/sh-coff/bin/sh-coff-gcc.exe"
    objcopy = kit / "SH_COFF/sh-coff/bin/sh-coff-objcopy.exe"
    require(compiler.is_file() and objcopy.is_file(), f"SH-COFF compiler/objcopy not found under {kit}")
    source = directory / "crowd_fixture.c"
    obj = directory / "crowd_fixture.o"
    binary = directory / "crowd_fixture.bin"
    source.write_text(fixture_source(storm), encoding="ascii")
    subprocess.run([str(compiler), "-m2", "-Os", "-std=gnu99", "-fno-builtin",
                    "-I../..", "-c", source.name, "-o", obj.name], check=True, cwd=directory,
                   env={**os.environ, "PATH":str(compiler.parent)+os.pathsep+os.environ["PATH"]})
    subprocess.run([str(objcopy), "-O", "binary", "-j", ".data", obj.name, binary.name], check=True, cwd=directory)
    # COFF's section file size includes alignment padding. Use the size
    # emitted by the target compiler, not that padding or the host ABI.
    section = binary.read_bytes()
    length = struct.unpack_from(">I", section)[0]
    require(4+length <= len(section) < 4+length+16, "unexpected fixture section layout")
    return section[4:4+length]


def seed(source: Path, destination: Path, storm=False) -> dict:
    require(source.is_dir(), f"stopped-run sav directory not found: {source}")
    require(not destination.exists(), f"destination already exists: {destination}")
    require(source not in destination.parents, "seed directory cannot be inside the source run")
    images = sorted(p for p in source.iterdir() if p.is_file() and p.suffix.lower() == ".bkr")
    require(images, f"no .bkr image in {source}")
    require(len(images) == 1, "expected exactly one .bkr image in stopped-run sav directory")
    image_path = images[0]
    original = image_path.read_bytes()
    slots, newest = qa_backup.inspect(original, "match")
    with tempfile.TemporaryDirectory(prefix="crowd-fixture-", dir=ROOT / "build") as temp:
        fixture = compile_fixture(Path(temp), storm)
    expected = slots[newest][3] - 12
    require(len(fixture) == expected,
            f"compiled Match is {len(fixture)} bytes; real save body is {expected} bytes")
    name, serial, positions, size = slots[newest]
    next_serial = (serial + 1) & 0xffffffff
    checksum = 2166136261 ^ SAVE_VERSION
    for byte in fixture:
        checksum = ((checksum ^ byte) * 16777619) & 0xffffffff
    checksum ^= next_serial
    record = struct.pack(">III", SAVE_VERSION, next_serial, checksum) + fixture
    require(len(record) == size, "fixture record does not match inspected save generation")
    changed = bytearray(original)
    for pos, byte in zip(positions, record):
        changed[pos] = byte
    # Independently validate the replaced generation and preservation of the other.
    verified, verified_newest = qa_backup.inspect(bytes(changed), "match")
    require(verified_newest == newest and verified[newest][1] == next_serial,
            "replacement did not retain valid generation ordering")
    destination.mkdir(parents=True)
    for path in source.iterdir():
        target = destination / path.name
        if path.resolve() == image_path.resolve():
            target.write_bytes(changed)
        elif path.is_file() and path.suffix.lower() in qa_backup.EXTENSIONS:
            shutil.copy2(path, target)
    return {
        "command": f"python tools/qa_crowd.py {source} {destination}" + (" --storm" if storm else ""),
        "source_image": str(image_path), "seed_image": str(destination / image_path.name),
        "replaced_generation": name, "preserved_generation": slots[1 - newest][0],
        "serial": next_serial, "match_bytes": len(fixture),
        "fixture_sha256": hashlib.sha256(fixture).hexdigest(),
        "record_checksum": f"0x{checksum:08x}", "flags": {
            "stormfront": storm, "race": [2, 2], "defender": 2, "mission": -1, "locale": 2,
            "fighting": 1, "wave": 12, "relayOwner": -1,
            "occupied_cells_per_side": 20, "living_units_per_side": 40,
            "pilot_order": [300, 40],
            "kit_variants": "alternating 0/1", "kind": 0,
        },
        "purpose": "render pressure only; not campaign, balance, or timing evidence",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sav_dir", type=Path, help="stopped emulator run's sav directory")
    parser.add_argument("destination", type=Path, help="new isolated seed directory (must not exist)")
    parser.add_argument("--storm", action="store_true", help="exercise full weather and moving relay")
    args = parser.parse_args()
    try:
        report = seed(args.sav_dir.resolve(), args.destination.resolve(), args.storm)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
