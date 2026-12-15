#!/usr/bin/env python3
"""Audit a menu-glass Mednafen capture; never launch the emulator.

Capture: powershell -ExecutionPolicy Bypass -File tools/emulator.ps1
    -Scenario tools/scenarios/menu-glass.json -NoAudioCapture -VideoCapture
Proof: python tools/menu_glass_proof.py RUN_OR_REPORT --coff build/game.coff

The COFF must be from the captured disc. Images and states are not atomic;
only pixels with no VDP1 pixel in either saved framebuffer are used for the
NBG1-underlay calculation. Other pixels, including actors, are not classified
as NBG1. Temporal checks use consecutive movie frames, not repeated snapshots.
Results are emulator evidence, not a hardware or human visual-acceptance claim.
"""
import argparse
import gzip
import json
from pathlib import Path

import cv2
import numpy as np

from atlas_proof import run_dir
from flight_probe import ram_words, region
from letterpress_proof import INK, MUTED, fonts, glyph_mask
from planetfall_gate import coff_symbols
from planetfall_optics import channels, film_frame, section
from terrain_proof import native, rgb555

LABELS = {
    'registry-meridian': (1, 0), 'registry-court': (1, 1),
    'registry-return': (1, 1), 'registry-choir': (1, 2),
    'registry-meridian-return': (1, 0),
    'chart-meridian': (2, 0), 'chart-court': (2, 1),
    'chart-court-next': (2, 1), 'chart-choir': (2, 2),
    'deploy': (8, 1), 'armory': (9, 1), 'armory-next': (9, 1),
    'works': (11, 1), 'works-next': (11, 1), 'field': (8, 1),
    'command': (10, 1), 'command-next': (10, 1), 'field-return': (8, 1),
    'registry-after-field': (1, 1), 'expedition': (13, 0),
    'expedition-next': (13, 0),
}
PAIRS = [('chart-court', 'chart-court-next'), ('armory', 'armory-next'),
         ('works', 'works-next'), ('command', 'command-next'),
         ('expedition', 'expedition-next')]
TEMPORAL = ('registry-court', 'chart-court', 'armory', 'works', 'command')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load(run, name, symbols):
    path = run / (name + '.mc0')
    ram = ram_words(path)
    integer = lambda addr: int.from_bytes(region(ram, addr, 4), 'big', signed=True)
    screen, fleet = integer(symbols['screen']), integer(symbols['race'])
    require((screen, fleet) == LABELS[name],
            f'{name}: screen/fleet {(screen, fleet)}, expected {LABELS[name]}')
    raw = gzip.decompress(path.read_bytes())
    v1, v2 = section(raw, b'VDP1'), section(raw, b'VDP2')
    regs = np.frombuffer(v2['RawRegs'], '<u2')
    reg = lambda addr: int(regs[addr // 2])
    vr = np.frombuffer(v2['VRAM'], '<u2')
    hud = vr[131072:262144].reshape(256, 512)[:224, :320].copy()
    ground = vr[:131072].reshape(256, 512)
    y, x = np.mgrid[:224, :320]
    base = ground[(y + (reg(0x84) & 255)) & 255,
                  (x + (reg(0x80) & 511)) & 511]
    fb = np.frombuffer(v1['&FB[0][0]'], '<u2').reshape(2, 256, 512)[:, :224, :320]
    image = cv2.imread(str(run / (name + '.png')))
    require(image is not None, f'{name}: missing snapshot')
    seen = channels(rgb555(native(image)))
    return dict(name=name, screen=screen, fleet=fleet, hud=hud, base=base,
                fb=fb, seen=seen, ccctl=reg(0xec), ccrna=reg(0x108),
                offset=reg(0x110), offset_select=reg(0x112), regs=regs)


def optical(record):
    name = record['name']
    hud, base, fb, seen = (record[k] for k in ('hud', 'base', 'fb', 'seen'))
    active = record['screen'] in (1, 2, 6, 9, 10, 11, 12, 13)
    require(bool(record['ccctl'] & 1) == active, f'{name}: NBG0 CC enable disagrees with screen')
    if active:
        require(record['ccrna'] & 31 == 1, f'{name}: NBG0 ratio is not 30:2')
    # Avoid assumptions about sprite priority, palette-coded sprites and moving actors.
    empty = np.all(fb == 0, axis=0)
    fg = channels(hud)
    ungraded8 = channels(base) * 8
    bg8 = ungraded8
    grade = np.zeros(3, dtype=int)
    if record['offset'] & 2:
        # CLOFSL selects offset B; otherwise offset A. Values are signed 9-bit.
        start = 0x11a if record['offset_select'] & 2 else 0x114
        regs = record['regs']
        grade = np.array([((int(regs[a // 2]) + 256) & 511) - 256
                          for a in (start, start + 2, start + 4)])
        bg8 = np.clip(bg8 + grade, 0, 255)
    bg = bg8 // 8
    present = (hud & 0x8000) != 0
    direct = (base & 0x8000) != 0
    eligible = empty & direct
    # Grade and blend in the native 8-bit mixer domain before RGB555 reduction.
    predicted = ((fg * 8 * 30 + bg8 * 2) // 32) // 8 if active else fg
    close = np.all(np.abs(seen - predicted) <= 1, axis=2)
    opaque = np.all(np.abs(seen - fg) <= 1, axis=2)
    distinct = np.max(np.abs(predicted - fg), axis=2) >= 2
    sample = eligible & present & (distinct if active else True)
    matched = sample & close
    outside = eligible & ~present
    unchanged = outside & np.all(np.abs(seen - bg) <= 1, axis=2)
    # Also expose the competing post-mixer offset hypothesis for diagnosis;
    # only the independently predicted per-layer model counts as a pass.
    post = np.clip((fg * 8 * 30 + ungraded8 * 2) // 32 + grade, 0, 255) // 8 if active else fg
    error = np.max(np.abs(seen - predicted), axis=2)
    post_error = np.max(np.abs(seen - post), axis=2)
    return {'eligible': int(sample.sum()), 'blend_matches': int(matched.sum()),
            'opaque_matches': int((sample & opaque).sum()),
            'blend_exact': int((sample & (error == 0)).sum()),
            'post_offset_matches': int((sample & (post_error <= 1)).sum()),
            'grade_rgb': grade.tolist(),
            'underlay_colors': int(len(np.unique(bg[matched], axis=0))),
            'outside_eligible': int(outside.sum()), 'outside_unchanged': int(unchanged.sum())}


def movie_evidence(run, records):
    """Decode overlapping capture windows once, retaining scores, not film frames."""
    names = (*TEMPORAL, 'field', 'command-next', 'field-return')
    movie = run / 'display.mov'
    video = cv2.VideoCapture(str(movie))
    require(video.isOpened(), 'missing or unreadable display.mov')
    fps, count = video.get(cv2.CAP_PROP_FPS), int(video.get(cv2.CAP_PROP_FRAME_COUNT))
    require(fps > 0 and count > 20, 'movie has no usable scanouts')
    stat = movie.stat()
    birth = getattr(stat, 'st_birthtime', stat.st_ctime)
    duration = stat.st_mtime - birth
    require(duration > 0, 'movie timestamps cannot locate capture')
    y, _ = np.mgrid[:224, :320]
    probes, windows = {}, {}
    for name in names:
        rec = records[name]
        mask = ((rec['hud'] & 0x8000) != 0) & (np.max(channels(rec['hud']), axis=2) >= 22)
        mask &= np.max(np.abs(rec['seen'] - channels(rec['hud'])), axis=2) <= 4
        mask &= ((y >= 4) & (y < 28)) | ((y >= 194) & (y < 220))
        require(mask.sum() >= 40, f'{name}: insufficient static mast/rail pixels')
        probes[name] = (mask, rec['seen'][mask])
        center = int(((run / (name + '.png')).stat().st_mtime - birth) / duration * count)
        windows[name] = (max(0, center - int(8 * fps)),
                         min(count, center + int(8 * fps) + 12), center)

    transitions = [('field', 'command'), ('command-next', 'field-return')]
    edge_probes = {}
    rectangles = {'field': [(8, 4, 120, 26), (8, 204, 158, 223)],
                  'field-return': [(8, 4, 120, 26), (8, 204, 158, 223)],
                  'command': [(38, 4, 214, 28), (162, 194, 296, 220)],
                  'command-next': [(38, 4, 214, 28), (162, 194, 296, 220)]}
    for old, new in transitions:
        a, b = records[old], records[new]
        contrast = np.max(np.abs(a['seen'] - b['seen']), axis=2) > 8
        hud_difference = ((a['hud'] & 0x8000) != (b['hud'] & 0x8000)) | (
            np.max(np.abs(channels(a['hud']) - channels(b['hud'])), axis=2) > 8)
        contrast &= hud_difference
        pair = []
        for rec in (a, b):
            group = []
            for x0, y0, x1, y1 in rectangles[rec['name']]:
                area = np.zeros((224, 320), dtype=bool)
                area[y0:y1, x0:x1] = True
                mask = area & contrast & ((rec['hud'] & 0x8000) != 0)
                mask &= np.max(channels(rec['hud']), axis=2) >= 22
                mask &= np.max(np.abs(rec['seen'] - channels(rec['hud'])), axis=2) <= 4
                require(mask.sum() >= 10, f"{old}->{new}: insufficient distinct {rec['name']} chrome")
                group.append((mask, rec['seen'][mask]))
            pair.append(group)
        edge_probes[new] = pair

    # Merge overlapping intervals; no repeated blind decoding of the same scanout.
    intervals = []
    for start, end, _ in sorted(windows.values()):
        if intervals and start <= intervals[-1][1]:
            intervals[-1] = (intervals[-1][0], max(end, intervals[-1][1]))
        else:
            intervals.append((start, end))
    rows = {name: {} for name in names}
    def score(frame, probe, tolerance):
        mask, ref = probe
        return float(np.mean(np.max(np.abs(frame[mask] - ref), axis=1) <= tolerance))
    for start, end in intervals:
        video.set(cv2.CAP_PROP_POS_FRAMES, start)
        previous = None
        for index in range(start, end):
            ok, raw = video.read()
            require(ok, f'movie missing scanout {index}')
            frame = channels(rgb555(film_frame(raw)))
            changed = 0 if previous is None else int(np.count_nonzero(np.any(frame != previous, axis=2)))
            previous = frame
            for name in names:
                lo, hi, _ = windows[name]
                if not lo <= index < hi:
                    continue
                entry = {'align': score(frame, probes[name], 2),
                         'stable': score(frame, probes[name], 4),
                         'changed': changed, 'maximum': int(frame.max())}
                if name in edge_probes:
                    entry['edge'] = [[score(frame, p, 4) for p in group]
                                     for group in edge_probes[name]]
                rows[name][index] = entry
    video.release()
    temporal = {}
    anchors = {}
    for name in names:
        _, _, center = windows[name]
        best = max(rows[name], key=lambda i: (rows[name][i]['align'], -abs(i - center)))
        require(rows[name][best]['align'] >= .95, f'{name}: cannot align snapshot to movie')
        seq = [rows[name].get(i) for i in range(best, best + 12)]
        require(all(row is not None for row in seq), f'{name}: incomplete consecutive scanouts')
        minimum = min(row['stable'] for row in seq)
        require(minimum >= .95, f'{name}: unstable mast/rail ({minimum:.3f})')
        changes = [row['changed'] for row in seq[1:]]
        anchors[name] = best
        temporal[name] = {'first_movie_frame': best, 'consecutive_scanouts': 12,
                          'static_mask_pixels': int(probes[name][0].sum()),
                          'minimum_static_fraction': minimum,
                          'changed_pixels_between_scanouts': changes,
                          'nonfrozen': any(changes)}

    edges = {}
    for old, new in transitions:
        lo,hi=anchors[old],anchors[new]
        require(lo<hi, f'{old}->{new}: movie witnesses not in order')
        first_new=None
        for index in range(lo,hi+1):
            row=rows[new][index]
            outgoing, incoming=row['edge']
            old_ok,new_ok=min(outgoing)>=.95,min(incoming)>=.95
            require(row['maximum']>4 and (old_ok or new_ok),
                    f'{old}->{new}: blank/partial at {index}: {outgoing}/{incoming}')
            if new_ok and first_new is None: first_new=index
            if first_new is not None:
                require(new_ok,f'{old}->{new}: old or incomplete HUD reappeared at {index}')
        require(first_new is not None and first_new>lo, f'{old}->{new}: did not observe both sides')
        edges[old+':'+new]=dict(last_outgoing=first_new-1,first_incoming=first_new,
                               start=lo,end=hi,scanouts_checked=hi-lo+1,blank_or_partial=0)
    return temporal, edges

def shutter_receipt(state, outgoing):
    chip=section(gzip.decompress(state.read_bytes()),b'VDP2')
    words=np.frombuffer(chip['VRAM'],'<u2')
    colors=np.frombuffer(chip['CRAM'],'<u2')
    names=words[0x78000//2:0x7c000//2].reshape(64,64,2)[:28,:40]
    y,x=np.mgrid[:224,:320]
    attr,number=names[y//8,x//8].astype(np.uint32).transpose(2,0,1)
    pair=words[number*16+(y%8)*4+(x%8)//2]
    index=(pair>>np.where(x%2,0,8))&255
    saved=np.where(index,colors[(attr&0x70)*16+index],0)
    require(np.array_equal(saved,outgoing),'indexed shutter did not retain the complete outgoing Command page')
    return saved.size


def registered_captions(records):
    body, caps = fonts()
    rows = {}
    for faction, registry, station, chart, instrument in (
        ('meridian', 'Meridian Union', 'M-01 / SURVEY', 'The Last Mile', 'SURVEY CHART'),
        ('court', 'Aurelian Court', 'A-02 / VOTIVE', 'The Broken Diadem', 'CROWN ATLAS'),
        ('choir', 'Marrow Choir', 'C-03 / CANTICLE', 'A Voice for the Deep', 'SONG MAP'),
    ):
        for page, title, badge in (('registry',registry,station), ('chart',chart,instrument)):
            record = records[page+'-'+faction]
            for x,y,w,h,caption,title_font,inks in (
                (38,4,176,28,title,True,INK), (218,7,85,22,badge,False,MUTED)
            ):
                ink = np.array(inks[record['fleet']]) // 8
                area = np.s_[y:y+h, x:x+w]
                mask = np.all(channels(record['hud'][area]) == ink, axis=2)
                yy,xx = np.where(mask)
                require(yy.size > 0, f'{caption}: empty ink')
                l,t,r,b = int(xx.min()),int(yy.min()),w-1-int(xx.max()),h-1-int(yy.max())
                require(np.array_equal(mask[t:h-b,l:w-r],glyph_mask(caption,body,caps,title_font)),
                        f'{caption}: wrong, clipped or misplaced glyph')
                require(abs(l-r)<=1 and abs(t-b)<=1, f'{caption}: off center')
                require(np.max(abs(record['seen'][area][mask]-ink))<=4, f'{caption}: missing scanout ink')
                rows[caption] = dict(margins_ltrb=[l,t,r,b], ink_pixels=int(mask.sum()))
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('run', type=Path, help='emulator run directory or report.json')
    p.add_argument('--coff', type=Path, required=True, help='COFF from captured disc')
    p.add_argument('--output', type=Path)
    a = p.parse_args()
    run = run_dir(a.run)
    symbols = coff_symbols(a.coff)
    for symbol in ('screen', 'race'):
        require(symbol in symbols, f'COFF missing {symbol}')
    # Match each state to its controller-script label before examining pixels.
    records = {name: load(run, name, symbols) for name in LABELS}
    optics = {name: optical(record) for name, record in records.items()}
    pairs = {}
    for first, second in PAIRS:
        a0, b0 = records[first]['hud'], records[second]['hud']
        central = np.s_[28:194, :]
        changed_mask = a0[central] != b0[central]
        changed = int(np.count_nonzero(changed_mask))
        visual = np.max(np.abs(records[first]['seen'][central] - records[second]['seen'][central]), axis=2) > 2
        visual &= np.max(np.abs(records[first]['seen'][central] - channels(a0[central])), axis=2) <= 4
        visual &= np.max(np.abs(records[second]['seen'][central] - channels(b0[central])), axis=2) <= 4
        visual &= ((a0[central] & 0x8000) != 0) & ((b0[central] & 0x8000) != 0)
        visible = int(np.count_nonzero(changed_mask & visual))
        require(changed >= 16 and visible >= 16,
                f'{first}/{second}: insufficient visible menu change ({changed} bitmap, {visible} scanout)')
        pairs[first + ':' + second] = {'changed_nbg0_pixels': changed, 'changed_scanout_pixels': visible}
    for name, record in records.items():
        row = optics[name]
        if record['screen'] == 8:
            require(row['eligible'] >= 100 and row['opaque_matches'] / row['eligible'] >= .95,
                    f'{name}: opaque field HUD not observed: {row}')
        else:
            require(row['blend_matches'] >= 16 and row['underlay_colors'] >= 3
                    and row['blend_matches'] > row['opaque_matches'],
                    f'{name}: insufficient intermediate-color evidence: {row}')
    temporal_results, transition = movie_evidence(run, records)
    require(any(row.get('outside_eligible', 0) >= 100 and
                row['outside_unchanged'] / row['outside_eligible'] >= .95 for row in optics.values()),
            'no sufficiently unchanged transparent NBG0 region')
    require(any(row['nonfrozen'] for row in temporal_results.values()),
            'movie evidence is frozen; no temporal stability claim possible')
    report = dict(run=str(run), coff=str(a.coff), optics=optics, selection_changes=pairs,
                  temporal=temporal_results, command_transition=transition,
                  shutter_pixels=shutter_receipt(run/'field-return.mc0',records['command-next']['hud']),
                  captions=registered_captions(records),
                  limitations=['Sprite-covered pixels excluded from optical prediction',
                               'Other screen transitions require visual inspection',
                               'No physical hardware or visual acceptance claim'])
    out = a.output or run / 'menu-glass-proof.json'
    out.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
