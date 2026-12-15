"""Plot nine engraved survey reliefs from the exact packed expedition plate.

Each 4 x 4 patch of relief is a one-byte index in a shared 2 KiB dictionary.
With a 16-tone ramp per theater this gives the entire 288 x 64 strip native
detail. NBG0 adds the moving route with the tactical team's own gate data.
"""
from pathlib import Path
import cv2
import numpy as np
from PIL import Image

from solstice_terrain import RECORD, rgb24

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'build/qa/solstice/terrain'
W,H=288,64
RAMPS=np.array((
    ((3,2,6),(7,3,7),(12,5,6),(18,9,6),(24,15,9)),
    ((1,2,5),(3,4,9),(5,8,13),(8,12,18),(15,19,21)),
    ((1,2,5),(1,4,7),(2,8,10),(4,12,12),(9,18,15))),dtype='f')


def ramps():
    stops=(0,4,8,12,15)
    return np.rint([[np.interp(range(16),stops,row) for row in base.T]
                    for base in RAMPS]).astype('u1').transpose(0,2,1)


def survey(plate):
    if plate[:4]!=b'SOL1' or not 24<=plate[4]<33:
        raise ValueError('expected a Prism Front field')
    colors=rgb24(np.frombuffer(plate,'>u2',count=256,offset=32)).astype('f')
    height=np.frombuffer(plate,'u1',count=1024,offset=576).reshape(16,64).astype('f')/8
    paint=np.frombuffer(plate,'u1',offset=8192).reshape(256,1024)
    # Project a fourfold supersampled tactical strip onto the real ground.
    # The source plate wraps vertically three times across the sortie.
    v,u=np.mgrid[:H*4,:W*4]
    v,u=np.floor((v+.5)*(80/(4*H))).astype(int),np.floor((u+.5)*(1080/(4*W))).astype(int)
    x,y=200+u-v,91+((u+v)>>1)
    z=cv2.remap(height,((x+(y>>1))/16).astype('f'),(y/16).astype('f'),
                cv2.INTER_LINEAR,borderMode=cv2.BORDER_WRAP)
    row=y-np.floor(z).astype(int)
    p=colors[paint[row&255,(x+(row>>1))&1023]]
    l=(.25*p[:,:,0]+.61*p[:,:,1]+.14*p[:,:,2])
    if plate[5]==2:
        wet=np.unpackbits(np.frombuffer(plate,'u1',count=1024,offset=6464)).reshape(64,128)
        l-=37*wet[(y>>2)&63,((x+(y>>1))>>3)&127]
    tone=cv2.resize(l,(W,H),interpolation=cv2.INTER_AREA)
    contour=cv2.resize(z,(W,H),interpolation=cv2.INTER_AREA)
    # Relief lighting, shelf edges and the original colour field all
    # contribute to the composite. Avoid treating a dark pool as a ridge.
    gy,gx=np.gradient(cv2.GaussianBlur(contour,(5,5),.95))
    ground=cv2.GaussianBlur(tone,(3,3),.61)
    biome=plate[5]
    sun=.7*contour+2.5*gx+3.1*gy
    level=ground+(6,4,2)[biome]*sun
    if biome==1:
        yy,xx=np.mgrid[:H,:W]
        level-=((xx+2*yy)%24==0)*17
        level+=((xx+2*yy)%24==1)*10
    lo,hi=np.percentile(level,(2,98))
    level=np.clip(2+11*(level-lo)/(hi-lo),0,15)
    if biome==0:
        # Sun-facing terraces in the canyon.
        profile=cv2.GaussianBlur(contour,(5,5),1)
        level+=((profile%3)<.45)*(abs(gx)+abs(gy)>.2)*2
    return level.clip(0,15)


def encode(planes):
    # Compress the nine maps together. Sharing motifs leaves more of the
    # Saturn's small linked image for model and font data.
    samples=planes.reshape(9,H//4,4,W//4,4).transpose(0,1,3,2,4).reshape(-1,16).astype('f')
    cv2.setNumThreads(1)
    cv2.setRNGSeed(1653)
    _,labels,dictionary=cv2.kmeans(samples,256,None,(cv2.TERM_CRITERIA_MAX_ITER,32,0),
                                  1,cv2.KMEANS_PP_CENTERS)
    codes=labels.ravel().astype('u1')
    d=dictionary.round().astype('u1')
    return ((d[:,::2]<<4)|d[:,1::2]).tobytes()+codes.tobytes()


def decode(data):
    raw=np.frombuffer(data,'u1')
    cells=raw[:2048]
    values=np.column_stack((cells>>4,cells&15)).reshape(256,4,4)
    return values[raw[2048:]].reshape(9,H//4,W//4,4,4).transpose(0,1,3,2,4).reshape(9,H,W)


def main():
    bank=(ROOT/'assets/solstice-fields.bin').read_bytes()
    planes=np.stack([survey(bank[i*RECORD:(i+1)*RECORD]) for i in range(24,33)])
    data=encode(planes)
    assert len(data)==12416
    ix=decode(data)
    error=np.sqrt(np.mean(np.square(planes-ix),axis=(1,2)))
    print('Shading RMS error, out of 15',error.round(2))
    if error.max()>1.75:
        raise ValueError('lost too much relief')
    r,g,b=ramps().astype('u2').transpose(2,0,1)
    inks=(32768|r|(g<<5)|(b<<10)).astype('>u2')
    (ROOT/'assets/solstice-routes.bin').write_bytes(inks.tobytes()+data)
    sheets=np.zeros((9*(H+2),W,3),'u1')
    for i in range(9):
        sheets[i*(H+2):i*(H+2)+H]=8*ramps()[(i//3+i%3)%3][ix[i]]
    OUT.mkdir(parents=True,exist_ok=True)
    Image.fromarray(sheets).save(OUT/'routes.png')


if __name__=='__main__':
    main()
