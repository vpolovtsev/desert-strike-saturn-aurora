#!/usr/bin/env python3
"""Verify captured Saturn sortie armory art against the packed source assets."""
from pathlib import Path
import json
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw

import cel_codec
from lantern_layout import BASE, PAIRS, RECORDS, SLOTS, active_records, turn_bank

ROOT = Path(__file__).resolve().parents[1]
SIZE = (96, 80)
FRAME_BYTES = 3840
POSES = 16
PANEL = (16, 42, 112, 122)
NAMES = (
    ("Survey Kite", "Anchor Rig", "Horizon Array", "Patchwing", "Beacon Ram"),
    ("Halo Guard", "Vesper Harp", "Crown Lance", "Chime Warden", "Prism Fang"),
    ("Tick Twins", "Briar Eel", "Blister Pod", "Nurse Moth", "Rift Stag"),
)
RACES = ("Meridian", "Court", "Choir")
TOLERANCE = 8
MIN_MATCH = .99


def rgb_from_clut(words):
    words = np.asarray(words, dtype=np.uint16)
    return np.stack(((words & 31) * 8, ((words >> 5) & 31) * 8,
                     ((words >> 10) & 31) * 8), axis=-1).astype(np.uint8)


def unpack4(frame, w=96, h=80):
    packed = np.frombuffer(frame, dtype=np.uint8).reshape(h,w//2)
    indices = np.empty((h,w), dtype=np.uint8)
    indices[:, 0::2] = packed >> 4
    indices[:, 1::2] = packed & 15
    return indices


def sample(path):
    image = Image.open(path).convert("RGB")
    if image.size != (330,240):
        raise ValueError(f"expected native 330x240 Mednafen snapshot: {path} ({image.size})")
    return np.asarray(image.crop(tuple(n+d for n,d in zip(PANEL,(5,8,5,8)))))


def score(actual, indices, clut):
    opaque = indices != 0
    # NBG0 is the top layer (CC_TOP). CLRate30_2 applies the same 30/32
    # weight over NBG1 terrain or visible VDP1 actors. A PNG cannot recover
    # the underlying channel, so predict the midpoint of its 0..255 range.
    # The maximum deviation remains eight display levels per channel.
    foreground = rgb_from_clut(clut)[indices].astype(np.int16)
    expected = (30 * foreground + 2 * 128) // 32
    delta = np.abs(actual.astype(np.int16) - expected.astype(np.int16))
    matches = np.all(delta <= TOLERANCE, axis=2) & opaque
    count = int(opaque.sum())
    return int(matches.sum()), count, (float(matches.sum()) / count if count else 0.0)


def require_match(path, frame, clut):
    indices = unpack4(frame)
    actual = sample(path)
    good, count, fraction = score(actual, indices, clut)
    result = {"capture": path.name, "matching_opaque": good, "opaque": count,
              "fraction": round(fraction, 6), "tolerance": TOLERANCE}
    if count == 0 or fraction < MIN_MATCH:
        raise ValueError(f"{path.name}: opaque source match {fraction:.3%} below 99%")
    return result, actual


def field_bank(blob,count):
    offsets=struct.unpack_from(f'>{count}I',blob)
    if offsets[0]!=count*4: raise ValueError('invalid bearing table')
    groups=[]
    for start,stop in zip(offsets,(*offsets[1:],len(blob))):
        record=blob[start:stop]
        clut=np.frombuffer(record,dtype='>u2',count=16)
        tags=struct.unpack_from(f'>{POSES}H',record,32)
        pos=[t&32767 for t in tags]+[len(record)]
        if pos[0]!=32+2*POSES or tags[0]&32768: raise ValueError('invalid anchor cel')
        frames=[]
        for i,(a,b) in enumerate(zip(pos,pos[1:])):
            if not a<b or (a|b|start)&1: raise ValueError('invalid cel span')
            frame=cel_codec.decode(record[a:b],960,word_padded=True)
            if i==0: idle=frame
            if tags[i]&32768: frame=bytes(x^y for x,y in zip(frame,idle))
            frames.append(unpack4(frame,48,40))
        groups.append((clut,frames))
    return groups


def main(run):
    run = Path(run).resolve()
    studio_path = ROOT / "assets" / "studio-views.bin"
    wings_path = ROOT / "assets" / "wing-frames.bin"
    specialists_path = ROOT / "assets" / "specialist-cluts.bin"
    studio = studio_path.read_bytes()
    wing = wings_path.read_bytes()
    specialists = specialists_path.read_bytes()
    studio_offsets = struct.unpack_from(">60I", studio)
    wing_offsets = struct.unpack_from(">15I", wing)
    if len(specialists) != 15 * 32:
        raise ValueError("specialist-cluts.bin must contain exactly fifteen CLUTs")

    views, palettes = [], []
    for idx in range(15):
        clut_pos = wing_offsets[idx]
        if clut_pos + 32 > len(wing):
            raise ValueError(f"wing CLUT {idx} outside wing-frames.bin")
        base_clut = np.frombuffer(wing[clut_pos:clut_pos + 32], dtype=">u2")
        variant_clut = np.frombuffer(specialists[idx * 32:(idx + 1) * 32], dtype=">u2")
        palettes.append((base_clut, variant_clut))
        for view in range(4):
            offset = studio_offsets[idx * 4 + view]
            end = studio_offsets[idx * 4 + view + 1] if idx * 4 + view + 1 < 60 else len(studio)
            if offset < 240 or end <= offset or end > len(studio):
                raise ValueError(f"invalid studio view span {idx}:{view} ({offset}:{end})")
            views.append(cel_codec.decode(studio[offset:end], FRAME_BYTES))

    matches = []
    gallery = Image.new("RGB", (5 * 112, 3 * 112), (24, 31, 42))
    draw = ImageDraw.Draw(gallery)
    for race in range(3):
        for kind in range(5):
            idx = race * 5 + kind
            base_path = run / f"r{race}-k{kind}-base.png"
            variant_path = run / f"r{race}-k{kind}-variant.png"
            for view in range(2):
                path = base_path if view == 0 else variant_path
                clut = palettes[idx][view]
                report, crop = require_match(path, views[idx * 4], clut)
                report.update({"race": RACES[race], "chassis": NAMES[race][kind],
                               "kind": kind, "variant": bool(view)})
                matches.append(report)
                if view == 0:
                    x, y = kind * 112 + 8, race * 112 + 5
                    gallery.paste(Image.fromarray(crop), (x, y))
                    draw.text((x, y + 82), NAMES[race][kind], fill=(232,229,207))

    extra = {}
    # The short legacy scenario supplies one turntable. The Lantern tour
    # supplies all 15, so one missing view in that set is a hard failure.
    rotating = range(15) if (run / "r0-k0-flank.png").exists() else (3,)
    for idx in rotating:
        for view,suffix in enumerate(("flank","rear","action"),1):
            name=f"r{idx//5}-k{idx%5}-{suffix}"
            extra[name],_=require_match(run / (name+".png"),views[idx*4+view],palettes[idx][0])

    banks=field_bank(wing,15)
    poses_for_live=[np.repeat(np.repeat(tex,2,axis=1),2,axis=0) for tex in banks[3][1]]
    field_counts=[]
    for idx,(_,frames) in enumerate(banks):
        unique=len({tex.tobytes() for tex in frames})
        if unique!=POSES: raise ValueError(f'chassis {idx} has only {unique} distinct poses')
        field_counts.append(dict(chassis=NAMES[idx//5][idx%5],unique_frames=unique))

    motion = {}
    for name in ("live","motion"):
        actual=sample(run / f"r0-k3-{name}.png")
        fraction,p,matched,count=max((s[2],p,s[0],s[1]) for p,tex in enumerate(poses_for_live)
                                     for s in [score(actual,tex,palettes[3][0])])
        if fraction<MIN_MATCH: raise ValueError(f"{name}: no matching Patchwing pose ({fraction:.3%})")
        motion[name]=dict(pose=p,matching_opaque=matched,opaque=count,fraction=round(fraction,6))

    bearings=turn_bank(banks)
    cuts=(ROOT/'assets/field-cuts.bin').read_bytes()
    if len(cuts)!=len(PAIRS)*RECORDS*8: raise ValueError('wrong field crop count')
    groups=banks+bearings
    if len(groups)!=RECORDS or len(bearings)!=4*len(banks):
        raise ValueError('each chassis must have a primary and four additional bearings')
    for idx, (_, keys) in enumerate(banks):
        views = [keys, *(frames for _,frames in bearings[4*idx:4*idx+4])]
        if len({tuple(im.tobytes() for im in view) for view in views})!=5:
            raise ValueError(f'chassis {idx} has duplicate viewing angles')
    for g,(clut,frames) in enumerate(groups):
        if g>=15 and not np.array_equal(clut,banks[(g-15)//4][0]):
            raise ValueError('turns must share their main chassis palette')
        if len({tex.tobytes() for tex in frames})!=POSES:
            raise ValueError(f'bearing {g} does not have {POSES} distinct poses')
    dimensions={}
    for pair_no,pair in enumerate(PAIRS):
        occupied=[]
        active=set(active_records(pair))
        for g,(_,frames) in enumerate(groups):
            cut=cuts[(pair_no*RECORDS+g)*8:(pair_no*RECORDS+g+1)*8]
            if g not in active:
                if cut!=bytes(8): raise ValueError(f'pair {pair}: inactive bearing {g} has a cut')
                continue
            x,y,w,h,base,step=struct.unpack('>4B2H',cut)
            a=BASE+8*base;b=a+32+POSES*step*8
            if a%32: raise ValueError(f'pair {pair}: bearing {g} has an unaligned VDP1 CLUT')
            if not w or not h or not step or step*8<w*h//2 or w%8 or x%4 or x+w>48 or y+h>40:
                raise ValueError(f'pair {pair}: invalid bearing crop {g}')
            if not any(lo<=a<b<=hi for lo,hi in SLOTS):
                raise ValueError(f'pair {pair}: bearing {g} overruns its VDP1 gap')
            if any(a<d and c<b for c,d in occupied):
                raise ValueError(f'pair {pair}: bearings overlap at {g}')
            occupied.append((a,b))
            dim=(x,y,w,h,step)
            if g in dimensions and dimensions[g]!=dim:
                raise ValueError(f'pair {pair}: inconsistent crop for bearing {g}')
            dimensions[g]=dim
            cropped=[]
            for tex in frames:
                crop=tex[y:y+h,x:x+w]
                if np.count_nonzero(tex)!=np.count_nonzero(crop):
                    raise ValueError(f'pair {pair}: cropped away visible ink in bearing {g}')
                cropped.append(crop.tobytes())
            if len(set(cropped))!=POSES:
                raise ValueError(f'pair {pair}: cropped bearing {g} has duplicate poses')

    if len(dimensions)!=RECORDS:
        raise ValueError('at least one bearing is absent from every fleet pairing')
    gallery.save(run / "sortie-roster.png")
    report = {"run": str(run), "source_assets": {"studio_views": str(studio_path),
              "wing_frames": str(wings_path), "specialist_cluts": str(specialists_path),
              "bearings": str(ROOT / "assets/bearings.bin")},
              "opaque_pixel_tolerance": TOLERANCE, "required_match_fraction": MIN_MATCH,
              "composite": "30/32 NBG0, unknown 2/32 backing channel centered at 128",
              "armory": matches, "additional_views": extra, "motion": motion,
              "field_frames": field_counts, "directional_frames":len(bearings)*POSES,
              "gallery": str(run / "sortie-roster.png")}
    (run / "sortie-proof.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Verified {len(matches)} armory captures, {len(banks)*POSES} poses and {len(bearings)*POSES} directional frames; {run/'sortie-proof.json'}")


def check_loop(run, poses, palette):
    """Compare complete 96x80 card frames, including newly uncovered dial pixels."""
    import cv2
    video=cv2.VideoCapture(str(run/'display.mov'))
    if not video.isOpened():raise ValueError("Missing lossless Armory capture")
    ref=np.asarray(Image.open(run/'k0-v0-h3.png').convert('RGB'))[8:232,5:325]
    y,x=np.indices((80,96))
    u=np.where(x<48,47-x,x-48)
    v=np.where(y<40,39-y,y-40)
    radius=u*u+v*v
    rim=((radius>=1130)&(radius<1196))|((u==0)&(v>=32))|((v==0)&(u>=32)&(u<=39))
    grid=(radius<1030)|(x%16==0)|(y%16==0)
    matte=np.where(rim[:,:,None],(5,10,14),np.where(grid[:,:,None],(3,7,10),(2,5,8)))*8
    expected=[]
    for tex in poses:
        indices=np.repeat(np.repeat(tex[:,::-1],2,axis=0),2,axis=1)
        colors=np.where(indices[:,:,None]!=0,rgb_from_clut(palette)[indices],matte)
        expected.append((30*colors+2*128)//32)
    expected=np.array(expected,dtype=np.int16)
    # The west-heading footer plus the stock label identify the long hold.
    start=int(24*video.get(cv2.CAP_PROP_FPS))
    video.set(cv2.CAP_PROP_POS_FRAMES,start)
    states,segments=[],[]
    for n in range(start,int(video.get(cv2.CAP_PROP_FRAME_COUNT))):
        ok,raw=video.read()
        if not ok:break
        h,w=raw.shape[:2]
        frame=raw[::h//240,::w//330,::-1][8:232,5:325]
        if (np.array_equal(frame[203:215,229:306],ref[203:215,229:306]) and
                np.array_equal(frame[7:20,225:303],ref[7:20,225:303])):
            if not states or states[-1][0]!=n-1: segments.append(len(states))
            states.append((n,frame[42:122,16:112].copy()))
        elif states and len(states)>180:break
    video.release()
    if not segments:raise ValueError("Cannot locate the west-facing hold")
    pairs=zip(segments,[*segments[1:],len(states)])
    first,last=max(pairs,key=lambda p:p[1]-p[0])
    # Skip the two title-change boundaries. Keep every mid-animation sync.
    checked=states[first+2:last-2]
    cache,results={},[]
    for n,im in checked:
        key=im.tobytes()
        if key not in cache:
            delta=np.abs(expected-im)
            bad=np.count_nonzero(np.any(delta>TOLERANCE,axis=3),axis=(1,2))
            best=int(np.argmin(bad))
            cache[key]=(best,int(bad[best]))
        results.append([n,*cache[key]])
    report=dict(frames=len(results),poses=sorted({p for _,p,_ in results}),
                mixed=[r for r in results if r[2]],tolerance=TOLERANCE,
                pixels_per_frame=96*80,measurements=results)
    (run/'turntable-loop.json').write_text(json.dumps(report,indent=2)+'\n')
    print('Hold:',len(results),'frames,',len(report['poses']),'poses,',len(report['mixed']),'off-model frames')
    if len(results)<180 or len(report['poses'])!=16 or report['mixed']:
        raise ValueError("Incomplete or mixed-pose Armory playback")


def turntable(run):
    """Test both trigger directions, palette and model changes against real field strips."""
    run=Path(run).resolve()
    primary=field_bank((ROOT/'assets/wing-frames.bin').read_bytes(),15)
    turns=turn_bank(primary)
    specialists=np.frombuffer((ROOT/'assets/specialist-cluts.bin').read_bytes(),
                              dtype=">u2").reshape(15,16)
    compass=(-1,1,-1,3,0,2,0,3)
    wanted=[(0,kit,h) for kit in (0,1) for h in range(8)]+[(1,0,3),(1,1,3)]
    results=[]
    for idx,kit,h in wanted:
        path=run/f'k{idx}-v{kit}-h{h}.png'
        actual=sample(path)
        angle=compass[h]
        palette,poses=primary[idx] if angle<0 else turns[4*idx+angle]
        if kit: palette=specialists[idx]
        candidates=[]
        for pose,indices in enumerate(poses):
            if 2<=h<=4: indices=indices[:,::-1]
            image=np.repeat(np.repeat(indices,2,axis=1),2,axis=0)
            good,count,fraction=score(actual,image,palette)
            candidates.append((fraction,pose,good,count))
        fraction,pose,good,count=max(candidates)
        if fraction<MIN_MATCH:
            raise ValueError(f"{path.name}: field pose match {fraction:.3%} below 99%")
        results.append(dict(capture=path.name,pose=pose,matching_opaque=good,opaque=count,
                            fraction=fraction))
    (run/'turntable-proof.json').write_text(json.dumps(results,indent=2)+'\n')
    print('Eight headings in both kits plus two chassis changes. Lowest opacity match',
          min(r['fraction'] for r in results))
    if (run/'display.mov').exists():
        check_loop(run,turns[3][1],primary[0][0])


if __name__ == "__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--turntable":
        turntable(sys.argv[2])
    elif len(sys.argv)==2:
        main(sys.argv[1])
    else:
        raise SystemExit("usage: python tools/sortie_proof.py [--turntable] RUN")
