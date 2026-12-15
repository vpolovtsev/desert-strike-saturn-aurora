"""Check the local review copy against its CUE without a Saturn toolchain."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from tools import package_disc


class MixedModeArchive(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.cue = root / 'game.cue'
        self.cue.write_text('FILE "game.iso" BINARY\nFILE "theme.wav" WAVE\n')
        self.wav = root / 'theme.wav'
        self.wav.write_bytes(b'RIFF')
        self.cue.with_suffix('.iso').write_bytes(b'disc')
        for suffix in ('.coff', '.map'):
            self.cue.with_suffix(suffix).write_bytes(b'symbols')
        self.archive = root / 'game.zip'
        self.qa = root / 'qa'

    def test_payload_and_analysis_inputs(self):
        package_disc.package(self.cue, self.archive)
        package_disc.stage(self.cue, self.archive, self.qa)
        with zipfile.ZipFile(self.archive) as z:
            self.assertEqual(z.namelist(), ['game.cue', 'game.iso', 'theme.wav'])
        self.assertEqual((self.qa / 'disc/game.coff').read_bytes(), b'symbols')
        manifest = json.loads((self.qa / 'release.json').read_text())
        self.assertEqual(manifest['sha256'], hashlib.sha256(self.archive.read_bytes()).hexdigest())
        self.assertEqual(manifest['members']['theme.wav'], hashlib.sha256(b'RIFF').hexdigest())

    def test_replaced_track_rejected(self):
        package_disc.package(self.cue, self.archive)
        self.wav.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'theme.wav'):
            package_disc.stage(self.cue, self.archive, self.qa)
        self.assertFalse((self.qa / 'release.json').exists())

    def test_cue_cannot_alias_itself_or_repeat_a_track(self):
        for name in ('game.cue', 'THEME.wav', '../data.wav'):
            with self.subTest(name=name):
                self.cue.write_text(f'FILE "theme.wav" WAVE\nFILE "{name}" WAVE\n')
                with self.assertRaisesRegex(ValueError, 'distinct sibling'):
                    package_disc.package(self.cue, self.archive)
