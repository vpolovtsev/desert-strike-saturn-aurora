"""Archive the exact mixed-mode payload referenced by a built CUE."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import zipfile


def members(cue: Path):
    names = re.findall(r'^FILE "([^"]+)" (?:BINARY|WAVE)$', cue.read_text(encoding='ascii'), re.M)
    files = [cue.name, *names]
    if (not names or any(Path(n).name != n or n == '..' for n in names)
            or len({n.casefold() for n in files}) != len(files)):
        raise ValueError('CUE must contain distinct sibling payloads')
    return files


def package(cue: Path, archive: Path):
    files = members(cue)
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for name in files:
            z.write(cue.parent / name, name)
    with zipfile.ZipFile(archive) as z:
        bad = z.testzip()
        if bad:
            raise ValueError(f'archive CRC failed: {bad}')
        print(f'{archive}: {len(z.namelist())} entries, {archive.stat().st_size:,} bytes')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def stage(cue: Path, archive: Path, qa: Path):
    """Extract the play copy and keep symbols beside it for read-only checks."""
    disc = qa / 'disc'
    if disc.resolve() == cue.parent.resolve():
        raise ValueError('Use a separate QA folder for the extracted disc')
    files = members(cue)
    with zipfile.ZipFile(archive) as z:
        if z.namelist() != files:
            raise ValueError('Archive does not match this CUE')
        disc.mkdir(parents=True, exist_ok=True)
        z.extractall(disc)
    hashes = {n: digest(disc / n) for n in files}
    for name, value in hashes.items():
        if value != digest(cue.parent / name):
            raise ValueError('Extracted payload differs from build: ' + name)
    for suffix in ('.map', '.coff'):
        shutil.copy2(cue.with_suffix(suffix), disc)
    proof = dict(file=str(archive), sha256=digest(archive), bytes=archive.stat().st_size,
                 members=hashes, matching=True)
    (qa / 'release.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
    print(f'{disc / cue.name} verified, archive SHA256 {proof["sha256"]}')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cue', type=Path)
    p.add_argument('archive', type=Path)
    p.add_argument('--stage', type=Path, help='also prepare a QA directory with disc and release.json')
    a = p.parse_args()
    package(a.cue, a.archive)
    if a.stage:
        stage(a.cue, a.archive, a.stage)
