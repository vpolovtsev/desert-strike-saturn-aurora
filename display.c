#include "chassis_art.h"
#include "atmosphere.h"
#include "phase_field.h"
#include "campaign.h"
#include "tactics.h"
#include "terrain_store.h"
#include "transit.h"
#define BASE_ART 0x6a000
#define ROAD_ART 0x76000
#define FORT_BYTES (32+3*56*48/2)
#define RELAY_BYTES (3*32+4*32*32/2)
#define CONTACT_BYTES (32+5*32*12/2)
#define RELAY_ART (BASE_ART+9*FORT_BYTES)
#define CONTACT_ART (RELAY_ART+3*RELAY_BYTES)
#define CREST_CLUT 0x75ea0
#define CREST_ART 0x75ec0
#define CREST_BYTES (32+5*64)
typedef char FieldVramBounds[(CONTACT_ART+CONTACT_BYTES<=CREST_CLUT &&
                              CREST_ART==CREST_CLUT+32 &&
                              CREST_CLUT+CREST_BYTES==ROAD_ART)?1:-1];
/* Cropped bearings occupy the chassis slot and the gap before sector hulls. */
#define TURN_A 0x61c00
#define PROP_A 0x68a00
#define PROP_B 0x7ee00
#define RIVAL_CLUT_BASE 0x7c000
#define RIVAL_CLUT_END (RIVAL_CLUT_BASE+3*KINDS*2*32)
typedef char MapVramBounds[(0x77c20+(32+8*896)<=0x7b500 &&
                            RIVAL_CLUT_BASE%32==0 &&
                            RIVAL_CLUT_END<=PROP_B &&
                            PLANET_LIGHT_END<=RIVAL_CLUT_BASE)?1:-1];
#define PROP_BYTES 1376
/* The unused slot between the last terrain inlay and the first impact basin. */
#define FOUNDATION_CLUT 0x79840
#define FOUNDATION_TEX (FOUNDATION_CLUT+32)
#include "foundation_shadows.inc"
typedef char FoundationFits[(0x77c20+7200==FOUNDATION_CLUT &&
                             FOUNDATION_TEX+sizeof(foundationWords)<=0x7b500)?1:-1];
extern const unsigned char fieldSheets[];
/* LZ references cross pose boundaries. Expand into ordinary SH-2 RAM
   once per strip so no LZ dictionary read ever touches VDP1. */
/* The largest packed turn expands to 8,960 bytes. lantern_layout
   rejects crops beyond this limit before a disc is accepted. */
static Uint16 turnScratch[9216/2];
extern const unsigned char fieldForts[], fieldFittings[];
/* Three 32-byte elite CLUTs occupy the reserved gap after the field cuts. */
#define ELITE_CLUT_BASE 0x5c380
#define ELITE_CLUT_END (ELITE_CLUT_BASE+3*32)
typedef char EliteVramBounds[(ELITE_CLUT_BASE%32==0 &&
                               ELITE_CLUT_END<=0x5c3e0 &&
                               ELITE_CLUT_END<=0x5c400)?1:-1];
#define LANDMARK_BASE 0x5c400
#define LANDMARK_BYTES (32+2*56*64/2)
typedef char ChassisVramBounds[(CHASSIS_VRAM<LANDMARK_BASE &&
                                LANDMARK_BASE+3*LANDMARK_BYTES<=SKY_BASE &&
                                SKY_BASE+SKY_COUNT*SKY_BYTES<=TURN_A) ? 1 : -1];
typedef char SpecialistVramBounds[(PROP_A+3*PROP_BYTES<=SPECIALIST_VRAM &&
                                   SPECIALIST_VRAM+SPECIALIST_BYTES<=BASE_ART) ? 1 : -1];
extern const Uint32 solsticeDecks[];

/* A 16-bit renormalized rANS stream with scanline predictors. All lookups
   fit celScratch (4,064 bytes) once the outgoing HUD is covered. Never
   fetch a dictionary through a VRAM port during these transitions. */
typedef char MatteScratch[(sizeof(celScratch)>=2*(1024+272)+1024)?1:-1];
static void matte(const Uint32 *bank,int id) {
    static const short delta[16]={1,320,321,319,2,640,318,3,641,639,322,4,638,642,960,959};
    const Uint16 *record=(const Uint16 *)((const Uint8 *)bank+bank[id]);
    int top=record[0],end=top+record[1];
    const Uint16 *palette=record+2,*count=palette+256,*src=count+272;
    Uint32 state=((Uint32)src[0]<<16)|src[1];
    src+=2;
    Uint16 *symbol=celScratch,*base=symbol+1024;
    Uint8 *history=(Uint8 *)(base+272);
    volatile Uint16 *dst=(volatile Uint16 *)VDP2_VRAM_A0;
    unsigned n=0;
    for (int i=0;i<272;i++) {
        base[i]=n;
        unsigned limit=n+count[i];
        while (n<limit) symbol[n++]=i;
    }
    n=0;
    for (int y=0;y<224;y++,dst+=512) {
        if (y<top || y>=end) {
            volatile Uint32 *bar=(volatile Uint32 *)dst;
            for (int x=0;x<160;x++) bar[x]=0x8c218c21;
            continue;
        }
        for (int x=0;x<320;x++) {
            unsigned j=state&1023,v=symbol[j];
            state=count[v]*(state>>10)+j-base[v];
            if (state<65536) state=(state<<16)|*src++;
            unsigned index=v>=16?v-16:history[(n-delta[v])&1023];
            history[n++&1023]=index;
            dst[x]=palette[index];
        }
    }
}
static void unpackPlate(const unsigned char *data) {
    const Uint16 *colors=(const Uint16 *)data;
    const unsigned char *p=data+512;
    volatile Uint16 *base=(volatile Uint16 *)VDP2_VRAM_A0;
    for (int y=0;y<224;y++) {
        volatile Uint16 *dst=base+y*512;
        for (int x=0;x<320;) {
            int code=*p++, n=(code&127)+(code&128 ? 3 : 1);
            if (code&128) {
                int off=(p[0]<<8)|p[1], from=y*320+x-off;
                p+=2;
                volatile Uint16 *src=base+(from/320)*512+from%320;
                int left=320-from%320;
                for (int i=0;i<n;i++) {
                    *dst++=*src++;
                    if (!--left) { src+=192; left=320; }
                }
            } else for (int i=0;i<n;i++) *dst++=colors[*p++];
            x+=n;
        }
        for (int x=320;x<512;x++) *dst++=RGB(1,1,3);
    }
    for (int x=224*512;x<256*512;x++) base[x]=RGB(1,1,3);
}
/* NBG1 line scroll gives the canyon depth without disturbing the eclipse
   or moving the typography. The 15 immutable tables fit between the NBG0
   shutter name page and the back color in B1. Only the base register
   changes during the patrol. All offsets are in 16.16 screen pixels. */
#define CANYON_LINES ((volatile Uint32 *)(VDP2_VRAM_B0+0x3c000))
static int canyonBank;
static void canyonInstall(void) {
    volatile Uint16 *plate=(volatile Uint16 *)VDP2_VRAM_A0;
    for (int y=0;y<224;y++) {
        volatile Uint16 *row=plate+y*512;
        for (int x=0;x<7;x++) {
            row[320+x]=row[319-x];
            row[511-x]=row[x];
        }
        int d=y>107?y-107:0;
        for (int i=0;i<15;i++) {
            int offset=((i-7)*d+58+116*8)/116-8;
            CANYON_LINES[i*256+y]=(offset&0x7ff)<<16;
        }
    }
    canyonBank=7;
    slLineScrollTable1((void *)(CANYON_LINES+canyonBank*256));
    slLineScrollModeNbg1(lineHScroll|lineSZ1);
}
const Uint16 accent[] = {RGB(30, 18, 7), RGB(13, 26, 30), RGB(16, 27, 10)};
int camera, cameraV=WIDTH/2;
static int scrollX(void) { return camera-(cameraV-WIDTH/2); }
static int scrollY(void) { return (camera+cameraV-WIDTH/2)>>1; }
static int currentArt = -1;
static int fieldSite, visibleSite=-1;
static Point submittedScroll, displayedScroll;
#include "solstice_surface.inc"
static int revealArt, revealHud, emerge;
static int menuAlphaWanted, menuAlphaApplied, fieldGlassEnabled;
void menuAlpha(int active) { menuAlphaWanted=active; }
static void applyMenuAlpha(int active) {
    if (active) slColRateNbg0(CLRate30_2);
    slColorCalc(CC_RATE|CC_TOP|(fieldGlassEnabled?SPRON:0)|(active?NBG0ON:0));
    menuAlphaApplied=active;
}
static unsigned phaseTick, phaseBank;
/* SGL calls this after transferring its VDP2 scroll registers at VBlank. */
static volatile unsigned phaseVblank;
static unsigned phaseSelectedAt;
static int phasePending;
static void phaseTransferred(void) { ++phaseVblank; }
#include "hud_shutter.inc"
void holdHudForRebuild(void) {
    if (!revealArt && !revealHud) {
        hudShutter();
        slSynch();
    }
    revealHud=1;
}
void landscape(int site,int locale) {
    fieldSite=site;
    submittedScroll=(Point){scrollX(),scrollY()};
    surfaceStage(site,locale);
    paintUnits();
    art(1+locale);
}
static void skyInstall(int biome);
static void fieldGlass(int active) {
    fieldGlassEnabled=active;
    if (!active) { applyMenuAlpha(0); return; }
    /* VDP1 never sees NBG1 pixels. Leave a tagged CRAM pixel for VDP2
       to composite with the landscape after priority resolution. */
    slSpriteType(0);
    slSpriteColMode(SPR_PAL_RGB);
    slPrioritySpr1(3);
    slSpriteCCalcCond(CC_PR_CN);
    slSpriteCCalcNum(3);
    slColRateSpr1(CLRate11_21);
    slColRateSpr2(CLRate17_15);
    slColRateSpr3(CLRate5_27);
    slColRateSpr4(CLRate24_8);
    applyMenuAlpha(0);
    volatile Uint16 *ink=(volatile Uint16 *)VDP2_COLRAM+0x280;
    ink[1]=RGB(1,2,4); ink[2]=RGB(16,27,28); ink[3]=RGB(26,28,24);
    ink[4]=RGB(31,18,6); ink[5]=RGB(10,25,31); ink[6]=RGB(13,31,15);
}
/* Cover a picture change with the outgoing scene, not the back color.
   NBG0 already contains the previous HUD. Fill its transparent viewport
   with the exact NBG1 scroll crop; palette movies resolve through CRAM.
   No third frame buffer, and no cost while playing or panning. */
static void holdPicture(void) {
    const volatile Uint16 *src=(const volatile Uint16 *)VDP2_VRAM_A0;
    volatile Uint16 *hud=(volatile Uint16 *)VDP2_VRAM_B0;
    const volatile Uint16 *palette=(const volatile Uint16 *)VDP2_COLRAM+phaseBank*256;
    int indexed=currentArt>=ART_PHASE && currentArt<ART_PHASE+3;
    int terrain=currentArt>=1 && currentArt<=3;
    int sx=terrain?displayedScroll.u:0, sy=terrain?displayedScroll.v:0;
    slScrWindowModeNbg0(0);
    slScrPosNbg0(0,0);
    if (lensCovered()) {
        /* Keep an opaque, black B0 through the complete A0 mode switch.
           A color offset by itself may unlatch mid-transfer on a VBlank.
           Clear both the film and the old lettering in one word pass. */
        volatile Uint32 *cover=(volatile Uint32 *)VDP2_VRAM_B0;
        for (int y=0;y<224;y++) {
            for (int i=0;i<160;i++) cover[i]=0x80008000u;
            cover+=256;
        }
        applyMenuAlpha(0);
        slPriorityNbg0(7);
        slSynch();
        return;
    }
    /* A skipped bridge can still have a light pulse. Resolve it on
       VBlank before the RGB copy starts, so there is no colour seam. */
    if (currentArt>=ART_BRIDGE) slColOffsetOff(NBG1ON);
    slPriorityNbg0(2);   /* fill below the retiring VDP1 actors */
    slSynch();
    for (int y=0;y<224;y++) {
        volatile Uint16 *d=hud+y*512;
        if (lensActive()) {
            for (int x=0;x<320;x++) if (!d[x]) d[x]=RGB(1,1,3);
        } else if (terrain) {
            const volatile Uint16 *line=src+((y+sy)&255)*512;
            int left=sx+((sy+y)>>1);
            for (int x=0;x<320;x++) if (!d[x]) {
                int u=(x+left)&1023;
                Uint16 pair=line[u>>1];
                d[x]=0x8000|palette[(u&1)?pair&255:pair>>8];
            }
        } else if (indexed) {
            const volatile Uint16 *s=src+y*256;
            for (int x=0;x<320;x+=2) {
                unsigned v=*s++;
                if (!d[x]) d[x]=0x8000|palette[v>>8];
                if (!d[x+1]) d[x+1]=0x8000|palette[v&255];
            }
        } else {
            const volatile Uint16 *line=src+((y+sy)&255)*512;
            if (currentArt==0) sx=CANYON_LINES[canyonBank*256+y]>>16;
            for (int x=0;x<320;x++) if (!d[x]) d[x]=0x8000|line[(sx+x)&511];
        }
    }
    /* The copied B0 is now the complete outgoing picture, not a panel.
       Do not blend it with the incoming A0 while the latter is rebuilt. */
    applyMenuAlpha(0);
    slPriorityNbg0(7);
    slSynch();   /* B0 is opaque before the first write to A0 */
}
static void installArt(int id,int land) {
    /* The final approach fade owns the lettering and the planet. Release
       both with the latched reveal so the next HUD inherits no tint. */
    slColOffsetOff(NBG0ON|SPRON);
    slZoomNbg1(65536,65536);
    slLineScrollModeNbg1(0);
    slScrPosNbg1(0,0);
    if (land) {
        static const signed char grade[3][3]={{-3,-4,-3},{-4,-4,-2},{-4,-2,-3}};
        slColOffsetAUse(NBG1ON);
        slColOffsetA(grade[id-1][0],grade[id-1][1],grade[id-1][2]);
        slColOffsetOn(NBG1ON);
    } else slColOffsetOff(NBG1ON);
    currentArt = id;
    slIntFunction(0);
    /* A0 is hidden by the outgoing B0 picture (TV off only at boot). */
    slBitMapNbg1(COL_TYPE_32768,BM_512x256,(void *)VDP2_VRAM_A0);
    slBMPaletteNbg1(0);
    slColRAMOffsetNbg1(0);
    slPriorityNbg1(1);
    slPrioritySpr0(4);
    slPriorityNbg0(7);
    slScrAutoDisp(NBG0ON | NBG1ON);
    fieldGlass(land);
    if (land) {
        skyInstall(id-1);
        slBitMapNbg1(COL_TYPE_256,BM_1024x256,(void *)VDP2_VRAM_A0);
        phaseBank=0;
        terrainScarsPalette(SUN_ROCK);
        surfaceTransfer(); visibleSite=fieldSite;
        phasePending=0; phaseTick=0;
        slIntFunction(phaseTransferred);
        return;
    }
    if (id>=ART_CHART && id<ART_CHART+3) {
        unpackPlate(campaignAtlas(id-ART_CHART)+36);
        return;
    }
    if (id==10 || id==11) { matte(orbitalMatte(),id-9); return; }
    if (id>=ART_PHASE && id<ART_PHASE+3) {
        slBitMapNbg1(COL_TYPE_256,BM_512x256,(void *)VDP2_VRAM_A0);
        phaseMap(id-ART_PHASE,(volatile unsigned short *)VDP2_VRAM_A0);
        phaseColors(id-ART_PHASE,0,(volatile unsigned short *)VDP2_COLRAM);
        phaseTick=0;
        phaseBank=0;
        phasePending=0;
        slIntFunction(phaseTransferred);
        return;
    }
    if (id>=ART_BRIDGE) matte(solsticeDecks,4+id-ART_BRIDGE);
    else if (id>=7) matte(solsticeDecks,1+id-7);
    else if (id>=5) matte(orbitalMatte(),id==5?0:3);
    else { matte(solsticeDecks,0); canyonInstall(); logoInstall(); }
}
void art(int id) {
    int land=id>=1 && id<=3, boot=currentArt<0;
    if (id==currentArt && (!land || visibleSite==fieldSite)) return;

    if (boot) { slTVOff(); slSynch(); revealArt=1; }
    else holdPicture();
    emerge=0;
    installArt(id,land);

    if (lensCovered()) {
        /* The optical dive finishes in black. Match that value until
           the first VDP1 list, camera and text all reach scanout. */
        emerge=9;
        slColOffsetBUse(NBG0ON|NBG1ON|SPRON);
        slColOffsetB(-255,-255,-255);
        slColOffsetOn(NBG0ON|NBG1ON|SPRON);
    }
    if (!boot) {
        if (land) slSynch();  /* let the camera and line table latch under the cover */
        slPriorityNbg0(0);  /* atomically uncover the complete incoming A0 */
        slSynch();
        revealHud=1;
        clearText();
    }
}
void backdropMotion(unsigned frame) {
    if (currentArt==0) {
        int t=((frame+112)>>4)%28;
        canyonBank=t>14?28-t:t;
        slLineScrollTable1((void *)(CANYON_LINES+canyonBank*256));
    }
    if (currentArt>=ART_PHASE && currentArt<ART_PHASE+3) {
        /* Never overwrite a bank until a VBlank has transferred the last
           selection. If rendering overruns, drop the intermediate palette
           rather than wait or write a potentially visible bank. */
        if (phaseTick && phaseTick<=111 &&
            (!phasePending || phaseVblank!=phaseSelectedAt)) {
            phaseBank ^= 1;
            phaseColors(currentArt-ART_PHASE,phaseTick,
                        (volatile unsigned short *)(VDP2_COLRAM+phaseBank*512));
            slBMPaletteNbg1(phaseBank);
            /* Sampling after the call is conservative if interrupted within
               it: in that case wait for the following transfer instead. */
            phaseSelectedAt=phaseVblank;
            phasePending=1;
        }
        if (phaseTick<=111) ++phaseTick;
        return;
    }
    if (!lensActive()) atmosphere(currentArt,frame,camera);
}
void present(void) {
    if (emerge) {
        int t=--emerge;
        if (t) {
            int lift=t==8?-255:-4*t*t;
            slColOffsetBUse(NBG0ON|NBG1ON|SPRON);
            slColOffsetB(lift,lift,lift);
        } else {
            /* Selecting A also enables it. Only the moving sun or bridge
               owns a live A value. The launch sky must never inherit
               the chart's final -256 exposure. Retire B in either case. */
            slColOffsetB(0,0,0);
            slColOffsetOff(NBG0ON|NBG1ON|SPRON);
            if (fieldGlassEnabled || currentArt>=ART_BRIDGE) {
                slColOffsetAUse(NBG1ON);
                slColOffsetOn(NBG1ON);
            } else {
                slColOffsetA(0,0,0);
                slColOffsetOff(NBG1ON);
            }
        }
    }
    if (menuAlphaApplied!=menuAlphaWanted) applyMenuAlpha(menuAlphaWanted);
    if (revealHud) {
        slBitMapNbg0(COL_TYPE_32768, BM_512x256, (void *)VDP2_VRAM_B0);
        slScrAutoDisp(NBG0ON|NBG1ON);
        slPriorityNbg0(7);
        revealHud=0;
    }
    slSynch();
    armoryPresent();
    if (revealArt) {
        revealArt = 0;
        slTVOn();
    }
}
Point projectSurface(int u,int v,int z) {
    /* Snap world and camera independently. Odd camera positions must translate
       the whole field, not reshape every other edge of the tessellation. */
    int x=200+u-v,y=91+((u+v)>>1);
    Point p={x-scrollX(),y-scrollY()-z-reliefHeight(x,y)};
    return p;
}
Point project(int u,int v,int z) {
    Point p=projectSurface(u,v,z);
    p.v+=terrainDent(u,v);
    return p;
}
static void quad(Point a, Point b, Point c, Point d, Uint16 color, int depth) {
    SPRITE p = {0};
    p.CTRL = 4;
    p.PMOD = 0xc0;
    p.COLR = color;
    p.XA = a.u - 160;
    p.YA = a.v - 112;
    p.XB = b.u - 160;
    p.YB = b.v - 112;
    p.XC = c.u - 160;
    p.YC = c.v - 112;
    p.XD = d.u - 160;
    p.YD = d.v - 112;
    slSetSprite(&p, depth * 65536);
}

static void tile(int u, int v, int w, int d, int z, Uint16 color, int depth) {
    Point a=project(u,v,z);
    if (w<=5 && d<=5) {
        /* One ground sample for a single small fitting, rather than four. */
        int parity=(u+v)&1;
        quad(a,(Point){a.u+w,a.v+((parity+w)>>1)},
               (Point){a.u+w-d,a.v+((parity+w+d)>>1)},
               (Point){a.u-d,a.v+((parity+d)>>1)},color,depth);
    } else
        quad(a,project(u+w,v,z),project(u+w,v+d,z),project(u,v+d,z),color,depth);
}

Uint16 celScratch[FORT_BYTES/2];
void unpackCel(const unsigned char *p,Uint16 *dst,int bytes) {
    unsigned char *out=(unsigned char *)dst,*end=out+bytes;
    while (out<end) {
        int tag=*p++;
        if (tag<128) {
            int n=tag+1;
            do { *out++=*p++; } while (--n);
        } else {
            int n=(tag&127)+3,distance=(p[0]<<8)|p[1];p+=2;
            do { *out=out[-distance];out++; } while (--n);
        }
    }
}
static void expandField(const Uint16 *record,int pose,Uint16 *dst) {
    int tag=record[16+pose];
    unpackCel((const unsigned char *)record+(tag&32767),dst,FRAME_BYTES);
    if (tag&32768) for (int i=0;i<FRAME_BYTES/2;i++) dst[i]^=celScratch[FRAME_BYTES/2+i];
}
const Uint16 *loadFieldPose(const Uint16 *record,int pose) {
    if (record[16+pose]&32768) expandField(record,0,celScratch+FRAME_BYTES/2);
    expandField(record,pose,celScratch);
    return celScratch;
}
static int fieldUnits(const unsigned char *cut,int offset) {
    return (cut[offset]<<8)|cut[offset+1];
}

static const unsigned char *installSheets(const unsigned char *p,int addr,int count,int bytes) {
    volatile Uint16 *dst=(volatile Uint16 *)(SpriteVRAM+addr);
    while (count--) {
        int n=(p[0]<<8)|p[1];
        unpackCel(p+2,celScratch,bytes);
        for (int j=0;j<bytes/2;j++) *dst++=celScratch[j];
        p+=2+n;
    }
    return p;
}

/* CPU copy is also consumed by the armory and portrait. */
const Uint16 *acePalette(int race) {
    static Uint16 palettes[3][16];
    static int ready;
    static const unsigned char tone[3][3]={{12,21,31},{29,20,8},{23,10,27}};
    if (!ready) {
        for (int fleet=0;fleet<3;fleet++) {
            const Uint16 *src=chassisPalette(fleet,0);
            palettes[fleet][0]=src[0];
            for (int i=1;i<16;i++) {
                Uint16 c=src[i];
                int r=c&31,g=(c>>5)&31,b=(c>>10)&31;
                int light=(r*3+g*6+b)/10;
                if (!(c&0x8000) || light<4) { palettes[fleet][i]=c; continue; }
                int hi=r>g?r:g, lo=r<g?r:g;
                if (b>hi) hi=b;
                if (b<lo) lo=b;
                if (hi-lo>7 && light>12) {
                    r=fleet==0?14:31;
                    g=fleet==0?31:fleet==1?27:13;
                    b=fleet==0?31:fleet==1?12:24;
                } else {
                    r=(r+tone[fleet][0]*light/17)/2;
                    g=(g+tone[fleet][1]*light/17)/2;
                    b=(b+tone[fleet][2]*light/17)/2;
                    if (r>31) r=31;
                    if (g>31) g=31;
                    if (b>31) b=31;
                }
                palettes[fleet][i]=RGB(r,g,b);
            }
        }
        ready=1;
    }
    return palettes[race];
}

static void prismInstall(void);

/* Preserve clear pixels, ink and near-white highlights. The amber ramp is
   blended with a quarter of the source color so specialist materials retain
   some of their individual character without losing the rival silhouette. */
static void installRivalCluts(void) {
    static const unsigned char red[32]={
        0,1,3,4,6,7,9,10,12,13,15,16,18,19,21,22,
        24,25,27,28,30,31,31,31,31,31,31,31,31,31,31,31
    };
    volatile Uint16 *dst=(volatile Uint16 *)(SpriteVRAM+RIVAL_CLUT_BASE);
    for (int race=0;race<3;race++) for (int kind=0;kind<KINDS;kind++)
        for (int variant=0;variant<2;variant++) {
            const Uint16 *src=unitPalette(race,kind,variant);
            for (int i=0;i<16;i++) {
                Uint16 c=src[i];
                int r=c&31,g=(c>>5)&31,b=(c>>10)&31;
                int light=(2*r+5*g+b)>>3;
                if (i && (c&0x8000) && light>3 && light<28)
                    c=RGB((3*red[light]+r)>>2,(3*light+g)>>2,
                          (3*(light>>2)+b)>>2);
                *dst++=c;
            }
        }
}

static void lightAtlas(void);
typedef struct {
    unsigned char active, resident[2];
} MotionSlots;
static MotionSlots fortSlots[9],neutralSlots[6];

static void installMapGlyphs(void);
static void fieldFurniture(void) {
    static int resident;
    if (resident) return;
    resident = 1;
    prismInstall();
    lightAtlas();
    /* Index zero stays transparent. Small changes in opacity reveal the
       ground texture through the cast without a mesh or temporal dithering. */
    static const Uint16 shade[16]={0,0x5a81,PLANET_GLASS_SHADOW,0x5281,0x6281};
    volatile Uint16 *shadow=(volatile Uint16 *)(SpriteVRAM+FOUNDATION_CLUT);
    for (int i=0;i<16;i++) *shadow++=shade[i];
    for (unsigned i=0;i<sizeof(foundationWords)/sizeof(*foundationWords);i++)
        *shadow++=foundationWords[i];
    const unsigned char *sheet=installSheets(fieldSheets,PROP_A,3,PROP_BYTES);
    sheet=installSheets(sheet,PROP_B,3,PROP_BYTES);
    installSheets(sheet,LANDMARK_BASE,3,LANDMARK_BYTES);
    installRivalCluts();
    installMapGlyphs();
    volatile Uint16 *v;
    v = (volatile Uint16 *)(SpriteVRAM + SPECIALIST_VRAM);
    for (int i = 0; i < SPECIALIST_BYTES/2; i++) v[i] = specialistCluts[i];
    v=(volatile Uint16 *)(SpriteVRAM+ELITE_CLUT_BASE);
    for (int race=0;race<3;race++) {
        const Uint16 *src=acePalette(race);
        for (int i=0;i<16;i++) *v++=src[i];
    }
    v = (volatile Uint16 *)(SpriteVRAM + BASE_ART);
    const unsigned char *src=fieldForts;
    for (int record=0;record<13;record++) {
        int bytes=record<9 ? FORT_BYTES : record<12 ? RELAY_BYTES : CONTACT_BYTES;
        int packed=(src[0]<<8)|src[1];
        src+=2;
        unpackCel(src,celScratch,bytes);
        src+=packed;
        for (int i=0;i<bytes/2;i++) *v++=celScratch[i];
        if (record==8) src=fieldFittings;
    }
}
/* Banks never change while a match is running. A third fleet cannot enter
   an existing battle; its memory can safely host the active fleet's cels. */
/* Index one is the silhouette ink on every Lantern model. Keep two
   immutable pilot palettes for the current fleet. Cycling units now
   costs one CLUT selection instead of a second sprite or a VRAM rewrite. */
enum { PILOT_INK = 0x67580 };
static void pilotPalettes(int race) {
    volatile Uint16 *dest=(volatile Uint16 *)(SpriteVRAM+PILOT_INK);
    for (int kit=0;kit<2;kit++) {
        const Uint16 *src=unitPalette(race,0,kit);
        for (int i=0;i<16;i++) *dest++=i==1 ? RGB(9,31,26) : src[i];
    }
}
static const unsigned char *activeCuts;
static int studyTurn=-1;
static const Uint16 *loadTurn(int turn,int words) {
    if (studyTurn!=turn) {
        const Uint32 *dir=(const Uint32 *)BEARING_DATA;
        unpackCel(BEARING_DATA+dir[1+turn],turnScratch,FIELD_POSES*words*2);
        studyTurn=turn;
    }
    return turnScratch;
}
/* A partially installed bank is never exposed to the actors. During
   flight, transfer one bearing per frame into retired texture space.
   Synchronous entry (including checkpoint restore) fills any holes. */
static unsigned char staged[BEARINGS];
static const unsigned char *stageCuts;
void releaseFieldSheets(void) { activeCuts=stageCuts=0; }

static const unsigned char *chooseCuts(int a,int b) {
    int pair=(a==2 || b==2)?((a==1 || b==1)?2:1):0;
    const unsigned char *cuts=fieldCuts+pair*BEARINGS*8;
    if (cuts!=stageCuts) {
        for (int k=0;k<BEARINGS;k++) staged[k]=0;
        stageCuts=cuts; activeCuts=0;
    }
    return cuts;
}
static void fillBearing(const unsigned char *cut,int k) {
    volatile Uint16 *v;
    int turn=k-CHASSIS_COUNT;
    int id=turn>=0?turn/4:k;
    const Uint16 *record=(const Uint16 *)((const unsigned char *)wingFrames+wingFrames[id]);
    int stride=fieldUnits(cut,6)*8, rowWords=cut[2]/4;
    v=(volatile Uint16 *)(SpriteVRAM+CHASSIS_VRAM+fieldUnits(cut,4)*8);
    for (int i=0;i<16;i++) *v++=record[i];
    if (turn>=0) {
        int words=rowWords*cut[3];
        const Uint16 *src=loadTurn(turn,words);
        for (int pose=0;pose<FIELD_POSES;pose++) {
            for (int i=0;i<words;i++) *v++=*src++;
            for (int i=words;i<stride/2;i++) *v++=0;
        }
        return;
    }
    Uint16 *idle=celScratch+FRAME_BYTES/2;
    expandField(record,0,idle);
    for (int pose=0;pose<FIELD_POSES;pose++) {
        const Uint16 *frame=idle;
        if (pose) {
            expandField(record,pose,celScratch);
            frame=celScratch;
        }
        frame+=cut[1]*12+cut[0]/4;
        for (int y=0;y<cut[3];y++,frame+=12)
            for (int x=0;x<rowWords;x++) *v++=frame[x];
        for (int i=rowWords*cut[3];i<stride/2;i++) *v++=0;
    }
}
void stageUnits(int a,int b,int first,int past) {
    const unsigned char *cuts=chooseCuts(a,b);
    for (int k=0;k<BEARINGS;k++) {
        const unsigned char *cut=cuts+8*k;
        if (staged[k] || !cut[2]) continue;
        if (past) {
            /* The local globe owns [first,past), or the lens owns the
               current, previous and all future poses. Both use the sky. */
            int start=CHASSIS_VRAM+8*fieldUnits(cut,4);
            int end=start+32+FIELD_POSES*8*fieldUnits(cut,6);
            if ((start<past && end>first) || (start<LENS_END && end>LENS_SKY)) continue;
        }
        fillBearing(cut,k);
        staged[k]=1;
        return;
    }
}
void paintUnits(void) {
    fieldFurniture();
    effectsInit();
    int a=game.race[0];
    const unsigned char *cuts=chooseCuts(a,game.race[1]);
    if (game.mission==-1) pilotPalettes(a);
    if (activeCuts==cuts) return;
    for (int k=0;k<BEARINGS;k++) {
        const unsigned char *cut=cuts+8*k;
        if (!cut[2] || staged[k]) continue;
        fillBearing(cut,k);
        staged[k]=1;
    }
    activeCuts=cuts;
}
/* Sort world footprints, not view-relative quotients. Panning must never
   change the order of two stationary actors which overlap on screen. */
int depthAt(Point p) {
    int sum=p.u+p.v;
    if (game.mission==-2) return 416-(sum>>2);
    /* SGL rejects sprites nearer than half the 160-unit screen distance.
       The old far HQ was at 76: its shadow survived but the building did
       not. Fit the complete 600x176 field, including the -8 weapon offset,
       between that near plane and the ground marks at 458. */
    return 440-((7*sum)>>4);
}
static int intersects(Point p,int left,int top,int right,int bottom) {
    return p.u+right>=0 && p.u+left<320 && p.v+bottom>=0 && p.v+top<224;
}
/* Each texel resolves to a pigment and one of four VDP2 mixing ratios. */
static void lightAtlas(void) {
    volatile Uint16 *w=(volatile Uint16 *)(SpriteVRAM+PLANET_LIGHT_BASE);
    for (int race=0;race<3;race++) {
        static const unsigned char level[5]={0,3,1,2,4};
        for (int j=0;j<16;j++)
            *w++=j>0 && j<5 ? (0x4000|(level[j]<<11)|(0x284+race)) : 0;
    }
    for (int y=0;y<16;y++) for (int x=0;x<32;x+=4) {
        unsigned word=0;
        for (int i=0;i<4;i++) {
            int dx=2*(x+i)-31,dy=4*y-30,d=dx*dx+dy*dy;
            word=word*16+(d>930?0:d>550?1:d>245?2:d>65?3:4);
        }
        *w++=word;
    }
}
void groundLight(Point p,int race,int radius) {
    if (!intersects(p,-radius,-radius/2,radius,radius/2)) return;
    SPRITE s={0}; s.CTRL=1; s.PMOD=0x88;
    s.COLR=(PLANET_LIGHT_BASE+32*race)/8; s.SRCA=PLANET_LIGHT_TEX/8; s.SIZE=0x410;
    s.XA=p.u-160-radius; s.XC=p.u-160+radius;
    s.YA=p.v-112-radius/2; s.YC=p.v-112+radius/2;
    /* Under physical VDP1 geometry, including wounds and tactical paint. */
    slSetSprite(&s,490*65536);
}

/* One fixed cast per visible building. Share its relief/dent-corrected
   anchor with the body, but cull independently: a tall tower off the left
   edge can still cast onto the viewport. Farther than paint, wreckage and
   units; never punch a palette-coded hole through an opaque foreground cel. */
static void foundationShadow(Point foot,int index) {
    int x=foot.u+foundationCel[index].x, y=foot.v+foundationCel[index].y;
    int w=foundationCel[index].w, h=foundationCel[index].h;
    if (x>=320 || y>=224 || x+2*w<=0 || y+2*h<=0) return;
    SPRITE s={0};
    s.CTRL=1; s.PMOD=0x88;
    s.COLR=FOUNDATION_CLUT/8;
    s.SRCA=FOUNDATION_TEX/8+(foundationCel[index].word>>2);
    s.SIZE=((w>>3)<<8)|h;
    s.XA=x-160; s.YA=y-112; s.XC=s.XA+2*w-1; s.YC=s.YA+2*h-1;
    slSetSprite(&s,488*65536);
}
/* Ground-only blend layer: all actor sprites sort in front of depth 464. */
static void contact(Point screen,int shape) {
    static const unsigned char cuts[5][4]={
        {4,4,24,6}, {4,3,24,9}, {0,2,32,10}, {0,2,32,9}, {8,5,16,5}
    };
    SPRITE sprite={0};
    sprite.PMOD=0x80; /* Color-bank mask; zero transparent, one optical shadow. */
    sprite.COLR=PLANET_CONTACT_BANK;
    sprite.SRCA=(CONTACT_ART+32+shape*32*12/2)/8;
    sprite.SIZE=((cuts[shape][2]/8)<<8)|cuts[shape][3];
    sprite.XA=screen.u-160-16+cuts[shape][0];
    sprite.YA=screen.v-112-6+cuts[shape][1];
    slSetSprite(&sprite,464*65536);
}
/* Crests sort behind every chassis, but in front of ground contacts. */
static void crest(int index,int x,int y) {
    SPRITE sprite={0};
    sprite.PMOD=0x88;
    sprite.COLR=CREST_CLUT/8;
    sprite.SRCA=(CREST_ART+64*index)/8;
    sprite.SIZE=(2<<8)|8;
    sprite.XA=x-160-8;
    sprite.YA=y-112;
    slSetSprite(&sprite,458*65536);
}
static void unitMarks(int side,int index,Point p,int top) {
    int x=p.u, y=p.v-36+top-6;
    int lead=!side && index==tac.lead;
    crest(side?1:0,x,y);
    if (game.mission!=-2) return;
    if (lead) crest(2,x,y-7);
    if ((!side && game.race[0]==0 && tac.chapter==1 && index==2) ||
        (side && tac.stage<2 && tac.chapter==2 && game.race[0]==0 &&
         index==tac.stage*2) ||
        (side && tac.stage<2 && tac.chapter==1 && game.race[0]==2 &&
         (index==tac.stage*2 ||
          (index==tac.stage*2+1 && game.field[1][tac.stage*2].hp<=0))))
        crest(side?4:3,x+(lead?16:0),y-7);
}
#include "living_actors.inc"
#include "weather.inc"
/* Projected headings SE, S, SW, W, NW, N, NE, E. Both consumers
   reflect the image after picking the appropriate orthographic camera. */
static const signed char angle[8]={-1,1,-1,3,0,2,0,3};
static const unsigned char *vehicleCut(int idx,int facing) {
    int a=angle[facing];
    int bearing=a<0?idx:CHASSIS_COUNT+idx*4+a;
    return activeCuts+8*bearing;
}
/* Live Armory views share the install scratch. A turn costs one
   decompression. Later poses read the same cropped strip in work RAM. */
const Uint16 *studyBearing(int race,int kind,int facing,int pose) {
    if (angle[facing]<0) return loadFieldPose(chassisPalette(race,kind),pose);
    int idx=chassisIndex(race,kind);
    const unsigned char *cut=vehicleCut(idx,facing);
    int row=cut[2]>>2,words=row*cut[3];
    const Uint16 *src=loadTurn(idx*4+angle[facing],words)+pose*words;
    for (int n=0;n<FRAME_BYTES/2;n++) celScratch[n]=0;
    Uint16 *out=celScratch+12*cut[1]+(cut[0]>>2);
    for (int y=0;y<cut[3];y++,out+=12)
        for (int x=0;x<row;x++) out[x]=*src++;
    return celScratch;
}
static void drawVehicle(int s, int i,unsigned frame,int pilot) {
    Vehicle *v = &game.field[s][i];
    Point pos = v->position;
    if (v->hp <= 0)
        return;
    int race = game.race[s], k = v->kind, depth = depthAt(pos);
    Point p = project(pos.u, pos.v, 0);
    if (!intersects(p,-25,-38,25,8)) return;
    static const unsigned char shadow[3][KINDS]={
        {0,1,2,3,2}, {1,0,0,0,1}, {4,3,0,3,1}
    };
    if (game.locale==2 && game.fighting && (pursuing[s][i] || game.mission==-2) &&
        wakeBudget && inChannel(pos)) {
        /* A wake runs behind its owner and all foreground actors. Give
           both sides the same fixed budget even on an 80-unit field. */
        if (wakeCount[s]<wakeBudget) {
            Point h=heading[v->facing];
            int age=(game.tick+i*11)&31;
            int w=7+(age>>1), x=p.u-((h.u-h.v)*(age+8)>>5);
            int y=p.v-((h.u+h.v)*(age+8)>>6);
            skyLayer(AIR_WAKE,0,x-w,y-(w>>1),2*w,w,0,487);
            wakeCount[s]++;
        }
    }
    contact(p,shadow[race][k]);
    if (v->variant)
        tile(pos.u + 3, pos.v + 4, 3, 2, 1, RGB(31, 22, 6), 459);
    /* A reloading chassis can still be pursuing a new target. Drive its
       gait from the simulation's range decision, not a guessed cooldown. */
    static const unsigned char stride[3][KINDS]={{0,1,1,0,1},{1,0,1,1,0},{0,0,1,0,1}};
    /* Ten keys sampled over 32 ticks, without an integer division in the
       80-body render loop. Successive keys describe one complete gait. */
    int pose=0;
    if (v->flash) {
        static const unsigned char discharge[]={15,15,14,13,12,12,11};
        pose=discharge[v->flash>6?6:v->flash];
    } else if (game.fighting && pursuing[s][i]) {
        unsigned phase=((game.tick>>(stride[race][k]))+i*7)&31;
        pose=1+((phase*10)>>5);
    } else if (game.fighting && v->cooldown>0 && v->cooldown<=4) pose=11;
    int idx=chassisIndex(race,k);
    const unsigned char *cut=vehicleCut(idx,v->facing);
    int addr=CHASSIS_VRAM+fieldUnits(cut,4)*8;
    SPRITE sprite = {0};
    Point facing = heading[v->facing];
    sprite.CTRL = (facing.u - facing.v < 0 || (facing.u == facing.v && s)) ? 0x10 : 0;
    sprite.PMOD = 0x88;
    sprite.COLR = (s && game.race[0]==game.race[1]
                   ? RIVAL_CLUT_BASE+(idx*2+(v->variant!=0))*32
                   : !s && k==0 && !v->variant && (game.kits&ACE_LICENSE)
                     ? ELITE_CLUT_BASE+race*32
                     : v->variant ? SPECIALIST_VRAM+idx*32 : addr)/8;
    if (!s && i==pilot) {
        sprite.COLR=(PILOT_INK+32*(v->variant!=0))/8;
        /* A pilot stays above overlapping chassis and scenery, below
           the shield reaction and meters. Keep clear of SGL's near plane. */
        depth=depth>Z_PILOT+25?depth-25:Z_PILOT;
    }
    sprite.SIZE = ((cut[2]/8) << 8) | cut[3];
    sprite.SRCA = (addr + 32 + pose*fieldUnits(cut,6)*8)/8;
    sprite.XA = p.u - 160 - 24 + ((sprite.CTRL & 0x10) ? 48-cut[0]-cut[2] : cut[0]);
    sprite.YA = p.v - 112 - 36 + cut[1];
    fieldLighting(&sprite,p,frame,v->flash,sprite.CTRL&0x10);
    if (!pose) restingBody(&sprite,race,k,s,i,frame,depth);
    else slSetSprite(&sprite,depth*65536);
    unitMarks(s,i,p,cut[1]);
}
/* Both live slots start as pose zero. A model has one phase per frame, so
   multiple visible instances can submit the same slot without overwriting it. */
static int motionSlot(MotionSlots *state,const unsigned char *bank,int id,
                      unsigned frame,int address,int paletteBytes,int width,int height) {
    unsigned pose=(((frame+(id&1))>>1)+id*7)&(MOTION_POSES-1);
    int slot=state->active;
    if (state->resident[slot]==pose) return slot;
    slot^=1;
    if (state->resident[slot]!=pose) {
        const MotionClip *c=((const MotionClip *)bank)+id;
        unsigned words=c->w>>3,rows=c->h;
        const Uint32 *src=(const Uint32 *)(bank+c->offset)+pose*words*rows;
        volatile Uint32 *dst=(volatile Uint32 *)(SpriteVRAM+address+paletteBytes+
                                  slot*width*height/2+c->y*width/2+c->x/2);
        for (unsigned j=0;j<rows;j++,dst+=width/8)
            for (unsigned k=0;k<words;k++) dst[k]=*src++;
        state->resident[slot]=pose;
    }
    state->active=slot;
    return slot;
}
static void structures(int s,unsigned frame) {
    int race = game.race[s];
    for (int t = 0; t < 3; t++) {
        Point p = building(s, t);
        Point pos = project(p.u, p.v, 0);
        Defense *d = t < 2 ? &game.fort[s][t] : 0;
        int dead = d ? d->hp <= 0 : game.base[s] <= 0;
        foundationShadow(pos,((race*3+t)*2+s)*2+dead);
        if (!intersects(pos,-28,-44,28,12))
            continue;
        int w = t == 2 ? 22 : 12, depth = depthAt(p), x = p.u - w / 2, y = p.v - w / 2;
        int id=race*3+t,addr=BASE_ART+id*FORT_BYTES;
        int pose=dead?2:motionSlot(&fortSlots[id],FORT_MOTION_DATA,id,frame,addr,32,56,48);
        SPRITE sprite = {0};
        sprite.CTRL = s ? 0x10 : 0;
        sprite.PMOD = 0x88;
        sprite.COLR = addr/8;
        sprite.SIZE = (7 << 8) | 48;
        sprite.SRCA = (addr+32+pose*56*48/2)/8;
        sprite.XA = pos.u - 160 - 28;
        sprite.YA = pos.v - 112 - 44;
        if (!dead) fieldLighting(&sprite,pos,frame,d?d->flash:0,s);
        slSetSprite(&sprite, depth * 65536);
        if (d && !dead) {
            for (int n = 0; n < d->level; n++)
                tile(x + 2 + 3 * n, y + w - 2, 2, 2, 1, accent[race], depth - 4);
        }
    }
}
/* Give shore props a permanent berth outside the fort column. Their world
   coordinates must not pop when a defender is destroyed or the camera pans. */
static Point shoreBerth(int u,int v,int radius) {
    Point p={u,v};
    if (game.mission!=-2 && ((v<0 && u>364) || (v>FIELD_WIDTH && u<216))) {
        Point g=building(v<0,0);
        int d=(u-v)-(g.u-g.v), room=28+radius+5;
        if (d>-room && d<room) p.u+=v<0?-room-d:room-d;
    }
    return p;
}
static void basinProp(int u, int side, int loc) {
    int seed = u / 40;
    int v=side?(game.mission==-2?WIDTH:FIELD_WIDTH)+18+(seed&3)*3:-15-((seed*5)&15);
    Point pos=shoreBerth(u+18,v,20),p=project(pos.u,v,0);
    int frame = loc * 2 + ((seed / 3 + side) & 1);
    int addr = frame < 3 ? PROP_A + frame * PROP_BYTES : PROP_B + (frame - 3) * PROP_BYTES;
    int w = 30 + (seed % 3) * 5, h = w * 56 / 48;
    if (!intersects(p,-w/2,-h,(w+1)/2,0)) return;
    SPRITE sprite = {0};
    sprite.CTRL = 2;
    sprite.PMOD = 0x88;
    sprite.COLR = addr / 8;
    sprite.SRCA = (addr + 32) / 8;
    sprite.SIZE = (6 << 8) | 56;
    sprite.XA = p.u - 160 - w / 2; sprite.YA = p.v - 112 - h;
    sprite.XB = sprite.XA + w; sprite.YB = sprite.YA;
    sprite.XC = sprite.XB; sprite.YC = sprite.YA + h;
    sprite.XD = sprite.XA; sprite.YD = sprite.YC;
    slSetSprite(&sprite, depthAt(pos) * 65536);
}

/* Set pieces occupy a turnout off the navigable ground. */
static void installation(int u,int v,int loc,unsigned frame) {
    Point pos=shoreBerth(u,v,28),p=project(pos.u,pos.v,0);
    foundationShadow(p,36+loc);
    if (!intersects(p,-28,-56,27,7)) return;
    int addr=LANDMARK_BASE+loc*LANDMARK_BYTES;
    /* A nursery breathes more slowly than a drive motor. Berths of the
       same model must share the source while this command list is live. */
    int pose=motionSlot(&neutralSlots[loc],NEUTRAL_MOTION_DATA,loc,frame>>(loc==2),addr,32,56,64);
    SPRITE spr={0};
    spr.PMOD=0x88; spr.SIZE=(7<<8)|64;
    spr.SRCA=(addr+32+pose*(56*64/2))/8; spr.COLR=addr/8;
    spr.XA=p.u-160-28; spr.YA=p.v-112-56;
    slSetSprite(&spr,depthAt(pos)*65536);
}
static void irisGrid(int u) {
    if (u<PULSE_MIN_U || u>=PULSE_MAX_U) return;
    int t=game.tick%PULSE_PERIOD;
    int impact=game.fighting && game.tick>=PULSE_PERIOD && t<14;
    int warn=game.fighting && t>=PULSE_PERIOD-PULSE_WARNING;
    Uint16 ink=impact ? RGB(31,28,16) : warn && ((t>>2)&1) ? RGB(31,16,4) : RGB(19,8,7);
    tile(u,1,38,2,1,ink,479);
    tile(u,FIELD_WIDTH-3,38,2,1,ink,479);
    if (u==PULSE_MIN_U || u+40==PULSE_MAX_U)
        tile(u==PULSE_MIN_U?u:u+38,1,2,FIELD_WIDTH-2,1,ink,478);
    if (warn || impact) {
        int scan=impact ? t*3 : (t&15)*2;
        tile(u+scan,3,2,FIELD_WIDTH-6,1,ink,480);
    }
}
static void relay(unsigned frame) {
    Point p = activeRelay(), screen=project(p.u,p.v,0);
    foundationShadow(screen,39+game.locale);
    if (!intersects(screen,-44,-80,44,22)) return;
    int u=p.u, v=p.v, depth=depthAt(p);
    int ink=game.relayOwner==0 ? RGB(5,31,24) : game.relayOwner==1 ? RGB(31,10,8) : RGB(31,23,10);
    int owner=game.relayOwner==0 ? 1 : game.relayOwner==1 ? 2 : 0;
    if (stormMode()) signalColumn(screen,owner,frame);
    groundLight(screen,game.relayOwner>=0 ? game.race[game.relayOwner] : game.locale,16+(int)((frame>>2)&3));
    int addr=RELAY_ART+game.locale*RELAY_BYTES;
    for (int i=-1;i<=1;i+=2) for (int j=-1;j<=1;j+=2) {
        tile(u+i*16-2,v+j*16,5,1,1,ink,478);
        tile(u+i*16,v+j*16-2,1,5,1,ink,478);
    }
    SPRITE sprite={0};
    sprite.PMOD=0x88;
    sprite.COLR=(addr+owner*32)/8;
    int slot=motionSlot(&neutralSlots[3+game.locale],NEUTRAL_MOTION_DATA,
                        3+game.locale,frame,addr,3*32,32,32);
    sprite.SRCA=(addr+3*32+slot*32*32/2)/8;
    sprite.SIZE=(4<<8)|32;
    sprite.XA=screen.u-160-16;
    sprite.YA=screen.v-112-26;
    slSetSprite(&sprite,depth*65536);
}
#include "prism_objective.inc"

#include "prism_land.inc"
void arena(unsigned frame) { arenaForPilot(frame,-1); }
void arenaForPilot(unsigned frame,int pilot) {
    int loc = game.locale;
    /* NBG1 registers latch one presentation BEFORE the VDP1 list built
       below reaches scanout. Feed the matching previously submitted camera. */
    surfaceScroll(submittedScroll);
    displayedScroll=submittedScroll;
    submittedScroll=(Point){scrollX(),scrollY()};
    int end=game.mission==-2?TAC_LENGTH:LENGTH;
    for (int u=0;u<end;u+=80) {
        if (u<camera-300 || u>camera+260) continue;
        basinProp(u,(u/80+fieldSite)&1,loc);
    }
    weather(loc,frame);

    terrainScarsDraw();
    if (game.mission==BLACK_IRIS)
        for (int u=PULSE_MIN_U;u<PULSE_MAX_U;u+=40) irisGrid(u);
    int anchor=102+(fieldSite*29%90);
    /* One machine on the near bank, visible at the relay inspection stop.
       Two far-bank berths left the moving heads behind the upper HUD. */
    if (game.mission!=-2) installation(290+8*loc,FIELD_WIDTH+8,loc,frame);
    else installation(anchor,-12,loc,frame);
    installation(anchor+321,-12,loc,frame);
    if (game.mission==-2) {
        installation(anchor+651,-12,loc,frame);
        prismGates(frame);
        tacObjective(frame);
    } else {
        relay(frame);
    }
    for (int s = 0; s < 2; s++) {
        if (game.mission!=-2) structures(s,frame);
        for (int i = 0; i < game.count[s]; i++)
            drawVehicle(s,i,frame,pilot);
    }
}

static void rails(int u,int v,int w,int h,int ink,int depth) {
    tile(u,v,w,1,0,ink,depth);tile(u,v+h-1,w,1,0,ink,depth);
    tile(u,v,1,h,0,ink,depth);tile(u+w-1,v,1,h,0,ink,depth);
}
void deploymentGrid(int column,int row,int kind,int variant,int moving) {
    const Slot *held=moving<0?0:slotAt(0,moving%COLUMNS,moving/COLUMNS);
    if (held) { kind=held->kind; variant=held->variant; }
    Point p=cell(0,column,row),size=footprint(game.race[0],kind);
    if (held) {
        const Slot *dest=slotAt(0,column,row);
        if (dest) p=cell(0,dest->column,dest->row);
    }
    int fit=held?fitsMove(0,held->column,held->row,column,row):fitsCell(0,column,row,kind);
    for (int i=0;i<game.slots[0];i++) {
        const Slot *s=&game.roster[0][i];Point b=cell(0,s->column,s->row),f=footprint(game.race[0],s->kind);
        rails(b.u-7,b.v-7,16*f.u-2,16*f.v-2,RGB(11,21,20),461);
    }
    for (int c=0;c<COLUMNS;c++) for (int r=0;r<ROWS;r++) {
        Point b=cell(0,c,r),s=project(b.u-1,b.v-1,0);
        if (s.u>=-2 && s.u<322 && s.v>=24 && s.v<164)
            quad(s,(Point){s.u+2,s.v+1},(Point){s.u,s.v+1},
                   (Point){s.u-2,s.v+1},PLANET_GLASS_GRID,490);
    }
    rails(p.u-8,p.v-8,16*size.u,16*size.v,fit?RGB(13,31,24):RGB(31,13,8),450);
    int reach=fleetRatings(0,kind,variant).reach;
    p.u+=(size.u-1)*8; p.v+=(size.v-1)*8;
    /* Fixed-point compass rose shows the weapon envelope, not sprite size. */
    static const signed char ring[16][2]={{64,0},{59,24},{45,45},{24,59},{0,64},
        {-24,59},{-45,45},{-59,24},{-64,0},{-59,-24},{-45,-45},{-24,-59},
        {0,-64},{24,-59},{45,-45},{59,-24}};
    for (int j=0;j<16;j++)
        tile(p.u+(reach*ring[j][0]>>6)+(ring[j][0]>0?1:ring[j][0]<0?-1:0)*(size.u-1)*4,
             p.v+(reach*ring[j][1]>>6)+(ring[j][1]>0?1:ring[j][1]<0?-1:0)*(size.v-1)*4,
             3,2,0,RGB(24,24,12),460);
}
static void markerBar(int x,int y,int w,int h,Uint16 color,int z) {
    quad((Point){x,y},(Point){x+w-1,y},(Point){x+w-1,y+h-1},(Point){x,y+h-1},color,z);
}
#include "tactical_map.inc"
static void selectedHull(int index) {
    const Vehicle *v=&game.field[0][index];
    Point p=project(v->position.u,v->position.v,0);
    if (p.u<0 || p.u>=320 || p.v<30 || p.v>184 || v->hp<=0) return;
    int kind=v->kind;
    int top=vehicleCut(chassisIndex(game.race[0],kind),v->facing)[1];
    int x=p.u-9,y=p.v-36+top-11;
    int full=fleetRatings(0,kind,v->variant).hull;
    int n=v->hp>=full?16:(v->hp*16+full-1)/full;
    if (y<28) y=28;
    /* Only the pilot has a hull bar. It stays readable through contact,
       even when a near chassis occludes the normal team crest. */
    markerBar(x,y,18,4,RGB(1,2,4),86);
    markerBar(x+1,y+1,n,2,n>8?RGB(8,31,25):n>4?RGB(31,24,7):RGB(31,9,6),85);
    if (v->shield>0) {
        int sh=v->shield>8?16:v->shield*2;
        markerBar(x+1,y-1,sh,1,RGB(11,22,31),84);
    }
    markerBar(x+8,y+4,3,2,RGB(31,31,25),84);
}
void fieldCursor(Point target,int selected,int wing) {
    if (selected<0) return;
    for (int i=0;i<game.count[0];i++) if ((wing || selected==i) && game.field[0][i].hp>0) {
        Point p=game.field[0][i].position;
        tile(p.u-6,p.v+5,12,2,1,RGB(10,31,22),451);
        if (i==selected && game.orderU[i]) rails(game.orderU[i]-6,game.orderV[i]-5,11,11,RGB(7,26,20),449);
    }
    selectedHull(selected);
    rails(target.u-7,target.v-7,15,15,RGB(31,27,11),448);
    tile(target.u-2,target.v-1,5,2,0,RGB(31,31,23),448);
}
