"""Pair-selected VDP1 strips and the boot-resident CD turn bank.

The first 15 records retain independently decodable 48x40 frames for NBG0
portraits. The 60 alternate views are never needed in isolation. Compress a
whole cropped gait at a time so later frames can reference any earlier pose.
"""
from pathlib import Path
import struct

from cel_codec import decode, encode

BASE = 0x11000
SLOTS = ((BASE, 0x5c380), (0x61c00, 0x67000), (0x7c3c0, 0x7ee00))
PAIRS = ((0, 1), (0, 2), (1, 2))
RECORDS = 75
TURN_LIMIT = 0x1e000
TURN_SCRATCH = 9216  # display.c: turnScratch
ASSETS = Path(__file__).resolve().parents[1] / "assets"


def active_records(pair):
    return [i for i in range(RECORDS)
            if (i // 5 if i < 15 else (i - 15) // 20) in pair]


def allocate_cuts(metadata):
    if len(metadata) != RECORDS:
        raise ValueError("expected five bearings for each of fifteen chassis")
    result = bytearray()
    for pair in PAIRS:
        cursors = [lo for lo, _ in SLOTS]
        active = active_records(pair)
        offsets = [0] * RECORDS
        for i in sorted(active, key=lambda n: (-metadata[n][4], n)):
            length = metadata[i][4]
            for j, (_, end) in enumerate(SLOTS):
                base = (cursors[j] + 31) & ~31
                if base + length <= end:
                    offsets[i] = (base - BASE) // 8
                    cursors[j] = base + length
                    break
            else:
                raise ValueError(f"no VDP1 slot for pair {pair} bearing {i}")
        for i, ((x, y, w, h, _, step), offset) in enumerate(zip(metadata, offsets)):
            result.extend(struct.pack(">BBBBHH", x, y, w, h, offset, step)
                          if i in active else bytes(8))
        used = sum(metadata[i][4] for i in active)
        print(f"Pair {pair}: {used} bytes, ends " + ", ".join(f"0x{x:05x}" for x in cursors))
    return bytes(result)


def fingerprint(data):
    value = 0
    for b in data:
        value = (value * 33 + b) & 0xffffffff
    return value


def pack_turns(records, metadata):
    # Big-endian checksum, 60 stream addresses, then word-aligned strips.
    from ink_wing import packed
    if len(records) != 60:
        raise ValueError("expected sixty alternate views")
    atlas = bytearray(4 + 60 * 4)
    for i, (_, images) in enumerate(records):
        bounds = [im.getbbox() for im in images]
        x = min(b[0] for b in bounds) // 4 * 4
        y = min(b[1] for b in bounds)
        right = max(b[2] for b in bounds)
        w = (right - x + 7) // 8 * 8
        while x + w > 48:
            x -= 4
            w = (right - x + 7) // 8 * 8
        h = max(b[3] for b in bounds) - y
        if x < 0 or y < 0 or x + w > 48 or y + h > 40:
            raise ValueError(f"invalid crop for bearing {i}")
        stride = (w * h // 2 + 7) // 8
        metadata.append((x, y, w, h, 32 + 16 * stride * 8, stride))
        poses = [packed(im.crop((x, y, x+w, y+h))) for im in images]
        if len(poses) != 16 or len(set(poses)) != 16:
            raise ValueError(f"bearing {i} must have sixteen unique poses")
        raw = b"".join(poses)
        if len(raw)>TURN_SCRATCH:
            raise ValueError(f"bearing {i} exceeds the turn scratch allocation")
        stream = encode(raw)
        if decode(stream, len(raw)) != raw:
            raise ValueError(f"bearing {i} did not round-trip")
        struct.pack_into(">I", atlas, 4+4*i, len(atlas))
        atlas.extend(stream)
        if len(atlas) & 1:
            atlas.append(0)
    if len(atlas) > TURN_LIMIT:
        raise ValueError(f"turns exceed low RAM by {len(atlas)-TURN_LIMIT} bytes")
    struct.pack_into(">I", atlas, 0, fingerprint(atlas[4:]))
    return atlas


def _read_cuts(cuts):
    """Check the emitted address tables without replaying the allocator."""
    if len(cuts) != len(PAIRS) * RECORDS * 8:
        raise ValueError("wrong field-cuts directory size")
    geometry, sizes = {}, {}
    for bank, pair in enumerate(PAIRS):
        spans = []
        for i in range(RECORDS):
            at = (bank * RECORDS + i) * 8
            x, y, w, h, offset, step = struct.unpack_from(">4B2H", cuts, at)
            label = f"field-cuts pair {pair} bearing {i}"
            chassis = i if i < 15 else (i - 15) // 4
            if chassis // 5 not in pair:
                if any(cuts[at:at+8]):
                    raise ValueError(f"{label}: inactive record must be zero")
                continue
            if not w or not h or x % 4 or w % 8 or x + w > 48 or y + h > 40:
                raise ValueError(f"{label}: invalid crop")
            if step != (w * h // 2 + 7) // 8:
                raise ValueError(f"{label}: incorrect pose stride")
            if geometry.setdefault(i, (x, y, w, h)) != (x, y, w, h):
                raise ValueError(f"{label}: crop differs between pairs")
            start = BASE + 8 * offset
            end = start + 32 + 16 * step * 8  # one CLUT followed by 16 padded poses
            if start % 32 or not any(lo <= start < end <= hi for lo, hi in SLOTS):
                raise ValueError(f"{label}: unaligned or outside VDP1 slot [{start:#x},{end:#x})")
            spans.append((start, end, i))
        if len(spans) != 50:
            raise ValueError(f"field-cuts pair {pair}: expected 50 live bearings")
        spans.sort()
        for (_, end, i), (start, _, j) in zip(spans, spans[1:]):
            if start < end:
                raise ValueError(f"field-cuts pair {pair}: VDP1 overlap between bearings {i} and {j}")
        sizes[f"{pair[0]}{pair[1]}"] = sum(end - start for start, end, _ in spans)
    return geometry, sizes


def _turn_strips(geometry, data):
    if not 244 < len(data) <= TURN_LIMIT:
        raise ValueError("turn bank outside low RAM budget or missing payload")
    check, *offsets = struct.unpack_from(">61I", data)
    if check != fingerprint(data[4:]):
        raise ValueError("turn bank checksum mismatch")
    if offsets[0] != 244:
        raise ValueError("invalid first turn address")
    for i, (start, stop) in enumerate(zip(offsets, [*offsets[1:], len(data)])):
        if not start < stop <= len(data) or (start | stop) & 1:
            raise ValueError(f"invalid address for turn {i}")
        x, y, w, h = geometry[15+i]
        size = 16 * w * h // 2  # unpackCel expands the entire unpadded strip at once
        if size > TURN_SCRATCH:
            raise ValueError(f"turn {i} exceeds SH-2 scratch space")
        try:
            raw = decode(data[start:stop], size, word_padded=True)
        except ValueError as exc:
            raise ValueError(f"turn {i}: {exc}") from exc
        yield i, x, y, w, h, raw


def check_layout(cuts, bearings):
    """Audit the linked pair tables and all disc streams using only the standard library."""
    geometry, sizes = _read_cuts(cuts)
    peak = max(len(raw) for *_, raw in _turn_strips(geometry, bearings))
    return {"pair_live_bytes": sizes, "peak_live_bytes": max(sizes.values()),
            "resident_poses": 50 * 16, "peak_turn_scratch_bytes": peak,
            "turn_bank_bytes": len(bearings), "turn_headroom_bytes": TURN_LIMIT - len(bearings)}


def turn_bank(primary):
    """Reconstruct uncropped poses independently for the emulator probes."""
    import numpy as np
    data = (ASSETS / "bearings.bin").read_bytes()
    geometry, _ = _read_cuts((ASSETS / "field-cuts.bin").read_bytes())
    banks = []
    for i, x, y, w, h, raw in _turn_strips(geometry, data):
        packed = np.frombuffer(raw, dtype=np.uint8).reshape(16, h, w//2)
        poses = np.zeros((16, 40, 48), dtype=np.uint8)
        poses[:, y:y+h, x:x+w:2] = packed >> 4
        poses[:, y:y+h, x+1:x+w:2] = packed & 15
        banks.append((primary[i//4][0], list(poses)))
    return banks
