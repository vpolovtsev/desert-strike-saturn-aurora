/* Host-only execution of the real sector renderer.
   cc -std=c99 -O2 -Itests tests/geometry.c campaign.c -o geometry
   ./geometry
   The tiny platform adapter is tests/sgl.h; no Saturn SDK is needed. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include "sgl.h"
/* workarea.c uses MAX_POLYGONS from common.h. That header pulls in the
   Saturn SDK, so keep this host-side budget synchronized with common.h. */
#define GEOMETRY_MAX_POLYGONS 1900
uint16_t geometrySpriteVRAM[0x80000/2];
uint16_t geometryVdp2VRAM[0x40000/2];
/* Load only the three coordinate records; Saturn uses the resident atlas. */
const Uint16 yardMaterials[3072/2+416] = {0};
static unsigned char atlasFixes[3][36];
static int loadAtlasFixes(void) {
    unsigned char directory[12];
    FILE *file=fopen("assets/route-atlas.bin","rb");
    if (!file) { perror("assets/route-atlas.bin"); return 0; }
    if (fread(directory,1,sizeof(directory),file)!=sizeof(directory)) {
        fprintf(stderr,"truncated atlas directory\n"); fclose(file); return 0;
    }
    for (int race=0;race<3;race++) {
        const unsigned char *p=directory+race*4;
        unsigned long offset=((unsigned long)p[0]<<24)|((unsigned long)p[1]<<16)|
                             ((unsigned long)p[2]<<8)|p[3];
        if (offset<12 || offset>0x7fffffffUL || fseek(file,(long)offset,SEEK_SET) ||
            fread(atlasFixes[race],1,36,file)!=36) {
            fprintf(stderr,"invalid or truncated atlas record %d\n",race);
            fclose(file); return 0;
        }
    }
    fclose(file);
    return 1;
}
const unsigned char *campaignAtlas(int race) { return atlasFixes[race]; }
const Uint16 accent[3] = {RGB(30,18,7),RGB(13,26,30),RGB(16,27,10)};

#define COLLECT_LIMIT 8192
static struct { SPRITE q; int depth; } commands[COLLECT_LIMIT];
static int commandCount, failures, printed;
void slSetSprite(SPRITE *sprite,int depth) {
    if (commandCount<COLLECT_LIMIT) {
        commands[commandCount].q=*sprite;
        commands[commandCount].depth=depth;
    }
    commandCount++;
}
#include "../sector.c"

/* This suite executes chart/cinematic VDP1 paths only. Fail if they ever
   scroll or clip the player's HUD or try to project an uninitialized field. */
static void unexpectedFieldCall(void) {
    fputs("chart/cinema modified the HUD or accessed battlefield geometry\n",stderr);
    abort();
}
void slScrWindowModeNbg0(int mode) { (void)mode; unexpectedFieldCall(); }
void slScrPosNbg0(int32_t x,int32_t y) { (void)x; (void)y; unexpectedFieldCall(); }
void slScrWindow0(Uint16 x,Uint16 y,Uint16 u,Uint16 v) {
    (void)x; (void)y; (void)u; (void)v; unexpectedFieldCall();
}
Point project(int u,int v,int z) { (void)u; (void)v; (void)z; abort(); }

static void fail(const char *what,int race,int frame,int detail) {
    failures++;
    if (printed++<60)
        fprintf(stderr,"FAIL %s race=%d frame=%d detail=%d\n",what,race,frame,detail);
}
static void reset(void) { commandCount=0; }
static int minimum(int a,int b) { return a<b?a:b; }
static int maximum(int a,int b) { return a>b?a:b; }
typedef struct { int minx,miny,maxx,maxy, n; } Bounds;
static Bounds bounds(void) { Bounds b={32767,32767,-32768,-32768,0}; return b; }
static void add(Bounds *b,int x,int y) {
    b->minx=minimum(b->minx,x); b->maxx=maximum(b->maxx,x);
    b->miny=minimum(b->miny,y); b->maxy=maximum(b->maxy,y); b->n++;
}
static void merge(Bounds *a,Bounds b) {
    if (!b.n) return;
    add(a,b.minx,b.miny); add(a,b.maxx,b.maxy);
}
static Bounds checkCommands(const char *label,int race,int frame,int lines) {
    Bounds b=bounds();
    if (commandCount>GEOMETRY_MAX_POLYGONS) fail("command budget",race,frame,commandCount);
    if (commandCount>COLLECT_LIMIT) fail("collector capacity",race,frame,commandCount);
    for (int i=0;i<commandCount && i<COLLECT_LIMIT;i++) {
        SPRITE q=commands[i].q; int kind=q.CTRL&15;
        int xs[4]={q.XA,q.XB,q.XC,q.XD},ys[4]={q.YA,q.YB,q.YC,q.YD};
        int n=kind==6?2:4;
        if (kind!=2 && kind!=4 && kind!=6) fail("command type",race,frame,kind);
        if (commands[i].depth<65536 || commands[i].depth>510*65536)
            fail("sort depth",race,frame,commands[i].depth);
        if (kind==2) {
            int width=((q.SIZE>>8)&63)*8,height=q.SIZE&255;
            unsigned src=(unsigned)q.SRCA*8,clut=(unsigned)q.COLR*8;
            if (!width || !height || src+(unsigned)(width*height/2)>0x80000 || clut+32>0x80000)
                fail("texture range",race,frame,i);
            if ((q.PMOD&4) && (unsigned)q.GRDA*8+8>0x80000)
                fail("gouraud range",race,frame,i);
        }
        for (int j=0;j<n;j++) {
            if (xs[j]<-1024 || xs[j]>1023 || ys[j]<-1024 || ys[j]>1023)
                fail("VDP1 coordinate range",race,frame,i);
            if (lines || kind!=6) add(&b,xs[j]+160,ys[j]+112);
        }
    }
    (void)label;
    return b;
}
static void aperture(const char *label,Bounds b,int race,int frame,int x0,int x1,int y0,int y1) {
    if (!b.n || b.minx<x0 || b.maxx>x1 || b.miny<y0 || b.maxy>y1) {
        if (printed<60)
            fprintf(stderr,"  %s bounds=[%d,%d]x[%d,%d], required=[%d,%d]x[%d,%d]\n",
                    label,b.minx,b.maxx,b.miny,b.maxy,x0,x1,y0,y1);
        fail(label,race,frame,0);
    }
}
static void show(const char *label,int race,Bounds b) {
    printf("%s race=%d bounds=[%d,%d]x[%d,%d]\n",label,race,b.minx,b.maxx,b.miny,b.maxy);
}

/* A command boundary carrying source row r must land at the same projected
   near/far edge, even if the renderer emits multiple slices. Vertical flip
   changes which of the two VDP1 edges is the first source row. */
static void clipCase(int reversed,int subrow,int neighbor) {
    int z0=subrow?40:48,z1=subrow?65:96;
    int y0=subrow?-32:-12,y1=subrow?32:12;
    int x0=neighbor?0:-32,x1=neighbor?32:0;
    Vertex a={x0,y0,z0},b={x1,y0,z0},c={x1,y1,z1},d={x0,y1,z1};
    int nearY=105+(y0+(y1-y0)*(64-z0)/(z1-z0))*120/64;
    int farY=105+y1*120/z1;
    int height=yardSize[DECK]&255;
    double nearRow=(double)(64-z0)*height/(z1-z0);
    int sawNear=0,sawFar=0,sawShared=0,textures=0;
    unsigned covered=0;
    if (reversed) { Vertex t=a; a=d; d=t; t=b; b=c; c=t; nearRow=height-nearRow; }
    camX=camY=camRoll=0; reset();
    cineQuad(a,b,c,d,RGB(8,13,17),DECK);
    checkCommands("clip",reversed,subrow*2+neighbor,1);
    for (int i=0;i<commandCount && i<COLLECT_LIMIT;i++) {
        SPRITE q=commands[i].q;
        int src=(int)q.SRCA*8-(yardAddr[DECK]+32);
        int stride=((yardSize[DECK]>>8)&63)*4;
        if ((q.CTRL&15)!=2) { fail("clip emitted non-texture",reversed,subrow,neighbor); continue; }
        textures++;
        if (src<0 || src%stride || src/stride+(q.SIZE&255)>height) {
            fail("clip source row range",reversed,subrow,src); continue;
        }
        double row[2]={src/stride,src/stride+(q.SIZE&255)};
        int yy[2]={(q.YA+q.YB)/2+112,(q.YC+q.YD)/2+112};
        if (q.CTRL&0x20) { double t=row[0];row[0]=row[1];row[1]=t; }
        for (int r=src/stride;r<src/stride+(q.SIZE&255);r++) covered|=1u<<r;
        if ((!reversed && (yy[1]-yy[0])*(row[1]-row[0])<0) ||
            (reversed && (yy[1]-yy[0])*(row[1]-row[0])>0))
            fail("clip row direction",reversed,subrow,i);
        for (int e=0;e<2;e++) {
            double difference=row[e]-nearRow;
            if (abs(yy[e]-nearY)<=2 && difference>=-1.01 && difference<=1.01) sawNear=1;
            difference=row[e]-(reversed?0:height);
            if (abs(yy[e]-farY)<=2 && difference>=-0.01 && difference<=0.01) sawFar=1;
        }
        { int xs[4]={q.XA,q.XB,q.XC,q.XD},ys[4]={q.YA,q.YB,q.YC,q.YD};
          for (int k=0;k<4;k++) if (abs(xs[k])<=1 && abs(ys[k]+112-nearY)<=2) sawShared=1; }
    }
    for (int r=0;r<height;r++) {
        double low=reversed?0:nearRow, high=reversed?nearRow:height;
        if (r+1>low && r<high && !(covered&(1u<<r)))
            fail("clip missing source row",reversed,subrow,r);
    }
    if (!textures || !sawNear || !sawFar || !sawShared)
        fail("clip coverage/orientation/shared edge",reversed,subrow*2+neighbor,
             (textures?1:0)|(sawNear?2:0)|(sawFar?4:0)|(sawShared?8:0));
}

/* Export host commands for comparison with actual SH2/SGL output. The VDP1
   table is painter-sorted; the verifier compares command multisets per tick. */
static int dump(int race,int scene,const char *path) {
    if ((unsigned)race>=3 || (unsigned)scene>=2) return 2;
    FILE *f=fopen(path,"wb");
    if (!f) return 2;
    for (int t=0;t<(scene?CINE_FRAMES:SORTIE_FRAMES);t++) {
        reset();cinematic(race,scene,(unsigned)t);
        if (commandCount>COLLECT_LIMIT) { fclose(f); return 2; }
        for (int i=0;i<commandCount;i++) {
            const SPRITE *q=&commands[i].q;
            uint16_t record[]={t,q->CTRL,q->PMOD,q->COLR,q->SRCA,q->SIZE,q->XA,q->YA,
                               q->XB,q->YB,q->XC,q->YC,q->XD,q->YD,q->GRDA};
            if (fwrite(record,sizeof(record),1,f)!=1) { fclose(f); return 2; }
        }
    }
    return fclose(f)!=0;
}

int main(int argc,char **argv) {
    if (!loadAtlasFixes()) return 2;
    if (argc==5 && !strcmp(argv[1],"--dump")) return dump(atoi(argv[2]),atoi(argv[3]),argv[4]);
    if (argc!=1) return 2;
    for (int reverse=0;reverse<2;reverse++)
        for (int sub=0;sub<2;sub++)
            for (int side=0;side<2;side++) clipCase(reverse,sub,side);
    for (int race=0;race<3;race++) {
        chartFixes(race);
        static const unsigned char origin[PORTS]={ANCHORAGE,0,1,0,1,2,5,5};
        /* Both endpoints lie outside the disc, but the segment crosses it. */
        int span=radius[0]+2;
        if (!chartBlocked(fix[0].u-span,fix[0].v,fix[0].u+span,fix[0].v))
            fail("crossing disc",race,0,0);
        for (int port=0;port<PORTS;port++) {
            for (int t=0;t<256;t+=3) {
                reset(); dockedHull(race,port,(unsigned)t);
                Bounds hull=checkCommands("mooring",race,t,1);
                aperture("mooring",hull,race,t,1,318,32,149);
                for (int j=0;j<PORTS;j++) {
                    Point p=fix[j];
                    int dx=maximum(0,maximum(hull.minx-p.u,p.u-hull.maxx));
                    int dy=maximum(0,maximum(hull.miny-p.v,p.v-hull.maxy));
                    if (dx*dx+dy*dy<radius[j]*radius[j]) fail("mooring intersects disc",race,port,j);
                }
            }
            reset(); linkPorts(origin[port],port,1,0);
            if (!commandCount) fail("invisible route",race,port,0);
            for (int i=0;i<commandCount && i<COLLECT_LIMIT;i++) {
                SPRITE *q=&commands[i].q;
                /* A route pip cannot cover the artwork of a third port. */
                for (int j=0;j<PORTS;j++) {
                    const unsigned char *f=atlasFixes[race]+4*j;
                    int dx=q->XA+160-((f[0]<<8)|f[1]), dy=q->YA+112-f[2];
                    if (dx*dx+dy*dy<=f[3]*f[3]) fail("route over port face",race,port,j);
                }
            }
        }
    }
    for (int race=0;race<3;race++) {
        Bounds exterior=bounds(),registry=bounds(),chart=bounds();
        int travelPeak=0;
        unsigned char mat[WORLD_TILE_COUNT];
        for (int i=0;i<WORLD_TILE_COUNT;i++) mat[i]=(unsigned char)(i%6);
        for (int t=0;t<WORLD_FRAMES;t++) {
            reset(); deploymentWorld(race,mat,t,(unsigned)t);
            checkCommands("world",race,t,1);
            int count=0;
            for (int i=0;i<commandCount && i<COLLECT_LIMIT;i++) {
                SPRITE q=commands[i].q;
                if (q.CTRL!=2) continue;
                int tile=((int)q.SRCA*8-WORLD_VRAM-WORLD_PALETTES)/32;
                if ((unsigned)tile>=WORLD_TILE_COUNT || q.SIZE!=0x108 || q.PMOD!=0xcc ||
                    q.GRDA*8!=WORLD_LIGHT+(t&1)*WORLD_LIGHT_BYTES+tile*8 ||
                    ((int)q.COLR*8-WORLD_VRAM)/256!=mat[tile])
                    fail("world address",race,t,tile);
                count++;
            }
            if (count<104 || count>160) fail("visible world tiles",race,t,count);
        }
        for (int scene=0;scene<2;scene++) {
            int frames=scene?CINE_FRAMES:SORTIE_FRAMES;
            for (int t=0;t<frames;t++) {
                reset(); cinematic(race,scene,(unsigned)t);
                Bounds b=checkCommands("cinematic",race,t,1);
                if (!scene && t>=SORTIE_CLEAR) {
                    aperture("exterior",b,race,t,3,316,24,185); merge(&exterior,b);
                }
            }
        }
        /* One full 8192-unit turn, matching fleetShip's 16-unit/frame yaw. */
        for (int t=0;t<512;t++) {
            reset(); fleetShip(race,(unsigned)t);
            Bounds b=checkCommands("registry",race,t,1);
            aperture("registry",b,race,t,3,316,32,140); merge(&registry,b);
        }
        for (int dock=0;dock<=PORTS;dock++) for (int target=0;target<PORTS;target++) {
            if (dock==target) continue;
            for (int t=0;t<=FLIGHT_FRAMES;t++) {
                reset(); plotRoute(race,dock,target,t,(unsigned)t);
                Bounds b=checkCommands("chart",race,t,1);
                int texturedCount=0;
                for (int i=0;i<commandCount && i<COLLECT_LIMIT;i++)
                    if ((commands[i].q.CTRL&15)==2) texturedCount++;
                if (!texturedCount) fail("travel textured hull",race,t,0);
                if (commandCount>travelPeak) travelPeak=commandCount;
                aperture("chart",b,race,t,1,318,32,149); merge(&chart,b);
            }
        }
        show("exterior",race,exterior); show("registry",race,registry); show("chart",race,chart);
        printf("travel race=%d peak_commands=%d budget=%d\n",race,travelPeak,GEOMETRY_MAX_POLYGONS);
    }
    if (failures) fprintf(stderr,"%d geometry failures (%d shown)\n",failures,minimum(printed,60));
    else puts("geometry checks passed");
    return failures?1:0;
}
