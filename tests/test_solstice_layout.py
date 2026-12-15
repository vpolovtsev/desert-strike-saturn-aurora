"""Malformed deployment records and a tiny, synthetic ISO 9660 directory."""
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
try:
    import solstice_layout as layout
finally:
    sys.path.pop(0)


FIXES = ((57,74,17), (112,56,16), (172,84,17), (70,124,15), (125,116,17),
         (226,60,16), (226,121,16), (286,91,19), (14,118,5))
INK = b"\x80\0"
# Literal, then overlapping runs of 130, 130 and 59 pixels.
ROW = b"\0\x01" + b"\xff\0\x01"*2 + b"\xb8\0\x01"
CHART = b"".join(struct.pack(">HBB", *p) for p in FIXES) + INK*256 + ROW*224
ATLAS = struct.pack(">III", 12, 12+len(CHART), 12+2*len(CHART)) + CHART*3


def field(site=0, biome=0):
    data = bytearray(layout.HEADER)
    data[:7] = b"SOL1" + bytes((site, biome, 1))
    data[32:544] = INK*256
    data[1600:5696] = INK*2048
    data[7488:7680] = (bytes(2) + INK*15)*6
    if biome == 2:
        data[6464] = 0x80
    return data + b"\x01"*(1024*256)


def body(race=0, port=0):
    data = bytearray(layout.HEADER)
    data[:7] = b"OBJ1" + bytes((race, port, FIXES[port][2]))
    data[34:544] = INK*255
    data[544:576] = INK*16
    data[576] = 16
    for i in range(16):
        data.extend(bytes([i+1]) + bytes(128*128-1))
    return data


def mattes(rects, symbol=16):
    # A one-symbol stream has the same initial and final rANS state.
    data = bytearray(len(rects)*4)
    freq = [0]*272
    freq[symbol] = 1024
    for j, (y, h) in enumerate(rects):
        struct.pack_into(">I", data, j*4, len(data))
        data.extend(struct.pack(">HH", y, h) + INK*256 + struct.pack(">272HI", *freq, 65536))
    return bytes(data)


def disc(files):
    # The root points to sector 17. File payloads begin on sector boundaries.
    def entry(sector, length, name):
        out = bytearray(33+len(name))
        out[0], out[32] = len(out), len(name)
        for pos, value in ((2,sector), (10,length)):
            out[pos:pos+8] = value.to_bytes(4, "little") + value.to_bytes(4, "big")
        out[33:] = name
        return out

    image = bytearray(18*2048)
    pvd = 16*2048
    image[pvd:pvd+7] = b"\x01CD001\x01"
    image[pvd+156:pvd+190] = entry(17, 2048, b"\0")
    pos = 17*2048
    for name, payload in files.items():
        item = entry(len(image)//2048, len(payload), name.encode()+b";1")
        image[pos:pos+len(item)] = item
        pos += len(item)
        image += payload
        image += bytes(-len(image) % 2048)
    return bytes(image)


class SolsticeLayout(unittest.TestCase):
    def test_deployed_records(self):
        biomes = (0,1,2,2,0,1,2,0, 1,2,0,0,1,2,0,1, 2,0,1,1,2,0,1,2,
                  0,1,2, 1,2,0, 2,0,1, 0,1,2)
        fields = b"".join(field(i,b) for i,b in enumerate(biomes))
        objects = b"".join(body(*divmod(i,8)) for i in range(24))
        orbit = mattes([(20,169)]*4)
        worlds = (INK*768 + bytes(9216+288))*3
        image = disc({"FIELDS.BIN": fields, "TERRAIN.BIN": ATLAS+orbit+worlds, "OBJECTS.BIN": objects})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"assets").mkdir()
            (root/"assets/route-atlas.bin").write_bytes(ATLAS)
            (root/"assets/solstice-orbit.bin").write_bytes(orbit)
            (root/"assets/solstice-worlds.bin").write_bytes(worlds)
            (root/"assets/solstice-decks.bin").write_bytes(
                mattes([(0,224)]+[(28,112)]*3+[(22,162)]*3))
            (root/"assets/solstice-pilots.bin").write_bytes((INK*64 + bytes(52*68))*3)
            (root/"assets/solstice-fields.bin").write_bytes(fields)
            (root/"assets/solstice-objects.bin").write_bytes(objects)
            config = {"vdp1_ranges": [{"start": "0x11000", "size": 0x4b380}]}
            (root/"saturn-dev.json").write_text(json.dumps(config))
            result = layout.check_solstice(root, image)
            self.assertEqual(result["approach_poses"], 384)
            self.assertEqual(result["low_ram_end"], "0x2c2000")
            self.assertEqual(result["approach_vdp1_end"], "0x52d80")
            (root/"assets/solstice-fields.bin").write_bytes(fields[:-1]+b"\x02")
            with self.assertRaisesRegex(ValueError, "FIELDS.BIN: ISO differs"):
                layout.check_solstice(root, image)

    def test_iso_endianness(self):
        image = bytearray(disc({"FIELDS.BIN": b"sample"}))
        image[17*2048+6] ^= 1
        with self.assertRaisesRegex(ValueError, "endian"):
            layout._files(image)

    def test_chart_record_boundaries(self):
        for offset, value, reason in (
            (3, 11, "directory"), (12+2, 12, "viewport"),
            (12+36, 0, "RGB555"), (12+548, 255, "LZ distance"),
            (12+548+8, 185, "overrun"),
        ):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                corrupt = bytearray(ATLAS)
                corrupt[offset] = value
                layout._atlas(corrupt)
        with self.assertRaisesRegex(ValueError, "boundary"):
            layout._atlas(ATLAS + bytes(4))

    def test_marker_overlap(self):
        with self.assertRaisesRegex(ValueError, "overlap"):
            layout._courses("Chart", [FIXES[0], FIXES[0], *FIXES[2:]])

    def test_field_record(self):
        for offset, value, reason in (
            (5, 1, "theater"), (6, 97, "anchors"), (5696, 4, "anchor 0"),
            (7, 6, "lighting"), (6464, 1, "tidal mask"), (5696+3, 10, "attachment"),
            (7488, 1, "scenery"), (7490, 0, "scenery"), (5696+4, 25, "attachment"), (544-2, 0, "RGB555"), (5696-2, 0, "light tracks"), (-1, 0, "transparent"),
        ):
            with self.subTest(offset=offset), self.assertRaisesRegex(ValueError, reason):
                corrupt = field()
                corrupt[offset] = value
                layout._field(0, corrupt)

    def test_missing_fen_mask(self):
        data = field(2, 2)
        data[6464] = 0
        with self.assertRaisesRegex(ValueError, "tidal mask"):
            layout._field(2, data)

    def test_mattes(self):
        rects = [(0,224)]
        data = mattes(rects)
        layout._mattes(data, rects)
        with self.assertRaisesRegex(ValueError, "predictor"):
            layout._mattes(mattes(rects, 0), rects)
        for offset, value, reason in (
            (3, 6, "Misaligned"), (5, 1, "dimensions"), (8, 0, "RGB555"),
            (4+516, 1, "frequency"), (-1, 2, "terminal"),
        ):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                corrupt = bytearray(data)
                corrupt[offset] = value
                layout._mattes(corrupt, rects)
        with self.assertRaisesRegex(ValueError, "truncated"):
            layout._mattes(data[:-4] + bytes(4), rects)

    def test_object_record(self):
        for offset, value, reason in (
            (6, 16, "atlas"), (32, 128, "transparent"), (34, 0, "RGB555"),
            (544, 0, "RGB555"), (576, 0, "sky"), (7616, 1, "overflow"),
            (8192, 0, "empty"), (8192+128*128, 1, "duplicate"),
        ):
            with self.subTest(offset=offset), self.assertRaisesRegex(ValueError, reason):
                corrupt = body()
                corrupt[offset] = value
                layout._object(0, bytes(corrupt), 17)


if __name__ == "__main__":
    unittest.main()
