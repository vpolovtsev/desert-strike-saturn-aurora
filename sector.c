#include "display.h"
#include "sector.h"
#include "terrain_store.h"

static void hullArtInit(void);
/* Decode once per fleet switch; all chart geometry uses the same atlas fixes. */
static Point fix[PORTS+1];
static int radius[PORTS+1], fixRace=-1;
static void chartFixes(int race) {
    if (race==fixRace) return;
    const unsigned char *p=campaignAtlas(race);
    for (int i=0;i<=PORTS;i++,p+=4) {
        fix[i].u=(p[0]<<8)|p[1];
        fix[i].v=p[2];
        radius[i]=p[3];
    }
    fixRace=race;
}
static const int sine[32] = {0,50,98,142,181,213,237,251,256,251,237,213,181,142,98,50,
                             0,-50,-98,-142,-181,-213,-237,-251,-256,-251,-237,-213,-181,-142,-98,-50};
/* Angles use eight fractional bits per table step. */
static int shipSin(int phase) {
    int i=(phase>>8)&31, f=phase&255;
    return sine[i]+((sine[(i+1)&31]-sine[i])*f>>8);
}
typedef struct { int x,y,z; } Vertex;
static void face(Vertex a, Vertex b, Vertex c, Vertex d, int color, int depth) {
    if (depth<1) depth=1; else if (depth>510) depth=510;
    SPRITE q = {0}; q.CTRL=4; q.PMOD=0xc0; q.COLR=color;
    q.XA=a.x-160; q.YA=a.y-112; q.XB=b.x-160; q.YB=b.y-112;
    q.XC=c.x-160; q.YC=c.y-112; q.XD=d.x-160; q.YD=d.y-112;
    slSetSprite(&q,depth*65536);
}
static void stroke(int x,int y,int u,int v,int col,int depth) {
    SPRITE q={0}; q.CTRL=6; q.PMOD=0xc0; q.COLR=col;
    if (depth<1) depth=1; else if (depth>510) depth=510;
    q.XA=x-160; q.YA=y-112; q.XB=u-160; q.YB=v-112;
    slSetSprite(&q,depth*65536);
}

typedef struct { int x,y,cs,sn,scale,bank,depthBias,originX,originY,originZ; } View;
static Vertex projectShip(const View *v,int x,int y,int z) {
    /* Keep component origins fractional until the final projection. */
    int cross=x*v->sn+y*v->cs, up=z*256+y*v->bank;
    Vertex p={v->x+(((x*v->cs-y*v->sn)*v->scale+v->originX+32768)>>16),
              v->y+(((cross-2*up)*v->scale+v->originY+65536)>>17),
              ((cross+up+v->originZ+128)>>8)+v->depthBias};
    return p;
}
/* The hulls are lofted along X.  Their end caps matter when the ship turns
   broadside to the camera: an open loft otherwise becomes a paper silhouette. */
typedef struct { signed char x,y,z,w,h; } Rib;
typedef struct { Uint16 top,side,belly,trim; } Finish;
/* Eight 16x16 4bpp motifs followed by four light CLUTs for each finish. */
#define HULL_VRAM 0x67600
#define HULL_PATTERNS 8
#define HULL_FINISHES 8
#define HULL_CLUT (HULL_VRAM + HULL_PATTERNS*128)
#define HULL_END (HULL_CLUT + HULL_FINISHES*4*32)
#define HULL_GOURAUD 0x67e00
#define HULL_GOURAUD_END (HULL_GOURAUD+64*8)
typedef char HullVramBounds[(HULL_VRAM%8 == 0 && HULL_CLUT%8 == 0 &&
                             HULL_END <= HULL_GOURAUD &&
                             HULL_GOURAUD_END <= 0x68000) ? 1 : -1];
enum { SKIN0, SKIN1, SKIN2, GLASS0, GLASS1, GLASS2, GOLD, ENGINE };
enum { GALLERY, DECK, GIRDER, PETAL, BAY_MARK, CHAMPLEVE, NACRE,
       YARD_BASE=0x61000, YARD_BYTES=3072, ALT_YARD=0x69c00, ENAMEL_BYTES=416 };
typedef char YardSlot[(YARD_BASE+YARD_BYTES<=0x61c00 && ALT_YARD+2*ENAMEL_BYTES<=0x6a000)?1:-1];
static const int yardAddr[]={YARD_BASE,YARD_BASE+800,YARD_BASE+1600,YARD_BASE+2400,
                            YARD_BASE+2816,ALT_YARD,ALT_YARD+ENAMEL_BYTES};
static const Uint16 yardSize[]={0x818,0x818,0x818,0x418,0x40e,0x418,0x418};
extern const Uint16 yardMaterials[];
static void textured(Vertex a,Vertex b,Vertex c,Vertex d,int tex,int clut,int size,int depth,int table) {
    if (depth<1) depth=1; else if (depth>510) depth=510;
    SPRITE q={0}; q.CTRL=2; q.PMOD=0xc8; /* opaque RGB CLUT, no end codes */
    if (table>=0) { q.PMOD|=4; q.GRDA=(HULL_GOURAUD+table*8)/8; }
    q.SRCA=tex/8; q.COLR=clut/8; q.SIZE=size;
    q.XA=a.x-160; q.YA=a.y-112; q.XB=b.x-160; q.YB=b.y-112;
    q.XC=c.x-160; q.YC=c.y-112; q.XD=d.x-160; q.YD=d.y-112;
    slSetSprite(&q,depth*65536);
}
static void hullFace(Vertex a,Vertex b,Vertex c,Vertex d,int pattern,int palette,int depth,int table) {
    textured(a,b,c,d,HULL_VRAM+pattern*128,HULL_CLUT+palette*32,0x210,depth,table);
}
static int hullPattern(int material,int section,int facet) {
    int inset=(section==2 || section==5) && facet!=3;
    if (material==ENGINE) return 3;
    if (material>=GLASS0 && material<=GLASS2) return 2;
    if (material==SKIN2) return inset?7:6;
    if (material==SKIN1 || material==GOLD) return inset?5:4;
    return inset?1:0;
}

/* Use the complete projected polygon: a quantized first triangle can vanish
   while the other half remains visible, including for c == d triangles. */
static int area(Vertex a,Vertex b,Vertex c,Vertex d) {
    return (c.x-a.x)*(d.y-b.y)-(c.y-a.y)*(d.x-b.x);
}
static int facing(Vertex a,Vertex b,Vertex c) {
    return area(a,b,c,c)>0;
}
static void panel3(Vertex a,Vertex b,Vertex c,Vertex d,int color,int twoSided) {
    int winding=area(a,b,c,d);
    if (!winding || (winding<0 && !twoSided)) return;
    if (winding<0) {
        Vertex t=a; a=d; d=t; t=b; b=c; c=t;
    }
    face(a,b,c,d,color,260-(a.z+b.z+c.z+d.z)/8);
}
static void ringAt(const View *v,const Rib *r,int offset,Vertex *ring) {
    static const signed char yy[]={-1,1,2,1,-1,-2}, zz[]={2,2,0,-1,-1,0};
    for (int k=0;k<6;k++)
        ring[k]=projectShip(v,r->x,offset+r->y+yy[k]*r->w/2,r->z+zz[k]*r->h/2);
}
static void cap(Vertex *r,int rear,int color,int material,int textured) {
    Vertex a,b,c,d,e,f;
    if (rear) { a=r[3]; b=r[2]; c=r[1]; d=r[0]; e=r[5]; f=r[4]; }
    else { a=r[0]; b=r[1]; c=r[2]; d=r[3]; e=r[0]; f=r[3]; }
    if (!textured) {
        panel3(a,b,c,d,color,0);
        if (rear) panel3(e,f,a,d,color,0);
        else panel3(e,f,r[4],r[5],color,0);
    } else {
        int palette=material*4+(rear?3:1), pattern=hullPattern(material,0,3);
        if (area(a,b,c,d)>0) hullFace(a,b,c,d,pattern,palette,260-(a.z+b.z+c.z+d.z)/8,-1);
        if (rear) { b=f; c=a; d=r[0]; a=e; }
        else { a=e; b=f; c=r[4]; d=r[5]; }
        if (area(a,b,c,d)>0) hullFace(a,b,c,d,pattern,palette,260-(a.z+b.z+c.z+d.z)/8,-1);
    }
}
/* Key at screen upper left, blue fill under the chines. The light is
   transformed once into the loft's local frame, including the bank angle.
   The two edge levels select one of 64 immutable VDP1 Gouraud tables. */
static int lightStep(int n) { return n<0?0:n>7?7:n; }
static int edgeLight(int a,int b) { return (lightStep(a)<<3)|lightStep(b); }
static void hull(const View *v,const Rib *r,int count,int offset,Finish coat,int material) {
    Vertex ring[2][6];
    int detailed=material>=0;
    int across=((3*v->sn-v->cs)>>2)+(v->bank>>1);
    int along=(-3*v->cs-v->sn)>>2;
    int normal[6]={174,across+64,across-123,-170,-across-123,64-across};
    for (int j=0;j<count;j++) {
        Vertex *next=ring[j&1];
        ringAt(v,&r[j],offset,next);
        if (!j) { cap(next,1,coat.belly,material,detailed); continue; }
        Vertex *prev=ring[(j-1)&1];
        int crown=r[j-1].z+r[j-1].h-r[j].z-r[j].h;
        int beam=r[j-1].w-r[j].w;
        for (int k=0;k<6;k++) {
            Vertex a=prev[k],b=next[k],c=next[(k+1)%6],d=prev[(k+1)%6];
            if (area(a,b,c,d)<=0) continue;
            int slope=k==0?crown:k==3?-crown:beam;
            int light=normal[k]+((slope*along)>>3);
            int shade=light>122?0:light>5?1:light>-132?2:3;
            int depth=260-(a.z+b.z+c.z+d.z)/8;
            if (detailed) {
                /* Rolled highlights cross the shoulders as the ship turns.
                   The top deck and the keel have softer cross gradients. */
                int tilt=k==0?-(across>>6):k==3?0:k<3?2:-2;
                int level=3+((light-(shade==0?164:shade==1?62:shade==2?-66:-190))>>5);
                int table=edgeLight(level+tilt,level-tilt);
                hullFace(a,b,c,d,hullPattern(material,j,k),material*4+shade,depth,table);
            } else {
                int ink=shade==0?coat.top:shade==1?coat.side:shade==2?coat.trim:coat.belly;
                face(a,b,c,d,ink,depth);
            }
        }
        if (j==count-1) cap(next,0,coat.side,material,detailed);
    }
}
#define F(A,B,C,D) {A,B,C,D}
static const Finish skin[]={
    F(RGB(27,26,22),RGB(16,18,18),RGB(3,5,8),RGB(8,12,15)),
    F(RGB(11,15,29),RGB(6,8,20),RGB(2,2,8),RGB(4,4,14)),
    F(RGB(24,9,14),RGB(16,5,12),RGB(4,2,8),RGB(9,3,10))};
static const Finish glass[]={
    F(RGB(6,20,24),RGB(4,12,18),RGB(1,4,8),RGB(1,8,12)),
    F(RGB(9,22,30),RGB(6,12,28),RGB(2,3,11),RGB(4,6,18)),
    F(RGB(31,16,6),RGB(29,9,3),RGB(10,2,5),RGB(19,4,7))};
static const Finish gold=F(RGB(31,24,9),RGB(24,14,3),RGB(7,3,8),RGB(14,7,4));
static const Finish engine=F(RGB(11,15,17),RGB(6,9,13),RGB(1,2,5),RGB(3,5,8));
/* Each finish has a private range of plate values and a pair of coloured
   inlays at indices 14/15. A broad mark survives VDP1's minification. */
static int hullTexel(int p,int x,int y) {
    switch (p) {
    case 0: /* bonded ceramic with a bevel down its length */
        if (y>11) return y==12?2:y==13?11:6;
        if (x==1 || x==2) return x==1?4:10;
        if (x>=10 && x<=13 && y>=3 && y<=4) return 3;
        return y<2?10:8;
    case 1: /* recessed hatch with a painted rescue band */
        if (x<4) return x==3?2:14;
        if (x>6 && x<14 && y>2 && y<13)
            return y==3?1:x==13?10:y<6?4:6;
        return 8;
    case 2: /* polarised canopy, dark sill, two angled sky bands */
        if (!x || y>13) return 2;
        if (x+y>=9 && x+y<=11) return 15;
        if (x+y>=13 && x+y<=15) return 14;
        return 10-(y>>1);
    case 3: /* coolant vanes */
        if (y<3) return 11;
        if (y>12) return 4;
        if (x<3) return 14;
        return (x&3)==0?10:(x&3)==1?6:2;
    case 4: /* gold ridge on lapis enamel */
        if (y>11) return y==12?3:14;
        return x<3?5:y<3?11:8;
    case 5: {
        int u=x>7?15-x:x,v=y>7?15-y:y;
        return u+v<6?7:u+v<8?14:u+v<11?4:15;
    }
    case 6: /* overlapping lacquer scales */
        if (x>12-y*(15-y)/9) return x>14-y*(15-y)/9?3:12;
        return y<4?10:y<12?8:6;
    default: {
        int u=x-8,v=y-7,r=u*u+v*v;
        return r<8?15:r<19?14:r<30?3:r<42?9:6;
    }
    }
}
static int hullChannel(int base,int delta) {
    int n=base+delta;
    return n<0?0:n>31?31:n;
}
static void hullArtInit(void) {
    static int initialized;
    static const signed char delta[16]={0,-9,-7,-6,-4,-3,-2,-1,0,1,2,3,4,6,8,10};
    const Finish *finishes[HULL_FINISHES]={
        &skin[0],&skin[1],&skin[2],&glass[0],&glass[1],&glass[2],&gold,&engine
    };
    if (initialized) return;
    volatile Uint16 *wall=(volatile Uint16 *)(SpriteVRAM+YARD_BASE);
    for (int i=0;i<YARD_BYTES/2;i++) wall[i]=yardMaterials[i];
    wall=(volatile Uint16 *)(SpriteVRAM+ALT_YARD);
    for (int i=0;i<ENAMEL_BYTES;i++) wall[i]=yardMaterials[YARD_BYTES/2+i];
    volatile Uint16 *tex=(volatile Uint16 *)(SpriteVRAM+HULL_VRAM);
    for (int p=0;p<HULL_PATTERNS;p++)
        for (int y=0;y<16;y++)
            for (int x=0;x<16;x+=4)
                *tex++=(hullTexel(p,x,y)<<12)|(hullTexel(p,x+1,y)<<8)|
                       (hullTexel(p,x+2,y)<<4)|hullTexel(p,x+3,y);
    volatile Uint16 *clut=(volatile Uint16 *)(SpriteVRAM+HULL_CLUT);
    static const Uint16 inlay[HULL_FINISHES][2]={
        {RGB(30,11,2), RGB(31,24,9)},  /* Tern */
        {RGB(29,20,6), RGB(30,28,16)}, /* Votive */
        {RGB(4,22,19), RGB(16,31,23)}, /* Canticle */
        {RGB(9,24,28), RGB(23,31,30)},
        {RGB(14,23,31),RGB(25,31,31)},
        {RGB(31,19,4), RGB(31,27,17)},
        {RGB(31,25,10),RGB(31,29,18)},
        {RGB(6,16,17), RGB(11,23,23)}
    };
    for (int f=0;f<HULL_FINISHES;f++) {
        const Finish *coat=finishes[f];
        Uint16 shades[4]={coat->top,coat->side,coat->trim,coat->belly};
        for (int s=0;s<4;s++) {
            int color=shades[s];
            for (int i=0;i<14;i++)
                *clut++=RGB(hullChannel(color&31,delta[i]),
                            hullChannel((color>>5)&31,delta[i]),
                            hullChannel((color>>10)&31,delta[i]));
            *clut++=inlay[f][0]; *clut++=inlay[f][1];
        }
    }
    /* Two independently lit edges per face. RGB offsets are centred at
       16 in the VDP1 table. Shadows cool before the amber line of glint. */
    volatile Uint16 *gouraud=(volatile Uint16 *)(SpriteVRAM+HULL_GOURAUD);
    static const Uint16 lamp[]={RGB(8,10,13),RGB(10,12,15),RGB(13,14,16),RGB(16,16,16),
                                RGB(18,18,17),RGB(21,20,19),RGB(24,22,20),RGB(28,26,25)};
    for (int i=0;i<64;i++) {
        *gouraud++=lamp[i>>3]; *gouraud++=lamp[i>>3];
        *gouraud++=lamp[i&7];  *gouraud++=lamp[i&7];
    }
    initialized=1;
}
static void surface(const View *v,int x1,int y1,int z1,int x2,int y2,int z2,
                    int x3,int y3,int z3,int x4,int y4,int z4,int color) {
    panel3(projectShip(v,x1,y1,z1),projectShip(v,x2,y2,z2),
           projectShip(v,x3,y3,z3),projectShip(v,x4,y4,z4),color,1);
}
/* A pair of matching rails, wing roots or keels shares one compact half
   model. Lines are stored in local coordinates, with the bevel order
   following the four points. Inlays get a two-unit bias on their support. */
typedef struct { Uint16 ink; signed char corner[4][3]; } Plate;
#define R(r,g,b,A,B,C,D,E,F,G,H,I,J,K,L) {RGB(r,g,b),{{A,B,C},{D,E,F},{G,H,I},{J,K,L}}}
#define COUNT(a) (sizeof(a)/sizeof((a)[0]))
static void plates(const View *v,const Plate *art,int count,int side,int lift) {
    for (int i=0;i<count;i++,art++) {
        Vertex p[4];
        for (int k=0;k<4;k++) {
            const signed char *q=art->corner[k];
            p[k]=projectShip(v,q[0],q[1]*side,q[2]);
            p[k].z+=lift;
        }
        panel3(p[0],p[1],p[2],p[3],art->ink,1);
    }
}
static void tender(View *v,unsigned tick) {
    /* Survey tug. Paired outrigger engines wrap around a central cockpit.
       The outside shoulder is deliberately broken by an orange rescue band. */
    static const Rib boom[]={{-32,0,0,4,4},{-28,0,0,6,6},{-18,0,1,6,5},
                             {-6,0,0,6,6},{9,0,0,5,4},{16,0,0,2,2}};
    static const Plate spar[]={
        R(6,9,12, -26,5,1, -24,18,2, 4,18,2, 16,5,1),
        R(18,20,19, -22,7,3, -21,18,3, 0,18,3, 11,7,3),
        R(7,10,13, -29,16,4, -31,18,14, -24,18,15, -11,16,4),
        R(24,23,20, -27,18,5, -29,19,13, -24,19,14, -14,18,5),
        R(14,16,16, -18,15,6, -12,15,7, 4,15,7, 12,16,4),
        R(22,22,20, -18,15,6, -18,21,6, 4,21,6, 4,15,6),
        R(26,24,21, 2,15,7, 3,21,7, 14,20,3, 15,17,3),
        R(8,10,13, -1,21,6, -6,25,1, 8,23,1, 12,20,4),
        R(5,7,10, 16,16,-1, 16,20,-1, 16,20,2, 16,16,2)
    };
    static const Plate stripe[]={
        R(31,12,2, -29,20,13, -27,20,9, -19,20,9, -24,20,14),
        R(30,11,1, -8,15,7, -9,21,7, -3,21,7, -2,15,7),
        R(26,9,1, -9,21,7, -11,25,1, -5,25,1, -3,21,7),
        R(4,6,8, -20,24,2, -21,24,4, -12,24,4, -12,24,2),
        R(8,27,26, -18,24,2, -18,24,3, -13,24,3, -13,24,2),
        R(31,20,5, -25,19,14, -25,19,15, -23,19,15, -23,19,14),
        R(29,17,4, -15,10,4, -17,16,4, -14,16,4, -12,10,4),
        R(9,12,13, -10,10,4, -12,16,4, -9,16,4, -7,10,4),
        R(3,8,10, -3,4,6, 6,4,6, 9,11,1, -3,11,1),
        R(12,24,24, -2,6,5, 5,6,5, 7,9,3, -1,9,3),
        R(26,13,4, 18,4,5, 21,3,4, 23,7,1, 20,8,1)
    };
    for (int s=-1;s<=1;s+=2) {
        hull(v,boom,COUNT(boom),s*18,engine,ENGINE);
        plates(v,spar,COUNT(spar),s,1);
        if (v->scale>150) plates(v,stripe,COUNT(stripe),s,5);
        /* A hollow cooling bell and two induction colours stay attached
           when there is no plume, including the fleet selection turn. */
        Vertex rim[6];
        ringAt(v,boom,s*18,rim);
        if (facing(rim[3],rim[2],rim[0])) {
            int y=s*18;
            surface(v,-33,y-3,2,-33,y+3,2,-33,y+3,-2,-33,y-3,-2,RGB(2,13,17));
            surface(v,-34,y-2,1,-34,y+2,1,-34,y+1,-1,-34,y-1,-1,
                    RGB(13,26+((tick>>1)&3),31));
        }
    }
    /* One broad dorsal stripe carries the survey mast. */
    surface(v,-20,-2,8,-20,2,8,-11,2,8,-11,-2,8,RGB(28,12,3));
    surface(v,-19,0,8,-21,0,15,-20,0,15,-17,0,8,RGB(14,16,16));
    int arm=shipSin((tick&127)*64)>>5;
    surface(v,-20-arm,-3,13,-20+arm,3,13,-20+arm,3,15,-20-arm,-3,15,RGB(29,24,15));
}
static void votive(View *v,unsigned tick) {
    /* Cobalt and gold double crescent, with curved ribs and a freestanding
       crystal. The port and starboard fins swing through the light together. */
    static const Rib tine[]={{-26,0,1,3,2},{-20,2,2,5,5},{-9,4,3,5,4},
                             {8,4,5,4,4},{22,1,5,3,3},{32,-5,8,1,1}};
    static const Plate arch[]={
        R(5,5,13, -23,4,1, -26,18,1, -2,22,2, 17,5,1),
        R(12,13,25, -21,6,3, -22,18,3, -5,20,4, 9,7,3),
        R(30,21,5, -21,6,4, -22,18,4, -20,18,4, -19,6,4),
        R(28,18,5, -6,20,5, 9,7,4, 14,5,3, -3,20,5),
        R(24,15,3, -21,18,6, -27,22,14, -16,22,11, -6,22,7),
        R(31,26,13, -27,22,14, -16,22,11, -6,22,7, -14,23,11),
        R(8,6,18, -8,26,4, 4,26,6, 16,23,6, 7,25,4),
        R(28,18,6, 5,7,5, 15,5,6, 35,0,2, 17,7,1)
    };
    static const Plate jewel[]={
        R(7,8,24, -12,20,8, 2,21,9, 16,21,9, 2,23,9),
        R(31,30,19, 14,19,9, 20,18,9, 32,13,9, 23,18,9),
        R(24,15,4, -17,11,5, -14,17,5, -6,15,5, -9,9,5),
        R(10,18,30, -15,11,6, -13,16,6, -8,15,6, -10,10,6),
        R(19,23,31, -14,11,6, -12,14,6, -10,10,6, -10,10,6),
        R(30,22,7, -9,5,9, -5,6,9, -2,10,5, -5,10,4),
        R(7,16,30, -3,10,4, 7,10,4, 9,9,2, -3,10,2)
    };
    for (int s=-1;s<=1;s+=2) {
        Rib blade[COUNT(tine)];
        for (int j=0;j<(int)COUNT(tine);j++) {
            blade[j]=tine[j]; blade[j].y*=s;
        }
        hull(v,blade,COUNT(tine),s*18,gold,GOLD);
        plates(v,arch,COUNT(arch),s,1);
        if (v->scale>150) plates(v,jewel,COUNT(jewel),s,4);
    }
    /* Two rotating orbital half-crowns enclose the prism. Alternate
       their depth at the near and far sides of the orbit. */
    int phase=(int)(tick&255)*32;
    int lev=16+(shipSin(phase*2)>>8);
    for (int i=0;i<16;i++) {
        if ((i&7)==7) continue;
        int a=phase+i*512,b=a+512;
        int za=lev+(shipSin(a-phase)>>6),zb=lev+(shipSin(b-phase)>>6);
        Vertex p=projectShip(v,shipSin(a+2048)*18/256,shipSin(a)*13/256,za);
        Vertex q=projectShip(v,shipSin(b+2048)*18/256,shipSin(b)*13/256,zb);
        int ink=(i&3)?RGB(30,21,7):RGB(31,30,21);
        stroke(p.x,p.y,q.x,q.y,ink,260-(p.z+q.z)/4);
    }
    Vertex pole=projectShip(v,1,0,lev+7),root=projectShip(v,1,0,lev-6);
    Vertex q[4];
    for (int i=0;i<4;i++) {
        int a=phase*3+i*2048;
        q[i]=projectShip(v,1+(shipSin(a+2048)*6>>8),shipSin(a)*6>>8,lev);
    }
    for (int i=0;i<4;i++) {
        Vertex a=q[i],b=q[(i+1)&3];
        int hot=i&1?RGB(14,24,31):RGB(31,30,22);
        panel3(pole,a,b,b,hot,1);
        panel3(root,a,b,b,i&1?RGB(12,10,29):RGB(4,15,23),1);
    }
}
static void canticle(View *v,unsigned tick) {
    /* The wing has three articulated spans and one continuous leading
       spar. Join points are shared by the membrane, ribs and edge colour. */
    static const Rib node[]={{-10,0,2,1,1},{-6,0,4,3,4},{3,0,4,4,4},{10,0,1,2,1}};
    static const Plate carapace[]={
        R(22,17,16, -22,4,6, -17,3,7, -11,13,3, -17,12,1),
        R(31,23,16, -16,4,8, -13,4,8, -9,13,2, -12,13,3),
        R(27,20,15, 5,4,9, 9,4,9, 6,13,5, 2,13,5),
        R(13,6,11, 8,4,8, 15,6,6, 11,14,3, 7,13,3),
        R(23,19,17, 14,4,8, 21,3,5, 14,11,1, 11,11,4),
        R(5,23,20, 22,3,5, 28,0,2, 22,9,1, 16,10,2)
    };
    int phase=(int)(tick&127)*64;
    for (int s=-1;s<=1;s+=2) {
        hull(v,node,COUNT(node),s*10,glass[2],GLASS2);
        plates(v,carapace,COUNT(carapace),s,2);
        int px=15,py=s*8,pz=4,bx=-22,bz=0;
        for (int j=0;j<3;j++) {
            int x=13-j*10, y=s*(17+7*j);
            int z=6+(shipSin(phase-j*680+s*320)*(2+j)>>8);
            int tail=-20-j*6,low=z-7+j;
            int pigment=RGB(6+j*2,17-j*3,16-j*2);
            surface(v,px,py,pz,x,y,z,tail,y,low,bx,py,bz,j==1?RGB(6,11,16):pigment);
            surface(v,px,py,pz,x,y,z,x-3,y,z+1,px-3,py,pz+1,RGB(27,20,16));
            surface(v,bx,py,bz,tail,y,low,tail+4,y,low+1,bx+4,py,bz+1,RGB(24,6,11));
            if (v->scale>150) {
                int bright=shipSin(phase*2-j*840)>>6;
                surface(v,px-6,py,pz,x-6,y,z,x-8,y,z,px-8,py,pz,RGB(8,26+bright,22));
                surface(v,px-9,py,pz,x-10,y,z,tail+8,y,low+3,bx+9,py,bz+3,RGB(16,4,11));
                surface(v,px-12,py,pz,x-13,y,z,x-15,y,z,px-14,py,pz,RGB(22,8,11));
            }
            px=x; py=y; pz=z; bx=tail; bz=low;
        }
        /* Delayed motion at the tips gives the two streamers a tailbeat. */
        int x=-22,y=s*7,z=1;
        for (int j=0;j<3;j++) {
            int nx=-28-j*6,ny=s*(8+3*j)+(shipSin(phase-j*780)>>6);
            int nz=(shipSin(phase+640-j*710)>>6);
            surface(v,x,y-2,z,nx,ny-1,nz,nx,ny+1,nz,x,y+2,z,j==2?RGB(15,30,22):RGB(25,10,13));
            x=nx; y=ny; z=nz;
        }
    }
}
#undef R
static void drawHull(int race,View v,unsigned frame) {
    static const Rib body[][7]={
        {{-30,0,0,4,3},{-23,0,1,8,6},{-14,0,0,10,8},{-3,0,0,11,7},
         {13,0,0,10,7},{26,0,0,6,3},{34,0,0,3,2}},
        {{-28,0,0,2,2},{-21,0,0,6,4},{-12,0,2,9,6},{0,0,3,11,7},
         {12,0,2,8,6},{23,0,1,4,4},{37,0,1,1,1}},
        {{-33,0,0,3,2},{-25,0,1,7,4},{-13,0,2,10,6},{0,0,3,12,8},
         {12,0,2,12,7},{24,0,0,8,4},{30,0,-2,1,1}}};
    static const Rib bridge[][5]={
        {{-9,0,7,4,1},{-5,0,8,6,5},{5,0,7,6,5},{12,0,6,5,4},{19,0,4,2,1}},
        {{-11,0,7,2,2},{-5,0,8,4,4},{3,0,9,5,4},{9,0,7,4,4},{16,0,4,1,1}},
        {{-15,0,7,1,1},{-6,0,8,4,4},{1,0,9,5,5},{8,0,8,4,3},{13,0,6,1,1}}};
    hull(&v,body[race],7,0,skin[race],SKIN0+race);
    hull(&v,bridge[race],5,0,glass[race],GLASS0+race);
    for (int j=0;j<2;j++) {
        int bx=-4+j*7,z=13;
        surface(&v,bx,-4,z,bx+1,-4,z,bx+1,4,z,bx,4,z,skin[race].belly);
    }
    if (!race) tender(&v,frame);
    else if (race==1) votive(&v,frame);
    else canticle(&v,frame);
}
#undef COUNT
static void drawShip(int race,int x,int y,int scale,int yaw,int tilt,unsigned frame) {
    View v={x,y,shipSin(yaw+2048),shipSin(yaw),scale,tilt,0};
    drawHull(race,v,frame);
}
void fleetShip(int race,unsigned frame) {
    /* A turntable camera for each silhouette. Thirty-two presentations
       per key hold the mast, crown and flexing wings in the same aperture
       as we cross the foreshortened bows and the much longer profiles. */
    static const short berth[3][16][2]={
        {{505,100},{472,98},{454,97},{452,99},{476,101},{532,102},{576,96},{600,86},
         {594,79},{570,79},{574,81},{600,81},{625,80},{613,86},{572,96},{535,101}},
        {{520,101},{490,98},{470,97},{465,98},{492,102},{550,105},{581,102},{568,96},
         {539,94},{511,95},{517,97},{536,98},{564,97},{607,97},{592,101},{560,105}},
        {{585,95},{574,91},{530,93},{516,96},{541,96},{570,97},{577,95},{545,88},
         {522,78},{521,76},{559,79},{557,79},{554,76},{552,81},{572,96},{600,103}}
    };
    hullArtInit();
    int t=(frame+416)&511, n=t>>5, q=t&31;
    const short *a=berth[race][n],*b=berth[race][(n+1)&15];
    int scale=(a[0]*(32-q)+b[0]*q)>>5, y=(a[1]*(32-q)+b[1]*q)>>5;
    drawShip(race,160,y,scale,1024+t*16,12+(shipSin(t*32)>>4),frame);
}
/* Reject a whole short segment if it intersects any painted clearance disc. */
static int chartBlocked(int x,int y,int u,int v) {
    int dx=u-x,dy=v-y,len=dx*dx+dy*dy;
    for (int i=0;i<=PORTS;i++) {
        int r=radius[i]+1, ex=fix[i].u-x,ey=fix[i].v-y;
        if ((ex < -r && ex-dx < -r) || (ex > r && ex-dx > r) ||
            (ey < -r && ey-dy < -r) || (ey > r && ey-dy > r)) continue;
        int dot=ex*dx+ey*dy;
        if (len && dot>0 && dot<len) {
            int cross=ex*dy-ey*dx;
            if (cross*cross<=r*r*len) return 1;
        } else {
            if (dot>0) { ex-=dx; ey-=dy; }
            if (ex*ex+ey*ey<=r*r) return 1;
        }
    }
    return 0;
}
static void linkPorts(int a,int b,int ink,unsigned packet) {
    Point p=fix[a],q=fix[b];
    for (int t=0;t<32;t+=2) {
        int x=p.u+(q.u-p.u)*t/32,y=p.v+(q.v-p.v)*t/32;
        int u=p.u+(q.u-p.u)*(t+1)/32,v=p.v+(q.v-p.v)*(t+1)/32;
        if (!chartBlocked(x,y,u,v)) {
            /* Only the selected course carries a running packet. Keep the
               other open roads readable, without eight competing beacons. */
            int c=ink;
            if (packet && (((packet>>2)-t)&31)<5) c=RGB(31,28,20);
            int du=(q.v-p.v>24 || q.v-p.v< -24), dv=!du;
            stroke(x+du,y+dv,u+du,v+dv,RGB(1,1,4),391);
            stroke(x,y,u,v,c,390);
            if (packet) stroke(x-du,y-dv,u-du,v-dv,c,390);
        }
    }
}
static void chartShip(int race,int x,int y,int scale,int yaw,unsigned frame) {
    /* Both ends of the approach and the enlarged pass fit between the mast
       and dispatch. The envelope includes the aureole, exhaust and wing tips. */
    int w=(46*scale+255)>>8, top=(47*scale+255)>>8, foot=(28*scale+255)>>8;
    if (x<2+w) x=2+w; else if (x>317-w) x=317-w;
    if (y<32+top) y=32+top; else if (y>149-foot) y=149-foot;
    drawShip(race,x,y,scale,yaw,36,frame);
}
/* Reject whole short segments at the painted discs and caption bands. */
static void astrolabeLine(int x,int y,int u,int v,int color) {
    if (x<1 || x>318 || u<1 || u>318 || y<32 || y>149 || v<32 || v>149) return;
    if (!chartBlocked(x,y,u,v)) {
        int dx=x==u?1:0,dy=1-dx;
        if (x+dx<=318 && y+dy<=149 && u+dx<=318 && v+dy<=149)
            stroke(x+dx,y+dy,u+dx,v+dy,RGB(1,1,3),365);
        stroke(x,y,u,v,color,360);
    }
}
static void astrolabe(int race,int target,unsigned frame) {
    Point p=fix[target];
    int r=radius[target]+5, phase=(int)(frame&255)*32;
    int open=portOpen(race,target);
    static const Uint16 fleetTint[3]={RGB(7,31,30),RGB(31,24,8),RGB(14,31,19)};
    int ink=open?fleetTint[race]:RGB(31,17,9);
    int light=open?RGB(31,31,27):RGB(31,26,15);
    /* Four bright optical arcs breathe out past the silhouette. Each
       faction retains its own survey jaws, lens points or echo wave. */
    int reach=r-1+(shipSin(phase*2)>>8);
    for (int n=0;n<4;n++) for (int i=0;i<4;i++) {
        int a=n*2048+i*114+phase, b=a+114;
        astrolabeLine(p.u+(shipSin(a+2048)*reach>>8),p.v+(shipSin(a)*reach>>8),
                      p.u+(shipSin(b+2048)*reach>>8),p.v+(shipSin(b)*reach>>8),
                      i==3?light:ink);
    }
    if (race==0) {
        /* Independent corner jaws and one moving vernier, like the head of
           the tender's optical survey bench. Leave the workpiece exposed. */
        int h=(r*4)/5;
        for (int sx=-1;sx<=1;sx+=2) for (int sy=-1;sy<=1;sy+=2) {
            int x=p.u+sx*h,y=p.v+sy*h;
            astrolabeLine(x-sx*7,y,x,y,light);
            astrolabeLine(x,y,x,y-sy*7,light);
            astrolabeLine(x-sx*4,y-sy,x-sx,y-sy,ink);
            astrolabeLine(x-sx,y-sy,x-sx,y-sy*4,ink);
        }
        int x=p.u+(shipSin(phase)*h>>8);
        astrolabeLine(x,p.v-r,x,p.v-r+2,light);
    } else if (race==1) {
        /* Separate gold leaf points, not a diamond through the reliquary. */
        int d=r+1+(shipSin(phase)>>7);
        for (int i=0;i<4;i++) {
            static const signed char normals[4][2]={{1,0},{0,-1},{-1,0},{0,1}};
            int nx=normals[i][0],ny=normals[i][1];
            int x=p.u+nx*d,y=p.v+ny*d;
            astrolabeLine(x-nx*4-ny*5,y-ny*4+nx*5,x,y,ink);
            astrolabeLine(x,y,x-nx*4+ny*5,y-ny*4-nx*5,light);
        }
    } else {
        /* Two successive sonar arrivals on either side of the specimen.
           The young, bright wave emerges inside its fading predecessor. */
        for (int echo=0;echo<2;echo++) {
            int age=((int)frame+echo*24)%48;
            int reach=r-2+age/8, spread=4+age/6;
            for (int side=-1;side<=1;side+=2) {
                int x=p.u+side*reach;
                astrolabeLine(x-side*3,p.v-spread,x,p.v-spread/2,age<24?light:ink);
                astrolabeLine(x,p.v-spread/2,x,p.v+spread/2,age<24?light:ink);
                astrolabeLine(x,p.v+spread/2,x-side*3,p.v+spread,age<24?light:ink);
            }
        }
    }
    /* Locked ports have paired bars rather than the open port's single
       radial pointers, so the state survives a monochrome display. */
    for (int side=-1;side<=1;side+=2) {
        int x=p.u+side*(r+2);
        astrolabeLine(x,p.v-3,x,p.v+3,ink);
        if (!open) astrolabeLine(x+side*3,p.v-3,x+side*3,p.v+3,ink);
    }
}
static void launchPlume(const View *v,int race,int length,unsigned tick);
/* Cubic easing in 8.8. Launch and recovery holds are exactly stationary
   at both ends, even when Start advances directly to the terminal sample. */
static int ease(int t,int duration) {
    if (t<=0) return 0;
    if (t>=duration) return 256;
    int q=t*256/duration;
    return (q*q*(768-2*q)+32768)>>16;
}
static void corridorShip(int race,int dock,int target,int travel,unsigned frame) {
    int t=travel,mirror=fix[target].u<fix[dock].u;
    if (t<0) t=0; else if (t>FLIGHT_FRAMES) t=FLIGHT_FRAMES;
    int approach=ease(t,45),roll=ease(t-27,50),dive=ease(t-66,FLIGHT_FRAMES-66);
    int lift=shipSin(t*4096/FLIGHT_FRAMES);
    /* Converge on the actual polar centre of NBG1, whichever way the
       route is read. A flat banking pass, procession and rising corkscrew. */
    int x=64+(85*approach+19*roll+20*dive)/256;
    int y=110-(12*approach+5*roll-6*dive)/256;
    int scale=145+(210*approach-28*roll-262*dive)/256;
    int yaw=-950+approach*4+roll-dive*9;
    int bank=-18+(lift>>2)-(roll>>3);
    if (race==1) {
        x-=lift/18; y-=lift/22;
        yaw=-1140+approach*7-roll*3-dive*7;
        bank=12+shipSin(roll*32)/8;
    } else if (race==2) {
        x+=lift/20; y+=shipSin(t*8192/FLIGHT_FRAMES)/31;
        yaw=-475+roll*2-dive*8;
        bank=shipSin(t*95)/4;
    }
    if (mirror) { x=376-x; yaw=4096-yaw; bank=-bank; }
    /* Bound the whole moving rig including both plumes. */
    int w=(66*scale+255)>>8,top=(42*scale+255)>>8,foot=(34*scale+255)>>8;
    if (x<1+w) x=1+w; else if (x>318-w) x=318-w;
    if (y<32+top) y=32+top; else if (y>149-foot) y=149-foot;
    View view={x,y,shipSin(yaw+2048),shipSin(yaw),scale,bank,0};
    launchPlume(&view,race,8+(lift>>5)+(dive>>5),frame);
    drawHull(race,view,frame);
}
static void chartLock(Point p,int size,int selected) {
    /* The same seven-pixel padlock is readable on each of the three
       palettes. Park it beside the lower limb to leave the centre clear. */
    int x=p.u+size-3,y=p.v+size-4;
    int ink=selected?RGB(31,23,10):RGB(19,21,23);
    for (int j=-2;j<=2;j++) stroke(x-4,y+j,x+4,y+j,RGB(2,2,5),348);
    stroke(x-2,y-1,x-2,y-4,ink,346);
    stroke(x+2,y-1,x+2,y-4,ink,346);
    stroke(x-1,y-5,x+1,y-5,ink,346);
    for (int j=-1;j<=1;j++) stroke(x-3,y+j,x+3,y+j,ink,346);
    stroke(x,y,x,y+1,RGB(2,2,5),345);
}
/* Each visited body has a berth clear of the neighboring silhouettes.
   The short pulsing tether always points back to the actual stop, even
   while the player is looking at a different destination. */
static const short mooring[3][8][2]={
    {{92,90},{93,89},{182,122},{91,94},{163,126},{263,53},{188,124},{269,128}},
    {{295,127},{175,61},{167,63},{292,88},{172,137},{136,62},{24,85},{94,123}},
    {{102,122},{106,118},{217,60},{28,51},{177,102},{230,68},{300,97},{236,65}}
};
static void dockedHull(int race,int dock,unsigned frame) {
    Point a=fix[dock];
    if (dock==ANCHORAGE) {
        chartShip(race,a.u+4,a.v-11,130,28*256,frame);
        return;
    }
    int u=mooring[race][dock][0],v=mooring[race][dock][1];
    for (int i=0;i<3;i++) {
        int k=39+(int)((frame/3+5*i)%15);
        int x=a.u+((u-a.u)*k>>6),y=a.v+((v-a.v)*k>>6);
        stroke(x,y,x,y+1,i?accent[race]:RGB(31,29,21),350);
    }
    chartShip(race,u,v,94,28*256,frame);
}
void plotRoute(int race,int dock,int target,int travel,unsigned frame) {
    static const unsigned char prev[PORTS]={ANCHORAGE,0,1,0,1,2,5,5};
    chartFixes(race);
    hullArtInit();
    if (travel>=0) { corridorShip(race,dock,target,travel,frame); return; }
    for(int i=0;i<PORTS;i++) {
        Point p=fix[i]; int r=radius[i]+2;
        int open=portOpen(race,i), selected=i==target;
        int ink=selected?(open?accent[race]:RGB(16,16,18)):
                         (open?RGB(12,23,24):RGB(10,12,15));
        linkPorts(prev[i],i,ink,selected && open ? frame+1 : 0);
        if (!open) chartLock(p,r-2,selected);
        if (logbook.cleared[race]&(1<<i)) {
            stroke(p.u-3,p.v+r+1,p.u,p.v+r+3,RGB(0,2,3),371);
            stroke(p.u,p.v+r+3,p.u+5,p.v+r-2,RGB(0,2,3),371);
            stroke(p.u-3,p.v+r,p.u,p.v+r+2,RGB(11,31,22),370);
            stroke(p.u,p.v+r+2,p.u+5,p.v+r-3,RGB(11,31,22),370);
        }
        if (i==target) astrolabe(race,target,frame);
    }
    dockedHull(race,dock,frame);
}

/* Clip at the near plane; VDP1 clips the projected geometry to the raster.
   Caption and HUD panels must be opaque and drawn over the cinematic. */
static int cineClamp(int n,int lo,int hi) {
    return n<lo?lo:n>hi?hi:n;
}
/* Canonical endpoint order makes a shared edge intersect identically in both
   traversal directions. Endpoints exactly on the plane are already inside. */
static Vertex cineNear(Vertex a,Vertex b) {
    Vertex p;
    if (a.z>b.z) { Vertex t=a; a=b; b=t; }
    p.x=a.x+(b.x-a.x)*(64-a.z)/(b.z-a.z);
    p.y=a.y+(b.y-a.y)*(64-a.z)/(b.z-a.z);
    p.z=64;
    return p;
}
static int camX,camY,camRoll;
/* All authored sheets project at 64..688 (the last deck ends at 88+4*150).
   The SH-2 can look up Q14 focal lengths directly instead of dividing per vertex. */
#define FOCUS(z) ((120<<14)/(z))
#define FOCUS4(z) FOCUS(z),FOCUS(z+1),FOCUS(z+2),FOCUS(z+3)
#define FOCUS16(z) FOCUS4(z),FOCUS4(z+4),FOCUS4(z+8),FOCUS4(z+12)
#define FOCUS64(z) FOCUS16(z),FOCUS16(z+16),FOCUS16(z+32),FOCUS16(z+48)
static const Uint16 cineFocal[]={FOCUS64(64),FOCUS64(128),FOCUS64(192),FOCUS64(256),
    FOCUS64(320),FOCUS64(384),FOCUS64(448),FOCUS64(512),FOCUS64(576),FOCUS64(640)};
#undef FOCUS64
#undef FOCUS16
#undef FOCUS4
#undef FOCUS
static Vertex cineProject(Vertex v) {
    int x=v.x+camX,y=v.y+camY,k=cineFocal[v.z-64];
    Vertex p={160+(((x*32-((y*camRoll)>>3))*k+(1<<18))>>19),
              105+(((y*32+((x*camRoll)>>3))*k+(1<<18))>>19),v.z};
    return p;
}
static int outside(Vertex a,Vertex b,Vertex c,Vertex d) {
    return (a.x<0 && b.x<0 && c.x<0 && d.x<0) ||
           (a.y<0 && b.y<0 && c.y<0 && d.y<0) ||
           (a.x>319 && b.x>319 && c.x>319 && d.x>319) ||
           (a.y>223 && b.y>223 && c.y>223 && d.y>223);
}
static Vertex rowPoint(Vertex a,Vertex b,int row,int rows) {
    Vertex p={a.x+(b.x-a.x)*row/rows,a.y+(b.y-a.y)*row/rows,a.z+(b.z-a.z)*row/rows};
    return p;
}
static void sheetBand(const Vertex *al,const Vertex *ar,const Vertex *br,const Vertex *bl,
                      int material,int first,int rows,int light) {
    int depth=cineClamp(160+(al->z+br->z)/4,1,510);
    Vertex a=cineProject(*al),b=cineProject(*ar),c=cineProject(*br),d=cineProject(*bl);
    if (outside(a,b,c,d) || !area(a,b,c,d)) return;
    int size=yardSize[material],clut=yardAddr[material];
    textured(a,b,c,d,clut+32+first*((size>>8)*4),clut,(size&0xff00)|rows,depth,edgeLight(light-3,light-6));
}
/* Textured faces are ruled strips: A/B share one depth, D/C the other.
   Crop in SOURCE rows, keeping left/right and winding even when A/B are
   behind the eye. The fractional boundary row gets its own one-row command;
   neither the photo nor its Gouraud edge is remapped onto a leftover fan. */
static void sheet(Vertex a,Vertex b,Vertex c,Vertex d,int texture,int color) {
    int h=yardSize[texture]&255,dz=c.z-a.z;
    if (a.z<64 && c.z<64) return;
    int light=texture>=PETAL?5+(color&31)/6:5+(color&31)/4;
    int first=0,end=h;
    Vertex da=d,cb=c,ab=a,bb=b;
    if (a.z<64 || c.z<64) {
        int num=(64-a.z)*h;
        int row=num/dz,partial=num%dz;
        Vertex left=cineNear(a,d),right=cineNear(b,c);
        if (a.z<64) {
            first=row+(partial!=0);
            ab=partial?rowPoint(a,d,first,h):left;
            bb=partial?rowPoint(b,c,first,h):right;
            if (partial) sheetBand(&left,&right,&bb,&ab,texture,row,1,light);
        } else {
            end=row;
            da=partial?rowPoint(a,d,end,h):left;
            cb=partial?rowPoint(b,c,end,h):right;
            if (partial) sheetBand(&da,&cb,&right,&left,texture,row,1,light);
        }
    }
    if (end<=first) return;
    /* Fixed material-space midpoint reduces affine swimming on long deck and
       throat surfaces. It does not move or appear/disappear at a camera LOD. */
    int mid=h/2;
    if ((dz>=90 || dz<=-90) && first<mid && end>mid) {
        Vertex l={(a.x+d.x)>>1,(a.y+d.y)>>1,(a.z+d.z)>>1};
        Vertex r={(b.x+c.x)>>1,(b.y+c.y)>>1,(b.z+c.z)>>1};
        sheetBand(&ab,&bb,&r,&l,texture,first,mid-first,light);
        ab=l;bb=r;first=mid;
    }
    sheetBand(&ab,&bb,&cb,&da,texture,first,end-first,light);
}
static void cineQuad(Vertex a,Vertex b,Vertex c,Vertex d,int color,int texture) {
    if (texture>=0) { sheet(a,b,c,d,texture,color); return; }
    Vertex in[4],out[6],p[6];
    int count=0;
    int depth=cineClamp(160+(a.z+b.z+c.z+d.z)/8,1,510);
    in[0]=a; in[1]=b; in[2]=c; in[3]=d;
    for (int i=0;i<4;i++) {
        Vertex u=in[i],v=in[(i+1)&3];
        if (u.z>=64) out[count++]=u;
        if ((u.z<64 && v.z>64) || (u.z>64 && v.z<64))
            out[count++]=cineNear(u,v);
    }
    if (count<3) return;
    for (int i=0;i<count;i++) p[i]=cineProject(out[i]);
    if (count==3) p[3]=p[2];
    if (!outside(p[0],p[1],p[2],p[3]) && area(p[0],p[1],p[2],p[3])) {
        face(p[0],p[1],p[2],p[3],color,depth);
    }
    for (int i=4;i<count;i++) if (area(p[0],p[i-1],p[i],p[i]))
        face(p[0],p[i-1],p[i],p[i],color,depth);
}
static Vertex cinePoint(int x,int y,int z) {
    Vertex p={x,y,z}; return p;
}
/* The travelling dock lights and recovery sparks share the same
   perspective as the girders. Keep specks off the near plane and cap
   their size, so a close fly-through cannot fill a whole frame. */
static void glint(int x,int y,int r,int ink,int depth) {
    stroke(x-r,y,x+r,y,ink,depth);
    if (r>1) stroke(x,y-r+1,x,y+r-1,ink,depth);
}
#include "world.inc"
static void beacon(int x,int y,int z,int reach,int ink) {
    if (z<64 || z>688) return;
    Vertex p=cineProject(cinePoint(x,y,z));
    if (p.x>2 && p.x<317 && p.y>26 && p.y<183)
        glint(p.x,p.y,1+((reach*cineFocal[z-64])>>14),ink,158+(z>>1));
}
#define P(x,y,z) (Vertex){x,y,z}
static void slipSection(int z,unsigned tick,int section) {
    int far=z+150;
    int metal=RGB(6,9,12),edge=RGB(10,16,19);
    int hot=(tick/4+section)%5;
    /* Substantial work platforms, dark undercut and suspended box truss. */
    for (int s=-1;s<=1;s+=2) {
        int inner=s*89,outer=s*178;
        cineQuad(P(inner,41,far),P(outer,41,far),P(outer,41,z),P(inner,41,z),metal,DECK);
        cineQuad(P(inner,41,far),P(inner,66,far),P(inner,66,z),P(inner,41,z),edge,GIRDER);
        cineQuad(P(s*109,-44,z),P(s*109,40,z),P(s*109,40,far),P(s*109,-44,far),
                 RGB(5,8,15),GALLERY);
        cineQuad(P(s*92,-42,z),P(s*109,-46,z),P(s*109,40,z),P(s*92,36,z),
                 RGB(11,15,18),-1);
        cineQuad(P(s*92,-42,z),P(s*92,36,z),P(s*92,39,z+20),P(s*92,-45,z+20),
                 RGB(4,7,10),-1);
        cineQuad(P(s*95,-22,z-1),P(s*108,-24,z-1),P(s*108,-6,z-1),P(s*95,-5,z-1),
                 hot?RGB(22,9,3):RGB(31,18,4),-1);
        cineQuad(P(s*93,-41,z),P(s*70,-63,z),P(s*70,-63,far),P(s*93,-41,far),
                 RGB(7,9,16),GIRDER);
        /* A descending light runs across each gantry as the rail energises. */
        int height=-34+((tick*2+section*13)&63);
        beacon(s*94,height,z-3,2,tick<22?RGB(31,15,4):RGB(18,30,31));
        for (int j=0;j<2;j++) {
            int lamp=z+32+j*68;
            int glow=hot==j?RGB(27,31,28):RGB(4,14,17);
            cineQuad(P(s*92,39,lamp),P(s*106,39,lamp),P(s*106,39,lamp+18),P(s*92,39,lamp+18),
                     glow,-1);
        }
    }
    cineQuad(P(-91,-67,z),P(91,-67,z),P(91,-52,z),P(-91,-52,z),edge,GIRDER);
    cineQuad(P(-91,-67,z),P(-78,-77,z+12),P(78,-77,z+12),P(91,-67,z),metal,-1);
    cineQuad(P(-74,-53,z-1),P(74,-53,z-1),P(74,-51,z-1),P(-74,-51,z-1),
             hot==1?RGB(24,31,31):RGB(5,17,18),-1);
    if (section==1 || section==3)
        cineQuad(P(-18,-65,z-3),P(18,-65,z-3),P(18,-51,z-3),P(-18,-51,z-3),
                 RGB(21,20,17),BAY_MARK);
}
/* Black Iris recovery. Offset the release of individual keys along the
   hairline fracture, then tumble each section independently. q/r and s/p
   always remain equal-depth pairs for near-clipped VDP1 texture rows. */
static void irisRing(int z,int ring,unsigned tick) {
    int t=(int)tick;
    for (int i=0;i<12;i++) {
        int age=t-31-ring*7-((i*5)&15);
        int open=ease(age,52),roll=(i&1)?open:-open;
        int spin=(ring&1?-1:1)*(t*(13+ring*5))+ring*689;
        int a=i*8192/12+spin+roll;
        int b=(i+1)*8192/12+spin+roll-(open>>1);
        int tilt=(shipSin(t*86+i*765+ring*812)*open)>>11;
        int spread=(open*(3+i%3))>>3;
        int inner=80+spread,outer=118+spread;
        int ca=shipSin(a+2048),sa=shipSin(a),cb=shipSin(b+2048),sb=shipSin(b);
        int light=(1024-ca-cb-sa-sb)>>8;
        Vertex p=cinePoint(ca*inner/256,sa*inner/256,z-tilt);
        Vertex q=cinePoint(ca*outer/256,sa*outer/256,z+tilt);
        Vertex r=cinePoint(cb*outer/256,sb*outer/256,z+tilt);
        Vertex s=cinePoint(cb*inner/256,sb*inner/256,z-tilt);
        cineQuad(q,r,s,p,RGB(7+light*3,7+light,9+light),PETAL);
        Vertex u=cinePoint(ca*(inner+4)/256,sa*(inner+4)/256,z+23-tilt);
        Vertex v=cinePoint(cb*(inner+4)/256,sb*(inner+4)/256,z+23-tilt);
        int flare=age>=0 && age<22;
        cineQuad(p,s,v,u,flare?RGB(31,21,7):RGB(17+light,5+light,3),-1);
        if (open) {
            Vertex w=cinePoint(ca*(outer-4)/256,sa*(outer-4)/256,z+23+tilt);
            cineQuad(p,q,w,u,RGB(8,4,8),-1);
            beacon(p.x,p.y,z-tilt-1,flare?4:1,flare?RGB(31,30,21):RGB(31,11,3));
        }
    }
}
static void shrapnel(int tick) {
    for (int i=0;i<30;i++) {
        int age=tick-31-(i*13%59);
        if (age<0 || age>59) continue;
        int a=i*2917+age*(i%2?7:-11);
        int r=43+age*(1+(i&3)),z=388-age*5;
        int dx=shipSin(a+2048),dy=shipSin(a);
        int len=3+(age>>2);
        Vertex p=cineProject(P(dx*r/256,dy*r/256,z));
        Vertex q=cineProject(P(dx*(r+len)/256,dy*(r+len)/256,z));
        int ink=i&1?RGB(31,20,7):RGB(24,7,5);
        stroke(p.x,p.y,q.x,q.y,ink,160+z/2);
        if (!(i&3)) glint(q.x,q.y,2,RGB(31,27,15),159+z/2);
    }
}
/* The flight deck is solid under the aircraft. The two catapult jaws part
   before the camera accelerates; their light runs toward the bay opening. */
static void launchDeck(int z,int section,unsigned tick) {
    if (z+150<64) return;
    slipSection(z,tick,section);
    int far=z+150;
    for (int s=-1;s<=1;s+=2) {
        cineQuad(cinePoint(0,45,far),cinePoint(s*94,45,far),
                 cinePoint(s*94,45,z),cinePoint(0,45,z),RGB(6,9,11),DECK);
        int rail=s*24;
        cineQuad(cinePoint(rail,44,z),cinePoint(rail,44,far),
                 cinePoint(rail+s*3,44,far),cinePoint(rail+s*3,44,z),
                 tick<22?RGB(21,12,4):RGB(8,21,22),-1);
        int lamp=z+((tick*5+section*31)&63);
        cineQuad(cinePoint(rail,43,lamp),cinePoint(rail,43,lamp+21),
                 cinePoint(rail+s*3,43,lamp+21),cinePoint(rail+s*3,43,lamp),
                 tick<22?RGB(31,20,5):RGB(22,31,30),-1);
    }
}
static void bayDoors(unsigned tick) {
    int gap=ease((int)tick-7,32)>>1;
    if (gap>115) return;
    for (int s=-1;s<=1;s+=2) {
        int edge=s*gap,far=s*130,z=310;
        cineQuad(cinePoint(edge,-65,z),cinePoint(far,-65,z),
                 cinePoint(far,44,z),cinePoint(edge,44,z),RGB(5,8,12),GALLERY);
        cineQuad(cinePoint(edge,-65,z-1),cinePoint(edge+s*4,-65,z-1),
                 cinePoint(edge+s*4,44,z-1),cinePoint(edge,44,z-1),RGB(30,19,6),-1);
    }
}
static void launchPlume(const View *v,int race,int length,unsigned tick) {
    static const Uint16 shell[]={RGB(5,13,24),RGB(19,8,5),RGB(14,4,16)};
    static const Uint16 glow[]={RGB(5,26,30),RGB(31,19,5),RGB(30,9,18)};
    static const Uint16 hot[]={RGB(23,31,31),RGB(31,29,19),RGB(31,23,15)};
    for (int s=-1;s<=1;s+=2) {
        int x=race==0?-32:race==1?-26:-23;
        int y=s*(race==2?8:18),z=race==1?1:0;
        int flutter=shipSin((int)(tick&31)*256+s*768)>>7;
        int tip=x-length-2+flutter;
        int curl=race==2?shipSin((int)(tick&127)*64+s*512)>>6:0;
        int waist=(tip*2+x)/3;
        /* A cruciform cross-section keeps both flares visible through the
           bank. The two outer sheets and the hot core do not share a plane. */
        surface(v,x,y-4,z,x,y+4,z,waist,y+2,z+curl,tip,y,z+curl,shell[race]);
        surface(v,x,y,z+4,x,y,z-3,waist,y,z-2+curl,tip,y,z+curl,glow[race]);
        surface(v,x,y-3,z+1,x,y+3,z+1,waist,y+1,z+curl,waist,y-1,z+curl,glow[race]);
        surface(v,x-1,y-2,z+2,x-1,y+2,z+2,x-length/2,y,z+1,x-length/2,y,z+1,hot[race]);
        if (length>11) {
            Vertex a=projectShip(v,x-1,y,z+2),b=projectShip(v,waist,y,z+curl);
            stroke(a.x,a.y,b.x,b.y,hot[race],258-(a.z+b.z)/4);
        }
    }
}
static void launchCraft(int race,int x,int y,int scale,int yaw,int tilt,int power,unsigned tick) {
    View view={x,y,shipSin(yaw+2048),shipSin(yaw),scale,tilt,216};
    if (power) launchPlume(&view,race,power,tick);
    drawHull(race,view,tick);
}

/* Totality: a real patrol crosses the painted canyon under the eclipse.
   Race and direction change only out of frame; the prompt never moves. */
void openingPatrol(unsigned tick) {
    unsigned clock=tick+155, pass=clock>>9, u=clock&511;
    int race=pass%3, x=(pass&1)?415-(int)u:(int)u-96;
    for (int i=0;i<3;i++) {
        int a=((int)(tick&1023)*8+i*2671)&8191;
        int dx=shipSin(a+2048),dy=shipSin(a);
        int sx=258+((44*dx+128)>>8), sy=64+((44*dy+128)>>8);
        stroke(sx,sy,sx-(dy>>7),sy+(dx>>7),RGB(31,25,16),501);
        if (!i && (tick&127)<48) {
            int r=4-(int)((tick&63)/12);
            glint(sx,sy,r,RGB(31,29,19),500);
        }
    }
    for (int i=0;i<17;i++) {
        int q=(tick+53*i)&255;
        if (q>=32) continue;
        int u=(47*i+71)%310+5,v=(67*i+34)%79+7;
        if (u>202 && (u-258)*(u-258)+(v-64)*(v-64)<2304) continue;
        int n=q<16?q:31-q;
        glint(u,v,n/7,RGB(4+n,5+n,12+n),507);
    }
    if (x < -52 || x > 372) return;
    int bank=shipSin((int)(tick&255)*32), rise=shipSin((int)u*16);
    int y=140-(x>>5)+(rise>>6), yaw=(pass&1)?4224:96;
    hullArtInit();
    /* The rising near nacelle shows the bank from the ground, rather than
       sliding a pre-rendered profile over the matte. */
    launchCraft(race,x,y,212+(rise>>4),yaw+(bank>>1),48+(bank>>1),
                12+(shipSin((int)(tick&31)*256)>>7),tick);
}
/* One world-space installation, not an enlargement of a fleet ship. All
   exterior surfaces sort in a band behind the departing courier. */
static void clad(const View *v,int material,Vertex a,Vertex b,Vertex c,Vertex d) {
    a=projectShip(v,a.x,a.y,a.z); b=projectShip(v,b.x,b.y,b.z);
    c=projectShip(v,c.x,c.y,c.z); d=projectShip(v,d.x,d.y,d.z);
    int addr=yardAddr[material];
    textured(a,b,c,d,addr+32,addr,yardSize[material],
             260-(a.z+b.z+c.z+d.z)/8,edgeLight(4,2));
}
static View component(const View *v,int x,int y,int z) {
    int cross=x*v->sn+y*v->cs,up=z*256+y*v->bank;
    View q=*v;
    q.originX+=(x*v->cs-y*v->sn)*v->scale;
    q.originY+=(cross-2*up)*v->scale;
    q.originZ+=cross+up;
    return q;
}
#include "court_yard.inc"
#include "choir_yard.inc"
static void unionCarrier(int t,unsigned tick) {
    static const Rib keel[]={{-92,0,-3,14,6},{-83,0,-4,23,13},{-51,0,-5,25,15},
        {8,0,-4,27,14},{62,0,-4,22,11},{88,0,-1,13,6},{94,0,-1,5,3}};
    static const Rib boom[]={{-86,0,4,5,5},{-72,0,4,9,6},{-38,0,4,8,6},
        {23,0,4,7,6},{75,0,5,5,4},{102,0,6,2,2}};
    static const Rib tower[]={{-68,0,14,5,4},{-57,0,16,11,10},{-30,0,17,9,10},
        {-17,0,15,7,5},{-11,0,13,4,2}};
    static const Rib bridge[]={{-58,0,27,7,2},{-54,0,28,11,5},{-39,0,28,10,4},{-31,0,27,4,2}};
    int u=ease(t,SORTIE_FRAMES-SORTIE_CLEAR-1),e=u*u>>8;
    int yaw=-508-(u*5>>1),scale=292-(u>>3);
    View v={160-u/10,114-u/36,shipSin(yaw+2048),shipSin(yaw),scale,18+(u>>4),-280};
    hull(&v,keel,7,0,engine,ENGINE);
    hull(&v,tower,5,-14,skin[0],SKIN0); hull(&v,bridge,4,-14,glass[0],GLASS0);
    for (int s=-1;s<=1;s+=2) {
        hull(&v,boom,6,s*24,engine,ENGINE);
        for (int j=0;j<3;j++) {
            int a=-70+46*j,b=a+46;
            clad(&v,DECK,P(a,2*s,11),P(b,2*s,11),P(b,20*s,11),P(a,20*s,11));
            clad(&v,GALLERY,P(a,31*s,8),P(b,31*s,8),P(b,31*s,-3),P(a,31*s,-3));
            int y=s*33;
            surface(&v,a,y,6,a+8,y,6,a+8,y,4,a,y,4,RGB(31,14,5));
        }
        /* The orange optical baseline ends at a wing-mounted collector.
           Turn its four large panels away from the departure corridor. */
        surface(&v,-66,s*4,12,74,s*4,12,77,s*6,12,-66,s*6,12,RGB(26,18,8));
        int fold=shipSin(t*16+256)>>5;
        for (int j=0;j<4;j++) {
            int bx=-67+j*16;
            int w=j<3?49:43,z=5+fold-j*2;
            clad(&v,GIRDER,P(bx,s*25,4),P(bx+13,s*25,4),P(bx+6,s*w,z),P(bx-7,s*w,z));
            surface(&v,bx-7,s*w,z,bx+6,s*w,z,bx+6,s*w,z-3,bx-7,s*w,z-3,RGB(18,15,11));
        }
        surface(&v,-86,s*19,4,-87,s*29,4,-98,s*25,3,-105,s*24,3,RGB(5,20,25));
        for (int j=0;j<8;j++) {
            Vertex a=projectShip(&v,-61+j*18,s*10,14);
            int lit=((j-(t>>2))&7)<2;
            glint(a.x,a.y,lit?2:1,lit?RGB(23,31,31):RGB(7,16,18),259-a.z/2);
        }
    }
    clad(&v,BAY_MARK,P(28,33,8),P(57,31,8),P(57,31,-3),P(28,33,-3));
    clad(&v,GIRDER,P(-56,-3,25),P(-30,-3,25),P(-30,-3,21),P(-56,-3,21));
    /* Two distinct instruments on the command island. */
    surface(&v,-70,-16,16,-65,-16,36,-64,-16,36,-65,-16,16,RGB(12,17,19));
    surface(&v,-74,-16,31,-59,-16,31,-59,-16,32,-74,-16,32,RGB(19,23,21));
    surface(&v,-53,-14,30,-51,-14,45,-49,-14,45,-49,-14,30,RGB(16,21,22));
    int a=shipSin(t*110)>>5,b=shipSin(t*110+2048)>>5;
    clad(&v,GIRDER,P(-51-a,-14-b,42),P(-51+a,-14+b,42),P(-51+a,-14+b,47),P(-51-a,-14-b,47));
    Vertex lamp=projectShip(&v,-65,-16,37);
    glint(lamp.x,lamp.y,1+((t>>3)&1),RGB(31,14,5),257-lamp.z/2);
    /* A low pass over the optical deck breaks away hard to starboard. */
    int x=139+(98*u>>8),y=105-(34*u>>8)-shipSin(u*16)/14;
    launchCraft(0,x,y,155+(213*e>>8),-990+u*3,-20+shipSin(u*22)/3,12+(u>>4),tick);
}
#undef P
static void departure(int race,int t) {
    if (t>=SORTIE_CLEAR) {
        int shot=t-SORTIE_CLEAR;
        if (!race) unionCarrier(shot,t);
        else if (race==1) courtCarrier(shot,t);
        else choirCarrier(shot,t);
        return;
    }
    if (race==1) { courtBerth(t); return; }
    if (race==2) { choirBerth(t); return; }
    /* The two movements have different focal distances. The opening dolly
       tracks the seated craft, the second races the disappearing catapult. */
    int burn=t>SORTIE_RELEASE?t-SORTIE_RELEASE:0;
    int lift=ease(t,SORTIE_RELEASE),run=ease(burn,SORTIE_CLEAR-SORTIE_RELEASE-1);
    int travel=(lift>>3)+burn*burn/6;
    camX=-24+(lift>>4)+(run>>4);
    camY=10-(lift>>6)-(run>>5);
    camRoll=-15+(lift>>4)+shipSin(run*20)/14;
    for (int i=-1;i<4;i++) launchDeck(88+i*150-travel,i+1,t);
    if (!burn) bayDoors(t);
    int yaw=465-lift*4-run*5;
    int scale=654-(lift>>2)-(run*3>>1),y=112-(lift>>5)-(run>>4);
    int x=132+(lift>>4)+(run>>3);
    launchCraft(race,x,y,scale,yaw,8+shipSin(run*18)/3,
                t>=20?5+(lift>>5)+(run>>4):0,t);
    if (t<SORTIE_RELEASE) {
        /* The hinged cuffs retract before the pistons swing out. They
           pass in front of the nacelles at the start of the tracking shot. */
        int r=ease(t-9,29);
        for (int s=-1;s<=1;s+=2) {
            int px=132+s*(47+(r>>2)),py=129+(r>>3);
            Vertex a={px+s*4,py+23,0},b={px+s*15,py+23,0};
            Vertex c={px+s*5,py,0},d={px-s*4,py,0};
            face(a,b,c,d,RGB(9,12,15),116);
            face(d,c,(Vertex){px+s*3,py-11,0},(Vertex){px-s*8,py-7,0},RGB(30,13,4),115);
            stroke(px+s*6,py+19,px,py+2,RGB(24,24,21),114);
            stroke(px-s*2,py-5,px+s*1,py-5,t<20?RGB(31,25,9):RGB(15,31,28),113);
            stroke(px+s*3,py+23,px+s*21,py+23,RGB(17,17,15),113);
        }
    }
}
void cinematic(int race,int scene,unsigned tick) {
    unsigned last=(scene?CINE_FRAMES:SORTIE_FRAMES)-1;
    if (tick>last) tick=last;
    hullArtInit();
    if (!scene) {
        departure(race,(int)tick);
    } else {
        int t=(int)tick,align=ease(t,45),escape=ease(t-34,65),clear=ease(t-86,63);
        int shake=(shipSin(escape*16)>>5);
        camX=shipSin(t*41)/12+shipSin(t*637)*shake/256;
        camY=shipSin(t*26)/21+shipSin(t*457)*shake/256;
        camRoll=-13+(align>>4)+shipSin(escape*19)/6;
        for (int i=0;i<3;i++) {
            int z=248+i*153-t*t/28;
            if (z+56>=64) irisRing(z,i,tick);
        }
        shrapnel(t);
        /* Start inside the front rim, roll past the failing section and
           clear it in a close broadside before pulling away into orbit. */
        int x=157-(align>>3)+(escape>>2)+(clear>>3);
        int y=106+(align>>4)-(escape>>5)-(clear>>3);
        int scale=151+(align>>2)+(escape*5>>2)-(clear*5>>3);
        int yaw=1940-align*2-escape*4-clear*(race==2?5:3);
        int bank=shipSin(align*18)/7+shipSin(escape*23)/(race==1?4:3);
        View craft={x,y,shipSin(yaw+2048),shipSin(yaw),scale,bank,-68+align/2+escape/2};
        launchPlume(&craft,race,9+(escape>>4),tick);
        drawHull(race,craft,tick);
    }
}

/* The central window spans the three paintings' common clear aperture.
   Each star uses one radial path. It grows a tail as the drive charges.
   Far halves of the two orbital sweeps sort behind the live globe. */
void transitBridge(int race,unsigned tick) {
    static const Uint16 base[3]={RGB(5,14,18),RGB(14,10,19),RGB(4,15,13)};
    static const Uint16 tint[3]={RGB(14,30,31),RGB(31,25,13),RGB(12,31,20)};
    int t=(int)tick, charge=cineClamp(t-75,0,70);
    unsigned seed=221+race;
    for (int i=0;i<84;i++) {
        seed=seed*1664525u+1013904223u;
        int a=seed>>19, q=((seed>>7)+t*(1+(i&1))+charge*charge/6)&255;
        int dx=shipSin(a+2048), dy=shipSin(a);
        int r=10+((q*q*57)>>16);
        int u=r-1-((r*(charge+5))>>8);
        int x=160+((dx*r)>>8), y=100+((dy*r*3)>>10);
        if (x<96 || x>222) continue;
        stroke(x,y,160+((dx*u)>>8),100+((dy*u*3)>>10),
               q>170 && (i%4)==1?tint[race]:base[race],452);
    }
    if (t>=119) return;
    int orbit=15+(ease(t,36)*39>>8)-(ease(t-95,24)*48>>8);
    for (int r=0;r<2;r++) for (int i=0;i<32;i++) {
        int a=(i*256+(r?-t:t)*22)&8191;
        int q=a+216;
        int x=orbit*shipSin(a+2048)>>8, u=orbit*shipSin(q+2048)>>8;
        int y=(orbit*shipSin(a)>>10)+(r?x:-x)/3;
        int v=(orbit*shipSin(q)>>10)+(r?u:-u)/3;
        stroke(160+x,100+y,160+u,100+v,i%8?base[race]:tint[race],a<4096?238:386);
        if (i==16) glint(160+x,100+y,2,tint[race],a<4096?235:385);
    }
}
/* Invert the isometric projection for a point in the hull's rotating
   ground silhouette. Each vertex then samples its own terrain height. */
static Vertex landingFoot(const View *ship,int u,int v,int x,int y) {
    int a=(ship->cs+ship->sn)*ship->scale;
    int b=(ship->cs-ship->sn)*ship->scale;
    Point p=project(u+((a*x+b*y+65536)>>17),v+((a*y-b*x+65536)>>17),1);
    return (Vertex){p.u,p.v,0};
}
static void landingShadow(const View *ship,int race,int u,int v) {
    static const signed char profile[3][3][8]={
        {{-27,-8,16,-9,34,0,-28,3},{-31,14,11,14,16,18,-31,23},{-22,5,14,4,0,18,-23,18}},
        {{-27,-5,14,-7,37,0,-26,3},{-26,16,30,13,13,23,-20,23},{-20,5,12,4,-6,22,-22,18}},
        {{-30,-6,12,-10,29,0,-26,4},{-16,7,13,7,-6,31,-30,31},{-25,5,14,6,5,22,-22,17}}
    };
    for (int s=-1;s<=1;s+=2) for (int i=0;i<3;i++) {
        const signed char *q=profile[race][i];
        Vertex p[4];
        for (int j=0;j<4;j++) p[j]=landingFoot(ship,u,v,q[2*j],s*q[2*j+1]);
        face(p[0],p[1],p[2],p[3],PLANET_GLASS_SHADOW,470);
    }
}
static void downwash(const View *ship,int race,int u,int v,int t) {
    /* Two fan wakes, an expanding crown and spiralling broken crescents. */
    for (int j=0;j<10;j++) {
        int age=(t+j*9)%34;
        if (age>t || t-age>49) continue;
        int a=j*8192/10+(race==2?t*33:0);
        int r=14+age,w=age<21?3:1;
        if (!race) a=(j&1?2048:-2048)+(j-5)*130;
        int x=shipSin(a+2048),y=shipSin(a);
        int dx=shipSin(a+2550),dy=shipSin(a+502);
        Vertex p=landingFoot(ship,u,v,x*r/256,y*r/256);
        Vertex q=landingFoot(ship,u,v,dx*r/256,dy*r/256);
        Vertex m=landingFoot(ship,u,v,dx*(r+w)/256,dy*(r+w)/256);
        Vertex n=landingFoot(ship,u,v,x*(r+w)/256,y*(r+w)/256);
        face(p,q,m,n,PLANET_GLASS_WAKE,460);
    }
}
void transitLanding(int race,int u,int v,unsigned tick) {
    int t=tick>LANDING_FRAMES?LANDING_FRAMES:(int)tick;
    int cross=256-ease(t,106),drop=256-ease(t-14,123);
    int sway=shipSin(cross*16);
    int x=u-(cross*103>>8),y=v+(cross>>3);
    if (race==1) y-=sway>>4;
    if (race==2) y+=shipSin(cross*32)>>4;
    int yaw=-512+(race==1?cross*4:race==2?-cross*2:-cross);
    int bank=12+(race==2?shipSin(cross*33)/4:sway/7);
    int height=(drop*72>>8)+shipSin(drop*16)/33;
    Point p=project(x,y,0);
    View ship={p.u,p.v-height-12,shipSin(yaw+2048),shipSin(yaw),240-(drop>>2),bank,0};
    landingShadow(&ship,race,x+(height>>3),y);
    if (t>=67 && t<LANDING_FRAMES) downwash(&ship,race,x,y,t-67);
    hullArtInit();
    if (t<93) launchPlume(&ship,race,4+(cross>>4),t);
    drawHull(race,ship,t);
}
void transitReveal(int race,unsigned tick) {
    int t=tick>REVEAL_FRAMES?REVEAL_FRAMES:(int)tick;
    int left=REVEAL_FRAMES-t;
    int amount=left*left;
    if (!left) {
        slScrPosNbg0(0,0);
        slScrWindowModeNbg0(0);
        return;
    }
    slScrWindowModeNbg0(win0_IN);
    if (race==0) {
        int x=319*amount/(REVEAL_FRAMES*REVEAL_FRAMES);
        slScrPosNbg0(((512-x)&511)*65536,0);
        slScrWindow0(x,0,319,223);
        stroke(x,0,x,223,RGB(23,16,7),99);
    } else if (race==1) {
        int x=159*amount/(REVEAL_FRAMES*REVEAL_FRAMES);
        int y=20*amount/(REVEAL_FRAMES*REVEAL_FRAMES);
        slScrPosNbg0(0,((256-y)&255)*65536);
        slScrWindow0(x,y,319-x,223);
        stroke(x,30,x/2,112,RGB(24,20,12),99);
        stroke(x/2,112,x,190,RGB(24,20,12),99);
        stroke(319-x,30,319-x/2,112,RGB(24,20,12),99);
        stroke(319-x/2,112,319-x,190,RGB(24,20,12),99);
    } else {
        int x=319*amount/(REVEAL_FRAMES*REVEAL_FRAMES);
        slScrPosNbg0(x*65536,0);
        slScrWindow0(0,0,319-x,223);
        for (int i=0;i<6;i++) {
            int y=20+i*37, reach=(left*(i%3+2))/3;
            stroke(319-x,y,319-x-reach,y+12,RGB(12,22,14),99);
        }
    }
}
