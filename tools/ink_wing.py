"""Pack original indexed fleet cels and render a native-size animated gallery."""
from pathlib import Path
import struct

from PIL import Image

import cel_codec

ROOT = Path(__file__).resolve().parents[1]
W, H, KEYS = 48, 40, 16
FRAME = W * H // 2
SLOTS = ((0x40000, 0x5c380), (0x61c00, 0x67600), (0x7c3c0, 0x7ee00))
PAIRS = ((0, 1), (0, 2), (1, 2))
RECORDS = 24


def active_records(pair):
    """Record indices needed by a pair, including Meridian's nine turns."""
    return [i for i in range(RECORDS)
            if (i < 15 and i // 5 in pair) or (i >= 15 and 0 in pair)]


def pair_index(a, b):
    if a == b:
        b = 1 if a == 0 else 0
    return PAIRS.index(tuple(sorted((a, b))))


def allocate_cuts(metadata):
    """First-fit-decreasing placement of active, whole records for each pair."""
    result = bytearray()
    for pair in PAIRS:
        cursors = [lo for lo, _ in SLOTS]
        offsets = [0] * RECORDS
        for i in sorted(active_records(pair), key=lambda n: (-metadata[n][4], n)):
            size = metadata[i][4]
            for j, (_, end) in enumerate(SLOTS):
                base = (cursors[j] + 31) & ~31
                if base + size <= end:
                    offsets[i] = (base - SLOTS[0][0]) // 8
                    cursors[j] = base + size
                    break
            else:
                raise ValueError(f"pair {pair}: no contiguous VDP1 slot for record {i}, {size} bytes")
        active = set(active_records(pair))
        for i, ((left, top, width, height, _, stride), offset) in enumerate(zip(metadata, offsets)):
            if i in active:
                result.extend(struct.pack(">BBBBHH", left, top, width, height, offset, stride))
            else:
                result.extend(bytes(8))
        print(f"Pair {pair} bank ends: " + ", ".join(f"0x{x:05x}" for x in cursors))
    return result


def packed(im):
    pixels = im.tobytes()
    return bytes((pixels[i] << 4) | pixels[i+1] for i in range(0, len(pixels), 2))


def pack_bank(records, metadata):
    """Encode ROM records and collect their cropped VRAM dimensions."""
    atlas = bytearray(4 * len(records))
    for i, (clut, images) in enumerate(records):
        boxes = [im.getbbox() for im in images]
        if any(box is None for box in boxes):
            raise ValueError(f"empty sprite in record {i}")
        left = min(b[0] for b in boxes) // 4 * 4
        right = max(b[2] for b in boxes)
        width = (right-left+7) // 8 * 8
        while left+width > W:
            left -= 4
            width = (right-left+7) // 8 * 8
        top, bottom = min(b[1] for b in boxes), max(b[3] for b in boxes)
        if left < 0 or top < 0 or left+width > W or bottom > H:
            raise ValueError(f"invalid crop in record {i}")
        height = bottom-top
        stride = (width*height//2+7)//8
        size = 32+KEYS*stride*8
        metadata.append((left, top, width, height, size, stride))
        frames = [packed(im) for im in images]
        if len(set(frames)) != KEYS:
            raise ValueError(f"record {i} does not have {KEYS} distinct poses")
        cropped = [packed(im.crop((left, top, left+width, bottom))) for im in images]
        if len(set(cropped)) != KEYS:
            raise ValueError(f"cropped record {i} does not have {KEYS} distinct poses")
        record = bytearray(clut+bytes(2*KEYS))
        for k, frame in enumerate(frames):
            stream, flag = cel_codec.encode(frame), 0
            if k:
                delta = cel_codec.encode(bytes(a^b for a,b in zip(frame, frames[0])))
                if len(delta) < len(stream):
                    stream, flag = delta, 0x8000
            restored = cel_codec.decode(stream, FRAME)
            if flag:
                restored = bytes(a^b for a,b in zip(restored, frames[0]))
            if restored != frame or len(record) >= 0x8000:
                raise ValueError(f"invalid encoded pose {i}:{k}")
            struct.pack_into(">H", record, 32+2*k, len(record)|flag)
            record.extend(stream)
            if len(record)&1:
                record.append(0)
        struct.pack_into(">I", atlas, 4*i, len(atlas))
        atlas.extend(record)
    return atlas


def colorize(im, clut):
    words = struct.unpack(">16H", clut)
    palette = [((word >> shift)&31)*255//31
               for word in words for shift in (0,5,10)]
    image = im.convert("P")
    image.putpalette(palette+[0]*(768-len(palette)))
    image.info["transparency"] = 0
    return image.convert("RGBA")


def main():
    # Legacy renderer retained for comparisons with the pre-Lantern game.
    from ink_fleet import pose
    blob = (ROOT/"assets/chassis-inks.bin").read_bytes()
    if len(blob) != 15*32:
        raise ValueError("expected fifteen original chassis CLUTs")
    cluts = [blob[i*32:(i+1)*32] for i in range(15)]
    records, turns = [], []
    for n, clut in enumerate(cluts):
        records.append((clut, [pose(n, k, clut) for k in range(KEYS)]))
        if n < 3:
            turns.extend((clut, [pose(n, k, clut, b) for k in range(KEYS)])
                         for b in range(1,4))
    metadata = []
    wings = pack_bank(records, metadata)
    turn_bank = pack_bank(turns, metadata)
    cuts = allocate_cuts(metadata)
    out=ROOT/"build"/"candidates"/"legacy"
    out.mkdir(parents=True,exist_ok=True)
    for name, data in (("wing-frames.bin", wings), ("union-turns.bin", turn_bank),
                       ("field-cuts.bin", cuts)):
        (out/name).write_bytes(data)
    qa = ROOT/"build/qa/ink-wing"
    qa.mkdir(parents=True, exist_ok=True)
    frames = []
    for k in range(KEYS):
        sheet = Image.new("RGBA", (W*5,H*3), (35,35,40,255))
        for n, (clut, images) in enumerate(records):
            sheet.alpha_composite(colorize(images[k], clut), ((n%5)*W,(n//5)*H))
        frames.append(sheet.convert("RGB"))
    frames[0].save(qa/"gallery.png")
    frames[0].save(qa/"gallery.webp", save_all=True, append_images=frames[1:],
                   duration=120, loop=0, lossless=True)
    print(f"Packed {len(PAIRS)} faction-pair layouts")
    print(f"Packed 15 chassis, 9 turns, {len(cuts)} cut bytes; gallery {qa}")


if __name__ == "__main__":
    main()
