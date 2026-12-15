"""Lantern native effects. Run python tools/lantern_fx.py.

Original 4-bit game artwork in a 16-pixel design grid. Each key is drawn
directly at its target resolution, using the actual CLUT indices. No source
images, former cels or resampling enter the generated Saturn texture bank.
"""
from pathlib import Path
from hashlib import sha256
from struct import pack, unpack_from
import json

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
QA = ROOT / 'build/qa/lantern'
ASSET = ROOT / 'assets/ordnance.bin'
# Index 1 ink, 2..4 settling material, 5..7 outer light, 8..10 body,
# 11..13 contrasting accent, 14 healing light, 15 luminous center.
RAMPS = (
    '121c2d 283855 496081 8199ac 8f3127 dc4b20 ff8625 ffb332 ffdf69 fff6ba 0b6890 19c8df 9bf7ff 60ffbf ffffff',
    '171534 322459 573590 8963de 3b3bcf 507af9 4faaff 5ad9ff abf5ff e9faff ad6228 f8ad38 ffe992 80ffd6 ffffff',
    '260f33 491942 893057 c05887 0f7758 0eb572 34e884 93fd81 c8ffa1 e9ffde c62759 ff5b68 ffa984 8fffd8 ffffff',
)
FLEETS = ('Union', 'Court', 'Choir')
NAMES = ('tracer', 'dual', 'lance', 'resonance', 'coil_a', 'coil_b', 'glob',
         'core', 'front', 'debris_a', 'debris_b', 'support', 'ignite',
         'flash', 'shock', 'plume', 'shred', 'embers', 'ash')
PLAYBACK = ('core', 'ignite', 'flash', 'front', 'shock', 'plume', 'shred', 'embers', 'ash')


def palette(ramp):
    def color(s):
        r, g, b = bytes.fromhex(s)
        return 0x8000 | r >> 3 | (g >> 3) << 5 | (b >> 3) << 10
    return [0, *map(color, ramp.split())]


class Tile:
    def __init__(self):
        self.data = bytearray(256)

    def dot(self, x, y, c):
        if 0 <= x < 16 and 0 <= y < 16:
            self.data[y*16+x] = c

    def line(self, x, y, a, b, c):
        steps = max(abs(a-x), abs(b-y), 1)
        for t in range(steps+1):
            self.dot(x+((a-x)*t+steps//2)//steps, y+((b-y)*t+steps//2)//steps, c)

    def path(self, c, *points):
        for a, b in zip(points, points[1:]):
            self.line(*a, *b, c)

    def oval(self, x, y, w, h, c):
        for j in range(-h, h+1):
            for i in range(-w, w+1):
                if (2*i/(2*w+1))**2 + (2*j/(2*h+1))**2 <= 1:
                    self.dot(x+i, y+j, c)

    def diamond(self, x, y, w, h, c, hollow=False):
        for j in range(-h,h+1):
            span = (w*(h-abs(j))+h//2)//h
            if hollow:
                self.dot(x-span, y+j, c)
                self.dot(x+span, y+j, c)
            else:
                self.line(x-span, y+j, x+span, y+j, c)

    def glint(self, x, y, c, r=1):
        self.line(x-r, y, x+r, y, c)
        self.line(x, y-r, x, y+r, c)
        self.dot(x, y, 15)

    def rows(self, y, *rows):
        for j, row in enumerate(rows, y):
            assert len(row) <= 16
            for i, p in enumerate(row):
                if p != '.':
                    self.dot(i, j, int(p,16))

    def key(self, color=1):
        # Dark underside only. The top edge stays hot against dark land.
        orig = self.data[:]
        for i in range(16,256):
            if not orig[i] and orig[i-16]:
                self.data[i] = color
        return self

    def packed(self):
        return bytes(a*16+b for a,b in zip(self.data[::2], self.data[1::2]))


def travels():
    # Right-facing. VDP1 aligns these long axes to each projected path.
    c = [Tile() for _ in range(7)]
    c[0].rows(4, '..........b', '.......bc..c', '...b..cddddcb',
              '.b.ccddfffffff9', 'bcdfffffffffff98', '....bbcccdd876',
              '.......7.78', '..........6')
    c[1].rows(3, '..........66', '...6.78899aa8', '57..899affffff8',
              '........56778', '', '', '.........bbcc', '....b.ccdddddc',
              '..b.ccddfffffffc', '.........bbcc')
    c[2].rows(3, '.........6', '........78', '.....6.789', '...67789a98',
              '5678899affff987', '.6799afffffffff9', '....6789a98',
              '......6789', '........78', '.........6')
    c[3].rows(1, '........6', '........8', '.......7d8', '......7dfd8',
              '...6.8df99d8', '..67adfa89fd8', '.78dfaa99aafd8', '67dfffffffffffd8',
              '..68dfaa9afd8', '....68dfafd8', '......8dfd8', '.......8d8',
              '........8', '........6')
    for frame in (4, 5):
        t=c[frame]
        for i in range(2):
            high=(i+frame)&1
            y=5+high*6
            t.path(12 if i else 7, (0,15-y),(3,15-y),(8,y),(11,y),(14,8))
            t.path(13 if i else 10, (3,15-y),(8,y),(10,y),(13,8))
        t.oval(12,8,3,2,6)
        t.oval(12,8,2,1,9)
        t.line(12,7,14,8,15)
        t.dot(10,3 if frame==4 else 13,12)
    c[6].rows(2, '..........66', '....8...67886', '.......78a9976', '..67.678fffa987',
              '.7a8789afff9998', '....7899aaa99876', '..ca..679998876',
              '.b...6.6788776', '...cb..567766', '.....7..555', '.........6')
    return [t.key() for t in c]


def fragments(fleet):
    a,b=Tile(),Tile()
    if fleet==0:
        a.rows(4,'......35','.....4973','....4f963','....2831','....21.....8','.........7')
        b.rows(5,'.......34c','......3fd8','......2963','..9....21','....6')
    elif fleet==1:
        a.diamond(7,7,2,5,6)
        a.line(7,3,7,9,9)
        a.line(7,5,7,7,15)
        a.dot(11,12,12)
        b.diamond(8,7,4,2,7)
        b.line(5,7,9,7,15)
        b.diamond(4,11,1,1,13)
    else:
        a.oval(8,7,2,3,11)
        a.oval(8,6,1,2,8)
        a.dot(8,5,15)
        a.line(9,9,10,11,12)
        a.dot(5,3,7)
        b.oval(8,8,3,2,12)
        b.oval(7,7,2,1,8)
        b.dot(6,7,15)
        b.dot(12,9,13)
        b.dot(12,12,11)
    return a.key(),b.key()


def support(fleet):
    t=Tile()
    if fleet==0:
        for x,dx in ((1,1),(14,-1)):
            for y,dy in ((3,1),(12,-1)):
                t.path(12,(x+dx*3,y),(x,y),(x,y+dy*2))
                t.dot(x+dx,y,13)
        t.rows(4,'.......ee','.......ff','.......ff','....effffffe','....effffffe',
               '.......ff','.......ff','.......ee')
    elif fleet==1:
        t.path(7,(8,1),(14,4),(13,10),(8,14),(3,10),(2,4),(8,1))
        t.path(10,(3,5),(4,9),(8,13),(11,10))
        t.diamond(8,7,3,4,12)
        t.glint(8,7,14,2)
    else:
        for d in (-1,1):
            t.path(7,(8,13),(8+d*5,10),(8+d*6,5),(8+d*3,7),(8,13))
            t.path(14,(8+d*5,7),(8+d*3,10),(8,13))
            t.dot(8+d*4,4,12)
        t.glint(8,5,14,2)
        t.dot(8,8,10)
    return t.key()


def union(t, phase):
    # Twin arcs of hot material break into steel-grey smoke. The flash
    # is deliberately narrow so the targeted unit remains recognizable.
    if phase<4:
        r=(3,5,7,7)[phase]
        if phase:
            for x,y in ((1,2),(4,1),(15,5),(12,13),(2,12)):
                t.line(8,8,x,y,7 if phase==2 else 6)
        t.oval(8,8,r-1,r-2,6)
        t.oval(8,7,max(1,r-2),r-2,8)
        t.oval(8,7,max(1,r-3),max(1,r-3),9 if phase<3 else 6)
        t.line(8,8-r,8,8+r,10)
        t.line(8-r,8,8+r,8,10)
        t.diamond(8,8,max(1,r-4),r-2,15)
        if phase==1: t.glint(11,6,13)
        if phase==2:
            t.path(12,(0,7),(4,10),(10,10),(15,6))
            t.line(1,8,13,8,15)
            t.dot(7,1,13)
            t.dot(8,0,8)
            t.glint(4,9,13)
        if phase==3:
            t.oval(8,8,4,3,0)
            t.path(13,(1,7),(4,5),(12,5),(15,7))
            t.path(8,(1,8),(5,11),(10,11),(14,8))
            t.oval(8,7,2,2,10)
            t.glint(8,7,15)
    elif phase<7:
        if phase<6:
            t.path(7,(0,8),(4,11),(11,11),(15,8))
            t.line(4,11,10,11,9 if phase==4 else 6)
            t.dot(14,7,13)
        for k,(x,y,r) in enumerate(((5,6,3),(10,5,3),(7,8,3))):
            x+=(-1 if k==0 else 1)*(phase-4)
            y-=phase-4
            r-=(phase==6)
            t.oval(x,y,r,r,2)
            t.oval(x-1,y-1,r-1,r-1,3)
            t.line(x-1,y-r,x+1,y-r,4)
            if phase<6:
                t.oval(x,y+1,r-1,r-1,6 if phase==4 else 5)
                t.line(x-1,y,x,y-2,9 if phase==4 else 7)
        t.dot(3,12,7)
        t.dot(12,10,9)
        if phase==4: t.glint(8,8,10,2)
    else:
        for x,y in ((4,4),(11,2),(9,9),(2,11),(13,6)):
            if phase==7: t.line(x,y,x+1,y-1,3)
            t.dot(x+phase-7,y,8 if phase==7 else 5)


def court(t, phase):
    # Double-cut crystal collapsing into free shards, then falling dust.
    if phase<4:
        h=(4,6,7,7)[phase]
        t.diamond(8,8,h-1,h,6,True)
        t.diamond(8,8,h-2,h-1,8,phase==3)
        t.line(8-h,8,8+h,8,9)
        t.line(8,8-h,8,8+h,10)
        if phase in (1,2):
            t.line(3,3,13,13,13)
            t.line(3,13,13,3,13)
        if phase==2:
            t.diamond(8,8,4,5,6)
            t.diamond(8,8,3,4,10,True)
            t.line(1,8,15,8,10)
        t.diamond(8,8,(1,2,2,2)[phase],h-2,15)
        if phase==3:
            t.diamond(8,8,5,5,0)
            t.glint(8,8,13,2)
            t.glint(3,5,8)
    elif phase<7:
        d=phase-4
        for x,y,s in ((8,4,3),(4,6,2),(11,8,2),(7,12,2),(12,3,1),(3,11,1)):
            x+=d if x>=8 else -d
            y+=d if y>7 else -d
            t.diamond(x,y,1,max(1,s-d),6)
            t.dot(x,y,10)
            if d==0: t.dot(x,y-1,15)
        if not d:
            t.path(12,(2,7),(8,13),(14,7))
            t.glint(8,8,10,2)
        else:
            t.dot(9,11-d,13)
            t.dot(2+d,4,12)
    else:
        for x,y in ((2,7),(13,10),(10,4),(6,11),(5,2),(7,7)):
            t.dot(x,y+phase-7,13 if phase==7 else 7)
        if phase==7: t.glint(10,4,10)


def choir(t, phase):
    # Coral curls around a seed-white heart. The crown breaks up as
    # discrete droplets instead of leaving a second, opaque silhouette.
    if phase<4:
        r=(2,3,4,3)[phase]
        for x,y in ((5,6),(11,6),(10,10),(6,10),(8,4)):
            if phase==0: x,y=(x+8)//2,(y+8)//2
            t.oval(x,y,r,r,11)
            t.oval(x,y-1,r-1,r-1,12)
            t.dot(x-1,y-1,13)
        t.oval(8,8,r+1,r,7)
        t.oval(8,7,r,r,9)
        t.oval(8,7,r-1,r-1,15)
        if phase==2:
            t.glint(3,4,14)
            t.dot(1,8,13)
            t.dot(13,2,9)
        if phase==3:
            t.oval(8,8,3,3,0)
            t.glint(8,8,14)
            t.dot(2,3,8)
            t.dot(14,8,13)
    elif phase<7:
        d=phase-4
        for x,y,r in ((4,6,2),(8,3,2),(12,7,2),(9,11,2),(4,10,1)):
            x+=d if x>=8 else -d
            y-=d
            r=max(1,r-(d==2))
            t.oval(x,y,r,r,11 if d!=2 else 3)
            t.oval(x,y-1,r-1,r-1,8 if d!=2 else 12)
            t.dot(x-1,y,13)
        if not d:
            t.glint(7,8,14,2)
            t.dot(3,12,12)
        if d==1: t.line(8,6,10,8,9)
    else:
        for x,y in ((1,5),(13,4),(8,9),(5,11),(12,12)):
            if phase==7: t.oval(x,y,1,1,11)
            t.dot(x,y+7-phase,8 if phase==7 else 12)


def family(fleet):
    a,b=fragments(fleet)
    keys={'debris_a':a,'debris_b':b,'support':support(fleet)}
    for phase,name in enumerate(PLAYBACK):
        t=Tile()
        (union,court,choir)[fleet](t,phase)
        keys[name]=t.key() if phase<7 else t
    return [keys[key] for key in NAMES[7:]]


def preview(data):
    # Reconstruct actual packed RGB555 and native nibbles for review.
    sheet = Image.new('RGB', (16+15*76, 3*132+24), '#111f30')
    draw=ImageDraw.Draw(sheet)
    for race,fleet in enumerate(FLEETS):
        pal=[tuple(((w>>sh)&31)*255//31 for sh in (0,5,10))
             for w in unpack_from('>16H',data,32*race)]
        row = (('tracer','dual'),('lance','resonance'),('coil_a','coil_b','glob'))[race]
        y=12+132*race
        draw.text((14,y),fleet,fill='#d8f7ff')
        for slot,key in enumerate(row+('debris_a','debris_b','support')+PLAYBACK):
            idx=NAMES.index(key)
            frame=idx if idx<7 else idx+12*race
            block=data[96+128*frame:96+128*(frame+1)]
            tile=Image.new('RGB',(16,16))
            tile.putdata([pal[n] if n else [(104,66,51),(72,85,102),(46,59,63)][race]
                          for b in block for n in (b>>4,b&15)])
            x=12+slot*76
            sheet.paste(tile.resize((64,64),Image.Resampling.NEAREST),(x,y+20))
            draw.text((x,y+86),key,fill='#8ed0ca')
            sheet.paste(tile,(x+24,y+102))
    sheet.save(QA/'ordnance.png')


def charge_bank():
    """Original 32x8 conducting paths and 24x24 shield fragments."""
    inks = palette('101431 222a6d 354ad4 497ef5 55baff 96deff efffff 3e1787 '
                   '5c43e3 a87bff f4bcff 189396 37ffdc ffff80 ffffff')
    keys = []
    for phase, spine in enumerate((
        [3, 2, 4, 1, 5, 3, 4, 3, 4], [4, 5, 2, 6, 2, 5, 3, 5, 3],
        [4, 2, 5, 4, 6, 1, 5, 3, 4], [4, 5, 3, 1, 4, 3, 6, 2, 4])):
        im = Image.new('L', (32, 8))
        draw = ImageDraw.Draw(im)
        path = [(min(i*4,31), v) for i,v in enumerate(spine)]
        draw.line(path, fill=9, width=3)
        for i in (2,4,6):
            x,y = path[i]
            draw.line([(x,y),(x+2,7-y),(x+5,0 if y>3 else 7)], fill=5)
        draw.line(path, fill=(6,15,7,10)[phase])
        for x,y in path[1+phase%2:-1:2]:
            draw.line((x,y-1,x,y+1), fill=14 if phase==1 else 6)
        keys.append(im)
    for phase in range(3):
        im = Image.new('L',(24,24))
        draw = ImageDraw.Draw(im)
        points = [(11,1),(18,3),(22,9),(21,16),(16,21),(8,21),(2,16),(1,9),(5,3),(11,1)]
        for edge,(a,b) in enumerate(zip(points,points[1:])):
            if phase==2 and edge%3==0:
                continue
            if phase==1:
                draw.line([a,b], fill=3, width=2)
            draw.line([a,b], fill=(5,7,4)[phase])
            if phase==2:
                draw.line([a,((a[0]+b[0])//2,(a[1]+b[1])//2)], fill=0)
            if (edge+phase)%2:
                x,y=a
                inner=((x*2+12)//3,(y*2+12)//3)
                draw.line([a,inner], fill=13 if phase!=2 else 12)
                draw.point(a,fill=15)
            if phase==1:
                draw.point(b,fill=15)
        keys.append(im)
    out = bytearray(pack('>16H',*inks))
    preview = Image.new('RGB',(144,35),(19,34,56))
    for index,im in enumerate(keys):
        raw = im.tobytes()
        out.extend((hi<<4)|lo for hi,lo in zip(raw[::2],raw[1::2]))
        rgb = Image.new('RGB',im.size)
        rgb.putdata([tuple(((inks[v]>>s)&31)*255//31 for s in (0,5,10))
                     if v else (19,34,56) for v in raw])
        preview.paste(rgb,(index*36,0) if index<4 else (24+36*(index-4),11))
    assert len(out)==1408
    preview.resize((720,175),Image.Resampling.NEAREST).save(QA/'charge.png')
    return out


def streak_bank():
    """Reuse fleet CLUTs. Four contact sweeps and four 32x8 trails."""
    frames=[]
    for phase in range(4):
        tile=Image.new("L",(16,16))
        d=ImageDraw.Draw(tile)
        # Concave edge sweeps through the contact, leaving two motes.
        path=[(2,0),(7,2),(11,5),(12,8),(11,10),(7,13),(2,15)]
        if phase==0:
            d.line(path[:4],fill=6,width=3)
            d.line(path[:4],fill=13)
            d.line([(1,3),(6,4),(9,7)],fill=12)
            d.line((9,5,13,5),fill=15)
        elif phase==1:
            d.polygon(path+[(5,13),(8,10),(9,7),(7,4)],fill=6)
            d.line([(3,1),(7,3),(10,6),(10,9),(7,12),(4,14)],fill=9,width=2)
            d.line(path,fill=15)
            d.line((4,8,14,8),fill=13)
            d.line((11,5,11,11),fill=15)
            d.point([(14,3),(14,12),(6,5)],fill=14)
        elif phase==2:
            d.line([(5,0),(11,3),(14,7),(13,10),(9,14),(5,15)],fill=6,width=2)
            d.line([(6,0),(11,3),(14,7),(13,10),(9,14)],fill=10)
            d.line([(3,5),(9,8),(5,11)],fill=12)
            d.point([(13,1),(13,13),(8,6),(3,15)],fill=15)
        else:
            d.line([(9,1),(12,3)],fill=7)
            d.line([(13,12),(8,15)],fill=6)
            d.line([(14,5),(15,7)],fill=12)
            d.point([(11,4),(13,9),(6,13),(3,15)],fill=10)
        frames.append(tile)
    for family in range(2):
        for phase in range(2):
            tile=Image.new('L',(32,8))
            d=ImageDraw.Draw(tile)
            if family==0:
                # Two ion trails wind past a continuous bright core.
                for j in range(2):
                    y=(2,1,2,4,6,5,3,2,1,2,4,6,5,4,2,1,2)
                    d.line([(min(i*2,31),7-v if j^phase else v)
                            for i,v in enumerate(y)],fill=11+j)
                d.line((0,3,31,3),fill=13)
                d.line((5+phase*7,3,16+phase*7,3),fill=15)
                d.line((20,4,31,4),fill=8)
            else:
                # Prismatic refraction wedges in two beats.
                for x in range(phase*4,32,8):
                    d.line([(x,0),(x+4,3),(x,7)],fill=6)
                    d.line([(x+2,1),(x+5,3),(x+2,6)],fill=7)
                    d.line((x+2,4,x+4,4),fill=12)
                d.line((0,3,31,3),fill=9)
                d.line((18,3,31,3),fill=15)
            frames.append(tile)
    out=bytearray()
    preview=Image.new('RGB',(128,3*28),(16,28,46))
    for i,tile in enumerate(frames):
        data=tile.tobytes()
        out.extend(a*16+b for a,b in zip(data[::2],data[1::2]))
        for j,ramp in enumerate(RAMPS):
            colors=palette(ramp)
            p=Image.new('RGB',tile.size)
            p.putdata([tuple(((colors[c]>>b)&31)*255//31 for b in (0,5,10))
                       if c else (16,28,46) for c in data])
            if i<4:
                preview.paste(p,(8+i*32,j*28))
            elif (i<6 and j==0) or (i>=6 and j==1):
                preview.paste(p,((i%2)*64+16,j*28+18))
    assert len(out)==1024 and len({t.tobytes() for t in frames})==8
    preview.resize((768,504),Image.Resampling.NEAREST).save(QA/'streaks.png')
    return out


def main():
    QA.mkdir(parents=True,exist_ok=True)
    records=travels()+[t for i in range(3) for t in family(i)]
    assert len({bytes(bool(v) for v in t.data) for t in records}) == 43
    data=b''.join(pack('>16H',*palette(r)) for r in RAMPS)+b''.join(t.packed() for t in records)
    assert len(data)==5600
    preview(data)
    ASSET.write_bytes(data)
    streaks=streak_bank()
    (ROOT/'assets/streaks.bin').write_bytes(streaks)
    charge=charge_bank()
    (ROOT/'assets/charge.bin').write_bytes(charge)
    manifest={'generator':'tools/lantern_fx.py','source':'Original indexed shapes and motion keys',
              'streak_bytes':len(streaks),'streak_sha256':sha256(streaks).hexdigest(),
              'charge_bytes':len(charge),'charge_sha256':sha256(charge).hexdigest(),
              'bytes':len(data),'sha256':sha256(data).hexdigest(),'travel':NAMES[:7],
              'fleet_cels':NAMES[7:],'impact_sequence':PLAYBACK}
    (QA/'ordnance.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(ASSET,len(data),manifest['sha256'])


if __name__=='__main__':
    main()
