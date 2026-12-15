"""Original Lantern fleet models. Dimensions in arbitrary model units.
Local +X is forward, +Z is up. Each material is a dedicated RGB555 ramp.
Bake with lantern_units.py. No external mesh or texture inputs.
"""
from math import pi, sin, cos
import numpy as np

STEEL, SHELL, PAINT, GLASS = range(4)

class Model:
    def __init__(self):
        self.parts=[]

    def skin(self, rings, mat):
        r=np.asarray(rings)
        a,b=r[:-1],r[1:]
        c,d=np.roll(b,-1,axis=1),np.roll(a,-1,axis=1)
        triangles=np.stack((a,b,c,a,c,d),axis=2).reshape(-1,3,3)
        caps=np.concatenate([np.stack((np.broadcast_to(f[0],f[1:-1].shape),f[1:-1],f[2:]),axis=1)
                             for f in (r[0],r[-1])])
        self.parts.append((mat,np.concatenate([triangles,caps])))

    def shell(self,sections,mat=SHELL,y=0):
        # Chined hull, flat dorsal strip and beveled lower pressure case.
        self.skin([[(x,y+u*w,z+v*h) for u,v in
                    [(-.58,1),(.58,1),(1,.34),(1,-.45),(.55,-1),(-.55,-1),(-1,-.45),(-1,.34)]]
                   for x,z,w,h in sections],mat)

    def vane(self,xy,z,t,mat):
        self.skin([[(x,y,z+dz+(p[0] if p else 0)) for x,y,*p in xy] for dz in (-t/2,t/2)],mat)

    def orb(self,p,r,mat,n=8):
        x,y,z=p; a,b,c=r
        self.skin([[(x+a*cos(u)*cos(v),y+b*sin(u)*cos(v),z+c*sin(v))
                    for u in [2*pi*i/n for i in range(n)]]
                   for v in [-1.55,-.85,-.35,.35,.85,1.55]],mat)

    def rod(self,p,q,w,mat,end=None,n=6):
        a,b=np.array(p),np.array(q)
        d=b-a
        if d@d<.00001: return
        d=d/np.linalg.norm(d)
        i=np.cross(d,(0,0,1) if abs(d[2])<.92 else (0,1,0))
        i/=np.linalg.norm(i)
        j=np.cross(d,i)
        ring=[i*cos(k*2*pi/n)+j*sin(k*2*pi/n) for k in range(n)]
        self.skin([[p+v*r for v in ring] for p,r in ((a,w),(b,w if end is None else end))],mat)

    def arc(self,p,u,v,r,mat,start=0,stop=2*pi,n=16):
        x,y,z=p
        pts=[(x+u*cos(t),y,z+v*sin(t)) for t in np.linspace(start,stop,n+1)]
        for a,b in zip(pts,pts[1:]): self.rod(a,b,r,mat)

def chassis(index,key):
    fleet,k=divmod(index,5)
    m=Model()
    t=(key-1)*pi/5 if 1<=key<=10 else .23
    stride=sin(t) if 1<=key<=10 else 0
    lift=cos(t) if 1<=key<=10 else 0
    kick=[-.75,1.1,1.55,-.49,.35][key-11] if key>=11 else 0
    if fleet==0: union(m,k,stride,lift,kick)
    if fleet==1: court(m,k,stride,lift,kick)
    if fleet==2: choir(m,k,stride,lift,kick)
    return m

def union(m,k,s,c,f):
    # Survey Kite and Patchwing share a glass teardrop but have different
    # lift systems. The latter carries twin open turbines and a rescue cross.
    if k in (0,3):
        z=4+.46*c-.24*f
        m.shell([(-6,z,1.1,.8),(-3,z,2,1.45),(2,z,2,1.5),(7+f,z-.35,.45,.56)])
        m.shell([(0,z+1.3,1,.35),(1.5,z+1.6,1.43,.9),(4.8,z+.8,.8,.3)],GLASS)
        for d in (-1,1):
            if k==0:
                m.vane([(2,d),(-3,d),(-6.5,d*7,1+s*.55),(-4,d*7,1+s*.55)],z,.84,SHELL)
                m.shell([(-7,z+.6,.82,.88),(-3,z+.6,1,1),(2,z+.7,.42,.48)],STEEL,d*4)
                m.shell([(-6,z+.8,.8,.88),(-3,z+.8,.95,.96),(-2,z+.7,.71,.73)],PAINT,d*4)
                m.rod((-6.8,d*4,z+.6),(-8.1-.65*s,d*4,z+.65),.61,GLASS,.22)
                m.vane([(-6,d,-.1),(-5,d*2,2.7),(-3,d*1.6)],z+.6,.62,PAINT)
            else:
                m.rod((-1,0,z),(-2,d*5,z),1.3,STEEL)
                y=5.1*d
                for a,b,rad,mat in [(-.9,.4,3,STEEL),(.4,1,2.88,SHELL),(1,1.15,2.1,STEEL),(1.15,1.35,1.2,GLASS)]:
                    m.rod((-1,y,z+a),(-1,y,z+b),rad,mat,n=12)
                for j in range(3):
                    a=j*2*pi/3+s+c*.7
                    m.rod((-1,y,z+1.5),(-1+2*cos(a),y+2*sin(a),z+1.5),.26,PAINT)
                m.shell([(-7,z,.65,.9),(-3,z,1.1,1.2),(1,z,.45,.4)],PAINT,d*2)
        if k==0:
            # Dorsal radio stripe and nacelle bands.
            m.shell([(-4.8,z+1.31,.44,.25),(-.7,z+1.55,.64,.21)],STEEL)
            m.shell([(-3.94,z+1.64,.38,.18),(-2.2,z+1.76,.44,.12)],GLASS)
            for d in (-1,1):
                m.shell([(-5.15,z+.87,.94,1.01),(-4.48,z+.9,1.02,1.02)],STEEL,4*d)
                m.rod((-.3,d*1.6,z+.93),(2,d*1.54,z+.94),.31,PAINT)
        if k==3:
            m.vane([(-5,-1.6),(-1,-1.6),(-1,1.6),(-5,1.6)],z+1.6,.38,PAINT)
            for a,b in [(1.46,.44),(.44,1.37)]:
                m.vane([(-3-a,-b),(-3+a,-b),(-3+a,b),(-3-a,b)],z+1.9,.15,SHELL)
        return
    z=3.35+.32*c
    m.shell([(-5,z,2,1),(-3,z,3.2,1.6),(3,z,3,1.55),(5,z,2,.88)],STEEL)
    for d in (-1,1):
        for j in (-1,1):
            x=3*j; a=x+s*j*d*1.3; y=d*3.65
            h=max(0,c*j*d)*1.25
            m.rod((x*.64,d*1.7,z),(x,y,z+1),.8,STEEL)
            m.rod((x,y,z+1),(a,y+d,h+.7),.84,PAINT)
            m.shell([(a-1.75,h+.68,.7,.51),(a-1,h+.95,1.3,.88),(a+1,h+.95,1.3,.88),(a+1.8,h+.64,.87,.52)],STEEL,y+d)
            m.orb((x,y,z+1),(1.6,1.45,1.44),SHELL)
            m.rod((x,y+d,z+1),(x,y+1.5*d,z+1),.75,PAINT)
    if k==1:
        m.shell([(-3,z+2.7,1.4,1.75),(0,z+2.8,2.8,2.55),(3.5,z+2.15,2.4,1.8),(4,z+2,1.5,.93)])
        m.shell([(1,z+4,2,.54),(3.35,z+3.4,1.86,.93),(4,z+2.7,1.5,.4)],GLASS)
        for x in (-1.45,-.77,-.09):
            m.rod((x,-1,z+5.28+x*.34),(x,.96,z+5.28+x*.34),.18,STEEL,n=4)
        for d in (-1,1):
            m.shell([(-3,z+3.6,.86,1.1),(0,z+3.7,1.2,1.45),(2,z+3.25,.92,.85)],PAINT,d*2.5)
            m.orb((.2+f,d*2.44,z+5.01),(.75,.5,.3),GLASS)
            m.rod((2,d*2.5,z+2.95),(6+f,d*2.5,z+2.65),.65,STEEL)
    if k==2:
        m.rod((0,0,z),(0,0,z+2),2.5,PAINT,n=10)
        m.shell([(-6,z+4,1.25,1.5),(-4,z+4,2.6,2.3),(0,z+3.8,2.35,2),(2,z+4,1.2,1)])
        for d in (-1,1):
            for x in (-4,-3.15,-2.3):
                m.rod((x,2.24*d,z+5.38),(x,1.38*d,z+6.49),.24,STEEL)
            m.rod((-4,d*2.55,z+4),(-1,d*2.46,z+4),.56,PAINT)
            m.orb((-1,d*2.32,z+4),(.58,.6,.65),GLASS)
            y=1.27*d
            m.rod((0,y,z+4),(10+f,y,z+5),.84,STEEL)
            for j in (2,4,6):
                m.rod((j+f,y,z+4+j*.1),(j+.94+f,y,z+4+j*.1),1.04,GLASS)
            m.rod((-5,d*2,z+4),(-6,d*3,z+6+.6*s),.72,PAINT,.4)
    if k==4:
        m.shell([(-5,z+1.2,1.7,1.65),(-1,z+2,3,2.1),(4,z+1,2.7,1.65)],PAINT)
        m.shell([(-3,z+3.55,1.35,.55),(0,z+3.55,1.63,1.15),(2,z+2.8,1,.5)],GLASS)
        for d in (-1,1):
            m.rod((-4,d*2,z+2),(-5,d*2,z+5+c),.85,STEEL)
            m.rod((4,d*3,z),(7+f,d*5,z+4),1.3,SHELL,.55)
            m.vane([(3,d*.1),(7+f,d*.1,-1),(4+f,d*5,-1),(2,d*4)],z,3.1,SHELL)
            for j in (1.2,2.38,3.56):
                m.rod((6.84+f-j*.6,d*j,z+.13),(6.84+f-j*.6,d*j,z-.88),.33,STEEL)
            m.rod((7+f,d*.1,z+.6),(4+f,d*4.7,z+.6),.33,PAINT)

def court(m,k,s,c,f):
    # Floating reliquaries. Negative space between gilt rails is as important
    # as the surfaces. The moving shard sits clear of its socket.
    z=4.3+.6*c+.22*f
    m.rod((0,0,z-2.8),(0,0,z+.5),.35,PAINT,2.2)
    m.rod((0,0,z+.5),(0,0,z+3.2),2.2,STEEL,.2)
    m.rod((0,0,z+.45),(0,0,z+1.04),2.29,SHELL)
    if k==0:
        m.arc((0,0,z+2),5.2,5.2,.78,SHELL)
        for j in (0,1,2,3):
            a=pi*j/2+s*.28
            m.orb((5.2*cos(a),0,z+2+5.2*sin(a)),(1.16,.97,1.14),STEEL)
            m.orb((5.2*cos(a),.76,z+2+5.2*sin(a)),(.69,.51,.65),GLASS)
        for d in (-1,1):
            m.vane([(-4,0),(1,d*4,1+s*d),(6+f,d*1.5,2),(0,d*1.6,2.3)],z,.87,PAINT)
            m.rod((1,d*3.8,z+1+s*d),(5+f,d*2,z+2),.59,SHELL,.06)
        m.orb((.4,0,z+3.8+.9*s),(1.48,1.48,1.65),GLASS)
    if k==1:
        for d in (-1,1):
            m.rod((1,0,z-1),(-3,d*4,z+2),.88,SHELL)
            for j in range(3):
                y=d*(2.3+j)
                x=-2.5+j*2
                m.rod((x,y,z),(x-1+s,y,z+7-j*1.6),.69,PAINT,.41)
                m.rod((x-1+s,y,z+7-j*1.6),(x-1+s,y,z+7.95-j*1.6),.64,SHELL,.3)
            m.rod((-3.5+s,d*2.3,z+7),(1+s,d*4.3,z+4),.34,GLASS)
        m.rod((1,0,z),(6+f,0,z+1),1.59,SHELL,.19)
    if k==2:
        for d in (-1,1):
            m.vane([(-6+s*d,d*(5+s*.6),4+c*d),(-3,d*.7,2),(2,d*2,2),(-2,d*4,2)],z,1.44,PAINT)
            m.rod((-6+s*d,d*(5+s*.6),z+4+c*d),(1,d*2,z+2),.66,SHELL)
        m.rod((-4,0,z+3),(4+f,0,z+3.5),1.86,SHELL,1.03)
        m.rod((2+f,0,z+3.5),(11+f,0,z+4),1.27,GLASS,.05,4)
        for x in (-3,-1,1):
            m.rod((x,0,z+3.1),(x+.7,0,z+3.1),2.35,PAINT)
    if k==3:
        for j in range(5):
            a=j*pi*.4+s*.2
            x,y=4.2*cos(a),4.2*sin(a)
            t=z+1.7+cos(a+s)*.9
            m.rod((0,0,z+2),(x,y,t),.54,SHELL)
            m.rod((x,y,t-2),(x,y,t+2),1.27,PAINT,.42)
            m.orb((x,y,t-2),(.7,.7,.7),GLASS)
            m.rod((x,y,t-1.6),(x,y,t-1.14),1.33,SHELL)
        m.rod((0,0,z+1),(0,0,z+5),2.18,SHELL,.23)
        m.orb((0,0,z+6.4+f),(.96,.96,1.38),GLASS)
    if k==4:
        for d in (-1,1):
            m.vane([(-6,d*2,2.8),(1,d*5,1),(8+f,d*(2+s),.18),(-1,d*2,1)],z,1.46,SHELL)
            m.vane([(-5,d*2,3.66),(1,d*4.6,1.87),(5+f,d*(3+s),1.33),(0,d*2.45,2.4)],z,.44,PAINT)
            m.rod((-4,d*2,z+3.65),(-.44,d*3.55,z+2.52),.42,STEEL)
            m.rod((1,d*4,z+1),(8+f,d*(2+s),z+.1),.57,GLASS,.18)
        m.rod((-5,0,z+2),(4,0,z),1.27,STEEL,.12)
        m.orb((0,0,z+2),(2,1.47,1.35),GLASS)
    m.orb((1.58,0,z+1),(.96,1.01,1.11),GLASS)

def choir(m,k,s,c,f):
    z=2.9+.38*c
    if k in (0,2,4):
        for d in (-1,1):
            for j in (-1,0,1):
                x=j*2.17
                u=d*(1 if j else -1)
                joint=(x*1.56+s*u,3.33*d,z+.5)
                m.rod((x,0,z),joint,.81,PAINT,.57)
                m.rod(joint,(1.86*x+1.52*s*u,4.73*d,.1+max(0,c*u)),.68,SHELL,.08)
        m.orb((-.54,0,z+.7),(3.77,2.87,2.36),STEEL)
        for j in range(3):
            m.orb((-2.51+j*1.44,0,z+1.77),(1.66,2.75-j*.21,1.72),SHELL if j==0 else PAINT)
        m.orb((2.94+f*.4,0,z+.65),(1.71,2,1.52),PAINT)
        for d in (-1,1):
            m.orb((3.83+f*.4,d*1.35,z+1.07),(.73,.64,.79),GLASS)
            m.rod((3,d*1.34,z),(5.63+f,d*(1.3+s*.5),z-.47),.76,SHELL,.09)
    if k==2:
        m.orb((-1,0,z+4.64),(3.66,3.33,4.05+.48*f),PAINT,12)
        for j in range(6):
            a=j*pi/3
            x,y=2.89*cos(a),2.72*sin(a)
            m.orb((x-1,y,z+5.04+.52*sin(a+s)),(.91,.91,1.27),GLASS)
            m.rod((x-1,y,z+1),(x*1.5-1,1.4*y,z+5),.78,SHELL,.1)
        m.orb((-1,0,z+8.07+.44*f),(1.64,1.64,.95),GLASS)
    if k==4:
        for d in (-1,1):
            start=(2.46,1.41*d,z+1.54)
            elbow=(4+f,d*(3.35+.4*s),z+4.3)
            m.rod(start,elbow,1.25,SHELL,.91)
            m.rod(elbow,(7.74+f,d*4.65,z+7),.96,SHELL,.09)
            m.rod(elbow,(4.6+f,d*2.45,z+7.61),.7,SHELL,.1)
            m.rod((-2,d*1.3,z+2),(-5,d*2,z+5.25),.82,PAINT,.08)
        m.orb((-.69,0,z+3.8),(2.55,2.26,1.5),PAINT)
    if k==1:
        for j in range(8):
            t=j/7
            y=2.75*sin(j*.8+s*.56)
            h=1.12+t*t*4.1+c*.55*t
            r=.57+t*1.66
            m.orb((-8+j*1.74,y,h),(1.77,r,r),PAINT if j%2 else STEEL)
            m.rod((-8+j*1.74,y,h+r*.5),(-9+j*1.74,y,h+2*r),r*.39,SHELL,.04)
        m.orb((5.55+f,y,h),(2.94,2.42,2.26),PAINT)
        for d in (-1,1):
            m.orb((6.6+f,y+1.85*d,h+.76),(.9,.77,.78),GLASS)
            m.rod((5+f,y+d,h),(2,y+4*d,h+2.9),1,SHELL,.05)
    if k==3:
        z+=1.56
        m.orb((0,0,z),(4.57,1.51,1.58),STEEL)
        for d in (-1,1):
            h=s*2.35
            m.vane([(-2,0),(1,0),(2,9*d,3+h),(-1,8*d,3+h),(-4,4*d,1+h*.45)],z,.88,PAINT)
            m.rod((1,0,z),(2,9*d,z+3+h),.73,SHELL,.2)
            m.rod((.11,1*d,z+.84),(-2.6,5.35*d,z+2.36+h*.58),.37,STEEL)
            m.rod((.55,1*d,z+.84),(-.9,7.74*d,z+3.64+h*.85),.31,SHELL)
            m.orb((.12,5.86*d,z+2.28+h*.61),(1.64,1.64,.67),STEEL)
            m.orb((.12,5.86*d,z+2.43+h*.61),(1.3,1.33,.6),GLASS)
            m.vane([(-1,0),(-3,0),(-7,5*d,1-h*.58),(-4,6*d,1-h*.58)],z,.75,SHELL)
            m.rod((3,d,z),(6+f,d*3,z+1.9),.33,SHELL,.09)
        m.orb((2.72+f,0,z+.45),(1.81,1.68,1.67),GLASS)
        m.orb((-.9,0,z+1.41),(2.22,1.2,.88),PAINT)
