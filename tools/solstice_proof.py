"""Audit Solstice controller tours against the exact disc and linked SH-2 symbols.

Use an isolated, all-clear pilot for solstice-orbits.json. States are read
only. The PNG key and state key land on different video fields. The audit
compares memory at the state, and separately checks ink on the actual PNG.
"""
from pathlib import Path
import argparse
import gzip
import json
import struct

import cv2
import numpy as np
from PIL import Image
from flight_probe import region
from planetfall_gate import coff_symbols
from planetfall_optics import section
from solstice_layout import RECORD, HEADER, POSE, _files
from terrain_proof import native, rgb555

ROOT=Path(__file__).resolve().parents[1]
OUTPUT=ROOT/'build/qa/solstice'


def check(condition, message):
    if not condition:
        raise ValueError(message)


def big(data):
    return np.frombuffer(data,'<u2').byteswap().tobytes()


class Capture:
    """Only named memory blocks and symbols from the captured build."""
    def __init__(self, path, symbols):
        self.label=path.stem
        raw=gzip.decompress(path.read_bytes())
        def ram(letter):
            marker=b'\x08WorkRAM'+letter+struct.pack('<I',1<<20)
            p=raw.index(marker)+len(marker)
            return memoryview(raw)[p:p+(1<<20)]
        self.ram=ram(b'H')
        self.low=ram(b'L')
        self.symbols=symbols
        self.v1=section(raw,b'VDP1')
        self.v2=section(raw,b'VDP2')
        self.shot=native(cv2.imread(str(path.with_suffix('.png'))))

    def integer(self,symbol):
        return int.from_bytes(region(self.ram,self.symbols[symbol],4),'big',signed=True)

    def reg(self,address):
        return struct.unpack_from('<H',self.v2['RawRegs'],address)[0]

    def commands(self):
        for c in struct.iter_unpack('<16H', self.v1['VRAM'][:0x10000]):
            if c[0]&0x8000:
                return
            yield c
        raise ValueError(self.label + ': no command terminator')

    def require(self, **values):
        for key, expected in values.items():
            value=self.integer(key)
            check(value==expected, f'{self.label}: {key} expected {expected}, got {value}')

    def resident(self, data):
        check(big(self.low[0x80000:0x80000+RECORD])==data,
              f'{self.label}: incomplete low work RAM scene record')


def orbits(run, symbols, files):
    bank=files['OBJECTS.BIN']
    shots=Image.new('RGB',(4*320,6*224))
    rows=[]
    for i in range(24):
        fleet,port=divmod(i,8)
        label=f'{fleet}-{port}'
        chart=Capture(run/('route-'+label+'.mc0'),symbols)
        chart.require(screen=2,race=fleet,node=port,dock=8,currentArt=15+fleet)
        check(chart.reg(0x88)==chart.reg(0x8c)==1 and
              chart.reg(0x8a)==chart.reg(0x8e)==0 and chart.reg(0x80)==chart.reg(0x84)==0,
              label+': chart scroll or zoom not reset after B')
        c=Capture(run/('orbit-'+label+'.mc0'),symbols)
        c.require(screen=14,race=fleet,node=port,dock=8,armed=1,loaded=36+i,pending=-1)
        rec=bank[i*RECORD:(i+1)*RECORD]
        c.resident(rec)
        check(big(c.v2['CRAM'][512:1024])==rec[32:544],label+': wrong destination palette')
        vram=c.v1['VRAM']
        check(big(vram[0x51000:0x52ba0])==rec[544:7616],label+': wrong nebula')
        poses=c.integer('poses')
        check(poses>0 and poses&(poses+1)==0,label+': skipped pose')
        n=poses.bit_count()
        check(big(vram[0x11000:0x11000+n*POSE])==rec[HEADER:HEADER+n*POSE],label+': corrupt pose')
        cards=[q for q in c.commands() if q[0]==0x501]
        check(len(cards)==2 and cards[0][4]*8==0x51020 and
              cards[1][2:4]==(0xa0,0x100) and cards[1][5]==0x1080,label+': missing scaled layer')
        pose=(cards[1][4]*8-0x11000)//POSE
        check(0<=pose<n and cards[1][8]==cards[1][9] and cards[1][8]>119,
              label+': wrong orbital command dimensions')
        # Use unique object inks excluding transparent zero and all sky inks.
        palette=np.frombuffer(rec[34:544],'>u2') & 32767
        sky=np.frombuffer(rec[544:576],'>u2') & 32767
        area=rgb555(c.shot)[28:178,68:252]
        pixels=int(np.isin(area,np.setdiff1d(palette,sky)).sum())
        check(pixels>1200,label+': no identifiable object on the final output')
        shots.paste(Image.fromarray(c.shot[:,:,::-1]),(320*(i%4),224*(i//4)))
        rows.append(dict(fleet=fleet,port=port,stream_ticks=c.integer('streamAge'),
                         tick=c.integer('travel'),pose=pose,poses_loaded=n,visible_pixels=pixels))
        if port==7:
            back=Capture(run/f'back-{fleet}.mc0',symbols)
            back.require(screen=2,race=fleet,node=7,dock=8)
            check(back.reg(0x88)==back.reg(0x8c)==1 and back.reg(0x80)==back.reg(0x84)==0,
                  label+': final zoom not reset')
    shots.save(OUTPUT/'orbits.png')
    return rows


CHECKS={'orbits':orbits}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=CHECKS)
    parser.add_argument('report',type=Path)
    args=parser.parse_args()
    meta=json.loads(args.report.read_text(encoding='utf-8-sig'))
    cue=Path(meta['cue'])
    run=Path(meta['run'])
    symbols=coff_symbols(cue.with_suffix('.coff'))
    files=_files(cue.with_suffix('.iso').read_bytes())
    OUTPUT.mkdir(exist_ok=True,parents=True)
    rows=CHECKS[args.mode](run,symbols,files)
    proof=dict(run=str(run),cue=str(cue),results=rows)
    (OUTPUT/(args.mode+'-proof.json')).write_text(json.dumps(proof,indent=2)+'\n')
    print(f'{args.mode} verified for {len(rows)} scenes')


if __name__=='__main__':
    main()
