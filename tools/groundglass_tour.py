#!/usr/bin/env python3
"""Groundglass controller tour and capture audit.

The pilot is an isolated all-clear QA fixture, not evidence of earned wins.
Generate a scenario with `scenario`, seed a new save directory with `seed`,
and audit completed emulator runs with `proof`. No game state is injected.
"""
import argparse
import gzip
import json
import re
import shutil
import struct
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

import flight_probe
import flight_recovery
import groundglass_ground
import living_relief_proof
import qa_backup
from terrain_proof import native, rgb555

ROOT = Path(__file__).resolve().parents[1]
BASE, GROUP, SIZE = 0x77c20, 7200, 21600
VERSION = 0x53470003


def require(condition, message):
    if not condition:
        raise ValueError(message)


def scenario(expeditions=False):
    steps = [{'wait_ms': 18000, 'key': 'START'}]
    def key(name, delay=180):
        steps.append({'wait_ms': delay, 'key': name})
    for fleet in range(3):
        if fleet:
            key('RIGHT',1000)
        key('START',1000)  # registry to chart; seeded all-clear starts at port 0
        for port in range(8):
            if port:
                key('RIGHT',750)
            key('A',900)
            steps.append({'fly':'arrival'})
            brief = f'd{fleet}-{port}'
            steps.append({'wait_ms': 850, 'state': brief, 'capture': brief})
            key('A',180)  # fresh press in BRIEF deploys
            steps.append({'wait_ms': 32 * 1000 // 60})
            label = f'p{fleet}-{port}'
            steps.append({'wait_ms': 1200, 'state': label, 'capture': label, 'paired': True})
            key('Y'); key('UP'); key('A', 350)
        key('B',950)
    if expeditions:
        for fleet in range(3):
            key('RIGHT',950); key('Y',950)
            for chapter in range(3):
                if chapter!=2: key('RIGHT' if chapter==0 else 'LEFT')
                key('A',500); key('C',3400)
                steps.append({'key':'FAST','hold_ms':600})
                label=f'r{fleet}-c{chapter}-field'
                steps.append({'state':label,'capture':label})
                key('Y'); key('B',350)
            key('B',450)
    return steps


def one_image(directory):
    images = list(directory.glob('*.bkr'))
    require(len(images) == 1, f'{directory}: expected exactly one .bkr, found {len(images)}')
    return images[0]


def seed(source, target, destination):
    source, target, destination = (p.resolve() for p in (source, target, destination))
    require(source.is_dir() and target.is_dir(), 'source and target key must be save directories')
    require(not destination.exists(), 'destination must not already exist')
    require(source not in destination.parents and target not in destination.parents,
            'destination must not be inside either input')
    source_image, target_image = one_image(source), one_image(target)
    image = bytearray(source_image.read_bytes())
    _, selected = flight_recovery.pilot_slots(source)
    require(selected['version'] == VERSION,
            'newest valid pilot must be v3 with a 10-byte payload')
    name, serial, positions = selected['name'], selected['serial'], selected['positions']
    data = bytearray(image[p] for p in positions)
    data[12:18] = bytes((255, 255, 255, 8, 8, 8))
    struct.pack_into('>I', data, 8, flight_recovery.checksum(VERSION, serial, data[12:]))
    for pos, byte in zip(positions, data):
        image[pos] = byte
    destination.mkdir(parents=True)
    # Preserve every source save byte except the selected pilot record; re-key
    # all Mednafen companion files to the target disc's existing save basename.
    for file in source.iterdir():
        if file.is_file() and file.suffix.lower() in qa_backup.EXTENSIONS:
            require(file.stem == source_image.stem, f'unexpected unrelated save key: {file.name}')
            out = destination / (target_image.stem + file.suffix)
            if file == source_image:
                out.write_bytes(image)
            else:
                shutil.copy2(file, out)
    print(json.dumps({'fixture': 'all-clear pilot; not earned wins', 'slot': name,
                      'serial': serial, 'destination': str(destination)}, indent=2))


def run_directory(path):
    if path.is_file():
        report = json.loads(path.read_text(encoding='utf-8-sig'))
        return Path(report['run']), Path(report['cue']).with_suffix('.map')
    report = json.loads((path / 'report.json').read_text(encoding='utf-8-sig'))
    return path, Path(report['cue']).with_suffix('.map')


def state_vram(path):
    raw = gzip.decompress(path.read_bytes())
    marker = b'\x04VRAM' + struct.pack('<I', 0x80000)
    def memory(chip):
        start=raw.index(marker,raw.index(chip))+len(marker)
        return memoryview(raw)[start:start+0x80000]
    return memory(b'VDP1\0'),memory(b'VDP2\0')




def inspect_capture(run, label, site, expected, relief, symbols, expedition=False):
    state, shot = run / (label + '.mc0'), run / (label + '.png')
    ram = flight_probe.ram_words(state)
    game = flight_probe.region(ram, symbols['game'], 3232)
    race = struct.unpack_from('>i', game)[0]
    mission = struct.unpack_from('>i', game, 40)[0]
    if expedition:
        info = flight_probe.probe(state, symbols)
        require(mission == -2 and race == (site-24)//3 and info['chapter'] == (site-24)%3
                and info['result'] == 0, f'{label}: not the requested active expedition')
    else:
        fighting = struct.unpack_from('>i', game, 36)[0]
        require(race == site//8 and mission == site%8 and fighting == 0,
                f'{label}: not the requested ordinary planning field')
    vram, vdp2 = state_vram(state)
    native_plane=np.frombuffer(vdp2,dtype='<u2',count=512*256).reshape(256,512)
    authored = living_relief_proof.bitmap(site, relief, expected)
    require(np.array_equal(native_plane,authored),
            f'{label}: scanned backdrop differs from the authored 512x256 scene')
    words = np.frombuffer(vram, dtype='<u2').astype('>u2').tobytes()
    require(words[BASE:BASE+GROUP] == expected[GROUP:2*GROUP],
            f'{label}: installed tactical material differs from site {site}')
    # VDP1 no longer supplies a full lane. Ground is proven by the native
    # plane and by actual RGB555 colors present in the captured field below.
    frame = cv2.imread(str(shot))
    require(frame is not None, f'{label}: missing capture')
    frame = native(frame)
    colors = rgb555(frame[35:155, 18:302])
    camera = struct.unpack('>i', flight_probe.region(ram, symbols['camera'], 4))[0]
    camera_v = struct.unpack('>i', flight_probe.region(ram, symbols['cameraV'], 4))[0]
    scroll_x, scroll_y = camera-(camera_v-40), (camera+camera_v-40)>>1
    # NBG1 offsets are signed eight-bit intensity before RGB555 reduction.
    # Sample the open ground away from HUD and allow one quantization step.
    # First locate the neighboring scanout phase cheaply; then score all pixels.
    yy,xx=np.ogrid[35:155,18:302]
    def channels(v): return np.stack([(v>>k)&31 for k in (0,5,10)],axis=-1).astype(np.int16)
    shown=channels(colors)
    terrain=channels(authored)
    radius=12 if expedition else 2
    def matches(dx,dy,step):
        target=terrain[(yy[::step]+scroll_y+dy)&255,(xx[:,::step]+scroll_x+dx)&511]
        return np.all(abs(shown[::step,::step]-target)<=1,axis=2)
    _,_,dx,dy=max((np.count_nonzero(matches(dx,dy,4)),-abs(dx)-abs(dy),dx,dy)
        for dy in range(-radius,radius+1) for dx in range(-radius,radius+1))
    match=matches(dx,dy,1)
    best=(int(match.sum()),int(np.unique(colors[match]).size),dx,dy)
    require(best[0]>colors.size*0.50 and best[1]>=5,
            f'{label}: little world-registered ground in the scanout: {best}')
    return {'site': site, 'name': groundglass_ground.NAMES[site], 'installed_bytes': GROUP,
            'verified_backdrop_texels':512*256,
            'visible_ground_colors': best[1], 'visible_ground_pixels': best[0],
            'scanout_camera_delta': best[2:], 'state': str(state), 'capture': str(shot)}, frame


def proof(campaign, expedition, output):
    campaign, cmap = run_directory(campaign)
    expedition, emap = run_directory(expedition)
    cs, es = flight_probe.load_symbols(cmap), flight_probe.load_symbols(emap)
    require('game' in cs and all(k in es for k in ('game', 'tac', 'tacGates')),
            'disc linker maps lack required symbols')
    for symbols, link_map in ((cs,cmap),(es,emap)):
        text = Path(link_map).read_text()
        for address, name in re.findall(r'^\s*(0x[0-9a-fA-F]+)\s+(cameraV|camera)\s*$', text, re.M):
            symbols[name] = int(address,16)
        require('camera' in symbols and 'cameraV' in symbols,
                f'{link_map}: missing camera symbols for native scanout proof')
    blob = (ROOT / 'assets/groundglass-ground.bin').read_bytes()
    relief=(ROOT/'assets/groundglass-relief.bin').read_bytes()
    installed = [groundglass_ground.installed_bytes(blob, site) for site in range(36)]
    require(all(len(x) == SIZE for x in installed), 'packed ground has incorrect installed size')
    # Compare decoded indices, not CLUT bytes: different pigment is not geometry.
    maps = [x[32:GROUP] for x in installed]
    seen = {}
    for site, pixels in enumerate(maps):
        require(pixels not in seen, f'duplicate packed lane pixel arrays: {seen.get(pixels)} and {site}')
        seen[pixels] = site
    records, frames = [], []
    for fleet in range(3):
        for port in range(8):
            site = fleet*8+port
            row, frame = inspect_capture(campaign, f'p{fleet}-{port}', site, installed[site], relief, cs)
            records.append(row); frames.append(frame)
    for fleet in range(3):
        for chapter in range(3):
            site = 24+fleet*3+chapter
            prefix=f'r{fleet}-c{chapter}'
            label=prefix+('-field' if (expedition/(prefix+'-field.mc0')).exists() else '-gate')
            row, _ = inspect_capture(expedition,label,site,installed[site],relief,es,True)
            records.append(row)
    output.mkdir(parents=True, exist_ok=True)
    sheet = Image.new('RGB', (8*320, 3*(224+18)), (12, 12, 16))
    draw = ImageDraw.Draw(sheet)
    for i, frame in enumerate(frames):
        x, y = (i%8)*320, (i//8)*242
        sheet.paste(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)), (x, y+18))
        draw.text((x+4, y+2), f'p{i//8}-{i%8} {groundglass_ground.NAMES[i]}', fill='white')
    sheet.save(output/'campaign-contact.png')
    report = {'fixture': 'all-clear pilot for navigation only; no campaign wins claimed',
              'method': 'exact VDP1 installed banks and VDP2 RGB555 bitmap; authored ground colors in native scanout; panel uniqueness excludes palettes',
              'unique_packed_lane_maps': len(seen), 'fields': records,
              'visual_acceptance': 'pending human inspection', 'hardware_verified': False}
    (output/'groundglass-proof.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({'report': str(output/'groundglass-proof.json'),
                      'contact_sheet': str(output/'campaign-contact.png'), 'fields': len(records)}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    s=sub.add_parser('scenario', help='print controller-only scenario JSON')
    s.add_argument('--expeditions',action='store_true',help='also visit all nine unlocked sorties')
    s = sub.add_parser('seed', help='create isolated all-clear v3 pilot fixture')
    s.add_argument('source_sav', type=Path); s.add_argument('target_key_sav', type=Path); s.add_argument('dest', type=Path)
    p = sub.add_parser('proof', help='audit campaign and expedition captures')
    p.add_argument('campaign_run', type=Path); p.add_argument('expedition_run', type=Path); p.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.command == 'scenario':
        print(json.dumps(scenario(args.expeditions), indent=2))
    elif args.command == 'seed':
        seed(args.source_sav, args.target_key_sav, args.dest)
    else:
        proof(args.campaign_run, args.expedition_run, args.output)


if __name__ == '__main__':
    main()
