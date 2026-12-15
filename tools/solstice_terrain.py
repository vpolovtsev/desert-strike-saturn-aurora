"""Build 36 native Solstice terrain fields. No runtime noise or scaling.

Each site is rendered in projected world space. A 1:2 shear puts the closest
copy of a lane outside the action on a 1024x256 VDP2 torus. The 16px height
lattice, the two fort columns, the three material zones and animated texels
are emitted together. See solstice_surface.inc for the reciprocal transform.
"""
import argparse
from pathlib import Path
import re
import struct

import cv2
import numpy as np
from PIL import Image
from solstice_ecology import dress

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'build/qa/solstice/terrain'
BANK = ROOT / 'assets/solstice-fields.bin'
SECTORS = 132
RECORD = SECTORS * 2048
H, W = 256, 1024
Y, X = np.mgrid[:H, :W].astype('i4')
U32 = np.uint32
F = np.float32
TAU = F(2*np.pi)
cv2.setNumThreads(1)
SKY = ('Mesa', 'Vault', 'Fen')
PADS = np.array([int(i) for i in re.findall(r'\d+', (ROOT/'garrison_pads.inc').read_text().split('= {')[1])]).reshape(27,2,3)


def biome(site):
    if site < 24:
        return (site//8 + (0,1,2,2,0,1,2,0)[site%8])%3
    return ((site-24)//3 + site%3)%3 if site < 33 else site-33


def sat(x):
    return np.clip(x,0,1)


def mix(a,b,t):
    a,b = np.asarray(a, dtype='f'), np.asarray(b, dtype='f')
    if np.ndim(t)==2 and t.shape[-1]!=1 and max(a.ndim,b.ndim) in (1,3):
        t=t[...,None]
    return a+(b-a)*t


def layer(image, color, alpha):
    image += (np.asarray(color,dtype='f')-image)*sat(alpha)[...,None]


def light(a,c):
    return a[...,None]*np.asarray(c,dtype='f')


def stroke(d,width):
    return sat(width+.5-np.abs(d))


def smooth(d):
    t=sat(d)
    return t*t*(3-2*t)


def noise(rng, period, stretch=1, warp=None):
    # Periodic in the storage plane. Subpixel interpolation keeps the
    # appearance stable when a site crosses either physical address seam.
    nx,ny = max(2,round(W/period)),max(2,round(H/(period*stretch)))
    g = rng.uniform(-1,1,(ny,nx)).astype('f')
    x,y = X,Y
    if warp is not None:
        x=x+warp[0]
        y=y+warp[1]
    return cv2.remap(g,F(x*(nx/W)),F(y*(ny/H)),
                     cv2.INTER_CUBIC,borderMode=cv2.BORDER_WRAP)


def vein(rng,p,stretch=1):
    warp=noise(rng,p*1.25)
    return (noise(rng,p,stretch,(warp*p*.24,warp*p*.11))
            +.46*noise(rng,p*.49,stretch)+.21*noise(rng,p*.21,stretch))


def lifted(y,x):
    return (y&255, (x+(y>>1))&1023)


def sample(data,dx,dy):
    """Sample a neighbour along Cartesian screen axes, including wraps."""
    iy = Y+dy
    return data[(iy&255),(X+dx+((iy>>1)-(Y>>1)))&1023]


def coords(exp):
    """Choose the nearest image of the board in the covering space.

    For one step in texture Y the world differential is (192,320).
    For a full step in X it is (512,-512). Render the apron as well.
    """
    width,length = (80,1080) if exp else (176,600)
    x = X-(Y>>1)-200
    u0 = F((Y-91)+x*.5)
    v0 = F((Y-91)-x*.5)
    best = np.full((H,W), 1e10, 'f')
    u,v = np.empty_like(best),np.empty_like(best)
    for k in range(-1,5):
        for j in range(-1,4):
            a,b=u0+192*k+512*j,v0+320*k-512*j
            da=np.abs(a-length*.5)-length*.5
            db=np.abs(b-width*.5)-width*.5
            d=np.maximum(da,0)**2+np.maximum(db,0)**2
            mask=d<best
            u[mask]=a[mask]
            v[mask]=b[mask]
            best[mask]=d[mask]
    da=np.abs(u-length*.5)-length*.5
    db=np.abs(v-width*.5)-width*.5
    return u,v,np.sqrt(best)+np.minimum(0,np.maximum(da,db))


def fort_sites(site):
    if 24<=site<33: return
    for side,row in enumerate(PADS[site if site<24 else site-9]):
        for tier,a in enumerate(row):
            b = 174-row[0]+a
            u,v = (600-a,176-b) if side else (a,b)
            target = ((156,118,76),(61,101,153))[side][tier]
            flat = 91+(u+v)//2-(273 if side else 59)
            yield u,v,flat-target


def footing(site,x,y):
    a,b=lifted(y,x)
    return int(site[a,b])


def ground(s):
    """Build a smooth, readable transit surface in 1/8 pixel steps.

    Fort anchors stay at the simulation's immutable garrison coordinates.
    The plateau at each locks its silhouette inside the HUD aperture.
    """
    u,v=s.u,s.v
    broad=vein(s.rng,73)
    half=vein(s.rng,42)
    if s.b==0:
        z=8.5+broad*4+half*2.3+5*s.bonus
    elif s.b==1:
        z=10+2.5*np.sin((u+17*s.site)*TAU/175)+2*broad
        z=2*np.rint(z/2)+1.5*s.bonus
    else:
        z=6+2.7*broad+2*half-2*s.bonus
    z=np.clip(z,2,19)
    # Stabilise the relay footprint, even between triangular contour breaks.
    if not s.exp:
        d=np.hypot(u-300,v-64-24*s.b)
        z=mix(z, (11,10,5)[s.b],smooth((36-d)/20))
    grid=z[::16,::16].copy()
    for a,b,h in fort_sites(s.site):
        y,x=lifted(91+(a+b)//2,200+a-b)
        ix,iy=x//16,y//16
        dy,dx=np.mgrid[:16,:64]
        dist=np.hypot((dy-y/16+8)%16-8,(dx-x/16+32)%64-32)
        grid=mix(grid,np.clip(h+.4,0,30),smooth((2.3-dist)/1.42))
    for a,b,h in fort_sites(s.site):
        y,x=lifted(91+(a+b)//2,200+a-b)
        ix,iy=x//16,y//16
        for j in (iy,(iy+1)&15):
            for i in (ix,(ix+1)&63):
                grid[j,i]=h+.5
    grid=np.clip(np.rint(grid*8),0,255).astype('i4')
    ix,iy,fx,fy=X>>4,Y>>4,X&15,Y&15
    def interp(j):
        return grid[j,ix]*(16-fx)+grid[j,(ix+1)&63]*fx
    raw=interp(iy)*(16-fy)+interp((iy+1)&15)*fy
    for a,b,h in fort_sites(s.site):
        assert footing(raw,200+a-b,91+(a+b)//2)>>11 == h,(s.site,a,b,h,footing(raw,200+a-b,91+(a+b)//2)>>11)
    return grid.astype('u1'), F(raw)/2048


def facet(rng,step,skew=0):
    """Cellular rock plates, chipped clay, rafts and ribbed crystals."""
    nx,ny=round(W/step),round(H/step)
    a,b=X*(nx/W),Y*(ny/H)
    i,j=a.astype(int),b.astype(int)
    f,g=a-i,b-j
    pts=rng.uniform(.06,.94,(ny,nx,3)).astype('f')
    d1=np.full((H,W),10,'f')
    d2=d1.copy()
    k=d1.copy()
    for r in (-1,0,1):
        for c in (-1,0,1):
            uv=pts[(j+r)%ny,(i+c)%nx]
            dx,dy=uv[...,0]+c-f,uv[...,1]+r-g
            d=F((dx+skew*dy)**2+dy**2)
            k=np.where(d<d1,uv[...,2],k)
            d2=np.where(d<d1,d1,np.minimum(d2,d))
            d1=np.minimum(d,d1)
    return np.sqrt(d1), (np.sqrt(d2)-np.sqrt(d1))*step*.55, k


class Site:
    def __init__(self,site):
        self.site=site
        self.rng=np.random.default_rng(19870407+site*7757)
        self.b=biome(site)
        self.exp=24<=site<33
        self.end,self.width=(1080,80) if self.exp else (600,176)
        self.u,self.v,self.edge=coords(self.exp)
        self.lo,self.hi=(((0,31),(28,52),(48,79)) if self.exp else
                        ((0,69),(61,114),(105,175)))[self.b]
        self.da=np.maximum(np.abs(self.u-300)-100,np.maximum(self.lo-self.v,self.v-self.hi))
        self.bonus=smooth((4-self.da)/9)
        self.grid,self.z=ground(self)
        self.radius=np.hypot(self.u-300,self.v-(self.width*.5-24+24*self.b))
        self.motion=np.zeros((H,W),'u1')
        self.anchors=[]
        self.tracks=np.zeros((32,64,3),'f')


def chisel(s):
    """Crossing marks set into each functional zone at the true game bounds."""
    a,b=s.u-300,s.v
    erode=noise(s.rng,6)
    mask=stroke(s.da,1.35)
    along=np.where(np.abs(a)-100 > np.maximum(s.lo-b,b-s.hi), b, a)
    t=(along+72)%23
    lip=(1-sat((erode+.55)*.68))*(t<14)
    corner=(np.abs(a)>91)&((b<s.lo+8)|(b>s.hi-8))
    line=mask*np.maximum(lip*.88,corner)
    border=((224,152,78),(209,166,79),(87,196,151))[s.b]
    layer(s.rgb,(31,24,36),sample(line,-1,1)*.71)
    layer(s.rgb,border,line*.86)


def mesa(s):
    u,v=s.u,s.v
    rng=s.rng
    marl=vein(rng,29,.71)
    grain=noise(rng,3.6,.7)
    fine=noise(rng,7,.44)
    rock=vein(rng,53,.94)
    bed,crack,chip=facet(rng,11,.15)
    boulder,split,veinid=facet(rng,31)
    wind=vein(rng,72,.53)
    edge=s.edge+np.maximum(-5,4*wind+3*marl+grain)
    slope=smooth((edge-4)/13)
    # Undercut paddocks and a second freestanding bench across the gap.
    cut=smooth((edge-8)*.62)
    strata=np.rint(marl*2+grain*.4+rock*2.9)
    butte=smooth((edge-27)/9)*smooth((rock+veinid+.15-.78)*3.8)
    rim=sat((split+1.2*rock-boulder*2.4)*.8)
    raised=butte*rim
    s.depth=(edge>9)*sat((edge-8)/23)
    s.elev=s.z - slope*12 - cut*(23+4*wind) + slope*2.4*strata
    s.elev+=raised*(24+24*veinid)+slope*rim*5
    s.elev+=smooth((edge+4)/5)*np.rint(1.4*rock+1.5*chip)
    # Eolian ribs crossing long tongues of ochre blow-sand.
    fan=noise(rng,62,.52,(12*wind+4*fine,6*marl))
    sandstone=sat(.33+.42*wind+.25*rock+.08*marl)
    paint=mix((124,64,56),(193,106,61),sandstone)
    dune=smooth((fan+.19*marl-.08)*2.3)
    striae=np.sin((Y/8*TAU+X/51*TAU+2.2*marl+wind*2))
    under=smooth((marl+grain*.18-.38)*5)
    layer(paint,(213,140,82),dune*.72)
    layer(paint,(100,55,60),under*(1-dune)*.42)
    ferric=np.abs(rock+.4*marl)
    layer(paint,(91,43,44),stroke(ferric-.27,.025)*.21)
    sig=1.5*marl+1.4*grain+2.4*fine+5*(chip-.5)+dune*striae*4
    sig+=np.where(crack<.38,-14,np.where(crack<.79,6,0))*sat(.25-marl*.7)
    sig+=np.where((striae>.68)&(dune>.5),6,0)
    sig+=np.where(grain>.83,10,0)
    # Bright tilted belt of bedrock, fissures and shale on the north berm.
    lip=smooth((3-s.da)/8)
    tumbled=np.floor((v-2.6*wind+.085*u+grain*.45)/5)
    imbedded=(2.7*rock+chip+fine*.4)
    band=mix((120,63,50),(204,136,78),sat(.53+.23*rock+.32*chip))
    channel=np.abs((v-2.6*wind+.085*u+grain*.45)%7-3.5)
    band+=light(stroke(channel,1)*10-sat(.9-split)*14+6*np.sin(tumbled*2),(1,.85,.41))
    layer(paint,band,lip*.87)
    # A broken ledge of sun-bleached stone, then shade and seeping copper water.
    rockband=mix((130,61,50),(224,148,86),sat(.48+rock*.34+veinid*.26))
    rockband+=light(np.rint(2.5*marl)*5+grain*2,(1,.85,.65))
    layer(paint,rockband,smooth((edge+5)/12))
    layer(paint,(246,173,88),stroke(edge-7,1.4)*.7)
    layer(paint,(242,178,112),smooth((s.elev-15)/15)*.74)
    layer(paint,(72,56,71),sat((2.6-split)/1.5)*slope*.75)
    layer(paint,(65,69,84),slope*sat((-s.elev-14)/18)*.88)
    water=(s.elev<-28)&(edge>22)
    shore=(s.elev<-25)&(edge>22)
    layer(paint,(48,110,117),shore*.81)
    s.elev=np.where(water,-28,s.elev)
    paint+=light(sig,(1,.88,.68))
    # Survey road bends around wind breaks. Two inset wheel ruts and ties.
    path=s.width*.5+np.sin((u+s.site*41)/68)*12+np.sin(u/30)*5
    d=np.abs(v-path)
    broken=sat(.69-.51*marl-.1*grain)*sat((6-edge)/6)
    road=(stroke(d-5,1.2)*.68+stroke(d-8,.82)*.53)*broken
    layer(paint,(56,35,48),road*.58)
    layer(paint,(219,139,70),sample(road,0,1)*.47)
    layer(paint,(69,46,53),(d<7)*broken*(u%7<2)*.21)
    s.rgb=paint
    chisel(s)
    # 24 timed specular flecks on the hidden waterways.
    c=Y+np.rint(noise(rng,7)*1.3)
    wave=(c+np.floor(X*.044+wind*2)).astype(int)%16
    s.motion[water]=192+wave[water]
    for t in range(32):
        for i in range(16):
            amp=.5+.5*np.cos((i/16+t/32)*TAU)
            s.tracks[t,i]=mix((37,64,91),(71,149,136),amp**3)
    salt=(s.da<-2)&(grain>.72)&(fine>.25)
    run=(u/14+2*rock+chip).astype(int)%16
    s.motion[salt]=208+run[salt]
    for t in range(32):
        for i in range(16):
            amp=np.maximum(0,np.cos((i/16-t/32)*TAU))**14
            s.tracks[t,16+i]=mix((170,111,70),(255,203,112),amp)
    solar(s, (70,49,66),(215,128,76),6)


def solar(s,shade,sun,amplitude):
    """Terrain normals and soft cast occlusion along the actors' light ray."""
    z=s.elev
    a=sample(z,1,0)-sample(z,-1,0)
    b=sample(z,0,1)-sample(z,0,-1)
    norm=(.8*a+.6*b+1.55)/np.sqrt(3.9+a*a+b*b)
    occlusion=np.zeros_like(z)
    for i in (1,2,4,6,9,12,16,21,28,38,50,65):
        test=sample(z,-i,-int(i*.35+.5))-z-i*1.05
        occlusion=np.maximum(occlusion,sat(test/(3+i*.21)))
    glint=smooth((norm-.82)*4.8)
    factor=np.clip(norm-.74,-1.2,.55)
    s.rgb *= (1+factor[...,None]*.35)
    layer(s.rgb,sun,glint*.11)
    layer(s.rgb,shade,sat(.82*occlusion+.35*sat(-norm)))
    # Broad pools of alternating light. Cross seams in projected coordinates.
    wind=vein(s.rng,81,1.26)
    intensity=np.rint(smooth((wind+.4)*1.21)*5-2.5)
    s.rgb += light(intensity*amplitude,(1.,.88,.66))
    s.motion[occlusion>.6]=0
    s.dark=occlusion


def paving(a,b,w,d):
    ia,ib=np.floor(a/w),np.floor(b/d)
    key=np.sin(ia*1.972+ib*4.613) + np.sin(ia*8.18+ib*1.891)*.53
    edge0=np.minimum(a%w,b%d)
    edge1=np.minimum(w-a%w,d-b%d)
    return key,np.minimum(edge0,edge1),edge0-edge1


def vault(s):
    u,v=s.u,s.v
    rng=s.rng
    mid=s.width*.5
    a,b=u-300,v-mid
    radius=np.hypot(a,b)
    angle=np.arctan2(b,a)
    marble=vein(rng,24,2)
    weather=noise(rng,4)
    frost=vein(rng,61)
    tile,line,up=paving(a,b,32,29 if s.exp else 24)
    z=s.z
    edge=s.edge
    # Buttressed deck high above a second city. Gaps between the flying piers.
    span=np.maximum(np.abs(u-s.end*.5)-s.end*.5,np.abs(v-mid)-mid)
    along=np.where(np.abs(u-s.end*.5)-s.end*.5>np.abs(b)-mid,v,u)
    pier=np.abs((along+16)%64-32)
    arch=(pier<10)&(edge<36)
    deck=np.maximum(sat((5-edge)*1.7),arch)
    cornice=np.minimum(np.abs(edge-3),np.abs(edge+4))
    under=-46+frost*1.5
    s.elev=mix(under,z,deck)
    s.elev+=arch*np.clip(edge-5,0,6)*.8+stroke(cornice,1.5)
    gap=mix((16,14,48),(38,49,104),sat(.45+frost*.32+marble*.15))
    day=.5+.21*frost+.15*tile+.11*marble
    tileink=mix((40,44,90),(108,134,176),sat(day))
    seal=sat(np.abs(marble+frost*.28)-.8)
    layer(tileink,(168,180,203),seal*.53)
    layer(tileink,(140,161,188),stroke(marble+frost*.28-.68,.03)*.19)
    tileink+=light(weather*3.5,(.8,.9,1))
    bevel=(line<1.5)
    layer(tileink,(17,29,63),bevel*.63)
    layer(tileink,(148,171,198),((line<=2)&(line>=1)&(up<0))*.56)
    layer(tileink,(99,145,197),smooth((5-line)/5)*.17)
    # A run of midnight enamel insets with gilt key and lock clasps.
    band=np.abs(b)
    edge0=np.abs(band-(s.hi-s.lo+1)*.5)
    layer(tileink,(25,36,82),s.bonus*.62)
    layer(tileink,(36,50,97),sat(1-(np.abs(edge+8)-2))*.86)
    border=np.minimum(np.abs(edge+6),np.abs(edge+12))
    inset=np.abs((along+16)%32-16)
    key=stroke(border,.82)*.93+stroke(edge+2,.8)*.8
    key=np.maximum(key,stroke(np.abs(edge+9)+inset-5,.78))
    gold=mix((125,76,73),(217,178,109),sat(.53+frost*.45+weather*.28))
    layer(tileink,gold,key*.91)
    # Nave in perspective. The inlaid orrery wraps the central relay.
    span=34 if s.exp else 63
    mark=radius/span
    wheel=1-sat((mark-.97)*7)
    stone=mix((46,43,89),(75,104,147),sat(.52+marble*.15+.34*frost))
    layer(tileink,stone,wheel*.88)
    spread=np.abs(np.sin(12*angle))
    prong=np.abs(np.sin(6*angle))
    shank=mark+.18*prong
    fingers=stroke((shank-.9)*span,.88)*sat((mark-.42)*10)
    leaf=stroke((mark-.78)*span+spread*12,1.4)
    ring=np.minimum.reduce([np.abs(radius-t*span) for t in (.25,.48,.68,.9,.985)])
    linework=sat(stroke(ring,.8)*.86+fingers*.86+leaf*.57)
    tick=(np.abs(np.sin(48*angle))<.51)&(mark<.985)&(mark>.93)
    layer(tileink,(37,37,64),sample(linework,-1,-1)*.81)
    layer(tileink,gold,np.maximum(linework,tick*.61)*.8)
    lens=sat((.54-mark)*6)*sat((.39-prong)*7)
    layer(tileink,(80,151,192),lens*.63)
    # Vermilion and blue glass pools travel across individual tiles.
    glass=((np.cos((u*.076+v*.028)*2)+np.sin((u*.037-v*.085)*2))*.5)
    shaft=smooth((np.sin(X*TAU/128+Y*TAU/256*2)+.05)*1.14)
    layer(tileink,np.where((glass>0)[...,None],(188,111,179),(62,176,221)),
          shaft*(np.abs(glass)*.3+.08))
    s.rgb=mix(gap,tileink,deck)
    layer(s.rgb,(154,141,136),arch*sat(edge/5)*.42)
    chisel(s)
    solar(s,(25,23,66),(114,162,224),5.5)
    belt=(((edge0<1.5)|((np.abs(np.abs(a)-98)<1.5)&(edge0<23)))&(s.da<=1))
    trace=((np.abs(a-9*np.sin(b*.08))%25<1.2)&(s.da<-3))&(mark>.95)
    lens=(wheel>.75)&(stroke((mark-.825)*span,.84)>.5)&(spread>.3)
    for i,mask in enumerate((belt,trace,lens,(deck<.5)&(weather>.91))):
        fc=np.floor((u*.068+v*.093) if i<2 else angle*16/TAU if i==2 else weather*73+X/23)
        s.motion[mask]=192+i*16+(fc[mask].astype('i')%16)
        for t in range(32):
            w=.5+.5*np.cos(TAU*(np.arange(16)/16-t/32))
            s.tracks[t,i*16:i*16+16]=mix(((51,98,145),(49,74,120),(173,120,74),(60,84,144))[i],
                ((142,210,236),(91,147,201),(255,231,155),(193,225,255))[i],w[:,None]**6)


def fen(s):
    u,v=s.u,s.v
    rng=s.rng
    shallow=smooth((4-s.da)*.18)
    cloud=vein(rng,71,.74)
    channel=vein(rng,43,.4)
    algae=vein(rng,16)
    reed=noise(rng,5,.6)
    silt=noise(rng,3.6,.78)
    hummock,runoff,shoal=facet(rng,24,.13)
    ball,ditch,bud=facet(rng,8)
    edge=s.edge+channel*5+algae*.87
    gut=sat(.05+np.abs(v-.5*s.width)/s.width+.4*algae)
    shore=smooth((edge+5)/14)
    # Half-drowned agate islands and the reflective cuts between them.
    level=cloud*.44+channel*.45+algae*.29+shoal*.53-.47*shallow
    level+=.32*sat((runoff-.25)*.8)-.38*hummock+.1*reed-.86*shore
    pad=level>.10
    land=smooth((level-.015)*6)
    shelf=shore*land*(5+shoal*13)
    s.elev=s.z+shelf*.58-(1-land)*shore*6
    paint=mix((25,36,65),(53,92,118),sat(.59+.36*channel+.27*cloud+.13*algae+.07*shoal))
    shoalink=mix((53,38,88),(96,95,137),sat(.44+.32*algae+.31*reed+.21*cloud))
    layer(paint,shoalink,shallow*.81)
    # Broader tranquil pools hold the lane clear.
    d=np.abs(v-.5*s.width-11*np.sin(u*.025+s.site))
    moss=mix((26,61,77),(86,155,110),sat(.56+.21*cloud+.18*shoal+.24*algae+reed*.054))
    layer(moss,(94,112,115),shallow*.55)
    layer(moss,(32,76,81),sat((1.15-ditch)*.64)*gut)
    layer(moss,(154,181,84),sat((reed*bud-.26)*2.8)*gut*.56)
    layer(moss,(53,40,77),sat((hummock-.65)*4+cloud*.76)*.36)
    layer(paint,moss,land)
    layer(paint,(128,181,146),stroke(level-.15,.02)*.24)
    layer(paint,(30,49,78),sat(1-(np.abs(level-.03)*13))*.6)
    # Shells and aquatic leaves rest along the shadow edge, never on a grid.
    strand=(u-8*np.sin(v*.08)+3*cloud)
    shell=stroke(ball-.38,.02)*sat((algae-.02)*1.8)*sat((d-25)/15)
    layer(paint,(64,130,111),shell*.48)
    paint+=light(silt*3.5+reed*2,(.71,1,.92))
    layer(paint,(117,63,122),shallow*.24)
    layer(paint,(107,159,154),s.bonus*(stroke((strand%30)-15,.98)*.22))
    s.rgb=paint
    chisel(s)
    solar(s,(29,26,65),(90,199,131),5.2)
    # Phase is anchored to the water, so ripples stay registered in a pan.
    wave=vein(rng,17,.17)
    ridge=wave+np.sin((Y*.136+X*.01)*7)*.17
    streak=(np.abs(ridge)<.39)&(silt>-.42)
    lightband=((Y*.9+cloud*7+X*.025+wave*1.7).astype(int))%16
    foam=stroke(level-.019,.02)>.36
    aqua=(~pad)&streak
    bud=(land>.54)&(reed>.5)&(silt>.53)&(cloud>.15)
    for i,mask in enumerate((aqua&(s.da>1),aqua&(s.da<=1),foam,bud)):
        offset=(lightband if i<2 else (Y//4+X//9+np.rint(4*cloud)).astype(int)%16)
        s.motion[mask]=192+i*16+offset[mask]
        for t in range(32):
            w=.5+.5*np.cos(TAU*(np.arange(16)/16-t/32))
            s.tracks[t,i*16:i*16+16]=mix(((26,57,80),(57,45,90),(41,82,96),(78,103,93))[i],
                ((80,156,158),(125,120,177),(96,191,167),(243,151,163))[i],w[:,None]**5)


def raster(s):
    """Forward-project the height field. Nearest wins an overlap, and
    separated rows expose vertical walls with their own strata and light."""
    z=np.floor(s.elev).astype('i4')
    y=Y-z
    x=(X+(y>>1)-(Y>>1))&1023
    depth=np.full((H,W),-999,'i4')
    np.maximum.at(depth,(y&255,x),z)
    # Trace each void to the last exposed top along the vertical screen ray.
    xx=np.arange(W)
    yy=np.arange(-128,H)[:,None]
    index=(yy&255,(xx+(yy>>1))&1023)
    solid=depth[index]>-999
    # A low terrace behind a closer vertical face cannot shine through an
    # exposed row. Resolve the frontmost intersecting column, even if its
    # top projected several scanlines ago.
    nearest=np.maximum.accumulate(np.where(solid,yy+depth[index],-1024),axis=0)[-H:]
    iy=nearest[Y,(X-(Y>>1))&1023]
    ij=lifted(iy,X-(Y>>1))
    above=iy-z[ij]
    wall=Y-above
    assert wall.min()>=0 and above.min()>-128
    rgb=s.rgb[ij].copy()
    motion=s.motion[ij].copy()
    motion[wall>0]=0
    q=X-(Y>>1)
    lines=noise(s.rng,5,.46)
    speck=noise(s.rng,2.1,.62)
    lean=sample(wall,2,0)-sample(wall,-2,0)
    if s.b==0:
        frost=noise(s.rng,19,.53)
        band=np.floor(wall+frost*1.25+np.sin(q*.14)*1.9+.5*lines)
        h=iy-above
        edge=sat(.5+lean*.17)
        lith=np.cos(band*1.71)+.6*np.cos(band*.58)
        strike=np.minimum(wall/14,1)
        face=mix((130,58,47),(66,39,56),strike)
        face+=light(lith*7+lines*5+speck*2+edge*15,(1,.71,.48))
        face+=light((((q+np.floor(frost))%11)<2)*-12,(1,.62,.58))
        layer(face,(205,111,63),sat(1.3-wall*.6)*.73)
        layer(face,(62,63,89),sat((-h+wall)/37)*.44)
    elif s.b==1:
        ribs=1-np.abs(np.sin(q*TAU/16))
        foot=sat(1-(wall/48))
        face=mix((22,19,52),(60,67,121),foot*.72+ribs*.22)
        layer(face,(119,92,76),sat((ribs-.48)*3)*.64)
        layer(face,(140,122,102),(wall<=2)*.84)
        layer(face,(25,21,63),((wall>3)&(wall<6))*.68)
        layer(face,(86,148,206),((q%18<3)&(wall%14<6)&(wall>9))*.53)
    else:
        face=mix((34,49,61),(15,34,53),sat(wall/6))
        face+=light(lines*6+np.sin(q*3)*8,(.51,1,.83))
        layer(face,(71,127,80),(wall==1)*.9)
        layer(face,(53,120,98),(q%13==3)*.58)
    drop=s.elev[ij]-sample(s.elev,0,1)[ij]
    layer(rgb,face,(wall>0)*smooth((drop-.48)/1.8))
    s.rgb=np.clip(rgb,0,255)
    s.motion=motion


def rgb15(a):
    c=np.clip(np.rint(a/8),0,31).astype('u2')
    return 0x8000 | c[...,0] | (c[...,1]<<5) | (c[...,2]<<10)


def rgb24(a):
    return np.stack([((a>>i)&31)*8 for i in (0,5,10)],axis=-1).astype('u1')


def quantize(rgb,count):
    """Deterministic nearest-centre refinement in hardware space."""
    h=rgb15(rgb)
    used,inv,pop=np.unique(h,return_inverse=True,return_counts=True)
    colors=rgb24(used).astype('f')
    table=np.zeros((count,3),'f')
    norm=np.array((.8,1.2,.7),'f')
    d=np.full(len(used),1e6,'f')
    for i in range(count):
        table[i]=new=colors[np.argmax(d*pop**.42)]
        d=np.minimum(d,np.sum(((colors-new)**2)*norm,axis=1))
    for step in range(3):
        err=np.sum(((colors[:,None,:]-table[None,:,:])**2)*norm,axis=2)
        assign=err.argmin(1)
        n=np.bincount(assign,weights=pop,minlength=count)
        for j in range(3):
            v=np.bincount(assign,weights=pop*colors[:,j],minlength=count)
            table[n>0,j]=np.round(v[n>0]/(8*n[n>0]))*8
    return rgb15(table),assign[inv.reshape(h.shape)].astype('u1')


def encode(s):
    pal,ids=quantize(s.rgb,191)
    lut=np.full(256,0x8000,'u2')
    lut[1:192]=pal
    lut[192:]=rgb15(s.tracks[0])
    values=np.where(s.motion>0,s.motion,ids+1)
    scales=((55,26,34),(22,24,48),(19,22,44))[s.b]
    accent=((195,110,65),(110,144,185),(87,154,126))[s.b]
    rocks=mix(scales,accent,np.linspace(0,1,16)[:,None])
    data=bytearray(8192)
    data[:8]=b'SOL1'+bytes([s.site,s.b,len(s.anchors),0])
    data[32:544]=lut.astype('>u2').tobytes()
    data[544:576]=rgb15(rocks).astype('>u2').tobytes()
    data[576:1600]=s.grid.tobytes()
    data[1600:5696]=rgb15(s.tracks).astype('>u2').tobytes()
    for i,item in enumerate(s.anchors):
        struct.pack_into('>H6B',data,5696+8*i,*item)
    data.extend(values.tobytes())
    if len(data)!=RECORD: raise ValueError('incorrect field bank size')
    return data


def render(site):
    s=Site(site)
    (mesa,vault,fen)[s.b](s)
    raster(s)
    dress(s)
    return encode(s)


def viewport(data,camera,v,phase=0):
    p=np.frombuffer(data,'>u2',256,32).copy()
    p[192:]=np.frombuffer(data,'>u2',64,1600+(phase%32)*128)
    t=np.frombuffer(data,'u1',H*W,8192).reshape(H,W)
    y,x=np.mgrid[:224,:320]
    sx,sy=camera-(v-40),(camera+v-40)//2
    return Image.fromarray(rgb24(p[t[lifted(y+sy,x+sx)]]))


def preview(data):
    s=data[4]
    is_exp=24<=s<33
    tile=Image.new('RGB',(960,224))
    for i,c in enumerate([85,392,975] if is_exp else [78,300,506]):
        tile.paste(viewport(data,c,40 if is_exp else 80),(i*320,0))
    tile.save(OUT/f'site-{s:02d}.png')
    return tile


def build_one(i):
    data=render(i)
    (OUT/f'site-{i:02d}.bin').write_bytes(data)
    preview(data)
    return i


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sites',type=int,nargs='*',help='render selected site numbers as proofs only')
    parser.add_argument('--jobs',type=int,default=3)
    args=parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    targets=args.sites or list(range(36))
    if len(targets)>2 and args.jobs>1:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(max_workers=args.jobs) as pool:
            for x in pool.map(build_one,targets): print(x,end=' ',flush=True)
    else:
        for i in targets: print(build_one(i),end=' ',flush=True)
    if not args.sites:
        chunks=[(OUT/f'site-{i:02d}.bin').read_bytes() for i in targets]
        BANK.write_bytes(b''.join(chunks))
        print(f'\n{BANK.stat().st_size:,} bytes')
    if len(targets)<=6:
        picture=Image.new('RGB',(960,len(targets)*224))
        for i,s in enumerate(targets):
            picture.paste(Image.open(OUT/f'site-{s:02d}.png'),(0,i*224))
        picture.save(OUT/'proof.png')


if __name__=='__main__':
    main()
