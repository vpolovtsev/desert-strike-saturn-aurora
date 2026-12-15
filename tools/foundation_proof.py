"""Check registered foundation shadows against Mednafen state and native scanout.

Usage: python tools/foundation_proof.py RUN --output REPORT [--ruins RUN]
RUN may be an emulator result JSON or its capture directory. Snapshots and states
are independently timed; framebuffer selection uses opaque body pixels only.
"""
import argparse
import gzip
import json
import re
from pathlib import Path

import cv2
import numpy as np

from atlas_proof import run_dir
from formation_proof import chassis_colors, read_commands, texture
from planetfall_optics import channels, section
from terrain_proof import native, rgb555

ROOT = Path(__file__).resolve().parents[1]
CLUT, TEX, LIMIT = 0x79840, 0x79860, 0x7b500
CODES = (0, 0x5a81, 0x4a81, 0x5281, 0x6281)
WEIGHTS = {1: 11, 2: 17, 3: 5, 4: 24}
INK_WEIGHT = tuple(WEIGHTS[(code >> 11) & 7] for code in CODES[1:])


def require(condition, message):
    if not condition:
        raise ValueError(message)


def signed(n):
    return n - 65536 if n & 0x8000 else n


def atlas():
    text = (ROOT / 'foundation_shadows.inc').read_text(encoding='utf-8')
    records = re.search(r'foundationCel\s*\[\s*42\s*\]\s*=\s*\{(.*?)\};', text, re.S)
    words = re.search(r'foundationWords\s*\[\s*\]\s*=\s*\{(.*?)\};', text, re.S)
    require(records is not None and words is not None, 'missing foundation atlas declarations')
    rows = [tuple(map(int, row)) for row in re.findall(
        r'\{\s*(-?\d+)\s*,\s*(-?\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\}', records.group(1))]
    values = [int(v, 0) for v in re.findall(r'0x[0-9a-fA-F]+|\b\d+\b', words.group(1))]
    require(len(rows) == 42 and values and TEX + 2 * len(values) <= LIMIT,
            'invalid foundation atlas size or record count')
    for x, y, w, h, word in rows:
        require(w > 0 and w % 8 == 0 and h > 0 and word % 4 == 0 and
                word + w * h // 4 <= len(values), 'invalid foundation cel bounds/alignment')
    return rows, np.array(values, dtype=np.uint16)


def body_info(q):
    if q[0] & 15 != 0:
        return None
    src = q[4] * 8
    size = (((q[5] >> 8) & 63) * 8, q[5] & 255)
    if size == (56, 48):
        for race in range(3):
            for tier in range(3):
                for pose in range(3):
                    if src == 0x6a000 + 4064 * (race * 3 + tier) + 32 + 1344 * pose:
                        side = int(bool(q[0] & 0x10))
                        return ((race * 3 + tier) * 4 + side * 2 + (pose == 2),
                                -28, -44, 'fort', race, pose == 2)
    if size == (56, 64):
        for locale in range(3):
            for pose in range(2):
                if src == 0x5c400 + 3616 * locale + 32 + 1792 * pose:
                    return (36 + locale, -28, -56, 'shore', locale, False)
    if size == (32, 32):
        for locale in range(3):
            for pose in range(4):
                if src == 0x72ee0 + 2144 * locale + 96 + 512 * pose:
                    return (39 + locale, -16, -26, 'relay', locale, False)
    return None


def paint(mask, x, y, image):
    h, w = image.shape
    x0, y0, x1, y1 = max(0, x), max(0, y), min(320, x + w), min(224, y + h)
    if x0 < x1 and y0 < y1:
        mask[y0:y1, x0:x1] |= image[y0-y:y1-y, x0-x:x1-x]


def inspect(run, label, rows, words):
    state = run / (label + '.mc0')
    vram, commands = read_commands(state)
    raw = gzip.decompress(state.read_bytes())
    v1, v2 = section(raw, b'VDP1'), section(raw, b'VDP2')
    resident = np.frombuffer(vram, '<u2')
    require(np.array_equal(resident[TEX//2:TEX//2+len(words)], words), label + ': atlas VRAM differs')
    require(tuple(resident[CLUT//2:CLUT//2+5]) == CODES, label + ': foundation CLUT differs')
    regs = np.frombuffer(v2['RawRegs'], '<u2')
    reg = lambda a: int(regs[a//2])
    expected_weights = {i: 31 - ((reg(0x100 + (i & ~1)) >> (8 * (i & 1))) & 31) for i in WEIGHTS}
    require(expected_weights == WEIGHTS and reg(0xe0) & 0x3f == 0x20 and
            reg(0xec) & 64 and reg(0xf0) & 0x707 == 0x304,
            label + ': sprite mixer configuration differs')
    cram = np.frombuffer(v2['CRAM'], '<u2')
    require(int(cram[0x281]) & 0x7fff == (1 | 2 << 5 | 4 << 10), label + ': ink CRAM differs')
    vr = np.frombuffer(v2['VRAM'], '<u2')
    yy, xx = np.mgrid[:224, :320]
    ground = vr[:131072].reshape(256, 512)[(yy + (reg(0x84) & 255)) & 255,
                                                   (xx + (reg(0x80) & 511)) & 511]
    hud = vr[131072:262144].reshape(256, 512)[:224, :320]
    bg = channels(ground) * 8
    if reg(0x110) & 2:
        start = 0x11a if reg(0x112) & 2 else 0x114
        grade = np.array([((reg(a) + 256) & 511) - 256 for a in (start, start+2, start+4)])
        bg = np.clip(bg + grade, 0, 255)
    fb = np.frombuffer(v1['&FB[0][0]'], '<u2').reshape(2, 256, 512)[:, :224, :320]
    image = cv2.imread(str(run / (label + '.png')))
    require(image is not None, label + ': missing snapshot')
    seen = channels(rgb555(native(image)))
    eligible = ((hud & 0x8000) == 0) & ((ground & 0x8000) != 0)

    bodies, shadows = [], []
    for address, q in commands:
        info = body_info(q)
        if info is not None:
            bodies.append((address, q, info))
        src = q[4] * 8
        if TEX <= src < LIMIT:
            require(q[0] & 0x3f == 1 and q[2] == 0x88 and q[3] * 8 == CLUT,
                    f'{label}: malformed foundation command at {address:#x}')
            matches = [i for i, (_, _, w, h, word) in enumerate(rows)
                       if src == TEX + word * 2 and q[5] == ((w // 8) << 8) | h]
            require(matches, f'{label}: unknown foundation texture at {src:#x}')
            w, h = rows[matches[0]][2:4]
            require(signed(q[10]) == signed(q[6]) + 2*w - 1 and
                    signed(q[11]) == signed(q[7]) + 2*h - 1,
                    f'{label}: malformed foundation scaling')
            shadows.append((address, q, matches))

    registered = []
    for address, q, matches in shadows:
        for body_address, b, info in bodies:
            index, bx, by, kind, race, ruin = info
            if index not in matches:
                continue
            x, y, _, _, _ = rows[index]
            if signed(q[6]) == signed(b[6]) - bx + x and signed(q[7]) == signed(b[7]) - by + y:
                registered.append((q, b, info))
                break
    require(registered, label + ': no foundation registered to an actual body')
    kinds = {info[3] for _, _, info in registered}
    by_kind = {kind: [np.zeros((224,320),bool) for _ in INK_WEIGHT] for kind in kinds}
    shade_masks = {i: np.zeros((224, 320), dtype=bool) for i in range(1, 5)}
    ruin_masks = {i: np.zeros((224, 320), dtype=bool) for i in range(1, 5)}
    cross_masks = {i: np.zeros((224, 320), dtype=bool) for i in range(1, 5)}
    body_expected = np.zeros((224, 320), dtype=np.uint16)
    core_expected = np.zeros_like(body_expected)
    for q, b, info in registered:
        indices = texture(vram, q)
        require(np.all(indices <= 4), label + ': foundation uses invalid ink index')
        for i in range(1, 5):
            scaled = np.repeat(np.repeat(indices == i, 2, axis=0), 2, axis=1)
            paint(shade_masks[i], signed(q[6]) + 160, signed(q[7]) + 112, scaled)
            paint(by_kind[info[3]][i-1], signed(q[6])+160, signed(q[7])+112, scaled)
            if info[5]:
                paint(ruin_masks[i], signed(q[6]) + 160, signed(q[7]) + 112, scaled)
            locale = label.split('-')[0]
            if (info[3] == 'fort' and locale in ('mesa', 'vault', 'fen') and
                    info[4] != ('mesa', 'vault', 'fen').index(locale)):
                paint(cross_masks[i], signed(q[6]) + 160, signed(q[7]) + 112, scaled)
        pixels = texture(vram, b)
        palette_addr = b[3] * 8
        require(palette_addr + 32 <= len(vram), label + ': body CLUT outside VRAM')
        palette = resident[palette_addr//2:palette_addr//2+16]
        # Lantern's VDP1 field light is interpolated in screen-facing
        # coordinates before clipping. Preserve the CLUT opacity bit.
        colors = chassis_colors(vram, b, pixels) | (palette[pixels] & 0x8000)
        x, y = signed(b[6]) + 160, signed(b[7]) + 112
        h, w = pixels.shape
        x0, y0, x1, y1 = max(0, x), max(0, y), min(320, x+w), min(224, y+h)
        if x0 < x1 and y0 < y1:
            src = colors[y0-y:y1-y, x0-x:x1-x]
            dest = body_expected[y0:y1, x0:x1]
            np.copyto(dest, src, where=(src & 0x8000) != 0)
            if info[3]=='fort' and info[0]//4%3==2:
                np.copyto(core_expected[y0:y1,x0:x1],src,where=(src&0x8000)!=0)
    body_mask = eligible & ((body_expected & 0x8000) != 0)
    body_seen = np.all(np.abs(channels(body_expected) - seen) <= 1, axis=2)
    scores = [int(np.sum(body_mask & (f == body_expected) & body_seen)) for f in fb]
    phase = int(np.argmax(scores))
    require(scores[phase] >= 8, label + ': insufficient actual body CLUT scanout alignment')
    f = fb[phase]
    core_hits = int(np.sum(eligible & ((core_expected&0x8000)!=0) & (f==core_expected) &
                           np.all(np.abs(channels(core_expected)-seen)<=1,axis=2)))
    matches, ruins, cross_matches = {}, {}, {}
    ink = channels(np.array([cram[0x281]], dtype=np.uint16))[0] * 8
    visible = {kind: 0 for kind in kinds}
    samples = {}
    for i, top in enumerate(INK_WEIGHT, 1):
        pred = ((ink * top + bg * (32-top)) // 32) // 8
        dark = np.max(bg // 8 - pred, axis=2) >= 2
        close = np.all(np.abs(seen - pred) <= 1, axis=2)
        hit = eligible & (f == CODES[i]) & dark & close
        hit &= np.max(np.abs(seen - bg//8), axis=2) >= 2
        samples[str(i)] = int(np.sum(eligible & (f==CODES[i]) & dark & shade_masks[i]))
        for kind in kinds:
            visible[kind] += int(np.sum(hit & by_kind[kind][i-1]))
        matches[str(i)] = int(np.sum(hit & shade_masks[i]))
        ruins[str(i)] = int(np.sum(hit & ruin_masks[i]))
        cross_matches[str(i)] = int(np.sum(hit & cross_masks[i]))
    return {'label': label, 'registered': len(registered),
            'registered_ruins': sum(int(info[5]) for _, _, info in registered),
            'core_body_matches': core_hits,
            'visible_by_kind': visible, 'distinguishable_candidates': samples,
            'registered_indices': [info[0] for _,_,info in registered],
            'cross_fleet': sum(int(info[3] == 'fort' and info[4] != ('mesa', 'vault', 'fen').index(label.split('-')[0]))
                               for _, _, info in registered) if label.split('-')[0] in ('mesa', 'vault', 'fen') else 0,
            'body_matches': scores[phase], 'framebuffer': phase,
            'blend_matches': matches, 'ruin_blend_matches': ruins,
            'cross_fleet_blend_matches': cross_matches}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('--ruins', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    rows, words = atlas()
    run = run_dir(args.run)
    records = [inspect(run, f'{locale}-{view}', rows, words)
               for locale in ('mesa', 'vault', 'fen') for view in ('home', 'mid', 'enemy')]
    for r in records:
        kind = 'relay' if r['label'].endswith('-mid') else 'fort'
        require(r['visible_by_kind'].get(kind,0) >= 8, f"{r['label']}: insufficient {kind} scanout")
        if kind=='fort':
            side=int(r['label'].endswith('-enemy'))
            tiers={i//4%3 for i in r['registered_indices'] if i<36 and (i//2)%2==side}
            require(tiers=={0,1,2}, f"{r['label']}: missing a sentry, battery or core body over its foundation")
            require(r['core_body_matches']>=32, f"{r['label']}: core did not reach native scanout")
    for i in range(3):
        subset=records[3*i:3*i+3]
        for expected in (36+i,39+i):
            require(any(expected in r['registered_indices'] for r in subset),
                    f'{subset[0]["label"]}: missing shore or uplink registration')
        require(sum(r['visible_by_kind'].get('shore',0) for r in subset)>=8,
                f'{subset[0]["label"]}: no actual shore foundation in scanout')
    for side in (0,1):
        require({index//12 for r in records for index in r['registered_indices']
                 if index<36 and index//2%2==side}=={0,1,2},'incomplete fleet/side coverage')
    cross = [r for r in records if r['cross_fleet']]
    require(sum(sum(r['cross_fleet_blend_matches'].values()) for r in cross) >= 8,
            'cross-fleet: insufficient registered and exposed scanout')
    for i, weight in enumerate(INK_WEIGHT, 1):
        require(sum(r['blend_matches'][str(i)] for r in records) >= 4,
                f'weight {weight}/32: insufficient exposed blended pixels')
    ruin_records = []
    if args.ruins:
        ruin_run = run_dir(args.ruins)
        ruin_records = [inspect(ruin_run, label, rows, words) for label in ('ruins-home', 'ruins-enemy')]
        require(sum(r['registered_ruins'] for r in ruin_records) >= 1 and
                sum(sum(r['ruin_blend_matches'].values()) for r in ruin_records) >= 8,
                'ruins: no registered ruin with exposed blended shade')
    report = {'run': str(run), 'captures': records, 'ruins': ruin_records}
    if args.ruins:
        report['ruin_run'] = str(ruin_run)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(f"foundation: {sum(r['registered'] for r in records)} registered, "
          f"{sum(sum(r['blend_matches'].values()) for r in records)} blended, "
          f"{sum(r['body_matches'] for r in records)} body pixels; "
          f"{sum(sum(r['ruin_blend_matches'].values()) for r in ruin_records)} ruin pixels")


if __name__ == '__main__':
    main()
