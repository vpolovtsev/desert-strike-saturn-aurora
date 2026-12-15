"""Original equirectangular worlds for the quick deployment camera.

Each eight-texel patch has a material ID. Six independent 4-bit palettes
keep cloud, ocean, land and city lamps distinct under eight light levels.
VDP1 projects and Gouraud-shades the rotating mesh at run time.
"""
from pathlib import Path

import numpy as np
from PIL import Image
from solstice_terrain import rgb15,rgb24,quantize
from solstice_objects import deep_sky

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'build/qa/solstice/worlds'
W,H=192,96
v,u=np.mgrid[:H,:W]
a=(u+.5)*np.pi/96
b=(v+.5)*np.pi/96
x,y,z=np.cos(a)*np.sin(b),np.cos(b),np.sin(a)*np.sin(b)


def sat(r):
    return np.clip(r,0,1)


def glow(r):
    return r[...,None]


def mix(lo,hi,t):
    return np.array(lo)*(1-glow(t))+np.array(hi)*glow(t)


def noise(x,y,z,seed):
    """A seamless band-limited three-dimensional gradient field."""
    r=np.random.default_rng(seed)
    out=0
    for oct in range(5):
        freq=1.92**oct
        for k in range(8):
            c,d,e=r.normal(0,1,3)
            w=r.random()*6.28
            out+=np.sin((x*c+y*d+z*e)*freq+w)*.47*.59**oct
    return out


def step(a,level,scale):
    return sat(.5+(a-level)/scale)


def mesa():
    # Iron-rich cratons and narrow flooded rifts. Long dust banks stream
    # east over a salt lake that is visible from orbit.
    w=noise(x*8,y*7,z*8,95)
    h=noise(x*4+w*.28,y*7-w*.25,z*4,43)
    dunes=noise(x*14,y*39+.7*h,z*14,125)
    height=h+.45*w+.12*dunes+.74
    sea=mix((11,44,67),(52,181,173),sat((height+.8)*1.2))
    land=mix((151,47,22),(247,180,90),sat((height+.29*dunes)/2))
    strata=(np.cos(height*13)*.5+.5)**5
    land+=glow(strata*22-w*9)
    globe=mix(sea,land,step(height,.07,.12))
    vapor=noise(x*5+height*.34,y*19+1.9*w,z*6,68)
    globe=mix(globe,(252,221,167),sat((vapor-.78)*.53))
    return mix(globe,(248,214,165),step(np.abs(y)+.07*w,.955,.09))


def vault():
    # A constructed shell with meridian ribs, blue ceramic fields and
    # gold buttresses. Each pole has its own concentric crown.
    clouds=noise(x*5,y*13,z*5,324)
    n=np.sin(a*18)*np.sin(6*b)
    glaze=mix((19,28,72),(103,159,235),sat(.36+.31*clouds+.31*n))
    px=u%24;py=v%16
    frame=(py==0)|(px==0)|((px==12)&(py>4))|((py==8)&(px<13))
    glaze[frame]=(17,18,53)
    edge=((py==1)&(px<13))|((px==1)&(py>6))
    glaze[edge]=(116,206,250)
    lamps=((u%6==3)&(v%4==2)) & (clouds>.37)
    glaze[lamps]=(241,233,167)
    ribbon=2.4*np.cos(a*8)
    rail=np.minimum(abs(v-28+ribbon),abs(v-67-ribbon))
    ribs=np.abs(np.sin(a*8))*(1+.8*np.sin(b))
    seams=(rail<2.35)|(ribs<.32)|((v%24)<2)
    gold=mix((111,50,28),(253,197,89),sat(.9+.22*clouds-.5*ribs))
    globe=mix(glaze,gold,seams.astype(float))
    globe[(rail<.58)|((ribs<.26)&(py==5))]=(255,242,177)
    return mix(globe,(78,191,252),step(np.abs(y),.988,.017))


def fen():
    # Turquoise waterways and a violet current. Pale white storms carry
    # density around the spiral feeding the southern hemisphere.
    w=noise(x*7,y*4,z*7,47)
    coast=noise(x*4+w*.45,y*4+w*.2,z*4-w*.34,19)
    sea=mix((15,20,66),(22,172,179),sat(.68+coast*.45))
    sea+=glow(20*w)
    land=mix((15,62,54),(84,202,133),sat(.55+.18*w+.25*coast))
    globe=mix(sea,land,step(coast,.47,.2))
    globe=mix(globe,(157,238,181),sat(1-np.abs(coast-.37)*6))
    vein=noise(x*4+w*.2,y*8+coast*.42,z*3,240)
    cloud=noise(x*7+1.15*vein,y*14+w,z*6-1.41*vein,11)
    globe=mix(globe,(204,85,155),sat((vein-1.07)*1.33))
    globe=mix(globe,(167,229,234),sat((cloud-.57)*.43))
    return mix(globe,(180,234,218),step(np.abs(y)+.035*w,.958,.047))


def tiles(p):
    return p.reshape(12,8,24,8,3).transpose(0,2,1,3,4).reshape(288,64,3)


def assemble(t):
    return t.reshape(12,24,8,8,3).transpose(0,2,1,3,4).reshape(H,W,3)


def record(surface,index):
    raw=tiles(np.clip(surface,0,255))
    # Give high-contrast architectural patches their own materials.
    traits=np.concatenate([raw.mean(1),raw.std(1),raw.max(1)*.5],axis=1)
    best=np.full(288,1e12)
    types=np.zeros(288,'u1')
    for j in range(6):
        diff=traits-traits[best.argmax()]
        error=(diff**2).sum(-1)
        types[error<best]=j
        best=np.minimum(best,error)
    for k in range(7):
        anchors=np.stack([traits[types==j].mean(0) for j in range(6)])
        types=(((traits[:,None]-anchors)**2).sum(-1)).argmin(-1).astype('u1')
    codes=np.zeros((288,64),'u1')
    check=np.zeros_like(raw,'u1')
    clut=bytearray()
    for j in range(6):
        which=types==j
        if not which.any():raise ValueError('Empty material class')
        pal,pix=quantize(raw[which],16)
        rgb=rgb24(pal).astype('f')
        check[which]=rgb[pix]
        codes[which]=pix
        for t in range(8):
            cold=.095+.905*t/7
            lit=rgb*cold+np.array([6,12,33])*(1-cold)
            if index==1:
                lit+=glow((rgb[:,0]>212)&(rgb[:,1]>186))*(1-cold)*(139,85,14)
            clut+=rgb15(lit).astype('>u2').tobytes()
    Image.fromarray(assemble(check)).save(OUT/f'world-{index}.png')
    data=bytes(clut)+((codes[:,::2]<<4)|codes[:,1::2]).tobytes()+types.tobytes()
    assert len(data)==11040
    return data


def main():
    OUT.mkdir(exist_ok=True,parents=True)
    bank=b''.join(record(surface(),i) for i,surface in enumerate((mesa,vault,fen)))
    (ROOT/'assets/solstice-worlds.bin').write_bytes(bank)
    sky=b''.join(deep_sky(i,12+i) for i in range(3))
    (ROOT/'assets/solstice-space.bin').write_bytes(sky)
    print('Three rotating worlds',len(bank),'bytes. Three skies',len(sky),'bytes.')


if __name__=='__main__':
    main()
