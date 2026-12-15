"""Isometric set dressing for Solstice. All geometry is original pixel work.

Larger silhouettes are separate VDP1 cels. Nearshore ornaments are part of
the VDP2 plate; their recordings contain attachment points for the moving
parts. Foreground and background use the same light direction as the forts.
"""
from math import cos, sin, tau
from random import Random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'build/qa/solstice/terrain'


class Cell:
    def __init__(self, seed, size=(112,112), origin=(56,85)):
        self.r=Random(seed)
        self.image=Image.new('RGBA',size)
        self.paint=ImageDraw.Draw(self.image)
        self.x,self.y=origin
        self.signals=[]

    def pt(self,x,y):
        return int(round(self.x+x)), int(round(self.y+y))

    def c(self,c):
        return '#'+c if isinstance(c,str) else c

    def poly(self,p,c):
        self.paint.polygon([self.pt(*pt) for pt in p],self.c(c))

    def oval(self,x,y,w,h,c):
        self.paint.ellipse((*self.pt(x-w,y-h),*self.pt(x+w,y+h)),self.c(c))

    def line(self,p,c,w=1):
        self.paint.line([self.pt(*pt) for pt in p],self.c(c),width=w)

    def dot(self,x,y,c):
        self.paint.point(self.pt(x,y),self.c(c))

    def emit(self,x,y,kind,scale=0):
        self.signals.append((round(x),round(y),kind,scale))


def outcrop(d,w=15,h=34):
    # Wind-carved escarpment. Chiselled facets stop at the next cross-bed.
    rng=d.r
    ramp=['402734','673543','934739','b85f3e','d77a49','f5bb70']
    n=rng.randint(7,10)
    points=[(-w,0)]
    for i in range(n):
        x=-w+(2*i+1)*w/n
        y=rng.randint(-1,4)-abs(x)*.29
        points.append((x,y))
    points.append((w,-3))
    radii=[1,.82,.66,.61,.52,.45]
    ledges=[0,.15,.45,.52,.93,1]
    for k,(r,f) in enumerate(zip(radii[1:],ledges[1:])):
        next_edge=[]
        offset=(rng.random()-.5)*.22*w
        for i,(x,y) in enumerate(points):
            px=-w+i*2*w/(n+1)
            py=-h*f
            v=py+.17*(w-abs(px))+rng.randint(-1,1)
            next_edge.append((px*r+offset,v))
        for i,(a,b) in enumerate(zip(points[:-1],points[1:])):
            j=min(4,max(0,(4 if i<3 else 2 if i<6 else 1)+rng.choice((-1,0,0,0,1))+(k==2)))
            p,q=next_edge[i],next_edge[i+1]
            d.poly([a,b,q,p],ramp[j])
            d.line([p,q],ramp[min(5,j+1)])
            if i%2:
                d.line([p,(a[0],a[1]-1)],ramp[max(0,j-1)])
        points=next_edge
    d.poly(points+[(w*.2,-h-3),(-w*.32,-h-2)],ramp[5])
    d.line(points,ramp[4])
    for i in range(w):
        x=rng.randint(-w-2,w+1)
        y=rng.randint(0,4)
        d.oval(x,y,1,0,ramp[rng.choice((0,1,2))])
        d.dot(x-1,y-1,ramp[rng.choice((3,4,5))])


def windpost(d,w=1,h=39):
    # Strutted radio tower, outrigger carrying the little orange pennant.
    ink='372a38'
    for a in (-1,1):
        d.poly([(0,-h),(a*9,1),(a*13,1)],ink)
        d.line([(0,-h),(a*10,0)],'c9784e' if a<0 else '9f5746')
        d.line([(0,-h+9),(a*18,0)],'443343')
        d.line([(a*14,0),(a*19,0)],'392538',2)
    for y in range(0,h-5,6):
        x=max(1,9-y*9//h)
        d.line([(-x,-y),(x,-y-6),(-x,-y-5)],'533842')
        d.dot(-x,-y,'ffd297')
    d.poly([(-10,-h+9),(2,-h+5),(11,-h+7),(10,-h+10),(-8,-h+13)],'3a3141')
    d.line([(-10,-h+9),(3,-h+5),(11,-h+7)],'c99066')
    d.line([(-3,-h+8),(-3,-h-7)],ink,2)
    d.line([(-3,-h-7),(6,-h-9)],'b9704c')
    d.dot(-3,-h-8,'ffb85c')
    d.emit(-3,-h-6,1)
    d.emit(7,-h+8,0)
    d.poly([(-6,-5),(-2,-9),(6,-6),(5,1),(-2,3),(-6,0)],'413040')
    d.line([(-6,-6),(-2,-8),(5,-6)],'df965c')
    d.line([(-6,-4),(-6,-1),(-2,1)],'aa5e40',2)
    d.dot(2,-4,'ffab4d')


def brush(d,copper=True):
    base='603844' if copper else '1a3445'
    sun='dec36f' if copper else '9abf72'
    half='b27047' if copper else '367966'
    for i in range(22):
        x=d.r.randrange(-11,11)
        y=d.r.randrange(-2,3)
        h=d.r.randrange(1,8)
        d.line([(x+2,y),(x,y),(x+x*.3,y-h)],base,2)
        d.line([(x-1,y-1),(x+x*.3-1,y-h)],half)
        d.dot(x+x*.3-1,y-h,sun)


def obelisk(d,w=10,h=43):
    # Lit west face, dark east face and a hairline gold chamfer.
    def block(x,y,w,h,tip,bright,dim):
        d.poly([(x-w,y-4),(x,y),(x+w,y-4),(x+w,y-h),(x,y-h-3),(x-w,y-h)],'151b40')
        d.poly([(x-w+1,y-4),(x,y),(x,y-h+4),(x-w+1,y-h)],bright)
        d.poly([(x+1,y),(x+w-1,y-4),(x+w-1,y-h),(x+1,y-h+4)],dim)
        d.poly([(x-w,y-h),(x,y-h+4),(x+w,y-h),(x,y-h-4)],tip)
    block(0,3,w,7,'788bb8','455280','272849')
    block(0,-3,w-2,6,'c09c72','836760','4e3a55')
    aw=max(3,w//2)
    block(0,-7,aw,h-19,'accde3','7785b7','353467')
    d.line([(0,-8),(0,-h+7)],'c49c78')
    d.line([(-aw+1,-10),(-aw+1,-h+10)],'acb3da')
    d.line([(aw-1,-10),(aw-1,-h+11)],'675977')
    block(0,-h+15,w-3,6,'e7c589','8c6f70','61445c')
    for a in (-1,1):
        d.poly([(0,-h-7),(0,-h+10),((aw+1)*a,-h+8)],'8daedf' if a<0 else '44477d')
        d.line([(0,-h-7),((aw+1)*a,-h+8)],'cca667' if a<0 else '946a58')
    d.line([(0,-h-7),(0,-h+6)],'f2d484')
    d.dot(0,-h-8,'e9f5ff')
    d.emit(0,-h-8,2)
    d.emit(0,-h+13,3,aw+2)


def rose(d,w=17,h=34):
    ink='2c284e'
    d.poly([(-13,0),(-10,-5),(0,-8),(11,-6),(13,1),(1,5)],ink)
    d.line([(-13,-1),(0,3),(12,-1)],'a27a60',2)
    d.line([(-10,-4),(1,-7),(10,-4)],'e8bf7a')
    for sign in (-1,1):
        arm=[(sign*9,-2),(sign*11,-12),(sign*20,-21),(sign*19,-34)]
        d.line(arm,ink,5)
        d.line(arm,'98715d',3)
        d.line([(x-1,y-1) for x,y in arm],'eac47f')
        d.poly([(sign*19,-41),(sign*16,-34),(sign*19,-30),(sign*22,-34)],'d2a571')
        d.dot(sign*19,-36,'8fcfe7')
    cy=-25
    def orbit(a,r):
        return (cos(a)*r,cy+sin(a)*r*.92)
    for r,c,weight in [(17,ink,3),(16,'c5a16d',2),(13,'69649b',1),(7,'bd8f66',1)]:
        d.line([orbit(i*tau/32,r) for i in range(33)],c,weight)
    for i in range(12):
        a=i*tau/12
        d.line([orbit(a,5),orbit(a+.16,10),orbit(a,15)],'776389')
        d.dot(*orbit(a,15),'ffe1a9')
    d.poly([(0,-32),(-4,-25),(0,-19),(4,-25)],'5671bb')
    d.line([(0,-32),(-4,-25),(0,-23)],'adcaec')
    d.emit(0,cy,3,14)


def tree(d,w=19,h=45):
    rng=d.r
    base='142e40'
    mid='29515a'
    sky='417d77'
    leaf='5fa181'
    # Split trunk and aerial roots.
    for side in (-1,1):
        for i in range(4):
            x=side*rng.randint(8,20)
            y=rng.randint(-4,3)
            line=[(side,-h+9),(side*7,-h*.5),(x*.8,-11),(x,y)]
            d.line(line,base,6)
            d.line([(x-1,y) for x,y in line],mid,3)
            d.line([(x-2,y-1) for x,y in line],sky)
            d.line([(x-5,y+2),(x+3,y+2)],'30666c')
        d.line([(0,-h*.42),(side*12,-h+10),(side*13,-h-1)],base,4)
    for x in (-10,13,-4,3):
        y=-h+rng.randint(-3,5)
        for i in range(14):
            a=x+rng.randint(-6,6)
            b=y+rng.randint(-4,6)
            c=rng.randint(2,5)
            d.oval(a,b,c,c-1,mid if i%3 else base)
            d.line([(a-c+1,b-1),(a-1,b-c),(a+2,b-c+1)],sky)
            if i%4==0: d.dot(a-2,b-c,leaf)
        d.line([(x,y),(x-1,y+11),(x-3,y+15)],mid)
        d.dot(x-3,y+14,'97c993')
    for i in range(5):
        x=-16+8*i
        y=-h+rng.randint(9,16)
        d.line([(x-3,y-8),(x,y-4),(x,y)],sky)
        lantern(d,x,y,3,4)
        if i%2==0: d.emit(x,y+2,4)


def lantern(d,x,y,w,h):
    d.oval(x,y,w,h,'502d57')
    d.oval(x-.5,y-1,w-.7,h-1,'a74172')
    d.oval(x-1,y-.5,max(.4,w-2),max(.5,h-2),'ef7996')
    d.line([(x-1,y-1),(x,y+2)],'ffb692')


def shell(d,w=19,h=32):
    # A fen spore chimney, growing out of concentric nacre ridges.
    rng=d.r
    for x,y,r in ((12,-12,8),(-5,-20,16)):
        d.oval(x,y,r,r,'152c3e')
        d.oval(x,y,r-1,r-1,'2a5a60')
        def point(t):
            return (x+cos(t)*r*t/12,y+sin(t)*r*t/12)
        for i in range(24):
            a=i*.5
            b=a+.5
            d.line([point(a),point(b)],'89aa90',2)
            d.line([point(b),point(b-tau*.66)],'40747a')
            d.dot(*point(a),'cdba95' if i>9 else 'bdd195')
        d.emit(x,y,4)
    for i in range(6):
        x=rng.randint(-18,18)
        y=rng.randint(-4,4)
        h=rng.randint(3,16)
        d.line([(x,y),(x+2,y-h),(x,y-h-4)],'142d42',3)
        d.line([(x-2,y),(x+1,y-h)],'488170')
        lantern(d,x,y-h-2,3,4)
        d.emit(x,y-h-1,5)


def iris_pad(d,x,y,w,full):
    # Unfurl a cluster of ridged pads, incorporating both a cast and the
    # reflected leading edge. Leaves have triangular splits at the veins.
    h=max(1,w//2)
    d.oval(x,y+1,w+1,h+1,'102439')
    d.oval(x,y,w,h,'286067')
    d.oval(x,y-1,w-1,h-1,'438873')
    d.line([(x-w,y-1),(x-w//2,y-h),(x+1,y-h)],'7eba88')
    d.poly([(x,y),(x+w,y+1),(x+w-2,y+h+1)],'173445')
    d.line([(x-w+1,y+1),(x,y)],'6aa781')
    if full:
        # One fleshy, open lotus. Gold pollen sits between pink inner petals.
        for i in range(7):
            a=-.36-i*.40
            ca,sa=cos(a),sin(a)
            q=x+ca*(w+1)
            r=y-2+sa*(w-1)
            d.poly([(x,y),(q+sa*1.4,r-ca*2.8),(q,r-2),(q-sa*2,r+ca),(x,y)],'5a315d')
            d.line([(x,y-2),(q,r-1)],'b74781',2)
            d.line([(x,y-3),(q,r-2)],'f996a4')
        d.oval(x,y-2,2,1,'d7657e')
        d.line([(x-1,y-3),(x+1,y-3)],'ffe5a0')
        d.emit(x,y-3,5)


def pool(d):
    for i in range(6):
        iris_pad(d,d.r.randint(-13,13),d.r.randint(-4,5),d.r.randint(3,7),False)
    iris_pad(d,-5,0,d.r.randint(5,8),True)
    iris_pad(d,8,3,d.r.randint(4,6),d.r.random()<.5)


def canopy(d,h):
    # The old trees have spread horizontally. Boughs trail lanterns into
    # the current; a gap in the roots lets the far shore show through.
    r=d.r
    for i in range(6):
        k=(-1 if i%2 else 1)
        a=k*r.randint(6,19)
        path=[(3,-h+5),(5*k,-h*.6),(2*k,-18),(a*.7,-4),(a,1)]
        d.line(path,'121f39',6-i//2)
        d.line([(x-1,y-1) for x,y in path],'295963',3)
        d.line([(x-2,y) for x,y in path],'578875')
        d.line([(a-5,2),(a+6,2)],'478e91')
    for u,v,scale in [(-15,6,9),(13,4,12),(0,1,11),(-4,-5,10)]:
        d.line([(0,-h+16),(u,-h+v)],'14233f',4)
        for j in range(19):
            x=u+r.randint(-scale,scale)
            y=v-h+r.randint(-6,6)
            l=r.randint(5,14)
            c=('122a48','18455a','1d5863','347568','458572')[(j+1)//5]
            d.poly([(x-4,y),(x+1,y-4),(x+4,y),(x-1,y+l),(x,y+4)],c)
            d.line([(x-4,y+1),(x,y-4),(x+3,y-2)],'4a9782' if j>7 else '29665e')
            if (j+u)%6==1:
                d.line([(x,y),(x-2,y+7),(x,y+l+9)],'225260')
                d.dot(x,y+l+8,'71c599')
        x=u-3
        dy=-h+v+r.randint(14,23)
        d.line([(u,-h+v),(x,dy-3)],'619270')
        lantern(d,x,dy,2.5,3.5)
        d.emit(x,dy,4)
        d.emit(x+2,dy+4,6)
    iris_pad(d,12,4,7,True)


MODELS=(outcrop,windpost,obelisk,rose,tree,shell)


def local(s,u,v):
    x=200+u-v
    y=91+(u+v)//2
    return x,y-int(s.z[y&255,(x+(y>>1))&1023])


def mask_at(x,y):
    return y&255,(x+(y>>1))&1023


def stamp(s,d,x,y,amount=1,shadow=1,air=0):
    """Stamp across both torus seams. A raised reed or antenna has a cast."""
    pix=np.asarray(d.image)
    iy,ix=np.where(pix[:,:,3]>0)
    dx,dy=ix-d.x,iy-d.y
    if s.b==2 and shadow and len(dx)>90:
        # A broken, compressed mirror of the actual tree on the water.
        # Preserve the live palette where it crosses the reflection.
        back=(dy<0)&(dy%4!=0)
        rx=dx[back]+np.rint(1.7*np.sin(dy[back]*1.24+x)).astype(int)
        ry=2+(-dy[back]*3>>2)
        iy2,ix2=mask_at(x+rx,y+ry)
        ok=s.reflections[iy2,ix2]
        shore=iy2[ok],ix2[ok]
        ink=pix[iy[back][ok],ix[back][ok],:3].astype('f')
        haze=(.63*np.exp(-ry[ok]*.038)*amount)[:,None]
        s.rgb[shore]+=haze*(ink*(.58,.65,.81)-s.rgb[shore])
    if shadow:
        a,b=mask_at(x+dx-(15*dy>>4),y-(11*dy>>5))
        # Dilate projected fragments so walls and twisted branches meet.
        fill=(.57 if s.b==0 else .63)*shadow
        for j,w in ((-1,.36),(1,.47),(0,1)):
            below=(a+j)&255
            s.rgb[below,b]*=1-fill*w
            s.rgb[below,b]+=np.array(((49,29,47),(22,21,59),(17,28,50))[s.b])*fill*w
            s.motion[below,b]=0
    dst=mask_at(x+dx,y+dy)
    c=pix[iy,ix,:3].astype('f')
    if air:
        c=c*(1-air)+np.array(((121,70,62),(59,61,106),(33,75,78))[s.b])*air
    s.rgb[dst]=s.rgb[dst]*(1-amount)+c*amount
    s.motion[dst]=0
    for ox,oy,k,m in d.signals:
        if len(s.anchors)>=96: break
        a,b=mask_at(x+ox,y+oy)
        s.anchors.append((b,a,k,m,d.r.randrange(256),0,0))


def random_marks(s):
    # Tiny hero-scale scatter, with density increasing away from transit.
    rng=Random(s.site+25314)
    for i in range(440 if s.exp else 300):
        u=rng.randrange(-5,s.end+4)
        v=rng.randrange(-6,s.width+5)
        access=min(u,s.end-u,v,s.width-v)
        if access>22 and rng.randrange(3): continue
        x,y=local(s,u,v)
        d=Cell(173*i+s.site)
        if s.b==0:
            if rng.randrange(4)==0 and access<11:
                for k in range(6):
                    xx,yy=rng.randrange(-4,4),rng.randrange(-2,3)
                    d.line([(xx,yy),(xx+2,yy)],'7d4339')
                    d.dot(xx,yy-1,'dca062')
            else:
                for j in range(rng.randrange(3,9)):
                    xx,yy=rng.randrange(-6,7),rng.randrange(-2,3)
                    d.dot(xx,yy,'68393b')
                    if j%3==0: d.dot(xx,yy-1,'deb578')
        elif s.b==1:
            # Hairline fractures gather along aged edges, leaving the dial intact.
            if access>14 or i%2: continue
            line=[(0,0)]
            for j in range(rng.randint(2,5)):
                a,b=line[-1]
                line.append((a+rng.randint(-4,5),b-rng.randint(1,3)))
            d.line([(a+1,b) for a,b in line],'96acc5')
            d.line(line,'1e254d')
        else:
            for j in range(rng.randint(5,11)):
                a,b=rng.randrange(-4,5),rng.randrange(-3,3)
                c=rng.choice(('27364d','75ba9b','263552','496b73'))
                d.line([(a,b),(a+rng.randrange(1,5),b)],c)
            if i%7==0:
                d.oval(0,0,3,1,'206260')
                d.dot(-2,-1,'b9c278')
        alpha=.58 if access<18 else .38
        stamp(s,d,x,y,alpha,0)


def concession(d,h):
    # Hand built turbines and little zinc-roofed desalinators. The rotor
    # pivots are exported separately as film-space attachment points.
    for x,y in ((-17,-1),(-6,3),(11,0)):
        d.oval(x+2,y,11,3,'4d2f38')
        d.poly([(x-8,y-1),(x+1,y+2),(x+9,y),(x+9,y-7),
                (x,y-11),(x-8,y-8)],'342432')
        d.poly([(x-7,y-7),(x,y-4),(x,y+1),(x-7,y-2)],'ae613e')
        d.poly([(x+1,y-4),(x+8,y-6),(x+8,y-1),(x+1,y+1)],'643c40')
        d.poly([(x-8,y-8),(x-1,y-11),(x+9,y-8),(x,y-5)],'c07852')
        d.line([(x-8,y-8),(x-1,y-11),(x+8,y-8)],'ffca77')
        for k in range(2,9,3):
            d.line([(x-k,y-3-k//3),(x+6-k,y-5-k//3)],'784542')
            d.dot(x+k-1,y-2-k//3,'ffb65d')
        d.line([(x-5,y-3),(x-5,y-1)],'583138',2)
    d.line([(-18,-10),(-18,-19)],'392334')
    d.line([(-21,-17),(-15,-19)],'422437')
    d.dot(-18,-20,'f19854')
    d.emit(-18,-20,0)
    x=4
    for k in (-1,1):
        d.line([(x+9*k,-4),(x,-h)],'442338',3)
        d.line([(x+9*k-1,-4),(x-1,-h)],'c58a62')
        d.line([(x+11*k,-3),(x+14*k,-5)],'a36b53',3)
    for i in range(3):
        a,b=8-i*2,-8-i*7
        d.line([(x-a,b),(x+a-2,b-7),(x-a+2,b-7),(x+a,b)],'643646')
    d.line([(x,-7),(x,-h)],'492738',3)
    d.line([(x-1,-8),(x-1,-h)],'f0b268')
    d.poly([(x-5,-h-2),(x+8,-h-1),(x+15,-h-6),
            (x+17,-h+3),(x+6,-h+1),(x-4,-h+3)],'52293b')
    d.line([(x+14,-h-5),(x+16,-h+1)],'d88146',2)
    d.line([(x-3,-h-2),(x+7,-h)],'ffca7c')
    d.oval(x-3,-h,3,3,'321d36')
    d.emit(x-3,-h,7,14)


def chapel(d,h):
    # Two small flying buttresses support a glass reliquary. The light
    # moves around the clerestory and cloth hangs from the east outrigger.
    for k in (-1,1):
        d.line([(0,-h+10),(k*17,-12),(k*17,-6)],'221d47',6)
        d.line([(0,-h+9),(k*17,-12),(k*17,-7)],'817491',3)
        d.line([(0,-h+8),(k*18,-12),(k*18,-7)],'d8ad65')
        d.line([(k*17,-15),(k*17,-2)],'222240',5)
        d.line([(k*17-1,-15),(k*17-1,-2)],'c2986c',2)
        d.poly([(k*17,-25),(k*17+3,-14),(k*17,-13),(k*17-3,-14)],'796688')
        d.dot(k*17,-25,'f5d076')
    for y,r,color in ((0,14,'212048'),(-3,12,'af8357'),(-7,9,'3b3862')):
        d.poly([(-r,y-4),(-r,y),(0,y+5),(r,y),(r,y-4),(0,y-8)],color)
        d.line([(-r,y-4),(0,y),(r,y-4)],'ebc07d')
    for k in (-1,1):
        d.poly([(0,-7),(k*8,-10),(k*8,-h+7),(0,-h-1)],
               '62689d' if k<0 else '323463')
        d.line([(k*8,-10),(k*8,-h+8),(0,-h-2)],'b58e64')
        d.poly([(k*2,-12),(k*6,-14),(k*6,-h+10),(k*4,-h+6),(k*2,-h+11)],'231f48')
        d.line([(k*3,-13),(k*3,-h+10)],'6e97bc',2)
        d.line([(k*4,-17),(k*4,-h+10)],'d4d2bd')
        d.poly([(0,-h-12),(k*10,-h+8),(0,-h+12)],'7181bd' if k<0 else '3b3162')
        d.line([(0,-h-12),(k*10,-h+8),(0,-h+12)],'d7a764')
    d.line([(0,-h-13),(0,-7)],'dca968')
    d.line([(8,-h+4),(22,-h+7)],'392450',3)
    d.line([(8,-h+3),(22,-h+6)],'e4b363')
    d.emit(0,-h-12,2)
    d.emit(0,-h+9,3,8)
    d.emit(12,-h+6,8,17)


def driftglass(d):
    # A small, mechanical pair of transit instruments at the lip.
    for x,y in ((-10,-3),(9,1)):
        d.oval(x,y,8,3,'201f43')
        d.oval(x,y-2,7,3,'aa785c')
        d.oval(x,y-3,6,2,'454775')
        d.line([(x,y-5),(x,y-13)],'3f3656',4)
        d.line([(x-1,y-5),(x-1,y-14)],'cba16c')
        d.oval(x,y-14,6,6,'1d1f45')
        d.oval(x,y-14,5,5,'99785f')
        d.oval(x,y-14,4,4,'384a87')
        d.line([(x-4,y-17),(x,y-19),(x+3,y-17)],'f6d19b')
        d.emit(x,y-14,9,6)


def arch(d,seed):
    # A flight of stone bridges receding through the deep side of the vault.
    h=seed%13
    for j in range(-2,2):
        a,b=24*j,12*j
        for k in range(24):
            edge=int(24*np.sqrt(max(0,1-((k-12)/11)**2)))
            y=b+(k//2)
            d.line([(a+k,y),(a+k,y+34-edge)],'232144' if k%6 else '3a315c')
        d.line([(a,b),(a+24,b+12)],'756585',2)
        d.line([(a,b+3),(a+24,b+15)],'473f67')
        for k in (1,3,9,13):
            d.dot(a+k,b+k//2+2,'c5a27b')
        for x in (a,a+12):
            d.line([(x,b+(x-a)//2),(x,b+(x-a)//2-6-h)],'38375d',2)
            d.dot(x,b+(x-a)//2-7-h,'948283')


def dress(s):
    rng=Random(110031+s.site*673)
    random_marks(s)
    # Towns and distant spans under the far bank.
    if s.b==1:
        for i,u in enumerate(range(-31,s.end+52,102)):
            d=Cell(i)
            arch(d,s.site+i)
            x,y=local(s,u,-63)
            iy,ix=np.where(np.asarray(d.image)[:,:,3])
            in_gap=s.edge[mask_at(x+ix-d.x,y+iy-d.y+16)]>21
            if in_gap.any():
                a=np.array(d.image)
                a[iy[~in_gap],ix[~in_gap],3]=0
                d.image=Image.fromarray(a)
                stamp(s,d,x,y+16,.72,0,.27)
    for side in (0,1):
        # An irregular cadence for the near lip, mounted piers for the Court.
        step=(59,64,57)[s.b]
        for i,a in enumerate(range(16,s.end,step)):
            u=a if s.b==1 else a+rng.randint(-9,9)
            far=0 if not side else s.width
            d=Cell(i+s.site*117+side*1379)
            v=far+(1 if side else -1)*rng.randint(1,5)
            x,y=local(s,u,v)
            # Keep the fort's contact column clear at all sites.
            if not s.exp and ((side and u<120) or (not side and u>s.end-120)):
                continue
            # Leave a clean outline around the moving pump, clock or
            # nursery. The outer contour still carries short undergrowth.
            if not s.exp and side and abs(u-(290+8*s.b)) < 54:
                if s.b==1: continue
                brush(d,s.b==0)
            elif s.b==0:
                if (s.site+i+side*3)%4==0:
                    concession(d,rng.randint(29,37))
                elif (s.site+i+side*3)%4==1:
                    windpost(d,h=rng.randint(27,41))
                elif (s.site+i+side)%3:
                    outcrop(d,w=rng.randint(9,19),h=rng.randint(13,39))
                else:
                    brush(d)
            elif s.b==1:
                kind=(s.site+i+side)%5
                if kind==2:
                    rose(d)
                elif kind==3:
                    chapel(d,rng.randint(30,41))
                elif kind==0:
                    driftglass(d)
                else:
                    obelisk(d,h=rng.randint(25,50))
            else:
                kind=(s.site+i+side*3)%6
                if kind==0:
                    shell(d)
                elif kind in (1,4):
                    if side:
                        pool(d)
                    else:
                        canopy(d,rng.randint(35,53))
                elif kind==3:
                    tree(d,h=rng.randint(26,36))
                else:
                    pool(d)
            stamp(s,d,x,y,.98,.67,.14 if side==0 else .08)
    # Quiet, lower details within the field: tufts, an inset load marker,
    # or a pond bloom. Used on the lip, so they can't suggest collision.
    for i in range(s.end//21):
        a=rng.randrange(15,s.end-15)
        b=rng.randint(2,16)
        v=s.width-b if i%2 else b
        x,y=local(s,a,v)
        d=Cell(7500+s.site+i*213)
        if s.b==2:
            if i%3: pool(d)
            else: brush(d,False)
        elif s.b==0:
            if i%3: brush(d)
            else: outcrop(d,w=7,h=5)
        else:
            for scale,c in ((6,'302f55'),(5,'95775e'),(4,'484d76'),(2,'89b6d5')):
                d.poly([(0,-scale//2),(scale,0),(0,scale//2),(-scale,0)],c)
        stamp(s,d,x,y,.8,.49,.25)


def pack_cell(image):
    a=np.asarray(image)
    q=image.convert('RGB').quantize(15,method=Image.Quantize.MAXCOVERAGE,
                                      dither=Image.Dither.NONE)
    i=np.where(a[:,:,3],np.asarray(q)+1,0).flatten()
    col=np.zeros((16,3),'u2')
    colors=np.array(q.getpalette()[:45]).reshape(-1,3)
    col[1:len(colors)+1]=(colors>>3)
    p=0x8000|col[:,0]|(col[:,1]<<5)|(col[:,2]<<10)
    p[0]=0
    return p.astype('>u2').tobytes()+((i[::2]<<4)|i[1::2]).tobytes()


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    proof=Image.new('RGB',(6*56,64),'#15192c')
    art=bytearray()
    for i,model in enumerate(MODELS):
        c=Cell(226+i,(48,56),(24,50))
        if i==4: tree(c,h=37)
        elif i==2: obelisk(c,h=39)
        else: model(c)
        art+=pack_cell(c.image)
        proof.paste(c.image,(4+56*i,4),c.image)
    proof.resize((1008,192),Image.Resampling.NEAREST).save(OUT/'props.png')
    assert len(art)==8256
    (ROOT/'assets/biome-props.bin').write_bytes(art)


if __name__=='__main__':
    main()
