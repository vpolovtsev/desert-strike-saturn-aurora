"""Verify the Watchfire tour against native movie pixels, not model previews.

python tools/watchfire_proof.py RUN OUTPUT [--native-movie 320x224-lossless.mkv]
Use --field-only with foundation-shadows.json for the six base views.
The optional pre-sampled movie must have one frame for each original scanout.
PNG registration is by image content; filesystem time only breaks ties.
"""
import argparse
import json
import struct
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from field_proof import records
from formation_proof import read_commands, texture, signed, horizontal_light
from foundation_proof import body_info, inspect, atlas, require
from letterpress_proof import fonts, glyph_mask, INK
from planetfall_optics import film_frame
from terrain_proof import rgb555, THEATERS

ROOT=Path(__file__).resolve().parents[1]
FIELDS=[f'{area}-{side}' for area in THEATERS for side in ('home','enemy')]
LABELS=['title-start','title-end','registry',*FIELDS]


def raster(raw):
    return raw if raw.shape[:2]==(224,320) else film_frame(raw)


def picture(run,label):
    return raster(cv2.imread(str(run/(label+'.png'))))


def locate(video,run,labels=LABELS):
    refs=[picture(run,k)[::5,::5].copy() for k in labels]
    fs=(run/'display.mov').stat(); birth=getattr(fs,'st_birthtime',fs.st_ctime)
    count=round(video.get(cv2.CAP_PROP_FRAME_COUNT))
    target=[count*((run/(k+'.png')).stat().st_mtime-birth)/(fs.st_mtime-birth) for k in labels]
    best=[None]*len(labels); idx=0
    while True:
        ok,frame=video.read()
        if not ok:break
        sample=raster(frame)[::5,::5].copy()
        for j,ref in enumerate(refs):
            rank=(int(cv2.norm(sample,ref,cv2.NORM_L1)),abs(idx-target[j]),idx)
            if best[j] is None or rank<best[j]:best[j]=rank
        idx+=1
    require(all(b and b[0]==0 for b in best),'missing exact native PNG fingerprints: '+str(best))
    anchors={label:b[-1] for label,b in zip(labels,best)}
    require(list(anchors.values())==sorted(set(anchors.values())),'out-of-order tour: '+str(anchors))
    return anchors


def segment(video,start,end):
    video.set(cv2.CAP_PROP_POS_FRAMES,start)
    for i in range(start,end+1):
        ok,frame=video.read();require(ok,f'truncated movie at {i}')
        yield raster(frame)


def rgb_image(bgr):return Image.fromarray(cv2.cvtColor(bgr,cv2.COLOR_BGR2RGB))


def opening(video,run,out,anchors,fps):
    raw=(ROOT/'assets/title.pic').read_bytes(); palette=np.frombuffer(raw[:512],'>u2')&32767
    still=palette[np.frombuffer(raw[512:],np.uint8).reshape(224,320)]
    ref=picture(run,'title-start');text=glyph_mask('Press Start',*fonts(),False)
    cap=ref[193:211,110:210,::-1];ink=np.all(cap==INK[0],axis=2)
    yy,xx=np.where(ink);require(len(xx)>0 and np.array_equal(ink[yy.min():yy.max()+1,xx.min():xx.max()+1],text),'missing/dirty Press Start glyphs')
    require(abs(int(xx.min()+xx.max())-(cap.shape[1]-1))<=1,'off-center Start prompt')
    views=[];centers=[];distinct=set(); start=anchors['title-start'];end=anchors['title-end']
    for i,f in enumerate(segment(video,start,end)):
        seen=rgb555(f)
        require(np.array_equal(seen[18:97,12:180],still[18:97,12:180]),'title wordmark changed during flyby')
        require(np.array_equal(f[193:211,110:210],ref[193:211,110:210]),'Start prompt flicker')
        ys,xs=np.where(seen[101:146,:]!=still[101:146,:]);distinct.add(seen[101:146,:].tobytes())
        if len(xs)>=90:centers.append(int(np.median(xs)))
        if i%4==0: views.append(rgb_image(f))
    require(len(distinct)>=12 and centers and max(centers)-min(centers)>=35,'no substantial patrol motion over stable matte')
    views[0].save(out/'opening.webp',save_all=True,append_images=views[1:],loop=0,lossless=True,duration=round(4000/fps),method=2)
    rgb_image(picture(run,'registry')).save(out/'registry.png')
    return dict(frames=[start,end],distinct_flyby_rows=len(distinct),centroid_x=[min(centers),max(centers)],start_glyph_ink=int(ink.sum()))


def nibble(buf,shape):
    b=np.frombuffer(buf,np.uint8);return np.stack((b>>4,b&15),axis=-1).reshape(shape)


def models():
    bank=(ROOT/'assets/fort-motion.bin').read_bytes();res=[]
    for i,record in enumerate(records(ROOT/'assets/field-forts.lz',[4064]*9)):
        ptr,x,y,w,h=struct.unpack_from('>IBBBB',bank,i*8)
        frames=np.repeat(nibble(record[32:1376],(1,48,56)),32,axis=0)
        frames[:,y:y+h,x:x+w]=nibble(bank[ptr:ptr+32*w*h//2],(32,h,w))
        require(len({p.tobytes() for p in frames})==32,f'fort {i}: repeated authored phase')
        res.append((frames,np.frombuffer(record[:32],'>u2')))
    return res


def field(run,label,models,frames):
    vram,commands=read_commands(run/(label+'.mc0')); side=int(label.endswith('enemy')); results={};bounds=[]
    for _,q in commands:
        info=body_info(q)
        if not info or info[3]!='fort' or info[0]//2%2!=side:continue
        id=info[0]//4; poses,palette=models[id]; require(not info[5],label+': unexpected wreck')
        if side:poses=poses[:,:,::-1]
        require(np.array_equal(np.frombuffer(vram,'<u2',count=16,offset=q[3]*8),palette),label+': palette mismatch')
        resident=np.flatnonzero(np.all(poses==texture(vram,q),axis=(1,2)))
        require(len(resident)==1,label+': inactive/wrongly patched body submitted')
        x,y=signed(q[6])+160,signed(q[7])+112
        py,px=np.where(poses.any(0));box=[x+int(px.min()),y+int(py.min()),x+int(px.max())+1,y+int(py.max())+1]
        require(box[0]>=0 and box[2]<=320 and box[1]>=26 and box[3]<=164,label+': building under HUD/outside field '+str(box))
        bounds.append(box)
        # Only changing texels vote. Transparent texels of a candidate are
        # don't-care; constant walls and unrelated terrain cannot win a phase.
        yy,xx=np.where(np.any(poses!=poses[0],axis=0));targets=poses[:,yy,xx]; opaque=targets!=0
        # During deployment the horizontal light on a fort cycles through
        # the eight ambient tables in weather.inc. Match each entire pose
        # under one installed light, never a best fit per pixel.
        if q[2]&4:
            start=0x688a0
            require(start<=q[14]*8<start+64,label+': non-ambient lighting')
            ramps=np.frombuffer(vram,'<u2',count=32,offset=start).reshape(8,4)
            require(np.array_equal(ramps[:,:2],ramps[:,3:1:-1]),label+': non-horizontal ramp')
            lit=horizontal_light((palette[poses]&32767).reshape(-1,poses.shape[2]),ramps[:,:2])
            expect=lit.reshape(8,*poses.shape)[:,:,yy,xx]
        else:
            expect=(palette[targets]&32767)[None]
        votes=opaque.sum(1);seen={};ordered=[]
        for j,img in enumerate(frames):
            obs=img[yy+y,xx+x];hits=((expect==obs)&opaque).sum(2).max(0);scores=hits/np.maximum(votes,1)
            idx=int(scores.argmax())
            if scores[idx]<.9 or hits[idx]<10 or np.count_nonzero(scores==scores[idx])!=1:continue
            seen.setdefault(idx,j);ordered.append(idx)
        require(len(seen)>=8,f'{label} fort {id}: only {len(seen)} uniquely matched poses: {seen}')
        results[str(id)]=dict(bounds=box,foot=[x+28,y+44],active_pose=int(resident[0]),movie_poses=seen,matched_scanouts=len(ordered),changing_texels=len(xx))
    require(len(bounds)==3,label+': missing installation')
    bounds.sort(key=lambda r:r[1]);gaps=[b[1]-a[3] for a,b in zip(bounds,bounds[1:])]
    require(min(gaps)>=1,label+': vertical silhouettes overlap')
    require(len({v['foot'][0] for v in results.values()})==1,label+': anchors do not form a vertical line')
    order=sorted(results,key=lambda k:results[k]['foot'][1])
    require([int(k)%3 for k in order]==([0,1,2] if side else [2,1,0]),label+': wrong approach order')
    return dict(installations=results,vertical_clear_pixels=gaps)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('run',type=Path);p.add_argument('out',type=Path);p.add_argument('--native-movie',type=Path)
    p.add_argument('--field-only', action='store_true',
                   help='measure both bases on all theaters without a title sequence')
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True); video=cv2.VideoCapture(str(a.native_movie or a.run/'display.mov'))
    require(video.isOpened(),'cannot open movie');fps=video.get(cv2.CAP_PROP_FPS);anchors=locate(video,a.run,FIELDS if a.field_only else LABELS)
    report=dict(run=str(a.run),fps=fps,anchors=anchors,fields={})
    if not a.field_only: report['title']=opening(video,a.run,a.out,anchors,fps)
    basis=models();rows,words=atlas();gallery=Image.new('RGB',(640,3*140)); loops=[]
    for i,label in enumerate(FIELDS):
        end=anchors[label];start=end-round(3.1*fps); frames=list(segment(video,start,end))
        result=field(a.run,label,basis,[rgb555(f) for f in frames]);result['movie_frames']=[start,end]
        shadow=inspect(a.run,label,rows,words);result['grounded_shadow_pixels']=shadow['visible_by_kind'].get('fort',0)
        require(result['grounded_shadow_pixels']>=8,label+': no registered shadow on scanout')
        report['fields'][label]=result;gallery.paste(rgb_image(frames[-1][26:166]),((i%2)*320,(i//2)*140))
        if i%2==0:loops.append([rgb_image(f[26:161,0:173]) for f in frames[::4]])
    for side in ('home','enemy'):
        ids={int(k) for label,r in report['fields'].items() if label.endswith(side) for k in r['installations']}
        require(ids==set(range(9)),side+': incomplete faction/tier coverage')
    video.release(); gallery.save(a.out/'bases.png');tiles=[]
    for f in zip(*loops):
        im=Image.new('RGB',(519,135))
        for i,tile in enumerate(f):im.paste(tile,(i*173,0))
        tiles.append(im)
    tiles[0].save(a.out/'garrisons.webp',save_all=True,append_images=tiles[1:],loop=0,lossless=True,duration=round(4000/fps),method=2)
    (a.out/'watchfire.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:{'poses':[len(v['movie_poses']) for v in r['installations'].values()],'gap':r['vertical_clear_pixels']} for k,r in report['fields'].items()}))

if __name__=='__main__':main()
