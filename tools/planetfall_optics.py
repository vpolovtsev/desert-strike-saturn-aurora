"""Compare actual VDP1 optical framebuffer words and VDP2 ground with scanout.

python tools/planetfall_optics.py RUN.json --capture biome-0-idle:biome-0-idle-1
Use stationary samples: issuing a Mednafen snapshot and a state is not atomic.
"""
import argparse
import gzip
import json
import struct
from pathlib import Path

import cv2
import numpy as np
from terrain_proof import native, rgb555

WEIGHTS = {1: (11,21), 2: (17,15), 3: (5,27), 4: (24,8)}
EFFECTS = {0x4a81:'contact', 0x4a83:'grid', 0x5282:'wake'}
for ratio in WEIGHTS:
    for index in range(0x284,0x287):
        EFFECTS[0x4000 | ratio<<11 | index] = f'light-{index-0x284}-{ratio}'


for ratio in WEIGHTS:
    for index in range(0x290,0x298):
        EFFECTS[0x4000 | ratio<<11 | index] = f'air-{index-0x290}-{ratio}'


def section(raw, chip):
    pos=raw.index(chip+b'\0'); end=pos+36+struct.unpack_from('<I',raw,pos+32)[0]; pos+=36
    out={}
    while pos<end:
        n=raw[pos]; key=raw[pos+1:pos+1+n].decode('ascii')
        size=struct.unpack_from('<I',raw,pos+1+n)[0]; pos+=5+n
        if pos+size>end: raise ValueError(f'truncated {key} in {chip}')
        out[key]=memoryview(raw)[pos:pos+size]; pos+=size
    return out


def film_frame(bgr):
    # Mednafen's Saturn MOV often duplicates every sample 32x2 (10560x480).
    # Exact centre picks avoid resizing fifteen million channel values per scanout.
    h,w=bgr.shape[:2]
    if w%330==0 and h%240==0:
        dx,dy=w//330,h//240
        return bgr[8*dy+dy//2:232*dy:dy,5*dx+dx//2:325*dx:dx].copy()
    return native(bgr)


def channels(a):
    return np.stack([((a>>i)&31).astype(np.int16) for i in (0,5,10)],axis=-1)


def field_plane(v2):
    """Decode the actual NBG1 fetches, including H-scroll and palette bank.

    The older discs use a direct-color 512 by 256 bitmap. Solstice shares
    the same amount of VRAM between a 1024-wide plate and its palette.
    Read the hardware table pointer, not an assumed camera projection.
    """
    regs,cram,vr=[np.frombuffer(v2[k],'<u2') for k in ('RawRegs','CRAM','VRAM')]
    def reg(addr): return int(regs[addr//2])
    sx,sy=reg(0x80)&1023,reg(0x84)&255
    y,x=np.mgrid[:224,:320]
    if reg(0x28)&0x3f00==0x1a00:
        base=((reg(0xa4)&7)<<16 | reg(0xa6)) * 2
        if reg(0x9a)&0x3f00!=0x200 or base not in (0x7c000,0x7c400):
            raise ValueError('invalid field line-scroll parameters')
        shifts=vr[base//2:base//2+448:2].astype(np.int16)[:,None]
        ink=(reg(0x2c)>>8 & 7)*256
        pixels=vr[:131072].byteswap().view('u1').reshape(256,1024)
        return cram[ink+pixels[(y+sy)&255,(x+sx+shifts)&1023].astype(int)]
    return vr[:131072].reshape(256,512)[(y+sy)&255,(x+sx)&511]


def ground_layers(v2):
    """NBG1 ink at the mixer and NBG1 displayed as the top layer.

    The landscape offset applies when NBG1 wins priority. For a tagged
    sprite, the palette/dot under it enters colour calculation ungraded.
    Keep both references to test whether a blend is visually distinct.
    """
    raw=channels(field_plane(v2))*8
    regs=np.frombuffer(v2['RawRegs'],'<u2')
    reg=lambda addr:int(regs[addr//2])
    if not reg(0x110)&2:
        return raw,raw
    base=0x11a if reg(0x112)&2 else 0x114
    offset=np.array([((reg(base+i)+256)&511)-256 for i in (0,2,4)])
    return raw,np.clip(raw+offset,0,255)


def evaluate(run,label,near_frame=None):
    state,_,snap=label.partition(':'); snap=snap or state
    raw=gzip.decompress((run/(state+'.mc0')).read_bytes())
    v1,v2=section(raw,b'VDP1'),section(raw,b'VDP2')
    regs,cram,vr=[np.frombuffer(v2[k],'<u2') for k in ('RawRegs','CRAM','VRAM')]
    reg=lambda addr:int(regs[addr//2]); sx,sy=reg(0x80)&1023,reg(0x84)&255
    weights={i:(31-((reg(0x100+(i&~1))>>(8*(i&1)))&31),1+((reg(0x100+(i&~1))>>(8*(i&1)))&31)) for i in WEIGHTS}
    if weights!=WEIGHTS or reg(0xe0)&0x3f!=0x20 or not reg(0xec)&64 or reg(0xf0)&0x707!=0x304:
        raise ValueError(f'{state}: expected type-0 mixed RGB/palette, sprite CC and PR0=4/PR1=3, got {reg(0xe0):04x}/{reg(0xec):04x}/{reg(0xf0):04x}, {weights}')
    im=cv2.imread(str(run/(snap+'.png')))
    if im is None: raise ValueError(f'no snapshot {snap}')
    seen=channels(rgb555(native(im))); y,x=np.mgrid[:224,:320]
    ground,displayed=ground_layers(v2)
    fbset=np.frombuffer(v1['&FB[0][0]'],'<u2').reshape(2,256,512)[:,:224,:320]
    if reg(0x110)&0x40:
        raise ValueError(f'{state}: sprite offset still active')
    # Exclude the upper and lower HUD: NBG0 is deliberately higher priority.
    field=(y>=34)&(y<154)
    def score(f):
        mask=field&((f&0x8000)!=0)
        return int(np.sum(mask & np.all(abs(channels(f)-seen)<=1,axis=2)))
    # Pick the take using only opaque actor pixels. The optical colors
    # we're trying to prove must never influence temporal alignment.
    index=None
    if near_frame is not None:
        cap=cv2.VideoCapture(str(run/'display.mov'));start=max(0,near_frame-65)
        cap.set(cv2.CAP_PROP_POS_FRAMES,start);best=-1
        try:
            for j in range(start,near_frame+66):
                ok,b=cap.read()
                if not ok:break
                pix=rgb555(film_frame(b))
                hit=max(int(np.sum(field&((f&0x8000)!=0)&((f&32767)==pix))) for f in fbset)
                if hit>best:best=hit;index=j;aligned=pix
        finally:cap.release()
        if best<=0:raise ValueError('movie has no aligned opaque actors')
        seen=channels(aligned)
    phase=max(range(2),key=lambda i:score(fbset[i])); fb=fbset[phase];effects={}
    bare=field&(fb==0)
    bare_hits=bare&np.all(abs(displayed//8-seen)<=1,axis=2)
    for code,name in EFFECTS.items():
        use=(fb==code)&field
        if not np.any(use):continue
        top,second=weights[(code>>11)&7]; fg=channels(cram[code&2047])*8
        bg=ground[use]; pred=((fg*top+bg*second)//32)//8; actual=seen[use]
        # Require a visibly intermediate result, not merely a dark underlying pixel.
        meaningful=(np.max(abs(pred-fg//8),axis=1)>1)&(np.max(abs(pred-displayed[use]//8),axis=1)>1)
        matches=meaningful&np.all(abs(actual-pred)<=1,axis=1)
        effects[name]={'sampled':int(use.sum()),'distinguishable':int(meaningful.sum()),'blend_matches':int(matches.sum()),'matching_underlay_colors':int(len(np.unique(bg[matches],axis=0)))}
    return {'state':state,'snapshot':snap,'movie_frame':index,'scroll':[sx,sy],'framebuffer':phase,'vdp2_spctl_ccctl_prisa':[hex(reg(i)) for i in (0xe0,0xec,0xf0)],'ratios':weights,'opaque_rgb_matches':score(fb),
            'bare_pixels':int(bare.sum()),'bare_matches':int(bare_hits.sum()),'effects':effects}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('summary',type=Path);p.add_argument('--capture',action='append',required=True);p.add_argument('--near-frame',type=int,help='align to movie actors near this scanout');p.add_argument('--output',type=Path);a=p.parse_args()
    run=Path(json.loads(a.summary.read_text(encoding='utf-8-sig'))['run']);records=[evaluate(run,label,a.near_frame) for label in a.capture]
    report={'run':str(run),'captures':records};text=json.dumps(report,indent=2);print(text)
    if a.output:a.output.write_text(text+'\n')
    if not any(e['blend_matches']>=16 and e['matching_underlay_colors']>=3 for r in records for e in r['effects'].values()):raise SystemExit('No effect has sixteen predicted intermediate-color scanout pixels over three different underlay colors')


if __name__=='__main__':main()
