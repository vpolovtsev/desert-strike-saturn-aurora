"""Capture all three campaign charts by pad, audit native scanout, VDP1 and VDP2.

prepare writes two emulator.ps1 scenarios under build/qa/atlas. Run fresh with
an empty pilot, cleared with an all-clear groundglass_tour.py seed. prove takes
the two resulting run directories (or emulator result JSONs) and the same COFF.
"""
import argparse
import json
import struct
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from flight_probe import ram_words, region
from groundglass_tour import state_vram
from planetfall_gate import coff_symbols
from terrain_proof import native, rgb555

ROOT=Path(__file__).resolve().parents[1]
QA=ROOT/'build/qa/atlas'
FLEETS=('Meridian','Court','Choir')


def tour(cleared):
    steps=[dict(wait_ms=17900,key='START')]
    for fleet in range(3):
        if fleet: steps.append(dict(wait_ms=900,key='RIGHT'))
        steps.append(dict(wait_ms=850,key='START'))
        previous=0
        for port in ((0,5,7) if cleared else range(8)):
            for _ in range(port-previous): steps.append(dict(key='RIGHT',wait_ms=225))
            previous=port
            if port==1 and not cleared: steps.append(dict(key='A',wait_ms=220))
            label=f'f{fleet}-p{port}'
            steps.append(dict(wait_ms=650,capture=label,state=label))
        if not cleared:
            steps.extend((dict(key='RIGHT',wait_ms=250),dict(key='A',wait_ms=400),dict(fly='arrival')))
            steps.append(dict(wait_ms=1000,state=f'f{fleet}-brief',capture=f'f{fleet}-brief'))
            steps.append(dict(key='B',wait_ms=550))
            steps.append(dict(wait_ms=1050,state=f'f{fleet}-return',capture=f'f{fleet}-return'))
        steps.append(dict(key='B',wait_ms=450))
    return steps


def plates():
    data=(ROOT/'assets/route-atlas.bin').read_bytes()
    result=[]
    for start in struct.unpack_from('>3I',data):
        fixes=[struct.unpack_from('>HBB',data,start+4*i) for i in range(9)]
        pal=np.frombuffer(data,'>u2',256,start+36);i=start+36+512;pix=bytearray()
        while len(pix)<320*224:
            t=data[i];i+=1
            if t<128:
                pix.extend(data[i:i+t+1]);i+=t+1
            else:
                dist=(data[i]<<8)|data[i+1];i+=2
                if not 0<dist<=len(pix): raise ValueError('bad chart LZ distance')
                for _ in range(t-125):pix.append(pix[-dist])
        result.append((fixes,pal[np.frombuffer(pix,'u1').reshape(224,320)]))
    return result


def run_dir(arg):
    return Path(json.loads(arg.read_text(encoding='utf-8-sig'))['run']) if arg.is_file() else arg


def check_run(path,cleared,art,symbols):
    run=run_dir(path);rows=[];shots=[]
    for fleet,(fixes,plane) in enumerate(art):
        for port in ((0,5,7) if cleared else range(8)):
            label=f'f{fleet}-p{port}';state=run/(label+'.mc0');ram=ram_words(state)
            def integer(name):return int.from_bytes(region(ram,symbols[name],4),'big',signed=True)
            if (integer('screen'),integer('race'),integer('node'))!=(2,fleet,port):raise ValueError(f'{label}: wrong chart or selection')
            mask=region(ram,symbols['logbook'],4)[fleet]
            if mask!=(255 if cleared else 0):raise ValueError(f'{label}: unexpected pilot mask {mask}')
            v1,v2=state_vram(state);installed=np.frombuffer(v2,'<u2',512*224).reshape(224,512)[:,:320]
            if not np.array_equal(plane,installed):raise ValueError(f'{label}: installed NBG1 differs from chart')
            lines={};previous=(8,0,1,0,1,2,5,5)[port]
            for q in struct.iter_unpack('<16H',v1):
                if q[0]&0x8000:break
                if q[0]&15==6:lines[tuple((v+o)&65535 for v,o in zip(q[6:10],(160,112,160,112)))]=q[3]
            x,y,r=fixes[port];locked=not cleared and port!=0
            ink=(0x8000|16|16<<5|18<<10) if locked else struct.unpack('>3H',region(ram,symbols['accent'],6))[fleet]
            a,b,_=fixes[previous]
            def point(t):return (a+int((x-a)*t/32),b+int((y-b)*t/32))
            signal=sum(lines.get(point(t)+point(t+1)) in (ink,0x8000|31|28<<5|20<<10) for t in range(0,32,2))
            if not signal:raise ValueError(f'{label}: selected route is not visible in fleet ink')
            def bar(dx):return (x+dx,y-3,x+dx,y+3) in lines
            if not any(bar(sign*(r+7)) for sign in (-1,1)):raise ValueError(f'{label}: selector absent at authored fix')
            if any(bar(sign*(r+10)) for sign in (-1,1))!=locked:raise ValueError(f'{label}: lock bars disagree with pilot')
            locks=sum((u+rad-4,v+rad-9,u+rad-2,v+rad-9) in lines for u,v,rad in fixes[:8])
            if locks!=(0 if cleared else 7):raise ValueError(f'{label}: unexpected lock count {locks}')
            marks=sum((u-3,v+rad+2,u,v+rad+4) in lines for u,v,rad in fixes[:8])
            if marks!=(8 if cleared else 0):raise ValueError(f'{label}: expected cleared marks, saw {marks}')
            shot=native(cv2.imread(str(run/(label+'.png'))));area=np.s_[36:148,:]
            shown=rgb555(shot)[area];ref=plane[area]&32767;exact=int(np.count_nonzero(ref==shown))
            if exact<30000:raise ValueError(f'{label}: only {exact} matching exposed chart pixels')
            rows.append(dict(fleet=FLEETS[fleet],port=port,fix=fixes[port],locked=locked,highlight_segments=signal,clear_marks=marks,lock_symbols=locks,nbg1_exact=320*224,native_exact=exact))
            if not port:shots.append(shot[:,:,::-1])
        if not cleared:
            for phase,screen in (('brief',6),('return',2)):
                state=run/f'f{fleet}-{phase}.mc0';ram=ram_words(state)
                if tuple(int.from_bytes(region(ram,symbols[k],4),'big') for k in ('screen','race','node','dock'))!=(screen,fleet,0,0):
                    raise ValueError(f'{state}: flight did not reach and return from the first destination')
            _,v2=state_vram(state)
            if not np.array_equal(plane,np.frombuffer(v2,'<u2',512*224).reshape(224,512)[:,:320]):
                raise ValueError(f'{state}: wrong map after returning from briefing')
    return rows,shots


def main():
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='command',required=True);sub.add_parser('prepare')
    p=sub.add_parser('prove');p.add_argument('fresh',type=Path);p.add_argument('cleared',type=Path);p.add_argument('coff',type=Path)
    args=parser.parse_args();QA.mkdir(parents=True,exist_ok=True)
    if args.command=='prepare':
        for seeded,key in ((False,'fresh'),(True,'cleared')):(QA/(key+'.json')).write_text(json.dumps(tour(seeded),indent=2)+'\n')
        return
    art=plates();sym=coff_symbols(args.coff);fresh,shots=check_run(args.fresh,False,art,sym);cleared,_=check_run(args.cleared,True,art,sym)
    Image.fromarray(np.concatenate(shots,axis=1)).save(QA/'campaign-gallery.png')
    (QA/'atlas-proof.json').write_text(json.dumps(dict(fresh=fresh,all_clear=cleared,fresh_run=str(run_dir(args.fresh)),cleared_run=str(run_dir(args.cleared))),indent=2)+'\n')
    print(f'{len(fresh)} fresh selections, {len(cleared)} all-clear; exact VDP2 plates, selectors and clearance marks')

if __name__=='__main__':main()
