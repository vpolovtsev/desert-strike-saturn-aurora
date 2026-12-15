"""Audit the Lantern disc, field residency and controlled effect captures.

Run after the isolated scenarios described in handoff.md. The guide uses
the same release summaries. No emulator or disc changes are made here.
"""
import hashlib
import json
from pathlib import Path
import re
import zipfile

import numpy as np

from formation_proof import is_body, read_commands, signed, verify_installed

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
QA = BUILD / "qa" / "lantern"
DISC = QA / "disc"
ASSETS = ROOT / "assets"


def require(test, message):
    if not test:
        raise ValueError(message)


def digest(stream):
    sha = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1 << 20), b""):
        sha.update(chunk)
    return sha.hexdigest()


def file_digest(path):
    with path.open("rb") as stream:
        return digest(stream)


def archive():
    """The ZIP is the hand-off. Check the extraction and the developer build."""
    path = BUILD / "Desert-Strike-Lantern.zip"
    cue = (DISC / "game.cue").read_text(encoding="ascii")
    expected = ["game.cue", *re.findall(r'^FILE "([^"]+)" (?:BINARY|WAVE)$', cue, re.M)]
    require(len(expected) == 9 and len(set(expected)) == 9 and
            expected[1] == "game.iso" and all(s.endswith(".wav") for s in expected[2:]) and
            all(Path(s).name == s for s in expected), "Unexpected mixed-mode payload")
    files = {}
    with zipfile.ZipFile(path) as disc:
        require(disc.namelist() == expected, "Archive differs from CUE")
        for name in expected:
            with disc.open(name) as stream:
                files[name] = digest(stream)  # ZIP reader verifies the CRC at EOF.
            require(file_digest(DISC / name) == files[name] == file_digest(BUILD / name),
                    f"Changed release file {name}")
    return dict(file=str(path.relative_to(ROOT)), sha256=file_digest(path),
                bytes=path.stat().st_size, members=files, matching=True)


def run(label):
    report = json.loads((QA / (label + ".json")).read_text(encoding="utf-8-sig"))
    require(report["isolatedSaveData"], label + " did not use separate backup RAM")
    require(Path(report["cue"]).resolve() == (DISC / "game.cue").resolve(),
            label + " was not run from the extracted disc")
    return Path(report["run"])


def residency():
    manifest = {}
    states = [("release-tour", stage + "-home", 33 + i)
              for i, stage in enumerate(("mesa", "vault", "fen"))]
    states.extend(("release-win", label, 35) for label in ("deployment", "contact", "won"))
    for scenario, label, site in states:
        state = run(scenario) / (label + ".mc0")
        memory, commands = read_commands(state)
        proof = verify_installed(memory, site)
        require(proof["poses"] == 800, label + " incomplete pose installation")
        proof.update(commands=len(commands), largest_address=hex(max(x for x, _ in commands)),
                     state=str(state), bodies=sum(is_body(q) for _, q in commands))
        manifest[label] = proof
    require(len({r["bank"] for r in manifest.values()}) == 3, "Not all fleet pairings observed")
    return manifest


def mid(a, b):
    return tuple((x + y) / 2 for x, y in zip(a, b))


def submitted(state):
    """Decode the actual VDP1 ribbon ends and centers of the registered rings."""
    vram, commands = read_commands(state)
    for start, name in ((0x67000, "charge"), (0x74be0, "streaks"), (0x76000, "ordnance")):
        packed = (ASSETS / (name + ".bin")).read_bytes()
        installed = np.frombuffer(vram, "<u2", count=len(packed)//2, offset=start)
        require(installed.astype(">u2").tobytes() == packed, f"{state}: {name} installation")
    for _, q in commands:
        addr, clut = q[4] * 8, q[3] * 8
        if not (0x67020 <= addr < 0x67580 or 0x74be0 <= addr < 0x74fe0):
            continue
        a, b, c, d = [(signed(q[i])+160, signed(q[i+1])+112) for i in (6, 8, 10, 12)]
        op = q[0] & 15
        require(q[2] == 0x88, f"{state}: unexpected color mode")
        if addr < 0x67580:
            require(clut == 0x67000, f"{state}: wrong arc palette")
            if addr < 0x67220:
                require(op == 2 and q[5] == 0x408 and (addr-0x67020) % 128 == 0,
                        f"{state}: malformed arc")
                yield ("arc", mid(a, d), mid(b, c))
            else:
                require(op == 1 and q[5] == 0x318 and (addr-0x67220) % 288 == 0,
                        f"{state}: malformed barrier")
                yield ("ring", mid(a, c))
        else:
            require(op == 2 and clut in (0x76000, 0x76020, 0x76040) and
                    (addr-0x74be0) % 128 == 0, f"{state}: malformed streak")
            if addr < 0x74de0:
                require(q[5] == 0x210, f"{state}: bad sweep size")
                yield ("sweep", mid(mid(a, c), mid(b, d)), clut)
            else:
                require(q[5] == 0x408 and (addr-0x74de0)//256 == (clut-0x76000)//32,
                        f"{state}: wrong trail size or fleet")
                yield ("trail", mid(a, d), mid(b, c), clut)


def effects():
    """Isolated fixtures. These are camera-space checks, not timing benchmarks."""
    evidence = {}
    for label in ("played-meridian", "played-choir", "release-arc"):
        records = {state.stem: list(submitted(state)) for state in sorted(run(label).glob("*.mc0"))}
        require(records, "No labeled VDP1 states for " + label)
        evidence[label] = records

    trails = [s for frame in evidence["played-meridian"].values() for s in frame
              if s[0] == "trail" and s[-1] == 0x76000 and s[2][0] > s[1][0]+5]
    require(trails, "No forward Meridian trail observed")
    contact = []
    for frame in evidence["played-choir"].values():
        centers = {s[1] for s in frame if s[0] == "ring"}
        # effects.c projects sweeps at height 9, rings at height 10.
        for action in frame:
            if action[0] == "sweep" and action[2] == 0x76040:
                x, y = action[1]
                if (x, y-1) in centers:
                    contact.append(dict(sweep=(x, y), ring=(x, y-1)))
    require(contact, "No Choir sweep and barrier at the same projected contact")
    links = []
    for name, frame in evidence["release-arc"].items():
        centers = {s[1] for s in frame if s[0] == "ring"}
        paths = [s[1:] for s in frame if s[0] == "arc"]
        for a, b in paths:
            for x, c in paths:
                if b == x and len(centers) == 3 and centers == {a, b, c}:
                    links.append(dict(state=name, centers=[a, b, c]))
    require(links, "No two connected arcs meeting all three barrier centers")
    return dict(command_samples=evidence, sweep_centers=contact, double_bounces=links)


def main():
    for name, audit in (("release", archive), ("final-residency", residency),
                        ("effect-commands", effects)):
        result = audit()
        dest = QA / (name + ".json")
        dest.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print("Verified", dest)


if __name__ == "__main__":
    main()
