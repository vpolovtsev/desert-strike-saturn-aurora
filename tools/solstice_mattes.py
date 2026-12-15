"""Import the four original Solstice source sheets for the console.

FFmpeg samples the source windows at the native pixel grid. Encode the results
as hardware RGB555 + a word-renormalized rANS stream for the SH-2. No fonts
or system-dependent vector assets. Source descriptions live in art/solstice.
"""
from pathlib import Path
import shutil
import struct
import subprocess

import numpy as np
from PIL import Image, ImageDraw
from solstice_terrain import quantize,rgb24

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'build/qa/solstice/cinema'
SOURCE=ROOT/'art/solstice'
W,H=320,224


def ffmpeg():
    path=shutil.which('ffmpeg')
    if path: return path
    base=ROOT.parent.parent/'Audio Tools'/'video'/'imageio_ffmpeg'/'binaries'
    return next(base.glob('ffmpeg*.exe'))


def sample(name,offset,size,native):
    """Source pixel to native pixel conversion at author time only."""
    src=SOURCE/(name+'.png')
    filt='crop=%d:%d:%d:%d,scale=%d:%d:flags=lanczos'%(*size,*offset,*native)
    cmd=[str(ffmpeg()),'-v','error','-i',str(src),'-vf',filt,'-frames:v','1',
         '-f','rawvideo','-pix_fmt','rgb24','-']
    a=subprocess.check_output(cmd)
    return np.frombuffer(a,dtype='u1').reshape(native[1],native[0],3)


# rANS with a small directional predictor. Each symbol is either an RGB555
# palette index or a distance in the last three scanlines. The 1024-slot
# decode table, CDF and 1024-byte history share the existing fort scratch.
DIST=(1,320,321,319,2,640,318,3,641,639,322,4,638,642,960,959)
R=1024
L=1<<16


def predict(pixels):
    stream=pixels.reshape(-1).astype('i4')
    t=stream+16
    for k in reversed(range(len(DIST))):
        d=DIST[k]
        hit=(stream[d:]==stream[:-d])
        t[d:][hit]=k
    return t


def compress(pixels):
    tokens=predict(pixels)
    n=np.bincount(tokens,minlength=272)
    f=(n>0).astype('i4')
    # Add slots where one more code point saves the most information.
    for _ in range(R-int(f.sum())):
        gain=n*np.log1p(1/np.maximum(1,f))
        f[gain.argmax()]+=1
    first=np.cumsum(f)-f
    out=[]
    state=L
    for symbol in reversed(tokens.tolist()):
        count=int(f[symbol])
        if state>=count*(1<<22):
            out.append(state&65535)
            state>>=16
        state=(state//count)*R+int(first[symbol])+state%count
    words=np.asarray(out[::-1],'>u2').tobytes()
    return f.astype('>u2').tobytes()+struct.pack('>I',state)+words


def plate(name,picture,top=0,entries=256):
    table,pix=quantize(picture,entries)
    pal=np.full(256,0x8000,'>u2')
    pal[:len(table)]=table
    ref=Image.new('RGB',(320,224),(8,8,24))
    ref.paste(Image.fromarray(rgb24(pal[pix])),(0,top))
    ref.save(OUT/(name+'.png'))
    packet=struct.pack('>HH',top,len(picture))+pal.tobytes()+compress(pix)
    print(name,len(packet))
    return packet


def book(records):
    offsets=bytearray(4*len(records))
    for i,rec in enumerate(records):
        struct.pack_into('>I',offsets,i*4,len(offsets))
        offsets+=rec+bytes((-len(rec))%4)
    return offsets


def main():
    OUT.mkdir(exist_ok=True,parents=True)
    title=plate('sky',sample('iris-sky',(0,0),(1499,1049),(320,224)))
    berth=[plate(f'berth-{i}',sample('berths',(0,y),(1254,410),(320,112)),28)
           for i,y in enumerate((3,419,836))]
    orbit=[plate(f'orbit-{i}',sample('orbits',(836*(i%2)+1,470*(i//2)+1),(833,465),(320,169)),20)
           for i in range(4)]
    bridge=[plate(f'bridge-{i}',sample('voices',(0,512*i+2),(1024,508),(320,162)),22)
            for i in range(3)]
    faces=bytearray()
    for i in range(3):
        face=sample('voices',(4,512*i+23),(308,417),(52,68))
        shades,indices=quantize(face,64)
        Image.fromarray(rgb24(shades[indices])).save(OUT/f'captain-{i}.png')
        faces+=shades.astype('>u2').tobytes()+indices.tobytes()
    low=book(orbit)
    high=book([title,*berth,*bridge])
    print('Low',len(low),'High',len(high),'Faces',len(faces),'Total',len(low)+len(high)+len(faces))
    (ROOT/'assets/solstice-orbit.bin').write_bytes(low)
    (ROOT/'assets/solstice-decks.bin').write_bytes(high)
    (ROOT/'assets/solstice-pilots.bin').write_bytes(faces)


if __name__=='__main__':
    main()
