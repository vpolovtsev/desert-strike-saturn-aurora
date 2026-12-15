"""Original Solstice yard art in VDP1 4bpp RGB CLUT format.

Run "python tools/shipyard_materials.py" to reproduce assets/yard-materials.bin
and the contact sheet in build/qa/solstice/yards. No input bitmaps are used.
The seven source-row strides and heights also appear in sector.c.
"""
from pathlib import Path
from struct import pack

from PIL import Image, ImageDraw

ROOT=Path(__file__).resolve().parents[1]
# Dark steel, zinc, faded deck markings, emergency orange, work lamps.
STEEL='080c18 0f1726 142439 23354c 324d61 506878 72909b abbec0 f6dfb4 753425 bb5026 ef792a ffb552 056279 38c6ce daffff'
# A black stone iris with an incandescent seam.
IRIS='0c0818 170f27 29192e 3b263d 533243 80505a 9d6972 d29480 e8c5a3 671432 942135 c13032 f75d2c ff9729 ffd96c fff3c2'
# Vitreous enamel. Cobalt, lapis, opal, raised brass.
ENAMEL='080b23 101335 182450 28368b 3253c6 6378f2 63bef4 a8efe9 ead9f1 583152 703344 95532d c28231 f2ad46 f7dd8b fff5d2'
# Bloodstone and shell with jade phosphors and a luminous amber core.
NACRE='10081e 24122f 391139 5d2444 8f3150 be4c5c dc7480 f6a684 ffe2bb 123848 0c7473 2bb397 98e8c5 e75c30 ffaa37 fff6a9'


def gallery(d):
    # A recessed blast door with an overhead inspection gantry.
    d.rectangle((0,0,63,23),1)
    d.rectangle((3,3,60,19),3,0)
    d.polygon([(6,8),(14,3),(51,3),(57,8),(57,17),(6,17)],4,0)
    d.polygon([(9,9),(15,5),(49,5),(54,9),(54,15),(9,15)],2)
    d.rectangle((13,6,50,10),1)
    for x in range(15,50,5):
        d.line((x,7,x+2,7),14)
        d.line((x,8,x+1,8),15 if x%3==0 else 13)
    d.line((12,14,18,11,46,11,51,14),5)
    for x in (5,54):
        d.rectangle((x,8,x+4,17),1)
        d.line((x+1,8,x+1,17),6)
        d.line((x+3,10,x+3,14),11)
    d.rectangle((0,0,63,2),3);d.line((0,0,63,0),6)
    d.rectangle((0,18,63,22),2);d.line((0,18,63,18),5)
    for x in range(0,64,9):
        d.line((x,20,x+5,20),4)
        d.line((x,19,x,21),1)
    d.rectangle((29,2,34,17),1)
    d.rectangle((30,2,33,16),5)
    d.rectangle((31,2,32,16),2)
    for x in (0,60):
        d.rectangle((x,3,x+3,17),3)
        d.line((x,3,x,16),5)
        d.rectangle((x,6,x+3,9),10)
        d.line((x,6,x+3,6),12)


def deck(d):
    # Longitudinal ceramic strips with chevrons at the travel end.
    d.rectangle((0,0,63,23),3)
    for x in (1,59):
        d.rectangle((x,0,x+3,23),1)
        d.line((x+1,0,x+1,23),5)
    for x in (6,51):
        d.rectangle((x,0,x+6,23),2)
        d.line((x,0,x,23),0)
        d.line((x+3,0,x+3,23),11)
        for y in (1,11,21):
            d.rectangle((x+2,y,x+4,y+1),6)
    d.rectangle((14,2,49,21),4,1)
    d.line((15,20,47,20),5)
    d.line((15,3,47,3),2)
    for x in (17,41):
        d.rectangle((x,5,x+5,17),2)
        for y in range(6,17,3):
            d.line((x+1,y,x+4,y),5)
            d.line((x+1,y+1,x+4,y+1),1)
    for y,c in ((5,7),(11,5)):
        d.polygon([(24,y+4),(31,y),(39,y+4),(39,y+6),(31,y+2),(24,y+6)],c)
    d.line((13,22,50,22),6)
    for x in (16,37):d.rectangle((x,22,x+7,22),14)


def girder(d):
    d.rectangle((0,0,63,23),0)
    d.rectangle((0,0,63,4),3);d.line((0,0,63,0),7)
    for x in range(0,64,16):
        d.polygon([(x,4),(x+4,4),(x+13,19),(x+9,19)],2)
        d.polygon([(x+11,4),(x+15,4),(x+5,19),(x+1,19)],4)
        d.line((x+10,4,x+1,18),6)
        d.rectangle((x+1,2,x+8,3),13);d.line((x+2,2,x+7,2),15)
    d.rectangle((0,18,63,23),3);d.line((0,18,63,18),6)
    for x in range(0,64,10):
        d.polygon([(x,20),(x+5,20),(x+2,22),(x-3,22)],10)
        d.line((x,20,x+4,20),11)


def iris(d):
    d.rectangle((0,0,31,23),1)
    d.polygon([(1,0),(30,0),(28,18),(24,23),(6,23),(3,19)],4,6)
    d.polygon([(5,2),(26,2),(24,14),(18,20),(12,20),(6,14)],2,0)
    d.polygon([(5,2),(15,8),(26,2),(24,9),(15,13),(7,9)],3)
    d.line((6,5,15,11,24,5),6)
    d.polygon([(15,4),(20,11),(15,18),(10,11)],9,0)
    d.polygon([(15,6),(18,11),(15,16),(12,11)],12)
    d.line((15,8,15,13),15)
    for x in (3,27):
        d.line((x,1,x,6),7)
        d.line((x,9,x,14),10)
    d.line((4,18,7,22,23,22,27,18),12)
    d.line((8,22,21,22),14)
    d.line((12,22,18,22),15)


def berth(d):
    d.rectangle((0,0,31,13),1,5)
    d.polygon([(1,12),(6,1),(14,1),(9,12)],10)
    d.polygon([(3,12),(8,1),(12,1),(7,12)],12)
    d.rectangle((14,2,20,10),8);d.rectangle((16,4,18,8),1)
    d.polygon([(22,2),(29,2),(29,4),(25,10),(23,10),(27,4),(22,4)],8)
    d.line((12,12,29,12),4)


def enamel(d):
    d.rectangle((0,0,31,23),1,11)
    for x in (-1,15,31):
        d.polygon([(x,0),(x+8,10),(x+6,15),(x,22),(x-6,15),(x-8,10)],3,12)
        d.polygon([(x,2),(x+5,10),(x,19),(x-5,10)],2,14)
        d.polygon([(x,5),(x+3,10),(x,16),(x-3,10)],4)
        d.polygon([(x,5),(x,15),(x-3,10)],6)
        d.line((x-1,10,x+1,10),7)
        d.line((x,8,x,11),15)
        d.line((x+6,2,x+8,5,x+10,2),13)
        d.point((x+8,17),14)
    d.line((0,1,31,1),13);d.line((1,22,30,22),12)


def shell(d):
    d.rectangle((0,0,31,23),2)
    for x,y in ((2,5),(13,4),(27,0),(2,21),(17,18),(30,16)):
        d.ellipse((x-7,y-4,x+6,y+5),3,1)
        d.arc((x-6,y-3,x+5,y+5),230,355,5)
        d.arc((x-4,y-1,x+5,y+4),240,340,4)
    d.line((0,17,9,15,15,11,25,10,31,6),1,width=4)
    d.line((0,17,9,15,15,11,25,10,31,6),9,width=2)
    d.line((0,17,9,15,15,11,25,10,31,6),11)
    d.line((9,15,7,9,3,6),10);d.line((22,10,24,5,28,2),10)
    d.line((15,11,17,8,18,5),12)
    for x,y in ((6,12),(17,8),(26,12)):
        d.ellipse((x-2,y-2,x+2,y+2),13,1)
        d.line((x,y-1,x,y+1),14);d.point((x,y-1),15)
    d.line((0,23,7,21,17,22,25,19,31,19),6)
    d.line((0,22,7,20,17,21,25,18,31,18),4)


def material(kind):
    fn,palette=((gallery,STEEL),(deck,STEEL),(girder,STEEL),(iris,IRIS),
                (berth,STEEL),(enamel,ENAMEL),(shell,NACRE))[kind]
    im=Image.new('P',(32 if kind>=3 else 64,14 if kind==4 else 24))
    fn(ImageDraw.Draw(im))
    rgb=[tuple(bytes.fromhex(c)) for c in palette.split()]
    im.putpalette([v&248 for c in rgb for v in c]+[0]*720)
    hdr=b''.join(pack('>H',0x8000|(r>>3)|((g>>3)<<5)|((b>>3)<<10)) for r,g,b in rgb)
    pixels=im.tobytes()
    return hdr+bytes((a<<4)|b for a,b in zip(pixels[::2],pixels[1::2])),im


if __name__=='__main__':
    sheets=[material(i) for i in range(7)]
    (ROOT/'assets/yard-materials.bin').write_bytes(b''.join(data for data,_ in sheets))
    preview=Image.new('RGB',(100,110),(9,11,16))
    for (_,sheet),pos in zip(sheets,((1,1),(1,27),(1,53),(67,1),(67,27),(67,53),(67,79))):
        preview.paste(sheet,pos)
    out=ROOT/'build/qa/solstice/yards'
    out.mkdir(exist_ok=True,parents=True)
    preview.resize((600,660),Image.Resampling.NEAREST).save(out/'materials.png')
    print('yard-materials.bin',sum(len(data) for data,_ in sheets),'bytes')
