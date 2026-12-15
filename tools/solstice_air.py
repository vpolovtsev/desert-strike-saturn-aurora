"""Hand-directed density fields for the VDP1 atmosphere.

Levels are VDP2 mix weights. Voids in the dust or mist cost no opaque
fragments. The shaft samples carry different tint families within one cel.
"""
import numpy as np
import cv2
from PIL import Image
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
QA=ROOT/'build/qa/solstice/terrain'


def gr(q,shape,stretch):
    return cv2.resize(q.uniform(-1,1,stretch).astype('f'),shape[::-1],
                      interpolation=cv2.INTER_CUBIC)


def encode(mask):
    t=np.asarray(mask,'u1').reshape(-1)
    return ((t[::2]<<4)|t[1::2]).tobytes()


def sat(t):
    return np.clip(t,0,1)


def air(b):
    rng=np.random.default_rng(887+b*457)
    y,x=np.mgrid[:96,:128]
    a,c=x-64,y-48
    rough=(gr(rng,y.shape,(8,6))+.42*gr(rng,y.shape,(17,14))+
           .17*gr(rng,y.shape,(32,24)))
    broad=gr(rng,y.shape,(4,3))
    fringe=gr(rng,y.shape,(41,84))
    soft=sat((1-(a/63)**2-(c/47)**2)*2.4)
    if b==0:
        # A loose turbulent roll followed by two narrow leading filaments.
        r=c+13*np.sin(a*.056+c*.02)+8*rough+6*broad
        d=np.exp(-(r/15)**2)*(.62+.43*rough+.24*broad)
        line=sat(1-np.abs(r+19-2*fringe)/6)
        edge=sat(1-np.abs(r-20-4*rough)/1.8)
        amp=soft*(d+.56*line+.6*edge+.085*fringe)
        i=(amp>.22)*1+(amp>.58)+(amp>1.04)
        tint=np.where(r>9,4,0)
    elif b==1:
        # Slits in the clerestory. Cool sky light fringed in amber and lilac.
        r=a+.075*c
        gap=sat((.61-(a/64)**2-(c/51)**2+.09*broad)*3)
        d=(np.exp(-((r+18)/12)**2)+.42*np.exp(-((r-19)/9)**2)+
           .18*np.exp(-((r+23)/31)**2))
        glints=sat(1.1-np.minimum(abs(r-7),abs(r+36))*.73)
        amp=gap*((.68+rough*.081+.26*broad)*d+.41*glints)
        i=(amp>.115)*1+(amp>.36)+(amp>.99)
        tint=np.select([r>14,r<-26],[4,8],default=0)
    else:
        # Deep tidal vapour: broad volumes with a hollow curled lip.
        r=c+11*rough+13*broad+5*np.sin(x*.15+y*.068)
        d=.36*np.exp(-(r/25)**2)*(.75+.33*broad+.21*rough)
        edge=np.exp(-((r-4*rough+12)/5)**2)
        amp=soft*(d+.27*edge+.04*fringe)
        i=(amp>.19)*1+(amp>.43)+(amp>.76)
        tint=np.where(broad>0,4,0)
    return np.where(i,i+tint,0)


def cloud(b):
    rng=np.random.default_rng(75+b)
    y,x=np.mgrid[:64,:64]
    a,c=x-32,y-32
    detail=gr(rng,y.shape,(11,10))
    broad=gr(rng,y.shape,(6,4))
    r=(a/31)**2+(c/31)**2
    w=sat((1-r)*2.1)
    penumbra=w*sat(1-r+.33*broad+.14*detail)
    return 1*(penumbra>.31)+(penumbra>.97)


def whirl(b,k):
    y,x=np.mgrid[:32,:32]
    dx,dy=x-15.5,y-15.5
    r=np.hypot(dx,dy)
    a=np.arctan2(dy,dx)
    if b==0:
        v=dx+3*np.sin(y*.29+k*3)
        f=sat(1-abs(v)/(17-y*.44))
        d=f*sat((y-1)*.22)*sat((31-y)*.22)
        d*=.51+.35*np.sin(y*.66+v*.19+3*k)**5+.21*np.sin(v*.8+k*.5)
        if k:
            # A ragged, conical sand cloud over the rotating column.
            g=(dx/15)**2+((dy+3*np.sin(dx*.4))/11)**2
            d=sat(1-g)*(.57+.25*np.sin(a*5+r*.88))
    elif b==1:
        glow=2*np.exp(-r*.51)
        d=glow+.49*np.exp(-np.abs(dx)*2-dy*dy/(115-k*72))+.37*np.exp(-np.abs(dy)*1.6-dx*dx/(35+81*k))
    else:
        dash=np.sin(a*5+.4)*.33+.68
        d=sat(1.6-abs(r-12)*1.15)*dash if k==0 else sat(1-r/14)*(.81+.21*np.sin(3*a))
    return 1*(d>.2)+(d>.39)+(d>.69)+(d>1.15)


def main():
    QA.mkdir(exist_ok=True,parents=True)
    bank=bytearray()
    preview=Image.new('RGB',(256,288))
    for b in range(3):
        for im,x in zip((cloud(b),air(b),whirl(b,0),whirl(b,1)),(0,64,192,224)):
            bank.extend(encode(im))
            ramp=np.array(((0,0,0),(47,64,85),(115,161,187),(247,245,204),(254,209,150)),'u1')
            preview.paste(Image.fromarray(ramp[np.minimum(im,4)]),(x,b*96))
    assert len(bank)==3*(2048+7168)
    preview.save(QA/'air.png')
    (ROOT/'assets/solstice-air.bin').write_bytes(bank)


if __name__=='__main__':
    main()
