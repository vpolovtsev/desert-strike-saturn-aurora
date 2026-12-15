"""Measure dense formation raster coverage from a Mednafen state and movie.

Usage: python tools/formation_proof.py RUN
Writes formation-raster.json and formation-raster.png in RUN. The preview
shows the best movie frame on the left and the composed chassis on black on
the right; the comparison is limited to field rows 27 through 163.
"""
from pathlib import Path
import gzip
import json
import struct
import sys

import cv2
import numpy as np

from solstice_layout import RECORD as SURFACE
from lantern_layout import BASE, PAIRS, RECORDS, SLOTS, active_records, turn_bank
from sortie_proof import POSES, field_bank
from terrain_proof import native, rgb555
from flight_probe import load_symbols, ram_words, region


WIDTH, HEIGHT = 320, 224
FIELD_TOP, FIELD_BOTTOM = 27, 164
VRAM_SIZE = 0x80000


def signed(value):
    return value - 0x10000 if value & 0x8000 else value


def read_commands(path):
    raw = gzip.decompress(path.read_bytes())
    marker = b'\x04VRAM' + struct.pack('<I', VRAM_SIZE)
    start = raw.index(marker, raw.index(b'VDP1\0')) + len(marker)
    vram = raw[start:start + VRAM_SIZE]
    if len(vram) != VRAM_SIZE:
        raise ValueError('truncated VDP1 VRAM in state')
    commands = []
    address, stack, visited = 0, [], set()
    while True:
        if address in visited or address < 0 or address + 32 > BASE:
            raise ValueError(f'invalid or cyclic VDP1 command link at {address:#x}')
        visited.add(address)
        q = struct.unpack_from('<16H', vram, address)
        if q[0] & 0x8000:
            break
        jump = (q[0] >> 12) & 7
        if jump < 4:
            commands.append((address, q))
        action = jump & 3
        if action == 0:
            address += 32
        elif action == 1:
            address = q[1] * 8
        elif action == 2:
            stack.append(address + 32)
            address = q[1] * 8
        elif stack:
            address = stack.pop()
        else:
            raise ValueError('VDP1 return without a call')
    return vram, commands


from functools import lru_cache


@lru_cache(maxsize=1)
def source_groups(data):
    groups=field_bank(data,15)
    groups.extend(turn_bank(groups))
    return groups


def verify_installed(vram,site=35):
    """Match exactly one resident pair's active crops against source cels."""
    assets = Path(__file__).resolve().parents[1] / 'assets'
    memory = np.frombuffer(vram, dtype='<u2').astype('>u2').tobytes()
    cuts = (assets / 'field-cuts.bin').read_bytes()
    if len(cuts) != len(PAIRS) * RECORDS * 8:
        raise ValueError('wrong field crop count')
    groups = source_groups((assets / 'wing-frames.bin').read_bytes())
    if len(groups) != RECORDS:
        raise ValueError('wrong installed bearing count')
    matches = []
    for bank, pair in enumerate(PAIRS):
        valid = True
        active = set(active_records(pair))
        occupied = []
        for record, (palette, keys) in enumerate(groups):
            x, y, w, h, base, step = struct.unpack_from(
                '>4B2H', cuts, (bank * RECORDS + record) * 8)
            if record not in active:
                if any((x, y, w, h, base, step)):
                    valid = False
                    break
                continue
            address = BASE + base * 8
            end = address + 32 + POSES * step * 8
            if (not w or not h or w % 8 or x + w > 48 or y + h > 40 or len(keys) != POSES
                    or address % 32 or step * 8 < w * h // 2
                    or not any(lo <= address < end <= hi for lo, hi in SLOTS)
                    or any(address < hi and lo < end for lo, hi in occupied)):
                valid = False
                break
            occupied.append((address, end))
            if memory[address:address + 32] != palette.astype('>u2').tobytes():
                valid = False
                break
            address += 32
            for key in keys:
                tex = key[y:y+h, x:x+w]
                packed = ((tex[:, ::2] << 4) | tex[:, 1::2]).tobytes()
                if memory[address:address + step * 8] != packed.ljust(step * 8, b'\0'):
                    valid = False
                    break
                address += step * 8
            if not valid:
                break
        if valid:
            matches.append((bank, pair))
    if len(matches) != 1:
        raise ValueError(f'could not identify a unique resident fleet pair: {matches}')
    bank, pair = matches[0]
    counts = {'chassis': 0, 'specialist': 0, 'scenery': 0}
    counts['chassis'] = sum(
        32 + struct.unpack_from('>H', cuts, (bank * RECORDS + i) * 8 + 6)[0] * POSES * 8
        for i in active_records(pair))
    with (assets/'solstice-fields.bin').open('rb') as bankfile:
        bankfile.seek(site*SURFACE)
        ground=bankfile.read(SURFACE)
    if ground[:5]!=b'SOL1'+bytes((site,)):
        raise ValueError(f'missing Solstice site {site}')
    biome=ground[5]
    weather=(assets/'solstice-air.bin').read_bytes()[9216*biome:9216*(biome+1)]
    def check(address, data, label):
        if memory[address:address + len(data)] != data:
            raise ValueError(f'{label} installation differs at {address:#x}')
        counts[label] += len(data)
    ordnance = (assets / 'ordnance.bin').read_bytes()
    if len(ordnance) != 96 + (7 + 3*12)*128:
        raise ValueError('wrong ordnance atlas size')
    check(0x76000, ordnance, 'scenery')
    check(0x67000, (assets / 'charge.bin').read_bytes(), 'scenery')
    check(0x74be0, (assets / 'streaks.bin').read_bytes(), 'scenery')
    check(0x680a0, weather[:2048], 'scenery')
    check(0x77c40, weather[2048:], 'scenery')
    check(0x69a20, (assets / 'specialist-cluts.bin').read_bytes(), 'specialist')
    # Both resident animation slots must be intact authored phases. They need
    # not show the same phase: VDP1 may still be reading the previous page.
    from neutral_proof import source
    for i,(pal,poses) in enumerate(source()[:3]):
        addr=0x5c400+i*3616
        check(addr,pal.astype('>u2').tobytes(),'scenery')
        packed=(poses[:,:,::2]<<4)|poses[:,:,1::2]
        for slot in (0,1):
            start=addr+32+slot*1792
            if not any(memory[start:start+1792]==p.tobytes() for p in packed):
                raise ValueError(f'foreign landmark phase at {start:#x}')
            counts['scenery']+=1792
    props = bytearray((assets / 'biome-props.bin').read_bytes())
    for i in range(6):
        props[i*1376:i*1376+32]=ground[7488+32*i:7520+32*i]
    check(0x68a00, props[:len(props)//2], 'scenery')
    check(0x7ee00, props[len(props)//2:], 'scenery')
    return {'pair': list(pair), 'bank': bank,
            'poses': len(active_records(pair)) * POSES, 'exact_bytes': counts}


def is_body(q):
    src = q[4] * 8
    return ((q[0] & 15) in (0, 2) and q[2] in (0x88, 0x8c) and
            any(lo <= src < hi for lo, hi in SLOTS))


def horizontal_light(base, endpoints):
    """Apply one or more pairs of RGB555 endpoint values to an entire cel."""
    # All widths are even and wider than the light ramp. Nearest-integer
    # VDP1 interpolation between the first and last texel never hits a tie.
    # Calculate on the full screen-facing row before viewport clipping.
    length = base.shape[1] - 1
    x = np.arange(length + 1, dtype=np.int32)
    lit = np.zeros((len(endpoints), *base.shape), dtype=np.uint16)
    a, b = np.asarray(endpoints, dtype=np.int32).T[:, :, None, None]
    for shift in (0, 5, 10):
        left, right = (a >> shift) & 31, (b >> shift) & 31
        if np.any(abs(left - right) > length):
            raise ValueError('Gouraud range exceeds normal sprite width')
        bias = (left*(length-x) + right*x + length//2)//length - 16
        values = ((base >> shift) & 31).astype(np.int32) + bias
        lit |= np.clip(values, 0, 31).astype(np.uint16) << shift
    return lit


def chassis_colors(vram, q, indices):
    """Resolve normal 4bpp bodies, including the horizontal light from weather.inc."""
    palette = np.frombuffer(vram, dtype='<u2', count=16, offset=q[3]*8) & 32767
    base = palette[indices]
    if not q[2] & 4:
        return base
    a, b, c, d = struct.unpack_from('<4H', vram, q[14]*8)
    if a != d or b != c:
        raise ValueError('expected a horizontal chassis Gouraud table')
    return horizontal_light(base, [(a, b)])[0]


def texture(vram, q):
    width, height = ((q[5] >> 8) & 63) * 8, q[5] & 255
    source = q[4] * 8
    size = width * height // 2
    if not width or not height or source + size > VRAM_SIZE:
        raise ValueError('invalid VDP1 texture')
    if (q[2] & 0x38) not in (0,8) or not q[2] & 0x80:  # 4bpp bank or CLUT
        raise ValueError(f'unsupported VDP1 texture mode {q[2]:#x}')
    words = np.frombuffer(vram, dtype='<u2', count=size // 2, offset=source)
    data = words.astype('>u2').view(np.uint8)
    indices = np.empty(size * 2, dtype=np.uint8)
    indices[0::2], indices[1::2] = data >> 4, data & 15
    indices = indices.reshape(height, width)
    if q[0] & 0x10:
        indices = indices[:, ::-1]
    if q[0] & 0x20:
        indices = indices[::-1, :]
    return indices


def compose(vram, commands):
    """Predict normal chassis pixels, removing only later primitive coverage."""
    colors = np.zeros((HEIGHT, WIDTH), dtype=np.uint16)
    owners = np.full((HEIGHT, WIDTH), -1, dtype=np.int32)
    normal, halves, crests = [], [], [0, 0]
    on_screen, visible_halves = 0, set()
    local = (0, 0)
    clip = (0, 0, WIDTH - 1, HEIGHT - 1)
    for number, (address, q) in enumerate(commands):
        op = q[0] & 15
        if op == 10:
            local = signed(q[6]), signed(q[7])
            continue
        if op == 9:
            clip = (0, 0, min(WIDTH - 1, q[10]), min(HEIGHT - 1, q[11]))
            continue
        if op == 8:
            continue
        if op not in (0, 1, 2, 4, 5, 6):
            raise ValueError(f'unsupported VDP1 primitive {op} at {address:#x}')
        if q[2] & 0x600:
            raise ValueError(f'user clipping not supported at {address:#x}')
        body = is_body(q)
        if body and op == 0:
            normal.append(number)
        if body and op == 2:
            halves.append(number)
        if op == 0 and q[4] * 8 in (0x75ec0, 0x75f00):
            crests[(q[4] * 8 - 0x75ec0) // 0x40] += 1
        points = np.array([(signed(q[i]) + local[0], signed(q[i+1]) + local[1])
                           for i in (6, 8, 10, 12)], dtype=np.int32)
        if body and op == 2:
            if (points[:, 0].max() >= clip[0] and points[:, 0].min() <= clip[2] and
                    points[:, 1].max() >= clip[1] and points[:, 1].min() <= clip[3]):
                visible_halves.add(number)
        x, y = points[0]
        if op == 0:
            indices = texture(vram, q)
            height, width = indices.shape
            x0, y0 = max(clip[0], x), max(clip[1], y)
            x1, y1 = min(clip[2] + 1, x + width), min(clip[3] + 1, y + height)
            if x0 >= x1 or y0 >= y1:
                continue
            crop = indices[y0-y:y1-y, x0-x:x1-x]
            opaque = np.ones(crop.shape, dtype=bool) if q[2] & 0x40 else crop != 0
            owner_view = owners[y0:y1, x0:x1]
            owner_view[opaque] = -1
            if body:
                on_screen += 1
                clut = q[3] * 8
                if clut + 32 > VRAM_SIZE:
                    raise ValueError('chassis CLUT outside VDP1 VRAM')
                lit = chassis_colors(vram, q, indices)[y0-y:y1-y, x0-x:x1-x]
                colors[y0:y1, x0:x1][opaque] = lit[opaque]
                owner_view[opaque] = number
            continue
        # Rasterize the actual polygon or the opaque warped texture, rather
        # than masking a bounding rectangle. One pixel dilation covers VDP1
        # edge rounding differences without throwing away whole overlaps.
        covering = np.zeros((HEIGHT, WIDTH), dtype=np.uint8)
        if op in (1, 2):
            indices = texture(vram, q)
            h, w = indices.shape
            if op == 1:
                points = np.array([points[0], (points[2, 0], points[0, 1]),
                                   points[2], (points[0, 0], points[2, 1])], np.int32)
            src = np.float32([[0, 0], [w-1, 0], [w-1, h-1], [0, h-1]])
            transform = cv2.getPerspectiveTransform(src, points.astype(np.float32))
            opacity = np.ones_like(indices) if q[2] & 0x40 else (indices != 0).astype(np.uint8)
            covering = cv2.warpPerspective(opacity, transform, (WIDTH, HEIGHT),
                                           flags=cv2.INTER_NEAREST)
        elif op == 4:
            cv2.fillPoly(covering, [points], 1)
        else:
            cv2.polylines(covering, [points if op == 5 else points[:2]],
                          op == 5, 1, 1)
        covering = cv2.dilate(covering, np.ones((3, 3), np.uint8))
        covering[:clip[1], :] = covering[clip[3]+1:, :] = 0
        covering[:, :clip[0]] = covering[:, clip[2]+1:] = 0
        owners[covering != 0] = -1
    if len(halves) % 2:
        raise ValueError('unpaired idle body half')
    for a, b in zip(halves[::2], halves[1::2]):
        upper, lower = commands[a][1], commands[b][1]
        width = ((upper[5] >> 8) & 63) * 8
        if (b != a + 1 or upper[3] != lower[3] or
                upper[0] & 0x30 != lower[0] & 0x30 or
                upper[5] >> 8 != lower[5] >> 8 or
                lower[4] * 8 != upper[4] * 8 + width * (upper[5] & 255) // 2 or
                upper[10:14] != (lower[8], lower[9], lower[6], lower[7])):
            raise ValueError(f'invalid idle body pair at commands {a}, {b}')
    idle_on_screen = sum(a in visible_halves or b in visible_halves
                         for a, b in zip(halves[::2], halves[1::2]))
    return colors, owners, normal, halves, crests, on_screen, idle_on_screen


def best_frame(path, snapshot, colors, owners):
    mask = owners >= 0
    mask[:FIELD_TOP] = False
    mask[FIELD_BOTTOM:] = False
    expected = int(mask.sum())
    if not expected:
        raise ValueError('no predicted visible chassis pixels in field')
    video = cv2.VideoCapture(str(path))
    if not video.isOpened():
        raise ValueError(f'cannot open movie {path}')
    first, last = max(0, snapshot - 8), snapshot + 90
    video.set(cv2.CAP_PROP_POS_FRAMES, first)
    best = None
    try:
        for frame_number in range(first, last + 1):
            ok, raw = video.read()
            if not ok:
                break
            frame = native(raw)
            matches = (rgb555(frame) == colors) & mask
            count = int(matches.sum())
            if best is None or count > best[0]:
                best = (count, frame_number, frame, matches)
    finally:
        video.release()
    if best is None:
        raise ValueError(f'no movie frames in requested range {first}..{last}')
    return best, mask, expected, (first, last)


def snapshot_frame(run):
    ref=native(cv2.imread(str(run/'02-dense-engagement.png')))[FIELD_TOP:FIELD_BOTTOM:4,::4]
    video=cv2.VideoCapture(str(run/'display.mov'))
    try:
        for index in range(int(video.get(cv2.CAP_PROP_FRAME_COUNT))):
            ok,frame=video.read()
            if not ok:break
            if np.array_equal(native(frame)[FIELD_TOP:FIELD_BOTTOM:4,::4],ref):return index
    finally:
        video.release()
    raise ValueError('engagement snapshot not found in lossless recording')


def formation_state(run):
    # The map must come from the same release as the captured CUE.
    metadata = json.loads((run / 'report.json').read_text(encoding='utf-8-sig'))
    cue = Path(metadata['cue'])
    symbols = load_symbols(cue)
    state = run / '02-dense-engagement.mc0'
    game = region(ram_words(state), symbols['game'], 3232)
    deployed = list(struct.unpack_from('>2i', game, 96))
    locale = struct.unpack_from('>i', game, 44)[0]
    if locale not in range(3):
        raise ValueError(f'invalid theater {locale}; check release map')
    if any(n < 0 or n > 40 for n in deployed):
        raise ValueError(f'invalid deployed counts {deployed}; check release map')
    live = [sum(struct.unpack_from('>h', game, 264 + 36 * (side * 40 + i) + 20)[0] > 0
                for i in range(deployed[side])) for side in range(2)]
    return {'deployed': deployed, 'live': live, 'locale': locale,
            'killed': [deployed[i] - live[i] for i in range(2)],
            'link_map': str(cue.with_suffix('.map'))}


def main(run):
    snapshot=snapshot_frame(run)
    vram, commands = read_commands(run / '02-dense-engagement.mc0')
    colors, owners, normal, halves, crests, on_screen, idle_on_screen = compose(vram, commands)
    state = formation_state(run)
    (matched, frame_number, frame, matches), mask, expected, window = best_frame(
        run / 'display.mov', snapshot, colors, owners)
    units = []
    for unit in normal:
        visible = mask & (owners == unit)
        samples = int(visible.sum())
        if samples >= 8:
            hits = int(np.count_nonzero(matches & visible))
            units.append({'command': unit, 'predicted_visible_pixels': samples,
                          'matched': hits, 'coverage': hits / samples})
    coverage = matched / expected
    report = {
        'snapshot_frame': snapshot, 'search_frames_inclusive': list(window),
        'installed': verify_installed(vram, 33+state['locale']),
        'best_frame': frame_number, 'game_state': state,
        'crest_commands_by_side': crests,
        'normal_body_commands': len(normal), 'idle_half_commands': len(halves),
        'idle_bodies': len(halves) // 2,
        'submitted_bodies': len(normal) + len(halves) // 2,
        'on_screen_bodies': on_screen + idle_on_screen,
        'offscreen_submitted_bodies': len(normal) + len(halves) // 2 - on_screen - idle_on_screen,
        'field_rows': [FIELD_TOP, FIELD_BOTTOM],
        'expected_visible_color_pixels': expected, 'matched': matched,
        'coverage': coverage, 'units_with_at_least_8_visible_pixels': len(units),
        'units': units,
    }
    # Saturn RGB555 has red in the low bits; OpenCV images are BGR.
    preview = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)
    for channel, shift in enumerate((10, 5, 0)):
        component = ((colors >> shift) & 31).astype(np.uint8)
        preview[:, :, channel] = (component << 3) | (component >> 2)
    preview[~mask] = 0
    if not cv2.imwrite(str(run / 'formation-raster.png'), np.hstack((frame, preview))):
        raise ValueError('could not write formation-raster.png')
    text = json.dumps(report, indent=2)
    (run / 'formation-raster.json').write_text(text + '\n')
    print(json.dumps({k:v for k,v in report.items() if k!='units'},indent=2))
    if (state['deployed'] != [40, 40] or state['live'] != [40, 40] or
            crests != state['live'] or len(normal) + len(halves) // 2 != sum(crests) or
            on_screen + idle_on_screen != sum(crests) or
            expected < 5000 or len(units) < 55 or coverage < 0.94):
        raise SystemExit('dense body, crest, compared area, or raster coverage failed')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('usage: python tools/formation_proof.py RUN')
    main(Path(sys.argv[1]).resolve())
