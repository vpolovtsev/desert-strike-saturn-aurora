"""Audit a paused firefight: missile state, registered actors and their contribution through glass.

Record field-before, hold-a, hold-b, hold-c and resumed (state + PNG). Change
command selection between a and b, leave it untouched between b and c.
"""
import argparse
import gzip
import json
from pathlib import Path

import cv2
import numpy as np

from atlas_proof import run_dir
from flight_probe import ram_words, region
from formation_proof import is_body, read_commands
from planetfall_gate import coff_symbols
from planetfall_optics import channels, section
from terrain_proof import native, rgb555


def audit(run, coff):
    symbols = coff_symbols(coff)
    snapshots, planes = {}, []
    for label in ('field-before', 'hold-a', 'hold-b', 'hold-c', 'resumed'):
        path = run / (label + '.mc0')
        ram = ram_words(path)
        get = lambda name, size: region(ram, symbols[name], size)
        game, fx = get('game', 3392), get('effects', 64 * 18)
        tick = int.from_bytes(game[60:64], 'big')
        scene = int.from_bytes(get('screen', 4), 'big')
        if scene != (10 if label.startswith('hold') else 8):
            raise ValueError(f'{label}: wrong scene {scene}')
        snapshots[label] = game, fx, tick
        if label.startswith('hold'):
            chip = section(gzip.decompress(path.read_bytes()), b'VDP1')
            buffers = np.frombuffer(chip['&FB[0][0]'], '<u2').reshape(2,256,512)[:,:224,:320]
            # At VBlank one buffer may already be erased. Require the same
            # populated world in three captures, irrespective of buffer parity.
            planes.append({b.tobytes() for b in buffers if np.any(b&0x8000)})
    game, fx, tick = snapshots['hold-a']
    if not snapshots['field-before'][2] < tick < snapshots['resumed'][2]:
        raise ValueError('no live advance on both sides of pause')
    if not any(fx[14::18]) or any(snapshots[k] != (game, fx, tick) for k in ('hold-b', 'hold-c')):
        raise ValueError('fixture had no ordnance or the battle advanced behind the menu')

    state = run/'hold-c.mc0'; raw = gzip.decompress(state.read_bytes())
    v2 = section(raw, b'VDP2')
    vr = np.frombuffer(v2['VRAM'], '<u2').reshape(2, 256, 512)
    reg = np.frombuffer(v2['RawRegs'], '<u2')
    y, x = np.mgrid[:224,:320]; hud = vr[1,:224,:320]
    base = channels(vr[0,(y+int(reg[0x84//2]))&255,(x+int(reg[0x80//2]))&511])
    paper = channels(hud)
    common=set.intersection(*planes)
    if not common: raise ValueError('no persistent world raster across three paused states')
    world=np.frombuffer(max(common,key=lambda b: np.count_nonzero(np.frombuffer(b,'<u2'))),'<u2').reshape(224,320)
    if not int(reg[0xec//2])&1 or int(reg[0x108//2])&31 != 1:
        raise ValueError('Command blend is not 30/32 over the field')
    actor=channels(world); through=(30*paper+2*actor)//32
    floor_only = (30*paper+2*base)//32
    visible = ((hud&0x8000)!=0) & ((world&0x8000)!=0)
    # A 2/32 contribution usually shifts only one RGB555 level. Test
    # exact colors on pixels which neither opaque paper nor the terrain
    # below it could explain. Honor terrain-only color offset on NBG1.
    if int(reg[0x110//2])&2:
        start=0x11a if int(reg[0x112//2])&2 else 0x114
        grade=np.array([((int(reg[a//2])+256)&511)-256 for a in (start,start+2,start+4)])
        floor_only=(30*paper*8+2*np.clip(8*base+grade,0,255))//256
    visible &= np.any(through!=floor_only,axis=2) & np.any(through!=paper,axis=2)
    def scan(label): return rgb555(native(cv2.imread(str(run/(label+'.png')))))
    seen = scan('hold-c'); exact = int(np.sum(visible & np.all(channels(seen)==through,axis=2)))
    if visible.sum()<100 or exact<visible.sum()*.98: raise ValueError(f'actors not seen through panel: {exact}/{visible.sum()}')
    if not np.array_equal(seen,scan('hold-b')): raise ValueError('untouched command changed at native scanout')
    bodies=sum(is_body(q) for _,q in read_commands(state)[1]); live=sum(bool(k) for k in fx[14::18])
    if not bodies: raise ValueError('no unit body submitted under the glass')
    return dict(run=str(run),held_tick=tick,resumed_tick=snapshots['resumed'][2],active_effects=live,
                body_submissions=bodies,registered_sprite_matches=exact,distinguishable=int(visible.sum()),
                unchanged_native_pixels=seen.size,match_bytes=len(game),effect_bytes=len(fx))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('run',type=Path);p.add_argument('coff',type=Path)
    a=p.parse_args();print(json.dumps(audit(run_dir(a.run), a.coff),indent=2))
