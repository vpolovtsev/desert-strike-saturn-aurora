"""Draw the Lantern meshes directly into indexed Saturn frame banks.

python tools/lantern_units.py          # preview + binary candidates
python tools/lantern_units.py --apply  # install the checked candidate banks
"""
import sys,struct
from pathlib import Path
import numpy as np
from PIL import Image

from lantern_models import chassis
from ink_wing import pack_bank,packed,colorize
from lantern_layout import allocate_cuts,pack_turns
from cel_codec import encode,decode

ROOT=Path(__file__).resolve().parents[1]
QA=ROOT/'build/qa/lantern'
QA.mkdir(exist_ok=True,parents=True)
# Contour, mechanicals, enamel, heraldry and optical materials.
PALETTES=[
'0b101e 142339 29415b 4e7181 83adbc 416072 849ab5 d6e2e1 fff9df 8f381b df5520 ff9c32 005476 0ae0ed baffff',
'0f0c25 201641 392764 7651aa c8a1eb 92401c dc8229 ffc553 fff1ad 41448b 8678ef bdadfa 064eba 29cfff ebffff',
'150e25 301330 562043 95365a e07078 774744 b48363 f8d79d fff5da 8b163e e83f53 ff7056 117568 59f196 e6ff9b']
SPECIAL=[
('233e75 4875ae 82b8fb d6f8ff','1f475f 178ba5 62eafd','983a16 ff963a ffef91'),
('55477d 8e77c2 d6abe8 fff4d5','a34b21 fcb83d ffe459','048380 26ffb8 ceffde'),
('482655 70529e b786e8 ffe1d3','277066 37b69c bcf479','be243f ff6250 fff8ad')]
# Limits apply to all frames in an animation including the key extremes.
SIZES=[(32,24),(36,27),(38,27),(36,26),(38,28),
       (32,29),(34,31),(39,27),(33,31),(37,25),
       (21,17),(35,25),(28,28),(36,24),(36,28)]

def palette(i,alt=False):
    race,k=divmod(i,5)
    colors=PALETTES[race].split()
    if alt: colors=colors[:5]+(' '.join(SPECIAL[race])).split()
    def rgb(h):
        r,g,b=bytes.fromhex(h)
        return 0x8000|(r>>3)|((g>>3)<<5)|((b>>3)<<10)
    return struct.pack('>16H',0,*map(rgb,colors))

def project(m,angle,tilt=32):
    a,t=np.radians([angle,tilt])
    u,v=np.cos(a),np.sin(a)
    h,b=np.sin(t),np.cos(t)
    pts=np.concatenate([tri for _,tri in m.parts])
    mat=np.repeat([i for i,_ in m.parts],[len(g) for _,g in m.parts])
    return pts@np.array([[u,v*h,v*b],[-v,u*h,u*b],[0,-b,h]]),mat

def fit(views,w,h):
    low=np.min([v.reshape(-1,3).min(0) for v,_ in views],axis=0)
    high=np.max([v.reshape(-1,3).max(0) for v,_ in views],axis=0)
    scale=min((w-2)/(high[0]-low[0]),(h-2)/(high[1]-low[1]))
    return scale,(low[0]+high[0])/2,high[1]

def fringe(a):
    padded=np.pad(a,1,mode="edge")
    return np.maximum.reduce((a,padded[2:,1:-1],padded[:-2,1:-1],padded[1:-1,2:],padded[1:-1,:-2]))

def draw(view,placement,studio=False):
    # Vectorized barycentric visibility. Every triangle contributes only its
    # bounding box. Resolve depth before selecting one of 15 CLUT entries.
    tri,materials=view
    scale,x0,y0=placement
    w,h,baseline=(96,80,73) if studio else (48,40,35)
    tri=(tri-[x0,y0,0])*scale+[w/2,baseline,0]
    normals=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    valid=np.abs(normals[:,2])>1e-7
    normals=normals[valid]
    tri=tri[valid]; materials=materials[valid]
    normals*=np.sign(normals[:,2,None])/np.linalg.norm(normals,axis=1)[:,None]
    intensity=np.clip(normals@[-.51,-.76,.39]+.018,0,.9999)
    lo=np.maximum(0,np.ceil(tri[:,:,:2].min(1)-.5)).astype(int)
    hi=np.minimum([w,h],np.floor(tri[:,:,:2].max(1)-.5)+1).astype(int)
    dx,dy=np.maximum(hi-lo,0).T
    counts=dx*dy
    ids=np.repeat(np.arange(len(counts)),counts)
    offsets=np.arange(len(ids))-np.repeat(np.cumsum(counts)-counts,counts)
    x=lo[ids,0]+offsets%dx[ids];y=lo[ids,1]+offsets//dx[ids]
    a=tri[:,0];b=tri[:,1]-a;d=tri[:,2]-a
    den=b[:,0]*d[:,1]-b[:,1]*d[:,0]
    rx=x+.5-a[ids,0]; ry=y+.5-a[ids,1]
    u=(rx*d[ids,1]-ry*d[ids,0])/den[ids]
    v=(ry*b[ids,0]-rx*b[ids,1])/den[ids]
    good=(u>=-1e-7)&(v>=-1e-7)&(u+v<=1.0000001)
    z=a[ids,2]+u*b[ids,2]+v*d[ids,2]
    dest=(y*w+x)[good]
    order=np.lexsort((z[good],dest))
    nearest=np.flatnonzero(good)[order[np.r_[np.diff(dest[order])!=0,True]]]
    out=np.zeros((h,w),dtype=np.uint8)
    lights=np.array([4,4,3,3])[materials]
    pigments=np.array([2,6,10,13])[materials]+(lights*intensity).astype(int)
    out[y[nearest],x[nearest]]=pigments[ids[nearest]]
    # A one-pixel ink boundary and a cool occlusion edge where two parts
    # overlap are stable even at 20 pixels wide. Preserve bright lenses.
    depth=np.full((h,w),-500.)
    depth[y[nearest],x[nearest]]=z[nearest]
    shadow=(fringe(depth)-depth>scale*1.56)
    out[shadow&(out>1)&(out<13)]=2
    out[(out==0)&(fringe(out)>0)]=1
    return Image.fromarray(out)

def bake(i):
    models=[chassis(i,key) for key in range(16)]
    banks=[]
    # Fixed front, rear, down, up and side cameras. A two-degree offset
    # keeps the smallest Choir gait distinguishable from directly behind.
    for angle in (36,-36,89,-87 if i==10 else -89,0):
        poses=[project(model,angle) for model in models]
        scale,x,y=fit(poses,*SIZES[i])
        if not banks: normal=scale
        placement=(min(scale,normal*1.06),x,y)
        images=[draw(v,placement) for v in poses]
        banks.append((palette(i),images))
        if len(set(map(packed,images)))<16:
            raise ValueError(f"duplicate pose: chassis {i} at {angle} degrees")
    studies=[]
    for angle,tilt,key in [(36,26,0),(4,18,3),(143,29,6),(53,36,13)]:
        view=project(models[key],angle,tilt)
        studies.append(draw(view,fit([view],88,65),True))
    return banks,studies

def gallery(rows,dest,factor):
    w,h=rows[0][0].size
    sheet=Image.new('RGB',(w*len(rows[0]),h*len(rows)),(42,58,76))
    for y,row in enumerate(rows):
        for x,im in enumerate(row):
            sheet.paste(im,(x*w,y*h),im)
    sheet.resize((sheet.width*factor,sheet.height*factor),Image.Resampling.NEAREST).save(QA/dest)

def main():
    records=[];turns=[];studies=[]
    for i in range(15):
        (main,*extra),views=bake(i)
        records.append(main); turns.extend(extra); studies.append(views)
    # The field pilot highlight shares one standard and one specialist
    # palette per fleet, replacing only the outer contour ink at runtime.
    for race in range(3):
        for kit in (False, True):
            assert len({palette(5*race+k,kit) for k in range(5)})==1
    gallery([[colorize(recs[1][0],recs[0]) for recs in records[r:r+5]] for r in (0,5,10)],'units.png',4)
    gallery([[colorize(studies[i][0],palette(i)) for i in range(r,r+5)] for r in (0,5,10)],'models.png',2)
    gallery([[colorize(v,palette(i)) for v in vs] for i,vs in enumerate(studies)],'armory.png',1)
    gallery([[colorize(im,palette(i,True)) for im in ims] for i,(_,ims) in enumerate(records)],'poses.png',1)
    gallery([[colorize(ims[0],clut) for clut,ims in [main,*turns[i*4:i*4+4]]]
             for i,main in enumerate(records)],'bearings.png',2)
    if '--preview' in sys.argv: return
    meta=[]
    wings=pack_bank(records,meta)
    turn=pack_turns(turns,meta)
    cuts=allocate_cuts(meta)
    studio=bytearray(60*4)
    for i,view in enumerate(v for row in studies for v in row):
        raw=packed(view)
        payload=encode(raw)
        assert decode(payload,len(raw))==raw
        struct.pack_into('>I',studio,4*i,len(studio))
        studio.extend(payload)
    data={'wing-frames.bin':wings,'bearings.bin':turn,'field-cuts.bin':cuts,
          'specialist-cluts.bin':b''.join(palette(i,True) for i in range(15)),
          'chassis-inks.bin':b''.join(palette(i) for i in range(15)),
          'studio-views.bin':studio}
    print('Total ROM',len(wings)+len(turn)+len(studio))
    for name,body in data.items():
        print(name,len(body))
        (QA/name).write_bytes(body)
        if '--apply' in sys.argv: (ROOT/'assets'/name).write_bytes(body)

if __name__=='__main__': main()
