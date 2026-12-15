"""Read the linked scene from an isolated Mednafen state; never write the state."""
import struct
import sys
from pathlib import Path

import flight_probe


def coff_symbols(path):
    data=Path(path).read_bytes(); start,n=struct.unpack_from('>II',data,8);strings=start+18*n
    out={};i=0
    while i<n:
        pos=start+18*i;name=data[pos:pos+8]
        if not any(name[:4]):
            a=strings+int.from_bytes(name[4:],'big');name=data[a:data.index(b'\0',a)]
        out[name.rstrip(b'\0').decode('ascii','replace').lstrip('_')]=int.from_bytes(data[pos+8:pos+12],'big');i+=1+data[pos+17]
    return out


if __name__=='__main__':
    addresses=coff_symbols(Path(sys.argv[1]).with_suffix('.coff'))
    ram=flight_probe.ram_words(sys.argv[2])
    keys=['screen','travel'] if '--travel' in sys.argv else ['screen']
    print(*(int.from_bytes(flight_probe.region(ram,addresses[key],4),'big') for key in keys))
