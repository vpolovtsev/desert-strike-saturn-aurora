"""Check the cut and render a silent, native-pixel flight reel from Mednafen.

The unmodified controller tour runs on the disc. F5 snapshots are read-only.
Match each PNG to the decoded movie, then compare every drive frame with
phase_field.c. Frame numbers below are decoded frames, never time estimates.
"""
import argparse
import ctypes
import json
import subprocess
from collections import defaultdict
from pathlib import Path
from zlib import crc32

import cv2
import numpy as np

from phase_proof import FLEETS, wall_model
from terrain_proof import rgb555
from solstice_mattes import ffmpeg
from solstice_proof import Capture, OUTPUT, ROOT, coff_symbols, check, verify_program
from solstice_layout import _files

SHOTS = (('fleet',1),('chart',2),('orbit',14),('launch',7),('pass',7),
         ('bridge',3),('phase',4),('touch',5),('dispatch',6),('docked',2),
         ('ending',7),('back',1))


def transcode(run):
    source=run/'display.mov'
    dest=run/'native.mkv'
    if dest.is_file() and dest.stat().st_mtime_ns>=source.stat().st_mtime_ns:
        return dest
    v=cv2.VideoCapture(str(source))
    w,h=int(v.get(cv2.CAP_PROP_FRAME_WIDTH)),int(v.get(cv2.CAP_PROP_FRAME_HEIGHT))
    v.release()
    check(w and h and w%330==0 and h%240==0,
          f'Expected integer-scaled 330 x 240 video, saw {w} x {h}')
    # No averaging, colour space conversion, cadence change or interpolation.
    temp=run/'native-building.mkv'
    subprocess.run([str(ffmpeg()),'-loglevel','error','-threads','3','-nostdin','-y',
                    '-i',str(source),'-an','-vf',
                    'scale=330:240:flags=neighbor,crop=320:224:5:8:exact=1,setsar=1',
                    '-c:v','ffv1','-pix_fmt','bgr0','-fps_mode','passthrough','-threads','2',
                    str(temp)],check=True)
    temp.replace(dest)
    return dest


def references(run, symbols):
    frames={}
    rows={}
    for r,name in enumerate(FLEETS):
        art=(7+r,15+r,15+r,9+r if r else 5,9+r if r else 5,
             18+r,12+r,1+r,1+r,15+r,6,7+r)
        for (scene,screen),picture in zip(SHOTS,art):
            key=f'{name}-{scene}'
            s=Capture(run/(key+'.mc0'),symbols)
            s.require(screen=screen,race=r,node=0,currentArt=picture)
            if scene in ('orbit','launch','pass','bridge'):
                s.require(loaded=36+8*r)
            if scene in ('touch','dispatch','docked'):
                s.require(loaded=8*r,pending=-1)
            if scene=='dispatch':
                s.require(reveal=0)
            rows[key]=dict(scene=screen,tick=s.integer('travel'),captions=s.captions())
            if scene in ('fleet','chart','pass','bridge','docked','back'):
                # The matte under the VDP1 flyby must be on screen. A stale
                # exposure can leave a valid carrier flying over solid black.
                bg=np.frombuffer(s.v2['VRAM'],'<u2',count=131072).reshape(256,512)[33:160,:320]&32767
                pic=rgb555(s.shot)[33:160]
                exact=(pic==bg)&(bg!=0)
                ink=int(exact.sum())
                tones=len(np.unique(pic[exact]))
                check(ink>13500 and tones>=128,
                      f'{key}: sky or chart missing ({ink} exact pixels in {tones} colors)')
                if scene=='pass':
                    check(s.reg(0x110)&0x43==0,key+': approach still owns the exposure')
                rows[key].update(visible_matte=ink,matte_colors=tones)
            frames[key]=s.shot
    return frames,rows


def read_frames(path,refs,dll):
    # Anchor stills must appear unchanged. The PNG and movie may have
    # different time bases, so find pixel matches instead of seeking.
    lookup=defaultdict(list)
    for name,shot in refs.items():
        lookup[crc32(shot.tobytes())].append(name)
    tests=[wall_model(dll,r) for r in range(3)]
    hits=[[] for _ in FLEETS]
    anchors=defaultdict(list)
    frames=[]
    v=cv2.VideoCapture(str(path))
    check(v.isOpened(),f'Cannot read {path}')
    while True:
        ok,bgr=v.read()
        if not ok:
            break
        n=len(frames)
        check(bgr.shape==(224,320,3),'Wrong native dimensions')
        for label in lookup.get(crc32(bgr.tobytes()),()):
            if np.array_equal(refs[label],bgr):
                anchors[label].append(n)
        for i,(match,_) in enumerate(tests):
            ticks=match(bgr[:,:,::-1])
            if ticks:
                hits[i].append((n,ticks))
        view=bgr[26:181]
        frames.append((crc32(view.tobytes()),int(view.max()),int(view.mean()),
                       crc32(bgr[5:16,205:310].tobytes()),
                       crc32(bgr[190:217,10:190].tobytes())))
    rate=v.get(cv2.CAP_PROP_FPS)
    v.release()
    check(59<rate<61,'Expected NTSC video')
    return anchors,hits,np.array(frames),rate,tests[0][1]


def validate(run, symbols, dll, video):
    refs,rows=references(run,symbols)
    anchors,hits,frames,rate,points=read_frames(video,refs,ctypes.CDLL(str(dll.resolve())))
    last=-1
    result=dict(run=str(run),movie=str(video),frames=len(frames),fps=rate,
                phase_reference_samples=points,fleets={})
    for i,name in enumerate(FLEETS):
        records={}
        at={}
        for scene,_ in SHOTS:
            key=name+'-'+scene
            valid=[n for n in anchors[key] if n>last]
            check(valid,key+': PNG absent or out of order in video')
            at[scene]=last=valid[0]
            records[scene]=dict(rows[key],frame=last)
        flight=hits[i]
        check(flight,name+': transit wall not displayed')
        start=flight[0][0]
        stop=flight[-1][0]+1
        check(at['bridge']<start<=at['phase']<stop<at['touch'],
              name+': wrong flight order')
        check(len(flight)==stop-start,name+': unmatched frame between phase walls')
        # Some adjacent ticks share a palette. Each decoded image must
        # admit an ordered path through every step, with repeats allowed.
        paths={-1}
        for n,possible in flight:
            paths={k for k in possible if k in paths or k-1 in paths}
            check(paths,f'{name}: missing or reversed palette at movie frame {n}')
        check(111 in paths,name+': last palette not shown')
        # Exclude the scene cuts and verify every intervening caption.
        head,foot=frames[at['phase'],3:]
        stable=(frames[start:stop,3]==head)&(frames[start:stop,4]==foot)
        where=np.flatnonzero(stable)
        check(len(where)>100 and where[-1]-where[0]+1==len(where),
              name+': transit caption redraw or missing stills')
        # Match the same call sign and dispatch from scan through lock.
        # A late screenshot can be taken during the fade. Use the longest
        # unchanged interval in the lower bar preceding the launch instead.
        scan_start=at['chart']
        scan_end=at['launch']
        bar=frames[scan_start:scan_end,4]
        cuts=np.r_[0,np.flatnonzero(bar[1:]!=bar[:-1])+1,len(bar)]
        first,after=max(zip(cuts,cuts[1:]),key=lambda pair:pair[1]-pair[0])
        first,after=int(first+scan_start),int(after+scan_start)
        unique=len(set(frames[first:after,0]))
        check(unique>130 and after-first>=155,
              f'{name}: scan incomplete ({unique} different frames)')
        check(first<at['orbit'] and after>at['orbit']-35,name+': scan bar found outside lock')
        dark=[int(n+after) for n in np.flatnonzero(frames[after:scan_end,1]<35)]
        f=dict(shots=records,scan=[first,after],different_scan_frames=unique,
               black_interval=len(dark),wall=[start,stop],wall_frames=stop-start,
               drive_steps=112,stable_bars=len(where))
        result['fleets'][name]=f
        print(name, f'{unique} scan images, {stop-start} transit frames,',
              f'{len(where)} captioned, {len(dark)} dark between scenes')
    return result


def clips(video, intervals, out, scale=3):
    """Cut at exact frame numbers, preserving source cadence and sharp edges."""
    filters=[]
    stream='[0:v]'
    if len(intervals)>1:
        filters.append('[0:v]split='+str(len(intervals))+''.join(
                       f'[part{i}]' for i in range(len(intervals))))
    for i,(start,end) in enumerate(intervals):
        if len(intervals)>1:
            stream=f'[part{i}]'
        filters.append(f'{stream}trim=start_frame={start}:end_frame={end},setpts=PTS-STARTPTS[clip{i}]')
    stream='[clip0]'
    if len(intervals)>1:
        stream=''.join(f'[clip{i}]' for i in range(len(intervals)))+f'concat=n={len(intervals)}:v=1:a=0,'
    filters.append(f'{stream}scale=iw*{scale}:ih*{scale}:flags=neighbor,setsar=1[preview]')
    subprocess.run([str(ffmpeg()),'-loglevel','error','-threads','3','-nostdin','-y','-i',str(video),
                    '-an','-filter_complex',';'.join(filters),'-map','[preview]','-c:v','libx264',
                    '-threads','4','-crf','14','-pix_fmt','yuv420p','-movflags','+faststart',
                    '-fps_mode','passthrough',str(out)],check=True)
    cap=cv2.VideoCapture(str(out))
    expected=sum(end-start for start,end in intervals)
    actual=int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    check(cap.isOpened() and actual==expected,f'{out}: {actual} frames, expected {expected}')
    cap.release()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report',type=Path)
    parser.add_argument('--dll',type=Path,default=OUTPUT/'phase_reference.dll')
    parser.add_argument('--clips',action='store_true',help='also render 3 full flights and a short reel')
    args=parser.parse_args()
    meta=json.loads(args.report.read_text(encoding='utf-8-sig'))
    run=Path(meta['run'])
    cue=Path(meta['cue'])
    symbols=coff_symbols(cue.with_suffix('.coff'))
    verify_program(run,symbols,_files(cue.with_suffix('.iso').read_bytes())['0.BIN'])
    video=transcode(run)
    proof=validate(run,symbols,args.dll,video)
    proof['cue']=meta['cue']
    (OUTPUT/'film-proof.json').write_text(json.dumps(proof,indent=2)+'\n')
    if args.clips:
        closeups=[]
        for name,entry in proof['fleets'].items():
            live=entry['shots']
            start=live['chart']['frame']
            end=live['dispatch']['frame']+18
            check(end<live['docked']['frame'],name+': overlapping dispatch')
            clips(video,[(start,end)],OUTPUT/(name+'.mp4'),2)
            closeups.append((start,entry['scan'][1]+12))
        clips(video,closeups,ROOT/'build/Solstice-Approach.mp4')


if __name__=='__main__':
    main()
