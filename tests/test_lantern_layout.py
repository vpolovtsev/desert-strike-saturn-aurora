"""Exercise malformed packed sprite banks without writing to the project assets."""
from pathlib import Path
import struct
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
try:
    import lantern_layout as layout
finally:
    sys.path.pop(0)


class ChassisBanks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = (ROOT / "assets/field-cuts.bin").read_bytes()
        cls.turns = (ROOT / "assets/bearings.bin").read_bytes()

    def setUp(self):
        self.cuts = bytearray(self.directory)
        self.data = bytearray(self.turns)

    def reject(self, message, resign=False):
        if resign:
            # Exercise malformed input even when the authoring tool has
            # stamped a valid checksum on its own erroneous output.
            struct.pack_into(">I", self.data, 0, layout.fingerprint(self.data[4:]))
        with self.assertRaisesRegex(ValueError, message):
            layout.check_layout(self.cuts, self.data)

    def test_real_banks_fit(self):
        stats = layout.check_layout(self.cuts, self.data)
        self.assertEqual(set(stats["pair_live_bytes"]), {"01", "02", "12"})
        self.assertEqual(stats["resident_poses"], 800)
        self.assertEqual(stats["peak_live_bytes"], max(stats["pair_live_bytes"].values()))
        self.assertLessEqual(stats["peak_live_bytes"], sum(b-a for a, b in layout.SLOTS))
        self.assertLessEqual(stats["peak_turn_scratch_bytes"], layout.TURN_SCRATCH)
        self.assertEqual(stats["turn_headroom_bytes"], 0x1e000 - len(self.data))

    def test_directory_length(self):
        self.cuts.pop()
        self.reject("directory size")

    def test_wrong_active_fleet_despite_correct_count(self):
        # Bank 01 must have Union turn 0 (record 15), never Choir primary 0 (record 10).
        self.cuts[80:88] = self.cuts[120:128]
        self.cuts[120:128] = bytes(8)
        self.reject("inactive record")

    def test_missing_active_bearing(self):
        self.cuts[:8] = bytes(8)
        self.reject("bearing 0: invalid crop")

    def test_crop_bounds_and_quantization(self):
        for index, value in enumerate((1, 40, 7, 0)):
            with self.subTest(index=index):
                self.cuts[:] = self.directory
                self.cuts[index] = value
                self.reject("invalid crop")

    def test_inconsistent_shared_crop(self):
        # Union 0 occurs in both the 01 and 02 directories.
        at = layout.RECORDS * 8
        self.cuts[at + 1] = 0 if self.cuts[at + 1] else 1
        self.reject("crop differs between pairs")

    def test_bad_stride(self):
        self.cuts[7] ^= 1
        self.reject("incorrect pose stride")

    def test_overlapping_strips(self):
        # Move the smaller resident strip into the larger one, keeping
        # both individually aligned and fully within a legal slot.
        small, big = sorted((0, 8), key=lambda i: self.cuts[i+6:i+8])
        self.cuts[small+4:small+6] = self.cuts[big+4:big+6]
        self.reject("VDP1 overlap")

    def test_aligned_clut_with_pose_data_crossing_slot_end(self):
        last = layout.SLOTS[0][1] - 32
        struct.pack_into(">H", self.cuts, 4, (last - layout.BASE) // 8)
        self.reject("outside VDP1 slot")

    def test_unaligned_clut(self):
        self.cuts[5] ^= 1
        self.reject("unaligned")

    def test_turn_bank_low_ram_and_header_limits(self):
        for size in (0, 244, 0x1e001):
            with self.subTest(size=size):
                self.data = bytearray(size)
                self.reject("low RAM budget")

    def test_checksum(self):
        self.data[-1] ^= 1
        self.reject("checksum")

    def test_unsigned_turn_directory_addresses(self):
        for slot, offset in ((1, 246), (2, 244), (2, 245), (2, 0xfffffffe)):
            with self.subTest(slot=slot, offset=offset):
                self.data[:] = self.turns
                struct.pack_into(">I", self.data, 4 * slot, offset)
                self.reject("address", resign=True)

    def test_back_reference_before_strip(self):
        self.data[244:247] = bytes((128, 0, 1))
        self.reject("turn 0: invalid reference", resign=True)

    def test_trailing_word_cannot_be_mistaken_for_alignment_padding(self):
        self.data.extend(bytes(2))
        self.reject("turn 59: trailing bytes", resign=True)


if __name__ == "__main__":
    unittest.main()
