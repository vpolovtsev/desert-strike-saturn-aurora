"""Paint the three jump corridors in 4bpp materials and project their art proofs.

No imported pixels. X runs around the tube and Y goes into the distance.
The Saturn reads only phase_paint.inc. Rerun with --proof for native stills
of the texture before the 3D courier and flight instruments are composited.
"""
from argparse import ArgumentParser
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
NAMES = ("inductor", "orrery", "sporangium")


def inductor():
    """Riveted Ferris wheel stators, square glazing and two buried busbars."""
    im = Image.new("L", (64, 64), 0)
    d = ImageDraw.Draw(im)
    def box(x, y, w, h, body, lip, foot, notch=1):
        # Bevels turn at each clipped corner rather than one-pixel outlines.
        u=x+w-1; v=y+h-1; a=notch
        d.polygon([(x,y+a),(x+a,y),(u-a,y),(u,y+a),(u,v-a),
                   (u-a,v),(x+a,v),(x,v-a)],fill=body)
        d.line([(x,v-a),(x,y+a),(x+a,y),(u-a,y)],lip)
        d.line([(u,y+a),(u,v-a),(u-a,v),(x+a,v)],foot)

    # Structural plate, with cast recesses, silver and copper flanges.
    box(3,0,58,63,8,4,1,3)
    box(6,3,52,56,1,0,3,5)
    box(8,5,48,50,8,3,0,3)
    for y in (8,32):
        box(9,y,46,22,1,4,0,3)
        box(11,y+1,42,18,13,3,0,3)
        box(13,y+3,38,14,0,1,4,2)
        for x in (15,34):
            box(x,y+5,15,9,13,9,1)
            for h in (0,4):
                d.rectangle((x+2,y+7+h,x+12,y+8+h),9)
                d.line((x+2,y+7+h,x+9,y+7+h),10)
    # Diverging high voltage links and dark coupling plates.
    for x in (4,54):
        box(x,5,6,53,11,6,0,2)
        d.line((x+2,8,x+2,54),12)
        for y in (6,22,38,51):
            box(x-1,y,8,5,3,4,1)
            d.line((x+1,y+2,x+4,y+2),5)
    for x in (0,62):
        d.rectangle((x,0,x+1,63),8)
        d.line((x,1,x,59),9)
        for y in (0,1,14,15,48,49,62,63): d.line((x,y,x+1,y),1)
    # Inductive rib that runs the length of the tunnel.
    box(26,2,12,56,8,4,0,3)
    box(28,5,8,51,0,1,3,2)
    d.rectangle((30,8,33,53),8)
    d.line((31,10,31,50),9)
    d.line((32,10,32,50),3)
    box(27,22,10,18,11,6,5,2)
    box(29,25,6,12,0,1,6,1)
    for y in range(26,36,3):
        d.line((30,y,33,y),12)
    # Raised reinforcing bands that catch lamps at regular intervals.
    for x in (13,39):
        box(x,54,12,8,11,6,5,2)
        d.line((x+3,59,x+8,59),12)
        d.line((x+3,58,x+8,58),5)
    for x in (11,24,38,50):
        for y in (6,31,55):
            d.line((x,y,x+1,y),1)
            d.point((x,y-1),4)
    return np.array(im)



def orrery():
    """Pitched reliquary. A cut sapphire with a double gilded setting."""
    y,x=np.mgrid[:64,:64]
    u=np.abs(x-31.5); v=np.abs(y-31.5)
    # Surrounding pieces of vitreous enamel fitted neatly into the frame.
    shield=u*1.35+v
    sky=np.where(x<32,8,3)
    sky=np.where(y<x,2,sky)
    sky=np.where(u>v,13,sky)
    sky=np.where(v>2*u,9,sky)
    sky=np.where((x<32)&(v>u)&(v>23),3,sky)
    sky=np.where(u>v+17,1,sky)
    # Far field and inner gilded band.
    gem=np.where(y<32,13,8)
    gem=np.where(u*2>v,np.where(x<32,9,3),gem)
    gem=np.where(shield<16,2,gem)
    gem=np.where(shield<11,np.where(x<32,10,9),gem)
    gem=np.where(shield<5,4,gem)
    sky=np.select([shield<24,shield<27,shield<29,shield<32,shield<35,shield<39,shield<42],
                  [gem,5,6,11,5,1,3],sky)
    # Gold ribs on either side of the pane, raised faceted studs.
    sky=np.select([u>30,u>28,u>26,u>24],[11,12,5,1],sky)
    stud=31.5-u+.55*v
    sky=np.select([stud<3,stud<5,stud<7,stud<9,stud<12],[10,2,6,11,1],sky)
    corner=(31.5-u)+.86*(31.5-v)
    sky=np.select([corner<7,corner<9,corner<12,corner<15,corner<18],[5,11,6,1,9],sky)
    sky=np.select([u>30,u>29,u>27],[11,12,5],sky)
    sky=np.select([stud<2,stud<4,stud<6],[10,2,6],sky)
    return sky.astype(np.uint8)


def sporangium():
    """Fluted nacre and gently twisting bicolour phloem."""
    y,x=np.mgrid[:64,:64]
    a=x*np.pi/32; t=y*np.pi/32
    q=np.sin(t+.6*np.sin(a)+.1*np.sin(3*a))
    u=x+4.6*q+2.4*np.sin(a*2+t+.3)
    v=y-6.2*np.sin(a+.4)-1.6*np.sin(2*a+t)
    ridges=np.cos((u+9)*np.pi/16)*.63+np.sin(v*np.pi/32)*.37
    skin=np.select([ridges<-.6,ridges<-.2,ridges<.1,ridges<.32,ridges<.55,ridges<.78],
                   [1,13,2,3,8,9],3)
    marrow=np.abs((u+32)%64-32)
    skin=np.select([marrow<2,marrow<4,marrow<6,marrow<8,marrow<11],
                   [10,9,8,13,1],skin)
    duct=np.abs((u-30-6*np.cos(v*np.pi/32)+32)%64-32)
    skin=np.select([duct<2,duct<5,duct<8],[9,4,1],skin)
    for px,py,s in ((16,12,14),(19,49,10),(46,34,17)):
        xx=(u-px+32)%64-32; yy=(v-py+32)%64-32
        xx=xx-.22*yy-.012*yy*yy; xx*=1.22
        r=np.hypot(xx,yy)/s
        side=xx+yy*.6
        bright=np.where(side<0,9,13)
        dark=np.where(side<-1,8,1)
        core=np.where(side<-2,12,11)
        skin=np.select([r<.23,r<.39,r<.54,r<.72,r<.88,r<1],
                       [core,11,5,1,bright,dark],skin)
    return skin.astype(np.uint8)

# RGB555 key light. Slots 1..7 are alabaster / bronze / enamel in ambient
# light. Six pairs of keys below are the trough and crest of the moving wave.
TONES = np.array([
    [(1,2,3),(2,4,5),(4,7,9),(7,12,15),(13,19,20),(10,5,3),(27,13,6),(29,27,22)],
    [(1,1,4),(3,3,8),(5,6,14),(7,9,19),(13,16,25),(10,5,4),(26,16,8),(30,28,23)],
    [(1,1,3),(2,3,6),(2,6,7),(3,9,9),(10,18,14),(9,4,7),(23,10,12),(29,23,18)],
])
COLD = np.array([
    [(2,5,7),(3,8,10),(6,14,16),(10,5,3),(19,9,4),(2,4,6)],
    [(3,4,10),(4,8,16),(10,15,21),(11,7,5),(22,13,5),(7,4,13)],
    [(2,5,7),(2,10,10),(7,17,13),(10,3,9),(21,8,13),(4,6,10)],
])
HOT = np.array([
    [(6,17,20),(6,27,27),(24,31,30),(29,14,5),(31,27,15),(9,16,21)],
    [(7,12,24),(7,21,31),(24,29,31),(29,19,8),(31,28,17),(20,12,28)],
    [(2,13,11),(3,23,16),(17,30,19),(26,11,20),(31,20,18),(7,16,15)],
])
GATE = np.array([(19,30,29),(31,24,17),(23,31,23)])


# Indices 1..7 belong to the vanishing point, 8..63 to the graded shadow
# tones. The 192 remaining entries are traveling highlights. Far enough
# from the eye even the glass loses its specular response.
def remap():
    out=np.empty((8,16),np.uint8)
    for level in range(8):
        dim=[0,1,2,3,4,5,6,7]
        if level<2:
            glow=[1,2,3,5,6,2]
        elif level<3:
            glow=[2,3,4,5,6,2]
        elif level<4:
            glow=[2,3,8,5,11,2]
        elif level<5:
            glow=[2,8,9,5,11,8]
        elif level<6:
            glow=[8,9,9,11,12,13]
        else:
            glow=[8,9,10,11,12,13]
        for i,ink in enumerate(dim+glow+[0,0]):
            out[level,i] = (ink*8+level if ink else 8+(level>>1)) if ink<8 else 64+(ink-8)*32
    return out


def projection():
    x=np.arange(257)/256
    angle=np.rint(np.arctan(x)*256/np.pi).astype(int)
    sextant=np.rint(np.arctan(x)*192/np.pi).astype(int)
    shell=np.rint(128*np.sqrt(1+x*x)*(1+.046*np.cos(8*np.arctan(x)))).astype(int)
    # Subpixel radius is carried through the lookup. Limit the slope to a
    # texel per pixel in the distance to keep tracery from breaking up.
    r=np.arange(624)*.5
    depth=np.rint(16*np.minimum(42000/(r+72),352-np.minimum(110,r))).astype(int)
    # A sharp leading crest rolls out first. Following glow fades over a
    # greater distance, so bands read as travel rather than blinking.
    a=np.arange(64)-23
    pulse=np.rint(32*(np.exp(-.5*(a/np.where(a<0,6,10))**2)
                      +.12*np.exp(-.5*((a-27)/5)**2))).astype(int)
    return angle,shell,depth,sextant,pulse


def project(race,texture,tables):
    angle,shell,depth,sextant,_ = tables
    y,x=np.mgrid[:224,:320]
    ax=np.abs(2*x-375)
    ay=(np.abs(2*y-197)*3)>>1
    hi=np.maximum(ax,ay); lo=np.minimum(ax,ay)
    ratio=(lo*(65535//hi)+128)>>8
    a=np.where(ax>=ay,angle[ratio],128-angle[ratio]) if not race else np.where(ax>=ay,sextant[ratio],96-sextant[ratio])
    if race==0:
        r=np.maximum(hi,((ax+ay)*181)>>8)
        d=(depth[r]+8)>>4
        u=a+32; v=d
    if race==1:
        r=np.maximum(ay,((ax*7+ay*4)>>3))
        d=(depth[r]*3+32)>>6
        u=a; v=d+6
    if race==2:
        r=(hi*shell[ratio])>>7
        d=(depth[r]*3+32)>>6
        a=np.where((x>=188)==(y>=99),a,-a)
        u=a+(d>>2); v=d
    m=texture[v&63,u&63]
    r=r>>1
    level=np.clip((r-20)>>4,0,7)
    ink=remap()[level,m]
    ink=np.where(ink>=64,ink+((d>>1)&31),ink)
    ink=np.where(r<36, np.select([r<=2,r<=4,r<=5,r<=7,r<=10,r<=14,r<=20,r<=23,r<=25,r==26,r==31],
                                  [7,6,5,4,3,2,1,2,3,5,3],1),ink)
    return ink


def colors(race,tick,pulse):
    levels=np.arange(8)
    strength=np.minimum(32,12+tick)
    arrival=np.maximum(0,tick-85)
    grade=4+4*levels
    base=TONES[race,:,None,:]*grade[None,:,None]>>5
    shift=tick+(tick*tick>>7)
    hot=HOT[race]; cold=COLD[race]
    offset=np.array([6,3,0,7,4,10])
    q=(2*np.arange(32)[None,:]+shift+offset[:,None])&63
    glow=cold[:,None,:]+(((hot-cold)[:,None,:]*pulse[q,None])>>5)
    result=np.concatenate([base.reshape(64,3),glow.reshape(192,3)])*strength>>5
    # The light of the approaching gate spreads from the far end.
    bleach=np.concatenate([np.tile(np.clip(arrival-2*levels,0,24),8),
                           np.repeat(arrival//3,192)])
    result+=((GATE[race]-result)*bleach[:,None])>>5
    weights=np.array([1,2,4,7,11,18,28])[:,None]
    result[0]=0
    result[1:8]=((GATE[race]*(weights+arrival)*strength)>>10).clip(0,31)
    return (result*255//31).astype(np.uint8)


def write_inc(textures,tables):
    angle,shell,depth,sextant,pulse=tables
    lines=["/* tools/solstice_phase.py  |  angular paint, radial projection, light */"]
    def table(name,data,dtype="unsigned char",cols=16):
        dims="".join("["+str(i)+"]" for i in data.shape)
        lines.append(f"static const {dtype} {name}{dims}={{")
        def insert(a,space):
            if a.ndim==1:
                for i in range(0,len(a),cols):
                    lines.append(space+",".join(map(str,a[i:i+cols]))+",")
            else:
                for row in a:
                    lines.append(space+"{")
                    insert(row,space+"    ")
                    lines.append(space+"},")
        insert(data,"    ")
        lines.append("};")
    table("paint",np.stack([(tex[:,::2]*16+tex[:,1::2]).ravel() for tex in textures]))
    table("angle",angle)
    table("shell",shell)
    table("depth",depth,"unsigned short")
    table("sextant",sextant)
    table("pulse",pulse)
    table("inks",remap())
    table("tones",TONES)
    table("trough",COLD)
    table("crest",HOT)
    table("gate",GATE)
    (ROOT/"phase_paint.inc").write_text("\n".join(lines)+"\n",encoding="ascii")


def proof(textures,tables):
    out=ROOT/"build/qa/solstice/phase"
    out.mkdir(parents=True,exist_ok=True)
    sheet=Image.new("RGB",(3*320,224*4))
    walls=Image.new("RGB",(126*8,120*3))
    movies=[]
    for race,texture in enumerate(textures):
        grid=project(race,texture,tables)
        frames=[Image.fromarray(colors(race,t,tables[-1])[grid]) for t in range(112)]
        for j,t in enumerate([0,28,66,111]):
            sheet.paste(frames[t],(race*320,j*224))
        for j,t in enumerate(range(20,84,8)):
            walls.paste(frames[t].crop((0,38,126,158)),(126*j,120*race))
        frames[56].save(out/(NAMES[race]+".png"))
        movies.append(frames)
    sheet.save(out/"phase.png")
    walls.save(out/"walls.png")
    strip=[Image.new("RGB",(960,224)) for _ in range(112)]
    for i,t in enumerate(strip):
        for j,frames in enumerate(movies):
            t.paste(frames[i],(320*j,0))
    strip[0].save(out/"phase.webp",save_all=True,append_images=strip[1:],
                  loop=0,duration=33,lossless=True,method=1)


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--proof",action="store_true",help="save visual development sheets")
    args=parser.parse_args()
    art=[inductor(),orrery(),sporangium()]
    lut=projection()
    write_inc(art,lut)
    if args.proof:
        proof(art,lut)
