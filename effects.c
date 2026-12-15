#include "chassis_art.h"
#include "sound.h"

/* Shared flight cels followed by twelve impact cels per fleet. */
#define FX_BASE 0x76000
#define FX_CLUTS 96
enum { FX_FLIGHT_FRAMES=7, FX_FLEET_FRAMES=12,
       FX_BYTES=FX_CLUTS+(FX_FLIGHT_FRAMES+3*FX_FLEET_FRAMES)*128 };
typedef char EffectFits[(FX_BASE+FX_BYTES<=0x77c20)?1:-1];
extern const Uint32 ordnanceAtlas[FX_BYTES/4];
enum { CHARGE_BASE=0x67000, CHARGE_ARCS=4, CHARGE_RINGS=3,
       CHARGE_BYTES=32+CHARGE_ARCS*128+CHARGE_RINGS*288 };
typedef char ChargeBounds[(CHARGE_BASE+CHARGE_BYTES<=0x67580)?1:-1];
enum { STREAK_BASE=0x74be0, STREAK_BYTES=8*128 };
typedef char StreakBounds[(STREAK_BASE+STREAK_BYTES<=0x75000)?1:-1];
typedef char FixedPointFlight[(BOLT_TICKS==8)?1:-1];
extern const Uint32 streakAtlas[STREAK_BYTES/4];
extern const Uint32 chargeAtlas[CHARGE_BYTES/4];
#define LIMIT 64
enum { TRACER, DUAL, LANCE, RESONANCE, COIL_A, COIL_B, GLOB,
       CORE, FRONT, DEBRIS_A, DEBRIS_B, SUPPORT, IGNITE, FLASH, SHOCK,
       PLUME, SHRED, EMBERS, ASH };
enum { TRAVEL, BLAST, MOTE, AURA, ARC, BARRIER, SWEEP };
typedef struct {
    /* 1/16 world units: even the 1080-unit expedition fits in a short. */
    short u,v,du,dv;
    unsigned char type, race, frame, age, life, size, active, height;
    signed char dirX, dirY;
} Effect;
static Effect effects[LIMIT];
static short hp[2][MAX_UNITS], wall[2][2], base[2];
static unsigned char previousShield[2][MAX_UNITS];
static struct {short u,v;} previousPosition[2][MAX_UNITS];
static int oldCount[2], oldWave, shotDelay, deathDelay, releasing;
/* Tactical inlays end before the scar bank; rival CLUTs start at 0x7c000. */
enum { SCAR_BASE=0x7b500, SCAR_CLUT=32, SCAR_IMAGE=256, SCAR_IMAGES=9,
       SCAR_END=SCAR_BASE+SCAR_CLUT+SCAR_IMAGES*SCAR_IMAGE,
       SCAR_LIMIT=40, SCAR_COLS=34, SCAR_ROWS=6 };
typedef char ScarVramBounds[(SCAR_BASE>=0x77c20+7200 &&
                             SCAR_BASE%32==0 && SCAR_END==PLANET_LIGHT_BASE)?1:-1];
typedef struct {
    short u,v;
    unsigned char next,radius,depth;
} Scar;
static Scar scars[SCAR_LIMIT];
/* Index plus one; zero terminates a bucket chain. Cells are 32 world units. */
static unsigned char scarCells[SCAR_COLS*SCAR_ROWS], scarCount, scarReplace;
extern const unsigned char impactBasins[];

static int scarCell(int u,int v) {
    if (u<0 || v<0 || u>=SCAR_COLS*32 || v>=SCAR_ROWS*32) return -1;
    return (v>>5)*SCAR_COLS+(u>>5);
}

static void scarImpact(Point p,int force) {
    int cell=scarCell(p.u,p.v), radius=force==2?17:force?12:7;
    int cx=p.u>>5, cy=p.v>>5;
    if (cell<0) return;
    /* Consolidate repeated hits instead of rapidly evicting an active site. */
    for (int y=cy-1;y<=cy+1;y++) for (int x=cx-1;x<=cx+1;x++) {
        if (x<0 || x>=SCAR_COLS || y<0 || y>=SCAR_ROWS) continue;
        for (int n=scarCells[y*SCAR_COLS+x];n;n=scars[n-1].next) {
            Scar *s=&scars[n-1];
            int du=p.u-s->u,dv=p.v-s->v;
            if (du*du+dv*dv<=36) {
                if (s->radius<radius) s->radius=radius;
                if (s->depth<4) {
                    s->depth++;
                    if (s->radius<17) s->radius++;
                }
                return;
            }
        }
    }
    int index;
    if (scarCount<SCAR_LIMIT) index=scarCount++;
    else {
        index=scarReplace;
        if (++scarReplace==SCAR_LIMIT) scarReplace=0;
        Scar *old=&scars[index];
        int previous=scarCell(old->u,old->v);
        unsigned char *link=&scarCells[previous];
        while (*link && *link!=index+1) link=&scars[*link-1].next;
        if (*link) *link=old->next;
    }
    Scar *s=&scars[index];
    s->u=p.u; s->v=p.v; s->radius=radius; s->depth=force+1;
    s->next=scarCells[cell]; scarCells[cell]=index+1;
}

int terrainDent(int u,int v) {
    if (!scarCount || scarCell(u,v)<0) return 0;
    int dent=0,lo=(u-17)>>5,hi=(u+17)>>5,top=(v-17)>>5,end=(v+17)>>5;
    if (lo<0) lo=0;
    if (hi>=SCAR_COLS) hi=SCAR_COLS-1;
    if (top<0) top=0;
    if (end>=SCAR_ROWS) end=SCAR_ROWS-1;
    for (int y=top;y<=end;y++) for (int x=lo;x<=hi;x++) {
        for (int n=scarCells[y*SCAR_COLS+x];n;n=scars[n-1].next) {
            Scar *s=&scars[n-1];
            int du=u-s->u,dv=v-s->v, d=du*du+dv*dv;
            int r=s->radius, value;
            if (d>=r*r) continue;
            value=d*4<r*r ? s->depth : (s->depth+1)/2;
            if (value>dent) dent=value;
        }
    }
    return dent;
}

/* Match the exposed layers to this location's minerals, not just its biome. */
void terrainScarsPalette(const volatile Uint16 *stone) {
    static const unsigned char rank[]={0,1,1,2,3,5,7,9,4};
    volatile Uint16 *out=(volatile Uint16 *)(SpriteVRAM+SCAR_BASE);
    out[0]=0;
    for (int i=1;i<=8;i++) {
        Uint16 c=stone[rank[i]];
        if (i<=2) {
            Uint16 half=(c&0x7bde)>>1;
            c=0x8000|(i==1?half:half+((half&0x7bde)>>1));
        }
        out[i]=c;
    }
}

void terrainScarsDraw(void) {
    for (int i=0;i<scarCount;i++) {
        Scar *s=&scars[i];
        Point p=projectSurface(s->u,s->v,0);
        int d=s->radius*3/2;
        if (p.u+d<0 || p.u-d>=320 || p.v+d/2+4<0 || p.v-d/2-4>=224) continue;
        /* The four corners follow the hillside but not their own depression. */
        Point a=projectSurface(s->u-d,s->v,0),b=projectSurface(s->u,s->v-d,0);
        Point c=projectSurface(s->u+d,s->v,0),e=projectSurface(s->u,s->v+d,0);
        int grade=s->depth>=3?2:s->depth-1;
        SPRITE sprite={0};
        sprite.CTRL=2; sprite.PMOD=0x88;
        sprite.COLR=SCAR_BASE/8;
        sprite.SRCA=(SCAR_BASE+SCAR_CLUT+(game.locale*3+grade)*SCAR_IMAGE)/8;
        sprite.SIZE=(4<<8)|16;
        sprite.XA=a.u-160; sprite.YA=a.v-112; sprite.XB=b.u-160; sprite.YB=b.v-112;
        sprite.XC=c.u-160; sprite.YC=c.v-112; sprite.XD=e.u-160; sprite.YD=e.v-112;
        /* Over tactically painted soil (487), not over a solid gate (482). */
        slSetSprite(&sprite,485*65536);
    }
}
static unsigned seed = 42;

static unsigned randomPart(void) {
    seed = seed * 1664525u + 1013904223u;
    return seed >> 16;
}

void effectsInit(void) {
    static int resident;
    for (int i=0; i<LIMIT; i++) effects[i].active=0;
    for (int i=0;i<SCAR_COLS*SCAR_ROWS;i++) scarCells[i]=0;
    scarCount=scarReplace=0;
    shotDelay=deathDelay=0;
    if (resident) return;
    resident=1;
    unpackCel(impactBasins,celScratch,SCAR_IMAGES*SCAR_IMAGE);
    volatile Uint16 *ink=(volatile Uint16 *)(SpriteVRAM+SCAR_BASE+SCAR_CLUT);
    for (int i=0;i<SCAR_IMAGES*SCAR_IMAGE/2;i++) ink[i]=celScratch[i];
    volatile Uint32 *out=(volatile Uint32 *)(SpriteVRAM+FX_BASE);
    for (int i=0;i<FX_BYTES/4;i++) out[i]=ordnanceAtlas[i];
    out=(volatile Uint32 *)(SpriteVRAM+CHARGE_BASE);
    for (int i=0;i<CHARGE_BYTES/4;i++) out[i]=chargeAtlas[i];
    out=(volatile Uint32 *)(SpriteVRAM+STREAK_BASE);
    for (int i=0;i<STREAK_BYTES/4;i++) out[i]=streakAtlas[i];
}

/* Primary shots and blasts may reclaim settling motes, never each other. */
static Effect *allocate(int primary) {
    Effect *mote=0;
    for (int i=0; i<LIMIT; i++) {
        if (!effects[i].active) return &effects[i];
        if (!mote && effects[i].type==MOTE) mote=&effects[i];
    }
    return primary ? mote : 0;
}
static void spawn(Point p, int type, int race, int frame, int life, int size) {
    Effect *q=allocate(type!=MOTE);
    if (!q) return;
    q->u=p.u*16; q->v=p.v*16; q->du=q->dv=0;
    q->type=type; q->race=race; q->frame=frame;
    q->age=0; q->life=life; q->size=size; q->active=1;
}
static void burst(Point p, int race, int large) {
    scarImpact(p,large?2:1);
    spawn(p, BLAST, race, CORE, large ? 24 : 18, large ? 36 : 23);
    for (int i=0; i<(large ? 4 : 2); i++) {
        Effect *q=allocate(0);
        if (!q) break;
        q->u=p.u*16; q->v=p.v*16;
        q->du=(int)(randomPart()&31)-15;
        q->dv=(int)(randomPart()&31)-15;
        q->type=MOTE; q->race=race; q->frame=DEBRIS_A;
        q->age=0; q->life=large ? 28 : 20;
        q->size=large ? 15 : 10; q->active=1;
    }
}
static void fire(Point from, Point to, int race, int kind, int height) {
    Effect *q;
    Point a, b;
    int dx, dy, ax, ay, span;
    if (kind==3) {
        spawn(from, AURA, race, SUPPORT, 14, 22);
        return;
    }
    int melee=height==10 && game.mission!=-2 && isMelee(race,kind);
    if (melee) scarImpact(to,0);
    q=allocate(1);
    if (!q) return;
    q->u=from.u*16; q->v=from.v*16;
    q->du=(to.u-from.u)*2; q->dv=(to.v-from.v)*2;
    a=project(from.u,from.v,height);
    b=project(to.u,to.v,7);
    dx=b.u-a.u; dy=b.v-a.v;
    ax=dx<0 ? -dx : dx; ay=dy<0 ? -dy : dy;
    /* Q5 tangent. Approximate the length once per launch so the long
       axis follows the actual projection, even on shallow diagonals. */
    span=ax>ay ? ax+((ay*3)>>3) : ay+((ax*3)>>3);
    int scale=span ? 8192/span : 0;
    q->dirX=span ? (dx*scale+128)>>8 : 32;
    q->dirY=(dy*scale+128)>>8;
    q->height=height;
    if (melee) {
        q->u=to.u*16; q->v=to.v*16; q->du=q->dv=0;
        q->type=SWEEP; q->race=race; q->frame=0;
        q->age=0; q->life=8; q->size=22; q->active=1;
        return;
    }
    q->type=TRAVEL; q->race=race;
    q->frame=race==0 ? (kind==0 ? DUAL : TRACER) :
             race==1 ? (kind==2 ? RESONANCE : LANCE) :
             (kind==2 ? GLOB : COIL_A);
    q->age=0; q->life=BOLT_TICKS; q->size=kind==2 ? 18 : 13; q->active=1;
}
void effectsBefore(void) {
    oldWave=game.wave;
    releasing=stormMode() && game.relayOwner>=0 &&
              (game.relayCharge==1 || game.relayCharge==-1);
    for (int s=0; s<2; s++) {
        base[s]=game.base[s];
        oldCount[s]=game.count[s];
        for (int i=0; i<game.count[s]; i++) {
            hp[s][i]=game.field[s][i].hp;
            previousShield[s][i]=game.field[s][i].shield;
            previousPosition[s][i].u=game.field[s][i].position.u;
            previousPosition[s][i].v=game.field[s][i].position.v;
        }
        for (int t=0; t<2; t++) wall[s][t]=game.fort[s][t].hp;
    }
}
static void chainLinks(int side,int index,Point primary) {
    Point from=primary;
    for (int hop=0;hop<2;hop++) {
        int j=harpLinks[side][index][hop]-1;
        if (j<0 || j>=oldCount[1-side]) break;
        Point to={previousPosition[1-side][j].u,previousPosition[1-side][j].v};
        Effect *q=allocate(0);
        if (!q) return;
        /* Keep both impact points fixed in the world. The first link
           arrives with the parent bolt. The second follows two ticks later. */
        q->u=from.u*16; q->v=from.v*16;
        q->du=to.u*16; q->dv=to.v*16;
        q->type=ARC; q->race=1; q->age=0; q->height=BOLT_TICKS+hop*BOUNCE_TICKS;
        q->life=q->height+6; q->active=1;
        from=to;
    }
}
void effectsAfter(void) {
    int shot[2]={0,0}, breach=0, death=0;
    if (shotDelay) shotDelay--;
    if (deathDelay) deathDelay--;
    for (int s=0; s<2; s++) {
        /* A Stormfront lock can send survivors back to muster. Never
           present replacement slots as casualties of a mutual wipe. */
        for (int i=0; i<oldCount[s]; i++) {
            Vehicle *v=&game.field[s][i];
            if (hp[s][i]<=0 || (oldWave!=game.wave && releasing)) continue;
            if (oldWave==game.wave && v->flash==6) {
                /* A Pod or a simultaneous casualty still gets its last shot. */
                fire(v->position,v->aim,game.race[s],v->kind,10);
                if (game.mission!=-2 && game.race[s]==1 && v->kind==1)
                    chainLinks(s,i,v->aim);
                if (v->position.u>=camera-130 && v->position.u<=camera+130) shot[s]=1;
            }
            if (oldWave!=game.wave || v->hp<=0) {
                burst((Point){previousPosition[s][i].u,previousPosition[s][i].v},game.race[s],0);
                if (previousPosition[s][i].u>=camera-130 &&
                    previousPosition[s][i].u<=camera+130) death=1;
            } else if (v->shield<previousShield[s][i]) {
                int lag=game.mission==-2 ? 0 : barrierDelay[s][i];
                Point hit={previousPosition[s][i].u,previousPosition[s][i].v};
                spawn(hit,BARRIER,game.race[s],lag,lag+7,21);
            } else if (v->hp>hp[s][i] || v->shield>previousShield[s][i])
                spawn(v->position,AURA,game.race[s],SUPPORT,10,14);
        }
        for (int t=0; t<2; t++) {
            Defense *d=&game.fort[s][t];
            if (wall[s][t]>0 && d->hp<=0) {
                burst(building(s,t),game.race[s],1);
                breach=1;
            }
            if (wall[s][t]>0 && d->flash==5) {
                Point p=building(s,t);
                fire(p,d->aim,game.race[s],2,22);
                if (p.u>=camera-130 && p.u<=camera+130) shot[s]=1;
            }
        }
        if (base[s]>0 && game.base[s]<=0) {
            burst(building(s,2),game.race[s],1);
            breach=1;
        }
    }
    if (breach) { playFx(SFX_BREACH); deathDelay=12; }
    else if (death && !deathDelay) { playFx(SFX_DEATH); deathDelay=12; }
    else if (!shotDelay) for (int s=0; s<2; s++)
        if (shot[s] && (!s || !shot[0] || game.race[0]!=game.race[1])) {
            playFx(SFX_UNION+game.race[s]);
            shotDelay=5;
        }
}
static void drawnCharge(const Effect *q,Point world) {
    Point p=project(world.u,world.v,10);
    if (p.u < -48 || p.u >= 368 || p.v < -48 || p.v >= 272) return;
    SPRITE sprite={0};
    sprite.PMOD=0x88;
    sprite.COLR=CHARGE_BASE/8;
    if (q->type==ARC) {
        if (q->age<q->height) return;
        int tick=q->age-q->height;
        Point end=project(q->du>>4,q->dv>>4,10);
        int dx=end.u-p.u,dy=end.v-p.v;
        int ax=dx<0?-dx:dx,ay=dy<0?-dy:dy;
        int span=ax>ay?ax:ay;
        if (span<2) return;
        int scale=(tick<3?3:2)*256/span;
        int nx=dy*scale>>8,ny=-(dx*scale>>8);
        sprite.SRCA=(CHARGE_BASE+32+(tick*2/3)*128)/8;
        sprite.SIZE=(4<<8)|8; sprite.CTRL=2;
        sprite.XA=p.u+nx-160; sprite.YA=p.v+ny-112;
        sprite.XB=end.u+nx-160; sprite.YB=end.v+ny-112;
        sprite.XC=end.u-nx-160; sprite.YC=end.v-ny-112;
        sprite.XD=p.u-nx-160; sprite.YD=p.v-ny-112;
    } else {
        if (q->age<q->frame) return;
        int tick=q->age-q->frame;
        int cel=tick<2?0:tick<4?1:2;
        int r=(q->size>>1)+tick;
        sprite.SRCA=(CHARGE_BASE+32+128*CHARGE_ARCS+cel*288)/8;
        sprite.SIZE=(3<<8)|24; sprite.CTRL=1;
        sprite.XA=p.u-160-r; sprite.YA=p.v-112-r;
        sprite.XC=p.u-160+r; sprite.YC=p.v-112+r;
    }
    /* Keep short-lived chain paths and shield edges visible over the pilot. */
    slSetSprite(&sprite,Z_CHARGE*65536);
}
/* Stretch a paired 32x8 ribbon between the original hardpoint and the
   traveling core. Reproject the launch position to keep it world-locked
   during a camera pan. The same Q5 normal drives the head and the ribbon. */
static void energyTrail(const Effect *q,Point p,int depth) {
    int u=(q->u-q->du*q->age)>>4;
    int v=(q->v-q->dv*q->age)>>4;
    Point a=project(u,v,q->height);
    int dx=p.u-a.u,dy=p.v-a.v;
    if (dx*dx+dy*dy<36) return;
    int nx=(q->dirY+4)>>3,ny=(q->dirX+4)>>3;
    SPRITE sprite={0};
    sprite.CTRL=2; sprite.PMOD=0x88;
    sprite.COLR=(FX_BASE+q->race*32)/8;
    sprite.SRCA=(STREAK_BASE+128*(4+2*q->race+((q->age>>1)&1)))/8;
    sprite.SIZE=0x408;
    sprite.XA=a.u-160+nx; sprite.YA=a.v-112-ny;
    sprite.XB=p.u-160+nx; sprite.YB=p.v-112-ny;
    sprite.XC=p.u-160-nx; sprite.YC=p.v-112+ny;
    sprite.XD=a.u-160-nx; sprite.YD=a.v-112+ny;
    slSetSprite(&sprite,(depth+1)*65536);
}
void effectsDraw(int advance) {
    int lights=8;
    for (int i=0; i<LIMIT; i++) {
        Effect *q=&effects[i];
        Point world, p;
        int frame, size;
        if (!q->active) continue;
        world.u=q->u>>4; world.v=q->v>>4;
        if (q->type==ARC || q->type==BARRIER) {
            drawnCharge(q,world);
            if (advance && ++q->age>=q->life) q->active=0;
            continue;
        }
        p=project(world.u,world.v,q->type==TRAVEL ?
                  7+(((q->height-7)*(BOLT_TICKS-q->age))>>3) : q->type==SWEEP?9:5);
        frame=q->frame; size=q->size;
        if (q->type==TRAVEL) {
            if (frame==COIL_A && (q->age&1)) frame=COIL_B;
            if (frame==GLOB) p.v-=(q->age*(8-q->age))>>1;
        }
        /* Limit the extra ground sprites in large volleys. Reject
           effects outside the camera margin before charging a slot. */
        if (lights && p.u>=-24 && p.u<344 && p.v>=-24 && p.v<248 &&
            ((q->type==BLAST && q->age<8) || q->type==AURA)) {
            int r=q->type==AURA ? 9+q->age : size/2+(q->age<4?q->age:7-q->age);
            groundLight((Point){p.u,p.v+5},q->race,r);
            lights--;
        }
        if (q->type==BLAST) {
            static const unsigned char bloom[24]={CORE,CORE,IGNITE,IGNITE,FLASH,FLASH,
                FLASH,FRONT,FRONT,SHOCK,SHOCK,PLUME,PLUME,PLUME,SHRED,SHRED,
                SHRED,EMBERS,EMBERS,EMBERS,ASH,ASH,ASH,ASH};
            int key=q->life==14?(q->age*7>>2):q->life==18?(q->age*11>>3):q->age;
            frame=bloom[key];
            /* Ordinary contact is a brief spark, deaths get the full
               crown and an additional plume above the footprint. */
            size=(size*(key<8?10+key:key<14?19:18))>>4;
            p.v-=key>>(q->life==14?3:1);
        } else if (q->type==AURA) {
            p.v-=q->age+3;
            if (q->age<3) size-=3-q->age;
            if (q->life-q->age<4) size-=2*(4-q->life+q->age);
        } else if (q->type==MOTE) {
            frame=(q->age&4) ? DEBRIS_A : DEBRIS_B;
            p.v-=(q->age*(q->life-q->age))>>4;
            if (q->life-q->age<6) size=(size*3)>>2;
        }
        if (p.u>=-48 && p.u<368 && p.v>=-48 && p.v<272) {
            SPRITE sprite={0};
            sprite.CTRL=1; sprite.PMOD=0x88;
            sprite.COLR=(FX_BASE+q->race*32)/8;
            sprite.SRCA=(FX_BASE+FX_CLUTS+(frame+(frame>=CORE?q->race*FX_FLEET_FRAMES:0))*128)/8;
            sprite.SIZE=(2<<8)|16;
            int depth=depthAt(world)-8;
            /* Debris can coast beyond the front edge of the battlefield. */
            if (depth<Z_PARTICLE) depth=Z_PARTICLE;
            if (q->type==TRAVEL || q->type==SWEEP) {
                if (q->type==SWEEP) {
                    sprite.SRCA=(STREAK_BASE+128*(q->age>>1))/8;
                    depth=Z_SWEEP;
                } else if (q->race<2 && size>=18 && q->age>=2)
                    energyTrail(q,p,depth);
                int half=size>>1;
                int span=frame==GLOB || q->type==SWEEP ? half : half+1+(q->age>>1);
                int dx=(q->dirX*span+16)>>5, dy=(q->dirY*span+16)>>5;
                int nx=(q->dirY*half+16)>>5, ny=(q->dirX*half+16)>>5;
                sprite.CTRL=2;
                sprite.XA=p.u-160-dx+nx; sprite.YA=p.v-112-dy-ny;
                sprite.XB=p.u-160+dx+nx; sprite.YB=p.v-112+dy-ny;
                sprite.XC=p.u-160+dx-nx; sprite.YC=p.v-112+dy+ny;
                sprite.XD=p.u-160-dx-nx; sprite.YD=p.v-112-dy+ny;
            } else {
                sprite.XA=p.u-160-(size>>1); sprite.YA=p.v-112-(size>>1);
                sprite.XC=sprite.XA+size; sprite.YC=sprite.YA+size;
            }
            slSetSprite(&sprite,depth*65536);
        }
        /* A held glass overlay resubmits the same shot without moving it,
           consuming it or stamping another crater. */
        if (!advance) continue;
        q->u+=q->du; q->v+=q->dv;
        if (++q->age>=q->life) {
            if (q->type==TRAVEL) {
                /* Eight equal fixed-point steps end exactly at the firing aim. */
                Point target={q->u>>4,q->v>>4};
                int heavy=q->size>=18;
                scarImpact(target,heavy);
                /* Reuse this slot. Allocating a later slot would advance
                   its first key twice in one presentation. */
                q->du=q->dv=0; q->type=BLAST; q->frame=CORE;
                q->age=0; q->life=14; q->size=heavy?16:12;
            } else q->active=0;
        }
    }
}
