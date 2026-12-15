"""Eight small original cels for traffic, wildlife and transit.

Draw on the native 64 x 32 pixel grid. Both wing beats and both royal sails
share their registration at the thorax or golden pivot. No external sprites.
"""
from math import sin
from PIL import Image
from solstice_ecology import Cell, pack_cell, ROOT


def freighter(d):
    # Long-haul, nose left, bay doors below a segmented copper hull.
    dark='181a31'
    for k in (25,39):
        d.poly([(k,14),(k+4,2),(k+10,3),(k+12,15)],dark)
        d.line([(k+1,13),(k+5,3),(k+8,4),(k+9,12)],'bc6040',2)
        d.line([(k+4,5),(k+8,6)],'ffe391')
    d.poly([(3,17),(13,10),(27,10),(31,7),(49,8),(51,21),
            (32,26),(14,24),(4,21)],dark)
    d.poly([(5,17),(15,11),(24,11),(26,16),(19,20),(5,19)],'b6c2cc')
    d.line([(6,17),(13,12),(24,11)],'ffebc5')
    d.poly([(6,18),(11,14),(18,14),(15,18)],'193355')
    d.line([(8,17),(12,15),(16,15)],'64d3eb')
    d.line([(7,20),(15,20),(23,17)],'657997')
    for j in range(3):
        x=19+j*9
        d.poly([(x,17),(x+6,15),(x+8,23),(x+3,28),(x,27)],dark)
        d.poly([(x+1,18),(x+6,17),(x+6,23),(x+1,25)],'a94832')
        d.line([(x+2,18),(x+3,23)],'e68745')
        d.line([(x+1,19),(x+5,18)],'ffbd68')
        d.dot(x+4,24,'d69443')
    for y,x in ((9,25),(16,31)):
        d.poly([(x,y+3),(x+3,y),(49,y),(51,y+5),(41,y+6),(x+1,y+7)],dark)
        d.line([(x+1,y+3),(x+3,y+1),(46,y+1)],'df8746',2)
        d.line([(x+1,y+2),(x+3,y+1),(45,y+1)],'feca75')
        d.line([(x+3,y+5),(48,y+4)],'7c413c',2)
        for j in (38,42,46): d.line([(j,y+1),(j+1,y+5)],'512f35')
        d.line([(49,y),(50,y+5)],'7b93aa',2)
        d.poly([(51,y+1),(63,y+2),(52,y+4)],'ec5831')
        d.line([(51,y+2),(58,y+2)],'ffbb53',2)
        d.line([(51,y+2),(55,y+2)],'fff2a1')
    d.line([(28,10),(25,5),(20,4)],dark)
    d.dot(20,4,'ff7134')
    d.dot(5,19,'f9faf0')


def swallow(d,lower):
    # A Court messenger, gilded leading edges flanking a long sapphire keel.
    for b in (0,1):
        end=1 if not b else 31
        if lower: end=9 if not b else 24
        mid=6 if not b else 26
        root=13 if not b else 19
        d.poly([(10,16),(35,mid),(56,end),(46,root),(38,16)],'1d2142')
        d.poly([(15,16),(36,mid),(53,end),(41,root)],'80649b' if b else '48539b')
        d.poly([(25,16),(41,mid),(55,end),(41,root)],'bedaff' if b else '7c98d1')
        d.line([(12,16),(32,mid),(58,end)],'f5ba67',2)
        d.line([(19,14),(33,mid),(58,end)],'ffedb2')
        d.line([(30,16),(46,mid),(51,mid)],'4e5fa6')
        d.line([(44,root),(56,end)],'efb364')
        d.line([(32,root),(48,root)],'4f3765')
    d.poly([(1,16),(27,12),(40,13),(55,16),(37,19),(21,20)],'1b1e4d')
    d.line([(2,16),(25,13),(35,14),(47,15)],'ffc569',2)
    d.line([(6,16),(24,13),(32,13)],'fff9dc')
    d.line([(9,17),(24,18),(42,17)],'7a68b1')
    d.line([(21,16),(31,15),(40,16)],'272b78',2)
    d.oval(29,16,4,3,'be794c')
    d.oval(29,16,3,2,'594fd6')
    d.dot(28,15,'efebff')
    d.line([(46,16),(62,16)],'7399f3')
    d.line([(46,16),(54,16)],'cffafe')


def seed(d):
    # Inverted, jellyfish-like seed ferry with an illuminated gas sac.
    for j in range(7):
        pts=[(24+2*j+2*t+j*.3+3*sin(t*.85+j),14+2*t) for t in range(9-j%3)]
        d.line(pts,'183349',3)
        d.line(pts,'5a96a5' if j&1 else '7868ac')
        d.dot(*pts[-1],'ffc5b1')
    d.oval(26,15,13,6,'2e2351')
    d.oval(26,15,10,4,'924284')
    d.oval(26,14,8,4,'ff94b1')
    d.line([(21,16),(26,18),(30,16)],'ffe9ba')
    for i in (1,0,2,3):
        x=10+i*5
        d.poly([(x,16),(x+1,7),(x+10,2),(x+18,7),(x+20,17),(x+11,13)],'18324c')
        d.poly([(x+1,15),(x+3,7),(x+9,2),(x+16,7),(x+18,16),(x+11,12)],
               ('2d858b','3b7e8a','449e9d','296b83')[i])
        d.line([(x+1,13),(x+4,6),(x+9,3),(x+11,4)],'99e8b9')
        d.line([(x+3,14),(x+9,10),(x+15,13)],'62b6ac')
        d.dot(x+10,6,'c7fbbb')
    d.line([(7,16),(17,11),(26,12),(40,13),(49,18)],'2d3a5a',2)
    d.line([(6,16),(17,11),(28,12),(39,12),(49,17)],'9adea8')
    for x in (10,15,20,26,33,39):
        d.oval(x,14 if x in (10,39) else 12,1,1,'f798ba')

def lacewing(d,beat):
    # Double-winged fen skimmer, hinged at x=23. Four angular veins.
    for j in (1,-1):
        for k in (0,1):
            x=20+k*22
            y=16+j*((7 if beat else 15)-k*2)
            wing=[(23,16),(x-7,y-j),(x-4,y),(x+6,y-j),(x+4,y-j*4)]
            d.poly(wing,'23586d')
            d.line(wing,'9adaae' if k else 'cf90bb',2)
            d.line([(23,16),(x+4,y)],'59b3bb')
            d.dot(x+4,y,'ffdac4')
    d.line([(16,16),(30,16),(42,18),(58,16)],'15253e',4)
    d.line([(18,15),(30,15),(42,17),(58,15)],'6dd3bf',2)
    for x in range(29,58,5): d.dot(x,16,'ffe6a1')
    d.oval(15,16,6,4,'172641')
    d.oval(15,15,5,3,'4d8784')
    d.line([(14,15),(8,11),(5,11)],'3e6b79')
    d.oval(12,14,2,2,'f7739a')
    d.dot(11,13,'ffedad')
    d.line([(24,18),(19,22),(21,24)],'2b4867')


def relay(d):
    # Opposing photovoltaic arrays and a cupped dish, viewed from above.
    for k in (1,-1):
        for j in range(3):
            x=32+k*(8+7*j)
            y=16-k*(2+2*j)
            d.poly([(x,y-5),(x+k*6,y-7),(x+k*6,y+2),(x,y+4)],'253a71')
            for i in range(3):
                d.line([(x,y-4+i*3),(x+k*6,y-6+i*3)],'5e86b2')
            d.line([(x,y-5),(x+6*k,y-7),(x+6*k,y+2)],'e6b778')
        d.line([(32,16),(32+k*24,16-k*7)],'b97648',2)
    d.line([(19,4),(36,19),(48,27)],'c68560',3)
    d.line([(23,6),(41,21)],'f7dd9f')
    d.poly([(23,14),(32,10),(41,16),(36,23),(28,24),(23,20)],'1d243d')
    d.poly([(24,13),(33,10),(41,14),(34,19)],'e39956')
    d.line([(33,19),(40,15),(38,21)],'904637',2)
    d.line([(24,14),(32,18),(31,23)],'8594ad',2)
    d.line([(27,23),(21,30)],'ad765f')
    d.dot(21,30,'ff7f56')
    d.oval(27,10,7,6,'55506b')
    d.oval(26,9,6,5,'efb275')
    d.oval(25,9,5,4,'704254')
    d.line([(26,11),(25,5),(18,5),(18,9),(26,11)],'dfc5aa')
    d.dot(17,4,'ffe48d')


def comet(d):
    for n in range(8):
        y=16+n-4
        d.line([(9,16),(25+n,y),(62-abs(3-n)*6,16+n*2-8)],'514683')
    d.poly([(4,16),(20,13),(57,16),(22,18)],'638fb8')
    d.line([(6,16),(23,16),(47,16)],'97dbee',2)
    for r,c in ((5,'6f91d8'),(4,'8ddefe'),(2,'fafff7')):
        d.oval(9,16,r,r,c)
    d.line([(9,7),(9,25)],'a5ebfa')
    d.line([(1,16),(17,16)],'f0faff')


def main():
    cells=(lambda d:lacewing(d,True), freighter, lambda d:swallow(d,True),
           lambda d:swallow(d,False),seed,lambda d:lacewing(d,False),relay,comet)
    data=bytearray()
    sheet=Image.new('RGB',(4*68,2*36),'#0c1225')
    for k,draw in enumerate(cells):
        c=Cell(k,(64,32),(0,0))
        draw(c)
        data+=pack_cell(c.image)
        sheet.paste(c.image,(2+k%4*68,2+k//4*36),c.image)
    assert len(data)==8448
    (ROOT/'assets/sky-objects.bin').write_bytes(data)
    out=ROOT/'build/qa/solstice/cinema'
    out.mkdir(exist_ok=True,parents=True)
    sheet.resize((1088,288),Image.Resampling.NEAREST).save(out/'traffic.png')


if __name__=='__main__':
    main()
