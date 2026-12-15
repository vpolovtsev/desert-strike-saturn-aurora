"""Verify lossless Phaseworks movie walls against the native phase_field.c ABI.

From an MSVC developer prompt in build/qa: cl /LD /O2 /std:c11 ../../phase_field.c
/Fe:phase_reference.dll /link /EXPORT:phaseMap /EXPORT:phaseColors (one line).
Then: python tools/phase_proof.py RUN build/qa/phase_reference.dll
"""
import ctypes
import json
import sys
from collections import deque
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from field_proof import image
from letterpress_proof import INK, MUTED

FLEETS = ('union','court','choir')
OUT = Path(__file__).resolve().parents[1]/'build/qa'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def wall_model(dll, race):
    ptr = ctypes.POINTER(ctypes.c_uint16)
    dll.phaseMap.argtypes = (ctypes.c_int,ptr)
    dll.phaseColors.argtypes = (ctypes.c_int,ctypes.c_uint,ptr)
    dll.phaseMap.restype = dll.phaseColors.restype = None
    bitmap = np.zeros((256,256),np.uint16)
    dll.phaseMap(race,bitmap.ctypes.data_as(ptr))
    # The Prism Ark crosses y=66 at the outer edge. Sample only clear
    # strips above and below the flight corridor on both sides.
    grids = [np.mgrid[a:b:3,c:d:3] for a,b in ((30,55),(148,177)) for c,d in ((6,55),(267,313))]
    y,x = (np.concatenate([g[i].ravel() for g in grids]) for i in (0,1))
    # Native Solstice rays sample independent even / odd pixels. The
    # host array stores SH-2 words whose most significant pixel is left.
    pair=bitmap[y,x//2]
    index=np.where(x&1,pair&255,pair>>8).astype(np.uint8)
    colors = np.empty(256,np.uint16)
    lookup = {}
    for tick in range(112):
        dll.phaseColors(race,tick,colors.ctypes.data_as(ptr))
        w = colors[index]
        rgb = np.column_stack((w&31,(w>>5)&31,(w>>10)&31)).astype(np.uint8)
        lookup.setdefault(rgb.tobytes(),[]).append(tick)
    def match(frame):
        return lookup.get((frame[y,x]>>3).tobytes())
    return match,len(x)


def signature(ref,race,regions):
    yy,xx = [],[]
    for x,y,w,h in regions:
        box = ref[y:y+h,x:x+w]
        dy,dx = np.where(np.all(box==INK[race],axis=2) | np.all(box==MUTED[race],axis=2))
        require(len(dx)>15,f'not enough reference glyph ink at {x,y}')
        yy.extend(dy+y);xx.extend(dx+x)
    yy,xx = np.array(yy),np.array(xx)
    ink = ref[yy,xx]>>3
    return lambda frame: np.array_equal(frame[yy,xx]>>3,ink)


def verify(run,dll_path):
    dll = ctypes.CDLL(str(dll_path.resolve()))
    states = []
    for race,name in enumerate(FLEETS):
        def snap(k): return np.array(image(run,name+'-'+k))
        match,probes = wall_model(dll,race)
        phase,chart,arrival = snap('phase'),snap('chart'),snap('arrival')
        require(match(phase) and not match(chart) and not match(arrival),name+': wrong passage still or endpoint')
        chart_ink=signature(chart,race,[(215,8,90,17),(16,155,146,12),(24,198,88,17)])
        safe_ink=signature(phase,race,[(40,8,165,16),(216,8,88,17),(17,181,155,12),(102,199,115,15)])
        dispatch_ink=signature(arrival,race,[(215,8,90,17),(15,98,182,27),(24,198,134,17)])
        states.append(dict(name=name,match=match,probes=probes,chart=chart_ink,hud=safe_ink,dispatch=dispatch_ink,
                           orbit=deque(maxlen=140),chart_frame=None,arrival=None,hits=[],ticks=[],shots=[]))

    v=cv2.VideoCapture(str(run/'display.mov'))
    require(v.isOpened(),'cannot open display.mov')
    n=0; race=0
    while race<len(states):
        ok,raw=v.read()
        if not ok: break
        # Mednafen repeats pixels to a common movie width (often 10560)
        # and line-doubles. Do not average or color-convert 15 MB per frame.
        h,w=raw.shape[:2]; require(w%330==0 and h%240==0,f'non-native movie dimensions {w,h}')
        frame=np.ascontiguousarray(raw[::h//240,::w//330][8:232,5:325,::-1])
        s=states[race];name=s['name'];ticks=s['match'](frame)
        if ticks:
            if s['hits']:
                require(n==s['hits'][-1]+1,name+': unmatched intervening wall frame')
            possible=[t for t in ticks if not s['ticks'] or t>=s['ticks'][-1]]
            require(possible,f'{name}: reversing native palette at frame {n}: {ticks}')
            s['hits'].append(n);s['ticks'].append(min(possible));s['shots'].append(frame)
        elif not s['hits'] and s['chart'](frame):
            s['chart_frame']=(n,frame)
            # Ink in a 66x46 crop around the open first destination, not carrier pixels.
            roi=frame[61:107,31:97]; gold=np.all((roi>>3)==(31,23,11),axis=2) | np.all((roi>>3)==(31,29,19),axis=2)
            s['orbit'].append(np.packbits(gold))
        elif s['hits'] and s['dispatch'](frame):
            s['arrival']=(n,frame);race+=1
        elif s['hud'](frame):
            raise ValueError(f'{name}: flight HUD over unmatched wall at frame {n}')
        n+=1
    v.release()
    report={'run':str(run),'host_dll':str(dll_path),'fleets':{}}
    animation=[Image.new('RGB',(960,224)) for _ in range(24)]
    plate=Image.new('RGB',(960,672))
    for r,s in enumerate(states):
        name=s['name'];ticks=s['ticks'];shots=s['shots'];hits=s['hits']
        require(s['chart_frame'] and s['arrival'] and ticks,name+': missing chart, passage or arrival')
        require(ticks[0]<=3 and len(set(ticks))>=24,name+': missed entry or static passage')
        require(ticks[-1]>=107 if r<2 else 24<=ticks[-1]<100,name+': incorrect natural/Start exit: '+str(ticks[-1]))
        mid=shots[len(shots)//4:3*len(shots)//4]
        require(all(s['hud'](f) for f in mid),name+': changing mast, destination or skip text')
        changes=max(int(np.unpackbits(a^b).sum()) for a in s['orbit'] for b in s['orbit'])
        require(changes>15,name+': stationary destination locator')
        chart,chart_im=s['chart_frame'];arrival,arrival_im=s['arrival']
        measures=dict(chart_frame=chart,first_phase=hits[0],last_phase=hits[-1],dispatch_frame=arrival,
                      displayed=len(hits),first_tick=ticks[0],last_tick=ticks[-1],distinct_ticks=len(set(ticks)),
                      side_wall_probes=s['probes'],locator_changed_pixels=changes)
        report['fleets'][name]=measures
        for j,i in enumerate(np.linspace(0,len(shots)-1,len(animation),dtype=int)):
            animation[j].paste(Image.fromarray(shots[i]),(320*r,0))
        for j,f in enumerate((chart_im,shots[len(shots)//2],arrival_im)):
            plate.paste(Image.fromarray(f),(320*j,224*r))
    animation[0].save(OUT/'phase-tour.webp',save_all=True,append_images=animation[1:],duration=75,loop=0,lossless=True)
    plate.save(OUT/'phase-plates.png')
    (OUT/'phase-motion.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    verify(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
