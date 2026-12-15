"""Lantern shoreline machines and capturable uplinks. All-new indexed recipes.

Run python tools/lantern_neutral.py from the project tree. The bake includes
the old unit contact masks unchanged. Each uplink uses a single moving bitmap
with three palettes. The lower seat is stationary for the entire 32-pose loop.
"""
from math import cos, sin, tau
from struct import pack
import json
import numpy as np
from PIL import Image, ImageDraw
from cel_codec import encode_min, decode
from field_fittings import contact
from lantern_forts import Canvas, ROOT, OUT, frame, foundation, packed, shadow, words


class Panel(Canvas):
    def __init__(self, shore):
        self.im=Image.new('L',(56,64) if shore else (32,32))
        self.d=ImageDraw.Draw(self.im)

    def strut(self,a,b,w,c):
        self.d.line([a,b],fill=1,width=w+2)
        self.d.line([a,b],fill=c,width=w)

    def arc(self,x,y,w,h,skew,phase,c):
        def pos(p):
            u=w*cos(p)
            return round(x+u),round(y+h*sin(p)+skew*u)
        self.d.line([pos(i*tau/64) for i in range(65)],fill=c)
        return pos(phase)


def mill(s,a):
    # Mesa. A wind survey station rests on four separate footings. A painted
    # blade and a light at its tip let the eye follow the entire revolution.
    s.plate(28,47,21,4,5,2,3)
    s.plate(28,45,19,3,7,3,5)
    for k in (-1,1):
        x=28+13*k
        s.plate(x,43,6,5,7,2,4)
        s.box(2,x-3,44,7,3)
        s.box(11,x-2,45,4,1)
        s.strut((x,42),(28+3*k,24),3,4)
        s.l(7,x-1,41,27+3*k,24)
        s.l(6,x,43,28-4*k,32)
        s.l(4,x,44,28-4*k,33)
        s.l(14,x-3,49,x,50,x+3,49)
    s.box(2,25,21,7,25)
    s.box(5,26,23,2,22)
    s.plate(28,44,8,6,8,3,6)
    s.box(2,25,45,7,6)
    for y in (46,48,50):s.box(5,26,y,5,1)
    s.box(11,26,46,5,1)
    s.box(14,21,46,2,3)
    s.l(9,23,42,26,41,31,41)
    s.l(7,33,45,34,48)
    s.l(14,23,53,28,55,33,53)
    s.plate(28,21,7,4,7,3,4)
    for i in range(5):
        f=a+i*tau/5
        def pos(u,v):
            return 28+round(.86*(u*cos(f)-v*sin(f))),22+round(.75*(u*sin(f)+v*cos(f)))
        def blade(color,*pairs):
            s.d.polygon([pos(u,v) for u,v in pairs],fill=color)
        blade(2,(3,-1),(17,-4),(20,1),(14,4),(4,2))
        blade(13 if i==0 else 5,(4,0),(16,-3),(19,1),(14,3))
        blade(14 if i==0 else 8,(4,0),(17,-4),(19,1))
        s.d.line([pos(12,-2),pos(14,2)],fill=14 if i else 9)
        if i==0:s.glint(*pos(18,0))
    s.disc(1,28,22,5)
    s.disc(6,28,22,4)
    s.disc(2,28,22,3)
    s.disc(10,28,22,2)
    s.box(12,27,21,2,2)


def observatory(s,a):
    # Vault. The central ice sun remains visible through two opposing orbits.
    for y,r,h in ((50,22,8),(46,20,7),(42,16,6)):
        s.oval(2,28,y+1,r,h)
        s.oval(13,28,y,r,h)
        s.oval(15,28,y-2,r,h)
        s.oval(4,28,y-3,r-1,h)
    for i in (-1,1):
        x=28+17*i
        s.p(3,x-4,46,x,31,x+4,46)
        s.l(14,x-3,43,x,30,x+3,43)
        s.l(15,x-1,37,x,31)
        s.box(11,x-1,41,2,3)
    s.oval(2,28,40,12,4)
    s.oval(13,28,38,10,3)
    s.oval(5,28,37,9,2)
    s.p(14,22,39,28,25,34,39,28,42)
    s.p(15,22,39,28,27,28,41)
    s.l(11,28,48,28,54)
    s.l(12,28,35,28,40)
    s.l(14,24,37,28,41,32,37)
    s.l(8,26,37,28,39,30,37)
    s.l(15,22,49,28,54,34,49)
    for dx in (-5,5):s.l(15,28+dx,48,28,52)
    for i in range(16):
        p=tau*i/16
        x,y=28+round(18*cos(p)),22+round(18*sin(p))
        s.dot(15,x,y)
        if i==12:s.glint(x,y+1)
    for i in (-1,1):
        point=s.arc(28,22,14,6,.54*i,i*a,13)
        s.disc(14,*point,2)
        s.dot(9,*point)
    s.disc(1,28,22,11)
    s.disc(15,28,22,10)
    s.disc(3,28,22,9)
    s.disc(10,28,22,8)
    s.disc(11,27,21,7)
    s.disc(12,26,19,5)
    s.oval(9,25,18,2,1)
    s.arc(28,22,8,3,-.3,a,10)
    x,y=s.arc(28,22,15,5,-.17,a,15)
    s.disc(1,x,y,3)
    s.disc(14,x,y,2)
    s.glint(x,y)


def garden(s,a):
    # Fen. A seed lantern above a mangrove fan. The outer shell stays planted,
    # the three luminous fruits ride separate points on a rising spiral.
    s.oval(1,28,47,21,10)
    s.oval(3,28,45,19,10)
    for i in (-1,1):
        for k in range(4):
            x,y=28+i*(23-5*k),45+4*k
            s.p(2,x,y,x-i*3,y-10,28,27,x-i*6,y-7)
            s.p(5,x,y-1,x-i*4,y-11,28,27,x-i*4,y-6)
            s.l(7,x,y,x-i*3,y-9,28,29)
            s.l(15,x,y,x-i,y-4)
        for x,y in ((28+19*i,26),(28+13*i,16),(28+6*i,10)):
            s.p(3,x-i*3,y-5,x+i*4,y,x,y+8,28,41)
            s.p(5,x-i*3,y-5,x+i*3,y,x-i*3,y+12)
            s.l(8,x-i*3,y-5,x+i*2,y,x+i,y+4)
            s.l(15,x-i*3,y-5,x-i*2,y)
            s.disc(7,x,y,2)
            s.dot(9,x-1,y-1)
    s.oval(2,28,31,13,16)
    s.oval(10,28,30,11,14)
    y=25+round(2*sin(a))
    s.oval(11,28,y,9+round(cos(a)),11)
    s.oval(12,27,y-2,6,9)
    s.oval(9,26,y-5,4,3)
    # The ring of a seed within the fruit gives it a core even at 1x.
    s.oval(10,29,y+3,4,7)
    s.oval(2,29,y+3,3,6)
    s.oval(7,29,y+3,2,4)
    s.oval(9,28,y+2,1,2)
    s.l(12,21,y+2,23,y+6,25,y+8)
    for j in range(3):
        p=a+tau*j/3
        x,y=28+round(13*cos(p)),29+round(6*sin(p)+4*cos(p))
        s.disc(2,x,y,3)
        s.disc(11,x,y,2)
        s.disc(12,x-1,y-1,1)
        if j==0:s.glint(x,y)
    for i in (-1,1):
        for j in range(3):
            x=28+i*(16-5*j)
            y=40+4*j
            s.pod(x,y,5)
            s.l(15,x-3*i,y-3,x+3*i,y-8,x+1*i,y-3)
            s.oval(2,x,y,3,2)
            s.oval(10,x,y,2,1)
            s.dot(11,x-1,y-1)
    s.orbit(28,22,8,9,a)


# The shaft and ceramic housing have slightly different materials by theater.
# Six indices remain exclusively for the owner, even during a glint.
SHELL=[
    '0b1224 132336 233c53 3c5f72 73919d acc2c3 f0eee0 fffcf2 2f454a',
    '110e28 211836 362b50 645384 8e82af bca8cf e9dbee fffdf9 3d365e',
    '1b1122 281b2b 453244 6e5660 978178 bfaa94 e4dac0 fff2cc 523744',
]
SIGNAL=[
    '60350b 985014 de7807 ffad0a ffdb41 fff8bb',
    '005250 007d75 00bd9a 14f0bc 73ffde defff1',
    '68142d 9f1334 dd1533 ff3939 ff806b ffd8b8',
]


def relay_palette(b,owner):
    return bytes(2)+b''.join(pack('>H',0x8000|(r>>3)|((g>>3)<<5)|((b>>3)<<10))
                              for r,g,b in (bytes.fromhex(c) for c in (SHELL[b]+' '+SIGNAL[owner]).split()))


def uplink(s,b,a):
    # The status band follows the front edge of the plate on all three sites.
    s.plate(16,21,12,2,6,2,3)
    s.plate(16,20,9,3,7,2,4)
    s.l(12,5,24,12,27,20,27,27,24)
    s.l(13,6,24,12,26,20,26,26,24)
    s.box(1,13,16,7,8)
    s.box(5,14,16,5,7)
    s.box(12,15,18,3,5)
    s.box(15,16,18,1,4)
    if b==0:
        for i in (-1,1):
            x=16+7*i
            s.box(2,x-2,13,5,9)
            s.box(6,x-1,13,3,8)
            s.box(13,x-1,15,3,3)
            s.box(8,x-1,13,3,1)
        s.plate(16,10,8,4,4,2,4)
        s.box(1,10,5,13,11)
        s.box(11,11,6,11,9)
        s.box(13,12,6,9,8)
        x=16+round(cos(a)*3)
        s.box(14,x-1,7,3,6)
        s.box(15,x,7,1,5)
        s.box(11,12,13,9,1)
        s.box(14,12,6,9,1)
        s.l(12,12,9,14,11,18,11,20,9)
        s.box(15,x-1,7,2,2)
        dx=round(10*cos(a))
        dy=round(3*sin(a))
        s.l(5,16-dx,7-dy,16,5,16+dx,7+dy)
        s.box(13,12,15,9,1)
        s.disc(12,16+dx,7+dy,2)
        s.dot(15,16+dx,7+dy)
        s.box(8,15-dx,6-dy,3,2)
    if b==1:
        for i in (-1,1):
            x=16+9*i
            s.p(3,x-2,20,x,9,x+2,20,16,23)
            s.l(7,x-1,17,x,9,x+2,20)
            s.l(13,x,16,x,19)
        y=11+round(1.5*sin(a))
        s.p(1,16,y-7,24,y,16,y+8,8,y)
        s.p(11,16,y-6,23,y,16,y+7,9,y)
        s.p(13,16,y-6,22,y,16,y+5,9,y)
        s.p(14,16,y-6,15,y,10,y)
        s.l(15,15,y-4,14,y-1)
        s.p(12,17,y,22,y,17,y+4)
        s.l(14,15,y+1,16,y+4)
        s.orbit(16,y,5,5,a,.1)
        x,y=s.arc(16,11,10,4,-.25,a,7)
        s.disc(13,x,y,2)
        s.dot(15,x,y)
    if b==2:
        for i in (-1,1):
            x=16+i*9
            s.p(3,x,23,x-i*2,16,x+i*2,9,x+i*3,17)
            s.l(7,x,20,x+i*2,9)
            s.l(13,x+i,17,x+i,14)
        y=11+round(sin(a))
        s.oval(1,16,y,7,8)
        s.oval(11,16,y,6,7)
        s.oval(13,16,y-1,5,6)
        s.oval(14,15,y-2,4,4)
        s.oval(15,14,y-4,2,1)
        x=16+round(2*sin(a))
        s.oval(10,x,y,1,3)
        s.orbit(16,y,6,6,a)
        for i in (-1,1):
            x=16+i*(6+round(2*cos(a)))
            s.l(6,16+i*5,9,x,4)
            s.disc(13,x,4,1)
            s.dot(15,x,4)


def image(i,k):
    s=Panel(i<3)
    a=tau*k/32
    if i<3:(mill,observatory,garden)[i](s,a)
    else:uplink(s,i-3,a)
    return s.closed()


def preview(frames):
    views=[]
    for i,poses in enumerate(frames):
        data=[]
        for owner in range(1 if i<3 else 3):
            pal=words(i) if i<3 else relay_palette(i-3,owner)
            clut=np.frombuffer(pal,'>u2').astype(np.uint32)
            channels=np.stack((clut&31,(clut>>5)&31,(clut>>10)&31),axis=-1)*255//31
            channels[0]=[49,63,78]
            data.append(channels[poses].astype(np.uint8))
        views.append(data)
    movie=[]
    for k in range(32):
        plate=Image.new('RGB',(168,160),(49,63,78))
        for i,model in enumerate(views):
            for j,strip in enumerate(model):
                plate.paste(Image.fromarray(strip[k]),((i%3)*56+(12 if i>=3 else 0),64+32*j if i>=3 else 0))
        if k==0:plate.save(OUT/'neutral-native.png')
        movie.append(plate.resize((672,640),Image.Resampling.NEAREST))
    movie[0].save(OUT/'neutral.png')
    movie[0].save(OUT/'neutral.webp',save_all=True,append_images=movie[1:],lossless=True,duration=70,loop=0)


def main():
    OUT.mkdir(exist_ok=True,parents=True)
    frames=[np.stack([image(i,k) for k in range(32)]) for i in range(6)]
    preview(frames)
    directory=bytearray()
    patches=bytearray()
    landmarks=bytearray()
    records=[]
    metrics=[]
    neutral=[]
    for i,cels in enumerate(frames):
        distinct=len({c.tobytes() for c in cels})
        yy,xx=np.where(np.any(cels!=cels[0],axis=0))
        u,v=int(xx.min())&~7,int(yy.min())
        w,h=((int(xx.max())+8)&~7)-u,int(yy.max())+1-v
        y,x=np.where(cels.any(axis=0))
        item=dict(model=i,distinct=distinct,patch=[u,v,w,h],
                  bounds=[int(x.min()),int(y.min()),int(x.max()),int(y.max())])
        if i>=3:
            item['min_owner_pixels']=int(np.min(np.sum(cels>=10,axis=(1,2))))
        print(item)
        metrics.append(item)
        directory.extend(pack('>IBBBB',48+len(patches),u,v,w,h))
        patches.extend(packed(cels[:,v:v+h,u:u+w]))
        base=packed(cels[0])
        if i<3:landmarks.extend(words(i)+base*2)
        else:records.append(b''.join(relay_palette(i-3,j) for j in range(3))+base*4)
        neutral.append(shadow(cels[0]>0,3 if i<3 else 4,False))
    motions=directory+patches
    records.append(pack('>2H',0,0x8000)+bytes(28)+b''.join(contact(i) for i in range(5)))
    atlas=bytearray()
    for data in records:
        block=encode_min(data)
        assert decode(block,len(data))==data
        atlas.extend(pack('>H',len(block))+block)
    hero=[shadow(frame(r,t,k)>0,t,mirrored) for r in range(3) for t in range(3)
          for mirrored in (False,True) for k in (0,-1)]
    size,source=foundation(hero,neutral)
    print('Fittings',len(atlas),'Landmarks',len(landmarks),'Motion',len(motions),'Shadow texture',size)
    assert all(m['distinct']==32 for m in metrics)
    assert len(motions)<=0x16000 and len(landmarks)==10848 and size+32<=7328
    assert all(m['bounds'][1]>0 and m['bounds'][3]<(63 if i<3 else 31) for i,m in enumerate(metrics))
    (OUT/'neutral.json').write_text(json.dumps(metrics,indent=2))
    for name,data in [('landmarks.bin',landmarks),('field-fittings.lz',atlas),('neutral-motion.bin',motions)]:
        (ROOT/'assets'/name).write_bytes(data)
    (ROOT/'foundation_shadows.inc').write_text(source,encoding='ascii')


if __name__=='__main__':main()
