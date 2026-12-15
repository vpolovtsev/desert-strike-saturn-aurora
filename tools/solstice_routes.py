"""Plot nine engraved survey reliefs from the exact packed expedition plate.

At run time NBG0 supplies the moving course marker, tactical objectives and
impassable gates. A 2-bit hypsometric ramp is sufficient under that overlay.
"""
from pathlib import Path
import cv2
import numpy as np
from PIL import Image

from solstice_terrain import RECORD, rgb24

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'build/qa/solstice/terrain'
W,H=144,32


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
    sun=contour+.8*np.gradient(contour,axis=1)+.6*np.gradient(contour,axis=0)
    weight=7 if plate[5]==0 else 5 if plate[5]==1 else 2
    level=cv2.GaussianBlur(tone,(5,3),.78)+weight*sun
    if plate[5]==1:
        # Deliberate glass inlay seams.
        y,x=np.mgrid[:H,:W]
        level-=((x+2*y)%13==0)*16
    index=np.digitize(level,np.percentile(level,(16,54,88))).astype('u1')
    return np.packbits(np.stack((index>>1,index&1),axis=2)).tobytes()


def main():
    bank=(ROOT/'assets/solstice-fields.bin').read_bytes()
    data=b''.join(survey(bank[i*RECORD:(i+1)*RECORD]) for i in range(24,33))
    assert len(data)==10368
    (ROOT/'assets/solstice-routes.bin').write_bytes(data)
    tone=np.unpackbits(np.frombuffer(data,'u1')).reshape(9,H,W,2)
    ix=tone[:,:,:,0]*2+tone[:,:,:,1]
    sheets=np.zeros((9*(H+2),W,3),'u1')
    ramp=np.array([[(42,23,36),(86,41,43),(135,65,46),(202,114,58)],
                   [(12,17,44),(27,39,75),(45,72,107),(103,132,165)],
                   [(10,26,45),(15,50,63),(28,86,93),(61,125,108)]],dtype='u1')
    for i in range(9):
        sheets[i*(H+2):i*(H+2)+H]=ramp[(i//3+i%3)%3][ix[i]]
    OUT.mkdir(parents=True,exist_ok=True)
    Image.fromarray(sheets).resize((3*W,3*9*(H+2)),Image.Resampling.NEAREST).save(OUT/'routes.png')


if __name__=='__main__':
    main()
