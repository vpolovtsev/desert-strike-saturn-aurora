"""Black Iris logotype. Hand-cut, sloped steel and amber faces at native size.

The words, display capitals, wing motif and bevels below are the entire
source. No desktop fonts. Two sets of twelve silver and gold luminances are
repeated across eight diagonal strips for the in-game moving specular.
"""
from pathlib import Path

import cv2
import numpy as np
from PIL import Image,ImageDraw
from solstice_terrain import rgb24,quantize

ROOT=Path(__file__).resolve().parents[1]
OUTPUT=ROOT/'build/qa/solstice/cinema'
S,W,H=5,192,96
Y,X=np.mgrid[:S*H,:S*W].astype('f')/S
# Coordinates relative to a 28-unit cap. Apertures follow the positive shape.
DIE={
    'D':(26,[(0,0),(21,0),(26,5),(26,21),(19,28),(0,28)],
         [(8,6),(16,6),(18,8),(18,19),(15,22),(8,22)]),
    'E':(25,[(0,0),(25,0),(22,6),(8,6),(8,11),(22,11),(19,17),
             (8,17),(8,22),(25,22),(22,28),(0,28)]),
    'S':(27,[(6,0),(27,0),(24,6),(10,6),(8,8),(8,10),
             (21,10),(26,15),(26,22),(20,28),(0,28),(3,22),(16,22),
             (18,20),(18,17),(5,17),(0,12),(0,6)]),
    'R':(27,[(0,0),(21,0),(26,5),(26,13),(20,18),(27,28),(17,28),
             (11,18),(8,18),(8,28),(0,28)],
         [(8,6),(16,6),(18,7),(18,10),(16,12),(8,12)]),
    'T':(28,[(0,0),(28,0),(25,7),(17,7),(17,28),(9,28),(9,7),(0,7)]),
    'I':(10,[(0,0),(10,0),(10,28),(0,28)]),
    'K':(29,[(0,0),(8,0),(8,11),(11,11),(19,0),(29,0),(17,14),
             (28,28),(18,28),(10,17),(8,17),(8,28),(0,28)]),
}
# Compact navigator's alphabet, five bits to each master row.
CAPS={
    'A':(14,17,17,31,17,17,17),'B':(30,17,17,30,17,17,30),
    'C':(15,16,16,16,16,16,15),'E':(31,16,16,30,16,16,31),
    'G':(15,16,16,23,17,17,15),'H':(17,17,17,31,17,17,17),
    'I':(14,4,4,4,4,4,14),'K':(17,18,20,24,20,18,17),
    'L':(16,16,16,16,16,16,31),'N':(17,25,25,21,19,19,17),
    'R':(30,17,17,30,20,18,17),'S':(15,16,16,14,1,1,30),
    'T':(31,4,4,4,4,4,4),'U':(17,17,17,17,17,17,14)
}


def shape(s, y0, x0, width, height):
    word=Image.new('L',(S*W,S*H))
    pen=ImageDraw.Draw(word)
    space=2.85
    scale=width/(sum(DIE[c][0] for c in s)+space*(len(s)-1))
    pos=x0
    for c in s:
        advance,*parts=DIE[c]
        for i,part in enumerate(parts):
            outline=[(round(S*(pos+x*scale+.23*(28-y))),round(S*(y0+height*y/28)))
                     for x,y in part]
            pen.polygon(outline,fill=0 if i else 255)
        pos+=(advance+space)*scale
    return np.asarray(word)>0


def metal(layer, mask, top, height, amber):
    # Directional bevel, a dark extruded return, and a reflected light bar.
    d=cv2.distanceTransform(mask.astype('u1'),cv2.DIST_L2,5)/S
    v,u=np.gradient(d)
    edge=np.clip(1.55-d,0,1)
    t=(Y-top)/height
    if amber:
        points=[(255,249,190),(255,214,103),(255,175,54),
                (224,88,18),(255,138,24),(255,220,92)]
    else:
        points=[(255,255,248),(192,237,247),(155,204,229),
                (67,123,173),(153,208,242),(248,252,255)]
    levels=np.array([0,.30,.47,.51,.82,1])
    base=np.stack([np.interp(t,levels,ramp) for ramp in zip(*points)],-1).astype('f')
    bevel=(v*4.6+u*3.35)*edge
    base+=np.where(bevel>0,bevel*116,bevel*138)[...,None]
    # Pale short machining streaks across the face, never a random texture.
    glint=(np.maximum(0,np.cos((X+Y*.48+32)*.098))**10)
    base+=glint[...,None]*24
    outer=cv2.dilate(mask.astype('u1'),np.ones((S*3+1,S*3+1),'u1'))>0
    for dy in (4.4,3.8,3,2.1,1.1,0):
        m=np.roll(outer,(round(dy*S),-round(dy*S*.27)),axis=(0,1))
        layer[m]=(2,5,17)
    for dy in (2.7,1.9,1.4):
        m=np.roll(mask,(round(dy*S),-round(dy*S*.27)),axis=(0,1))
        layer[m]=(108,40,21) if amber else (30,72,107)
    edgeink=(d>0)&(d<.4)&(v+u>0)
    base[edgeink]=(255,248,196) if amber else (248,255,255)
    layer[mask]=base[mask].clip(8,255)


def legend(out,text,y,step,ink,shadow):
    x=(W-((len(text)-1)*step+5))//2
    for c in text:
        for line,row in enumerate(CAPS.get(c,())):
            for col in range(5):
                if row&(16>>col):
                    out[y+line+1,x+col]=shadow
                    out[y+line,x+col]=ink
        x+=step


def main():
    OUTPUT.mkdir(exist_ok=True,parents=True)
    dest=np.zeros((H*S,W*S,3),'f')
    top=shape('DESERT',14,10,172,28)
    low=shape('STRIKE',46,5,169,30)
    metal(dest,top,14,28,False)
    metal(dest,low,46,30,True)
    out=cv2.resize(dest,(W,H),interpolation=cv2.INTER_AREA).astype('u1')
    # Gold sight on the lower bar, navigation dashes aligned with the tagline.
    legend(out,'THE SIGNAL RUN',1,8,(182,227,245),(11,25,54))
    legend(out,'BLACK IRIS',85,10,(255,222,147),(9,17,34))
    for left,right,y,color in ((10,32,4,(73,163,210)),(8,40,88,(249,144,56))):
        for x in range(left,right):
            for u in (x,W-1-x):
                out[y,u]=np.array(color)*(x-left+4)/(right-left+4)
                out[y+1,u]=(6,14,34)
        for i in range(3):
            for v in range(-i,i+1):
                for u in (right+4-i,W-5-right+i):out[y+v,u]=color
    # Preserve fine edge blends and luminescent type separately from the
    # long reflective facets. Bright bands are indexed by longitude.
    solid=out.max(axis=-1)>0
    mask=cv2.resize((top|low).astype('f'),(W,H),interpolation=cv2.INTER_AREA)>.96
    palette=np.zeros(256,'>u2')
    codes=np.zeros((H,W),'u1')
    edges=solid&~mask
    pal,idx=quantize(out[edges,None,:],95)
    palette[1:96]=pal
    codes[edges]=1+idx.reshape(-1)
    y,x=np.mgrid[:H,:W]
    for amber in (0,1):
        m=mask&((y>=45)==amber)
        pal,idx=quantize(out[m,None,:],10)
        for k in range(8):
            offset=96+20*k+amber*10
            palette[offset:offset+10]=pal
        bands=np.minimum(7,((x[m]+y[m]*.46-10)//26).astype('i4').clip(0))
        codes[m]=96+20*bands+amber*10+idx.reshape(-1)
    rgb=rgb24(palette[codes])
    rgb[~solid]=(8,9,27)
    Image.fromarray(rgb).save(OUTPUT/'wordmark.png')
    Image.fromarray(rgb).resize((W*4,H*4),Image.Resampling.NEAREST).save(OUTPUT/'wordmark-4x.png')
    (ROOT/'assets/solstice-type.bin').write_bytes(palette.tobytes()+codes.tobytes())


if __name__=='__main__':
    main()
