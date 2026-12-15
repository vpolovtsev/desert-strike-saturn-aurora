#!/usr/bin/env python3
"""Verify native Prism glyph visibility and installed atlas from a tour.

Usage: python tools/prism_proof.py TOUR --dense DENSE --output DIR
"""
import argparse
import gzip
import json
import struct
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw
import formation_proof as formation
from lantern_layout import BASE as CHASSIS_BASE, RECORDS
import flight_probe
from planetfall_gate import coff_symbols
from ordnance_proof import read_state
from terrain_proof import native, rgb555

ROOT=Path(__file__).resolve().parents[1]
BASE=0x75000
RIVAL_BASE=0x7c000
NAMES=('ally','enemy','lead','cargo','target')
# Expedition play calls weather.inc on every field frame after installArt.
# Phase follows the engine's 32-step livingSin table, not the host clock.
DUSK=((0,-13,-16),(-17,-10,0),(-14,-5,-9))
WAVE=(0,3,6,9,11,13,15,16,16,16,15,13,11,9,6,3)
WAVE=WAVE+tuple(-v for v in WAVE)
CHAPTERS=(('Blue Lantern','The Water Train','Aurora Treaty'),
          ('Names in Glass','The Quiet Bell','No Crown'),
          ('Small Voices','Pale Ferry','The Second Mouth'))


def templates(atlas):
    palette=np.frombuffer(atlas,dtype='>u2',count=16,offset=3744)&32767
    for glyph in range(5):
        data=np.frombuffer(atlas,dtype='u1',count=64,offset=3776+glyph*64)
        tex=np.stack((data>>4,data&15),axis=1).reshape(8,16)
        yield tex,palette


def detect(field,art):
    # Vote on entire colored silhouettes, including their dark keylines. A
    # transparent texel is no evidence either for or against a marker.
    result={}
    for name,(tex,palette) in zip(NAMES,art):
        h,w=tex.shape; shape=(field.shape[0]-h+1,field.shape[1]-w+1)
        votes=np.zeros(shape,np.uint8); bright=np.zeros(shape,np.uint8)
        for y,x in zip(*np.nonzero(tex)):
            same=field[y:y+shape[0],x:x+shape[1]]==palette[tex[y,x]]
            votes+=same
            if tex[y,x]>1: bright+=same
        mask=(votes>=np.count_nonzero(tex)*.76)&(bright>=np.count_nonzero(tex>1)*.76)
        ys,xs=np.nonzero(mask);hits=[]
        for n in np.argsort(votes[ys,xs])[::-1]:
            x,y=int(xs[n]),int(ys[n])
            if not any(abs(x-a)<5 and abs(y-b)<4 for a,b,_ in hits):
                hits.append((x,y,int(votes[y,x])))
        result[name]=hits
    return result


def installed_commands(state,atlas):
    vram,cmd=read_state(state)
    installed=np.frombuffer(vram[BASE:BASE+4096],dtype='<u2').astype('>u2').tobytes()
    if installed!=atlas: raise ValueError(f'{state}: installed art differs from the authored 4096 bytes')
    return cmd


def plate_state(state,atlas,locale,site,symbols):
    cmd=installed_commands(state,atlas)
    data=gzip.decompress(state.read_bytes())
    tag=b'\x07RawRegs'+struct.pack('<I',512)
    start=data.index(tag,data.index(b'VDP2\0'))+len(tag)
    enable,select,*channels=struct.unpack_from('<5H',data,start+0x110)
    offset=[((x&511)^256)-256 for x in channels]
    ram=flight_probe.ram_words(state)
    frame=int.from_bytes(flight_probe.region(ram,symbols['fieldFrame'],4),'big')
    loaded=int.from_bytes(flight_probe.region(ram,symbols['fieldSite'],4),'big')
    if loaded!=site: raise ValueError(f'{state}: expected site {site}, saw {loaded}')
    shade=WAVE[((frame+site*83)>>4)&31]>>2
    expected=[component+shade for component in DUSK[locale]]
    if enable&0x7f!=2 or select&2 or offset!=expected:
        raise ValueError(f'{state}: unexpected VDP2 color offset {enable:x}, {select:x}, {offset}')
    return cmd,offset


def face_pixels(pixels,commands,palette):
    region=np.zeros(pixels.shape,np.uint8)
    for z in commands:
        coords=np.asarray(z[6:14],dtype=np.uint16).view(np.int16).reshape((4,2)).astype('int32')
        coords+=np.array([160,112-formation.FIELD_TOP],dtype=np.int32)
        cv2.fillConvexPoly(region,coords,1)
    # The snapshot follows the state; allow 10 pixels of camera motion.
    observed=pixels[cv2.dilate(region,np.ones((21,21),np.uint8))!=0]
    return [int(np.count_nonzero(observed==ink)) for ink in palette]


def snapshot(path):
    image=cv2.imread(str(path))
    if image is None: raise ValueError(f'missing {path}')
    return native(image)[formation.FIELD_TOP:formation.FIELD_BOTTOM]


def chart(proof,atlas,output):
    desc=json.loads((proof/'report.json').read_text(encoding='utf-8-sig'))
    symbols=coff_symbols(Path(desc['cue']).with_suffix('.coff'))
    art=list(templates(atlas));reports=[];totals=dict.fromkeys(NAMES,0)
    sheet=Image.new('RGB',(960,3*155),(21,25,32));pen=ImageDraw.Draw(sheet)
    for r in range(3):
        installed_commands(proof/f'r{r}-ace.mc0',atlas)
        for c in range(3):
            prefix=f'r{r}-c{c}';base=BASE+(r*3+c)*416
            state=proof/f'{prefix}-gate.mc0'
            cmds,offset=plate_state(state,atlas,(r+c)%3,24+r*3+c,symbols)
            if any((z[0]&15)==0 and RIVAL_BASE<=z[3]*8<RIVAL_BASE+960 for z in cmds):
                raise ValueError(f'{prefix}: mirror-only paint leaked into a cross-fleet battle')
            faces=[z for z in cmds if (z[0]&15)==2 and z[3]*8==base and z[4]*8==base+32]
            gate=snapshot(proof/f'{prefix}-gate.png');pixels=rgb555(gate)
            pal=np.frombuffer(atlas,dtype='>u2',count=8,offset=base-BASE+2)&32767
            counts=face_pixels(pixels,faces,pal)
            if not faces or sum(counts)<35 or sum(n>=4 for n in counts)<3:
                raise ValueError(f'{prefix}: no evidence of the map plate on screen: {len(faces)} quads, inks {counts}')
            contact_path=proof/f'{prefix}-contact.png'
            frames={'gate':gate}
            if contact_path.exists(): frames['contact']=snapshot(contact_path)
            # Include genuine stage changes; never fill a missing glyph with art.
            for p in proof.glob(prefix+'-site*.png'): frames[p.stem.split('-')[-1]]=snapshot(p)
            by_shot={}
            for kind,image in frames.items():
                hits=detect(rgb555(image),art)
                by_shot[kind]={n:len(points) for n,points in hits.items()}
                for n,k in by_shot[kind].items(): totals[n]+=k
            if not all(any(h[n] for h in by_shot.values()) for n in ('ally','lead')):
                raise ValueError(f'{prefix}: missing visible owner/lead: {by_shot}')
            x,y=c*320,r*155
            sheet.paste(Image.fromarray(gate[:,:,::-1]),(x,y+19))
            pen.text((x+5,y+2),CHAPTERS[r][c],fill=(227,226,210))
            reports.append(dict(mission=prefix,gate_quads=len(faces),gate_palette_pixels=counts,
                                sky_offset=offset,shots=by_shot,contact_captured=contact_path.exists()))
    if not all(totals[n] for n in NAMES): raise ValueError(f'missing role evidence: {totals}')
    sheet.save(output/'prism-crossings.png')
    return reports,totals


def mirror_ink(run):
    """Measure changed paint on actual bodies, not the badge or shadow."""
    state=run/'02-dense-engagement.mc0'
    vram,cmds=formation.read_commands(state)
    desc=json.loads((run/'report.json').read_text(encoding='utf-8-sig'))
    symbols=flight_probe.load_symbols(Path(desc['cue']).with_suffix('.map'))
    game=flight_probe.region(flight_probe.ram_words(state),symbols['game'],3232)
    a,b=struct.unpack_from('>2i',game)
    mission,locale=struct.unpack_from('>2i',game,40)
    if a!=b or mission!=-1: raise ValueError(f'{run}: not a free mirror engagement')
    resident=formation.verify_installed(vram,33+locale)
    colors,owners,normal,halves,*_=formation.compose(vram,cmds)
    bodies=len(normal)+len(halves)//2
    baseline=list(cmds);rivals={}
    cuts=(ROOT/'assets/field-cuts.bin').read_bytes()
    for i,(address,cmd) in enumerate(cmds):
        if not formation.is_body(cmd): continue
        addr=cmd[3]*8
        if RIVAL_BASE<=addr<RIVAL_BASE+960:
            if (addr-RIVAL_BASE)%32: raise ValueError(f'{run}: misaligned rival CLUT')
            group,kit=divmod((addr-RIVAL_BASE)//32,2)
            if group//5!=b: raise ValueError(f'{run}: rival ink belongs to wrong fleet')
            pos=(resident['bank']*RECORDS+group)*8
            if not cuts[pos+2]: raise ValueError(f'{run}: absent stock bearing')
            stock=int.from_bytes(cuts[pos+4:pos+6],'big')+CHASSIS_BASE//8
            q=list(cmd);q[3]=(0x69a20+group*32)//8 if kit else stock
            baseline[i]=(address,tuple(q));rivals[i]=(group,kit)
    # Two adjacent commands form one idling chassis. Only normal sprites
    # supply pixel evidence in compose; do not count either half as a hit.
    rival_count=sum(i in rivals for i in normal)+sum(i in rivals for i in halves[::2])
    if not rival_count or rival_count==bodies: raise ValueError(f'{run}: only one uniform submitted')
    original,*_=formation.compose(vram,baseline)
    snapshot=formation.snapshot_frame(run)
    (_,index,bgr,matches),_,_,_=formation.best_frame(run/'display.mov',snapshot,colors,owners)
    gap=np.zeros(colors.shape,dtype=np.int16)
    for shift in (0,5,10):
        lhs=((original>>shift)&31).astype(np.int16)
        rhs=((colors>>shift)&31).astype(np.int16)
        gap=np.maximum(gap,np.abs(lhs-rhs))
    visible={};covered=0;painted=0
    for i,(group,kit) in rivals.items():
        samples=int(np.count_nonzero((owners==i)&matches&(gap>=3)))
        covered+=samples>=4;painted+=samples
        label=f'{group//5}:{group%5}:{kit}'
        visible[label]=visible.get(label,0)+samples
    if not covered: raise ValueError(f'{run}: rival inks did not reach the screen')
    return dict(frame=index,bodies=bodies,rivals=rival_count,resident_pair=resident['pair'],
                rivals_showing_paint=covered,visible_repainted_pixels=painted,
                visible_by_fleet_chassis_kit=visible),bgr


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('tour',type=Path)
    p.add_argument('--dense',required=True,type=Path);p.add_argument('--output',required=True,type=Path)
    p.add_argument('--mirrors',type=Path,nargs=3,metavar=('MERIDIAN','COURT','CHOIR'),help='three live all-chassis mirror recordings')
    args=p.parse_args();args.output.mkdir(exist_ok=True,parents=True)
    atlas=(ROOT/'assets/prism-faces.bin').read_bytes()
    if len(atlas)!=4096: raise ValueError('wrong packed atlas size')
    reports,totals=chart(args.tour,atlas,args.output)
    art=list(templates(atlas));dense={}
    for path in sorted(args.dense.glob('0*-*.png')):
        found=detect(rgb555(snapshot(path)),art)
        dense[path.stem]={n:len(found[n]) for n in ('ally','enemy')}
    if not any(s['ally'] and s['enemy'] for s in dense.values()): raise ValueError(f'no resolved mirror team markers: {dense}')
    evidence={'atlas_address':hex(BASE),'bytes_matched':len(atlas),'missions':reports,'crest_totals':totals,
              'dense_markers':dense,'limits':'Exact RGB555 glyph ink and direct backdrop registers, sampled native frames. Partial occlusion allowed. Not a player study or timing proof.'}
    pressure,frame=mirror_ink(args.dense)
    if pressure['rivals']!=40 or pressure['bodies']!=80: raise ValueError(f'wrong pressure fixture: {pressure}')
    evidence['pressure_uniforms']=pressure
    Image.fromarray(frame[:,:,::-1]).save(args.output/'prism-mirror.png')
    if args.mirrors:
        sheet=Image.new('RGB',(320*3,formation.FIELD_BOTTOM-formation.FIELD_TOP));visible=set();evidence['fleet_uniforms']=[]
        for i,run in enumerate(args.mirrors):
            stats,frame=mirror_ink(run)
            visible.update(s for s,n in stats['visible_by_fleet_chassis_kit'].items() if n>=4)
            sheet.paste(Image.fromarray(frame[formation.FIELD_TOP:formation.FIELD_BOTTOM,:,::-1]),(i*320,0))
            evidence['fleet_uniforms'].append(stats)
        if len(visible)!=30: raise ValueError(f'only {len(visible)} of 30 uniforms observed: {visible}')
        sheet.save(args.output/'prism-uniforms.png')
    (args.output/'prism-proof.json').write_text(json.dumps(evidence,indent=2)+'\n')
    print(json.dumps({'missions':len(reports),'crests':totals,'dense':dense,'pressure':pressure}))


if __name__ == '__main__':
    main()
