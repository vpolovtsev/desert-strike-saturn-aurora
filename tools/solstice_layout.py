"""Validate the actual Solstice disc extents and both uses of the scene buffer.

No art generator dependencies. The front end and battlefield share one 132-sector
read area. Only the close-up copies its pixels into the idle VDP1 chassis bank.
"""
import json
import struct


SECTOR = 2048
RECORD = 132 * SECTOR
HEADER = 8192
HEIGHTS = 576
TRACKS = HEIGHTS + 16 * 64
ANCHORS = TRACKS + 32 * 64 * 2
POSE = 128 * 128
POSES = 16
ROUTES = (8, 0, 1, 0, 1, 2, 5, 5)
THEATERS = (0, 1, 2, 2, 0, 1, 2, 0)


def _files(image):
    """Index the flat ISO 9660 root used by GFS, checking both byte orders."""
    def extent(entry):
        if len(entry) < 34 or 33 + entry[32] > len(entry):
            raise ValueError("Truncated ISO directory entry")
        sector, size = struct.unpack_from("<I4xI", entry, 2)
        if (sector, size) != struct.unpack_from(">I4xI", entry, 6):
            raise ValueError("ISO extent differs between big and little endian")
        start = sector * SECTOR
        if start + size > len(image):
            raise ValueError("ISO extent exceeds data track")
        return image[start:start+size]

    pvd = image[16*SECTOR:17*SECTOR]
    if pvd[:7] != b"\x01CD001\x01":
        raise ValueError("Missing primary ISO volume descriptor")
    root = extent(pvd[156:190])
    files = {}
    pos = 0
    while pos < len(root):
        size = root[pos]
        if not size:
            pos += SECTOR - pos % SECTOR  # padding up to next directory sector
            continue
        entry = root[pos:pos+size]
        if len(entry) != size or size < 34:
            raise ValueError("Invalid ISO directory length")
        pos += size
        if entry[25] & 2:
            continue
        name = entry[33:33+entry[32]].split(b";")[0].decode("ascii")
        if name in files or entry[25] & 0x80:
            raise ValueError(f"Ambiguous ISO extent for {name}")
        files[name] = extent(entry)
    return files


def _inks(label, data):
    if min(data[::2]) < 128:
        raise ValueError(f"{label}: missing RGB555 high bit")


def _plate(label, record):
    """Simulate row-bounded unpackPlate including legal overlapping copies."""
    _inks(label, record[36:548])
    cursor = 548
    for y in range(224):
        x = 0
        while x < 320:
            if cursor >= len(record):
                raise ValueError(f"{label}: missing LZ token on row {y}")
            token = record[cursor]
            cursor += 1
            if token & 128:
                count = (token & 127) + 3
                offset = int.from_bytes(record[cursor:cursor+2], "big")
                if not 0 < offset <= y*320+x:
                    raise ValueError(f"{label}: invalid LZ distance on row {y}")
                cursor += 2
            else:
                count = token + 1
                cursor += count
            if cursor > len(record) or x + count > 320:
                raise ValueError(f"{label}: LZ overrun on row {y}")
            x += count
    if record[cursor:] != bytes(-cursor % 4):
        raise ValueError(f"{label}: wrong LZ record boundary")


def _courses(label, points):
    def turn(a, b, c):
        return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])

    for i, (x, y, r) in enumerate(points):
        margin = 8 if i < 8 else 0  # anchorage has no animated selector
        if not r or min(x, 319-x) < r+margin+2 or min(y-32, 149-y) < r+margin:
            raise ValueError(f"{label}: marker {i} outside chart viewport")
        for px, py, pr in points[:i]:
            if (px-x)**2 + (py-y)**2 <= (pr+r)**2:
                raise ValueError(f"{label}: overlap at marker {i}")

    for i, j in enumerate(ROUTES):
        a, b = points[i], points[j]
        dx, dy = b[0]-a[0], b[1]-a[1]
        length2 = dx*dx + dy*dy
        # Two one-pixel clipping margins and 16 px of exposed route.
        if length2 < (a[2]+b[2]+18)**2:
            raise ValueError(f"{label}: short route to {i}")
        for k, (x, y, r) in enumerate(points):
            if k in (i, j):
                continue
            u, v = x-a[0], y-a[1]
            t = min(1, max(0, (u*dx+v*dy)/length2))
            if (u-t*dx)**2 + (v-t*dy)**2 < (r+10)**2:
                raise ValueError(f"{label}: route to {i} intersects marker {k}")
        for k, origin in enumerate(ROUTES[:i]):
            c, d = points[k], points[origin]
            if (turn(a,b,c)*turn(a,b,d) < 0 and turn(c,d,a)*turn(c,d,b) < 0):
                raise ValueError(f"{label}: crossing routes to {i} and {k}")


def _atlas(data):
    if len(data) < 12:
        raise ValueError("Missing campaign atlas directory")
    offsets = (*struct.unpack_from(">3I", data), len(data))
    if offsets[0] != 12 or any(x % 4 for x in offsets):
        raise ValueError("Misaligned campaign atlas directory")
    radii = []
    for fleet, (start, end) in enumerate(zip(offsets, offsets[1:])):
        label = f"Chart {fleet}"
        if end > len(data) or end-start <= 548:
            raise ValueError(f"{label}: invalid atlas extent")
        record = data[start:end]
        fixes = list(struct.iter_unpack(">HBB", record[:36]))
        _courses(label, fixes)
        _plate(label, record)
        radii.extend(r for _, _, r in fixes[:8])
    return radii


def _field(site, record):
    if site < 24:
        biome = (site//8 + THEATERS[site%8]) % 3
    elif site < 33:
        biome = ((site-24)//3 + site%3) % 3
    else:
        biome = site-33
    label = f"Field {site}"
    if record[:6] != b"SOL1" + bytes((site, biome)):
        raise ValueError(f"{label}: wrong surface or theater")
    if record[6] > 96:
        raise ValueError(f"{label}: too many anchors")
    if record[7] >= 6:
        raise ValueError(f"{label}: invalid lighting preset")
    if bool(any(record[6464:7488])) != (biome == 2):
        raise ValueError(f"{label}: invalid tidal mask")
    for anchor in range(record[6]):
        if struct.unpack_from(">H", record, ANCHORS + 8*anchor)[0] >= 1024:
            raise ValueError(f"{label}: anchor {anchor} outside 1024-pixel plane")
        kind, scale = record[ANCHORS + 8*anchor+3:ANCHORS + 8*anchor+5]
        if kind > 9 or scale > 24:
            raise ValueError(f"{label}: invalid attachment {anchor}")
    _inks(label, record[32:544])
    for k in range(7488,7680,32):
        if record[k:k+2] != bytes(2):
            raise ValueError(f"{label}: scenery index zero is opaque")
        _inks(label + " scenery", record[k+2:k+32])
    _inks(label + " light tracks", record[TRACKS:ANCHORS])
    if 0 in record[HEADER:]:
        raise ValueError(f"{label}: transparent ground index")


def _object(index, record, radius):
    fleet, port = divmod(index, 8)
    label = f"Object {fleet}/{port}"
    if record[:7] != b"OBJ1" + bytes((fleet, port, radius)):
        raise ValueError(f"{label}: destination differs from atlas")
    if record[32:34] != b"\0\0":
        raise ValueError(f"{label}: palette zero must be transparent")
    _inks(label, record[34:544])
    _inks(label + " sky", record[544:576])
    if not any(record[576:7616]) or any(record[7616:HEADER]):
        raise ValueError(f"{label}: missing sky or overflow in object metadata")
    poses = set()
    for start in range(HEADER, RECORD, POSE):
        frame = bytes(record[start:start+POSE])
        if frame.count(0) == POSE or frame in poses:
            raise ValueError(f"{label}: empty or duplicate pose {len(poses)}")
        poses.add(frame)


DIST = (1, 320, 321, 319, 2, 640, 318, 3, 641, 639, 322, 4, 638, 642, 960, 959)


def _mattes(bank, expected):
    """Exercise every predictor reference and renormalization on the SH-2."""
    n = len(expected)
    offsets = (*struct.unpack_from(f">{n}I", bank), len(bank))
    if offsets[0] != 4*n or any(p % 4 for p in offsets):
        raise ValueError("Misaligned scene directory")
    for i, (start, stop) in enumerate(zip(offsets, offsets[1:])):
        rec = bank[start:stop]
        label = f"Scene {i}"
        if stop > len(bank) or len(rec) < 1064 or struct.unpack_from(">HH", rec) != expected[i]:
            raise ValueError(f"{label}: invalid dimensions or extent")
        _inks(label, rec[4:516])
        counts = struct.unpack_from(">272H", rec, 516)
        if sum(counts) != 1024:
            raise ValueError(f"{label}: invalid frequency table")
        symbols, base = [], []
        for token, frequency in enumerate(counts):
            base.append(len(symbols))
            symbols.extend([token]*frequency)
        state = int.from_bytes(rec[1060:1064], "big")
        src = 1064
        for pixel in range(320*expected[i][1]):
            j = state & 1023
            v = symbols[j]
            if v < 16 and pixel < DIST[v]:
                raise ValueError(f"{label}: backwards predictor out of bounds")
            state = counts[v]*(state >> 10)+j-base[v]
            if state < 65536:
                if src + 2 > len(rec):
                    raise ValueError(f"{label}: truncated rANS code")
                state = state << 16 | int.from_bytes(rec[src:src+2], "big")
                src += 2
        if state != 65536 or rec[src:] != bytes(-src % 4):
            raise ValueError(f"{label}: invalid terminal state or padding")


def check_solstice(root, image):
    """Check the staged files by name, then parse the exact deployed bytes."""
    files = _files(image)
    atlas = (root / "assets/route-atlas.bin").read_bytes()
    menus = files.get("TERRAIN.BIN", b"")
    if not menus.startswith(atlas) or len(menus) > 0x3E000:
        raise ValueError("TERRAIN.BIN: stale atlas or exceeds resident allocation")
    orbit = (root / "assets/solstice-orbit.bin").read_bytes()
    worlds = (root / "assets/solstice-worlds.bin").read_bytes()
    if len(worlds) != 3*11040 or menus[len(atlas)+len(orbit):] != worlds:
        raise ValueError("TERRAIN.BIN: missing theater spheres")
    for i in range(3):
        world = worlds[i*11040:(i+1)*11040]
        _inks(f"World {i}", world[:1536])
        if max(world[10752:]) >= 6:
            raise ValueError("World tile refers to an invalid material")
    if menus[len(atlas):len(atlas)+len(orbit)] != orbit:
        raise ValueError("TERRAIN.BIN: orbit bank differs from source")
    _mattes(orbit, [(20,169)]*4)
    _mattes((root / "assets/solstice-decks.bin").read_bytes(),
            [(0,224)] + [(28,112)]*3 + [(22,162)]*3)
    pilots = (root / "assets/solstice-pilots.bin").read_bytes()
    size = 128 + 52*68
    if len(pilots) != 3*size:
        raise ValueError("Missing crew portrait")
    for j in range(3):
        _inks(f"Pilot {j}", pilots[j*size:j*size+128])
        if max(pilots[j*size+128:(j+1)*size]) >= 64:
            raise ValueError("Crew portrait palette overrun")
    radii = _atlas(atlas)

    low_end = 0x280000 + RECORD
    vdp1_end = 0x11000 + POSES*POSE
    sky_end = vdp1_end + 32 + 160*88//2 + 15*32
    ranges = json.loads((root / "saturn-dev.json").read_text(encoding="utf-8"))["vdp1_ranges"]
    if low_end > 0x2C2000 or RECORD-HEADER != POSES*POSE or POSES*POSE != 1024*256:
        raise ValueError("Solstice shared record would overlap the turn bank")
    if not any(int(r["start"], 0) == 0x11000 and 0x11000 + r["size"] >= sky_end
               for r in ranges):
        raise ValueError("Approach animation exceeds the VDP1 chassis slot")

    for name, count in (("fields", 36), ("objects", 24)):
        filename = name.upper() + ".BIN"
        bank = files.get(filename, b"")
        if len(bank) != count*RECORD:
            raise ValueError(f"{filename}: expected {count} records of {RECORD} bytes")
        if bank != (root / f"assets/solstice-{name}.bin").read_bytes():
            raise ValueError(f"{filename}: ISO differs from source")
        for i in range(count):
            record = bank[i*RECORD:(i+1)*RECORD]
            if name == "fields":
                _field(i, record)
            else:
                _object(i, record, radii[i])
    return {"charts": 3, "fields": 36, "destinations": len(radii),
            "approach_poses": len(radii)*POSES, "resident_bytes": len(menus),
            "record_bytes": RECORD, "low_ram_end": hex(low_end),
            "approach_vdp1_end": hex(sky_end), "mattes": 11, "pilots": 3, "worlds": 3}
