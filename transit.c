#include "display.h"
#include "transit.h"
#include "sector.h"
#include "cockpit.h"
#include "typography.h"
#include "sound.h"
#include "terrain_store.h"
#include "chassis_art.h"

/* The approach lives entirely in the idle first chassis allocation.
   Transfer a pose at its first use. The next battle invalidates this
   binding and reinstalls the correct matchup, even for the same fleets. */
enum { LENS_SIDE=128, POSE_BYTES=LENS_SIDE*LENS_SIDE, LANDSCAPE=LENS_SKY,
       NEBULA_BYTES=160*88/2+32, DUSK=LANDSCAPE+NEBULA_BYTES };
typedef char LensSpace[(CHASSIS_VRAM+16*POSE_BYTES==LANDSCAPE &&
                        DUSK+15*32==LENS_END && LENS_END<=0x5c380)?1:-1];
/* The title uses the same idle texture window as the orbital camera.
   A small highlight chases through eight indexed stripes. Nothing in the
   lettering is redrawn, and the sky scrolls on its own plane. */
extern const Uint16 solsticeType[];
void logoInstall(void) {
    const Uint32 *src=(const Uint32 *)(solsticeType+256);
    volatile Uint32 *dst=(volatile Uint32 *)(SpriteVRAM+CHASSIS_VRAM);
    volatile Uint16 *ink=(volatile Uint16 *)VDP2_COLRAM+256;
    releaseFieldSheets();
    for (int i=0;i<192*96/4;i++) *dst++=*src++;
    for (int i=0;i<256;i++) ink[i]=solsticeType[i];
    slSpriteType(0);
    slSpriteColMode(SPR_PAL_RGB);
}
void logoDraw(unsigned age) {
    volatile Uint16 *ink=(volatile Uint16 *)VDP2_COLRAM+256;
    int t=(age+495)&511;
    if (t<110) for (int j=0;j<8;j++) {
        int dx=t-j*10-19;
        int gain=16-(dx<0?-dx:dx);
        if (gain<-1) continue;
        if (gain<0) gain=0;
        for (int k=96+j*20;k<116+j*20;k++) {
            int c=solsticeType[k],r=c&31,g=(c>>5)&31,b=(c>>10)&31;
            ink[k]=RGB(r+((31-r)*gain>>5),g+((31-g)*gain>>5),b+((31-b)*gain>>5));
        }
    }
    int dt=age<36?36-age:0;
    SPRITE s={0};
    s.CTRL=0x501; s.PMOD=0xa0; s.COLR=0x100;
    s.SRCA=CHASSIS_VRAM/8; s.SIZE=0x1860;
    s.XA=10-160; s.YA=12-112-((dt*dt)>>6);
    s.XB=191; s.YB=95;
    slSetSprite(&s,172*65536);
}
static int chartX,chartY,fleet,armed;
static unsigned poses;
static int active,covered,returnPage,nextPose;
int lensActive(void) { return active; }
int lensCovered(void) { return active && covered; }
void lensRelease(void) { active=0; }
void lensCancel(void) {
    cancelPage();
    slColOffsetOff(NBG0ON|NBG1ON|SPRON);
    slZoomNbg1(65536,65536);
    slScrPosNbg1(0,0);
    lensRelease();
}
void lensBegin(int race,int node) {
    const unsigned char *fix=campaignAtlas(race)+node*4;
    chartX=(fix[0]<<8)|fix[1]; chartY=fix[2];
    poses=0; fleet=race; armed=0; active=1;
    covered=returnPage=nextPose=0;
    releaseFieldSheets();
    slSpriteType(0);
    slSpriteColMode(SPR_PAL_RGB);
    slPrioritySpr0(4);
    slColOffsetAUse(NBG1ON);
    slColOffsetA(0,0,0);
    slColOffsetBUse(NBG0ON|SPRON);
    slColOffsetB(0,0,0);
    slColOffsetOn(NBG0ON|NBG1ON|SPRON);
    requestObject(race,node);
}
static void install(unsigned addr,unsigned offset,int bytes) {
    const Uint32 *s=(const Uint32 *)(FIELD_DATA+offset);
    volatile Uint32 *d=(volatile Uint32 *)(SpriteVRAM+addr);
    for (int j=0;j<bytes/4;j++) d[j]=s[j];
}
int lensReady(void) {
    if (armed) return armed;
    armed=pageTick();
    if (armed>0) {
        const Uint16 *clut=(const Uint16 *)(FIELD_DATA+32);
        volatile Uint16 *ink=(volatile Uint16 *)VDP2_COLRAM+256;
        for (int i=0;i<256;i++) ink[i]=clut[i];
        install(LANDSCAPE,544,NEBULA_BYTES);
        /* Precompute a short bank of dark-to-full CLUTs in the gap.
           Changing the sprite's lookup address never touches live texels. */
        volatile Uint16 *sky=(volatile Uint16 *)(SpriteVRAM+DUSK);
        const Uint16 *colors=(const Uint16 *)(FIELD_DATA+544);
        for (int j=1;j<16;j++) for (int k=0;k<16;k++) {
            int c=colors[k];
            int r=(c&31)*j>>4,g=((c>>5)&31)*j>>4,b=((c>>10)&31)*j>>4;
            *sky++=RGB(r,g,b);
        }
    }
    return armed;
}

/* Returning to the current port cuts straight to descent. Cache one
   pose per presentation in the dormant chassis pages, then give the CD
   reader the entire remainder of the orbit. Never read a half-written
   FIELD_DATA page. The camera, nebula and pose bank are self-contained. */
int lensRevisit(int site) {
    if (!returnPage) {
        while (nextPose<16 && (poses&(1u<<nextPose))) nextPose++;
        if (nextPose<16) {
            int offset=nextPose*POSE_BYTES;
            install(CHASSIS_VRAM+offset,FIELD_META+offset,POSE_BYTES);
            poses|=1u<<nextPose++;
            if (nextPose<16) return 0;
        }
        requestSurface(site);
        returnPage=1;
    }
    if (returnPage==1) {
        int result=pageTick();
        if (result) returnPage=result>0?2:-1;
    }
    return returnPage!=1;
}
void lensStage(int race,int defender,int tick) {
    /* Retire a pose only after the following pose has completed a
       presentation. A skip leaves all missing bearings to landing. */
    if (tick<LENS_LOCK) return;
    int retired=(tick-LENS_LOCK)/6;
    int first=CHASSIS_VRAM+(retired>0?(retired-1)*POSE_BYTES:0);
    stageUnits(race,defender,first,LANDSCAPE);
}
static void card(int address,int palette,int mode,int size,int x,int y,int w,int h,int depth) {
    SPRITE s={0};
    s.CTRL=1|0x500;  /* zoom from upper left, XB/YB are lengths */
    s.PMOD=mode; s.COLR=palette; s.SRCA=address/8; s.SIZE=size;
    s.XA=x-160; s.YA=y-112; s.XB=w-1; s.YB=h-1;
    slSetSprite(&s,depth*65536);
}
static void object(int x,int y,int size,int pose) {
    if (armed!=1 || pose<0 || pose>15) return;
    int address=CHASSIS_VRAM+pose*POSE_BYTES;
    if (!(poses&(1u<<pose))) {
        install(address,FIELD_META+pose*POSE_BYTES,POSE_BYTES);
        poses|=1u<<pose;
    }
    /* Bank 1 of type-0 sprites, 256-colour bank mode. End codes are
       disabled because index 255 belongs to the palette. */
    card(address,0x100,0xa0,0x1080,x-size/2,y-size/2,size,size,353);
}
void lensCabin(int size,int pose) { object(160,100,size,pose); }

static void beam(int x,int y,int u,int v,int ink,int depth) {
    SPRITE p={0};
    p.CTRL=6; p.PMOD=0xc0; p.COLR=ink;
    p.XA=x-160; p.YA=y-112; p.XB=u-160; p.YB=v-112;
    slSetSprite(&p,depth*65536);
}
static int ease(int p,int duration) {
    if (p<0) return 0;
    if (p>=duration) return 1024;
    int a=p*1024/duration;
    return ((a*a)>>10)*(3072-2*a)>>10;
}
/* Two banks of parallax points streak away from the optical axis.
   Keep the foreground pass clear of the subject's illuminated contour. */
static void stars(int t) {
    unsigned seed=47139+fleet*101;
    for (int j=0;j<100;j++) {
        seed=seed*1664525u+1013904223u;
        int x=(int)((seed>>16)&511)-256,y=(int)((seed>>8)&255)-128;
        int q=(seed+(t<<((j&1)?2:1)))&255;
        int r=80+(q*q>>8);
        int u=160+(x*r>>8), v=101+(y*r>>8);
        if (u<1 || u>318 || v<22 || v>=185) continue;
        int light=(q<32?q:32)*((seed>>29)+3)>>5;
        if (q>223) light=light*(256-q)>>5;
        int streak=3+(t>68?t-68:0);
        int c=4+light*2;
        beam(u,v,u+(x*streak>>9),v+(y*streak>>9),RGB(c-2,c,c+4),470);
    }
}
void lensDraw(int tick,unsigned frame) {
    static const Uint16 tint[3]={RGB(7,28,27),RGB(31,24,12),RGB(21,31,13)};
    int focus=ease(tick,LENS_LOCK);
    int cx=chartX+((160-chartX)*focus>>10);
    int cy=chartY+((102-chartY)*focus>>10);
    int reciprocal=65536-42*focus;
    slZoomNbg1(reciprocal,reciprocal);
    /* At the edge ports a centred zoom could sample up to 61 pixels
       beyond the chart. Travel only as far as the real painted extent.
       The gimbal and first detailed pose share this clamped projection. */
    int sx=(chartX<<16)-cx*reciprocal, sy=(chartY<<16)-cy*reciprocal;
    int limit=320*(65536-reciprocal);
    if (sx<0 || sx>limit) {
        sx=sx<0?0:limit;
        cx=((chartX<<16)-sx+reciprocal/2)/reciprocal;
    }
    if (sy<0 || sy>224*(65536-reciprocal)) {
        sy=sy<0?0:224*(65536-reciprocal);
        cy=((chartY<<16)-sy+reciprocal/2)/reciprocal;
    }
    slScrPosNbg1(sx,sy);
    int accent=tint[fleet];
    int t=tick-LENS_LOCK;
    int shade=ease(t+3,15)>>2;
    int fade=-(ease(t-82,13)>>2);
    covered=fade<=-249;
    slColOffsetB(fade,fade,fade);
    slColOffsetA(-shade,-shade,-shade);
    if (t<0) {
        int radius=23+((focus*37)>>10)+((frame>>2)&1);
        /* Keep tracking the fix throughout an unusually long seek. */
        int phase=(frame*2)&127;
        int sweep=phase>64?128-phase:phase;
        int h=radius*3/4;
        int y=cy-h+(sweep*h>>5);
        for (int dir=-1;dir<=1;dir+=2) {
            int x=cx+dir*(radius+4);
            beam(x,y-1,x-dir*4,y-1,RGB(1,7,9),249);
            beam(x,y,x-dir*4,y,RGB(31,31,31),248);
            beam(x,y+1,x-dir*4,y+1,RGB(1,7,9),249);
        }
        /* The gimbal closes on the selected port, not an invented centre. */
        for (int i=-1;i<=1;i+=2) for (int j=-1;j<=1;j+=2) {
            int x=cx+i*radius,y=cy+j*(radius*3/4);
            beam(x-i*9,y,x,y,accent,250);
            beam(x,y,x,y-j*6,accent,250);
        }
        return;
    }
    if (t>=4) {
        int drift=ease(t-4,90);
        int w=352+(drift>>4),h=198+(drift>>5);
        int clut=t<19?DUSK+32*(t-4):LANDSCAPE;
        card(LANDSCAPE+32,clut/8,0xc8,0x1458,-11-(drift>>5),
             6-(drift>>6),w,h,506);
        if (t>=9) stars(t);
    }
    int arc=ease(t,89);
    int near=ease(t-72,26);
    int w=120+(arc*78>>10)+(near*90>>10);
    cx+=((160-cx)*ease(t,41)>>10)+((arc*15)>>10)+(near>>5);
    cy-=((arc*3)>>10);
    object(cx,cy,w,t/6);
    /* Tac marks bracket the transit path without a ring through the globe. */
    if (t>10 && t<80) {
        int s=w*46/100;
        for (int side=-1;side<=1;side+=2) {
            int x=cx+side*s;
            for (int j=-3;j<=3;j++) {
                int len=j==0?10:j&1?3:6;
                beam(x,cy+5*j,x+side*len,cy+5*j,j?RGB(10,16,21):accent,301);
            }
            int p=cy+13-((t*3)&31);
            beam(x+side*13,p-2,x+side*10,p,accent,301);
            beam(x+side*10,p,x+side*13,p+2,accent,301);
        }
    }
}

/* The local theater path needs no second disc seek. While the selected
   battlefield loads into FIELD_DATA, the VDP1 mesh uses only resident art. */
extern const Uint32 solsticeSpace[];
static int worldBiome,worldTime,worldAction;
static const unsigned char *worldMaterials;
typedef char WorldChassisSlot[(WORLD_VRAM==CHASSIS_VRAM)?1:-1];
void localBegin(int biome,int site) {
    const Uint32 *data=(const Uint32 *)worldPlate(biome);
    volatile Uint32 *dst=(volatile Uint32 *)(SpriteVRAM+WORLD_VRAM);
    releaseFieldSheets();
    for (int i=0;i<WORLD_TEX_BYTES/4;i++) *dst++=*data++;
    worldMaterials=(const unsigned char *)data;
    dst=(volatile Uint32 *)(SpriteVRAM+LANDSCAPE);
    data=solsticeSpace+biome*(NEBULA_BYTES/4);
    for (int i=0;i<NEBULA_BYTES/4;i++) *dst++=*data++;
    fleet=worldBiome=biome;
    worldTime=worldAction=covered=0;
    active=1;
    slColOffsetAUse(NBG1ON);
    slColOffsetBUse(NBG0ON|SPRON);
    slColOffsetOn(NBG0ON|NBG1ON|SPRON);
    requestSurface(site);
    playFx(SFX_JUMP);
}
int localTick(unsigned press) {
    if (press&PER_DGT_ST) worldAction=1;
    if (press&PER_DGT_TB) worldAction=-1;
    int ready=pageTick();
    if (ready && worldAction<0) { lensCancel(); return -1; }
    if (ready && (worldAction || worldTime>=WORLD_FRAMES-1)) return 1;
    if (ready || worldTime<58) ++worldTime;
    return 0;
}
void localStage(int a,int b) {
    if (worldTime>=4) stageUnits(a,b,WORLD_VRAM,
        WORLD_VRAM+WORLD_TEX_BYTES+2*WORLD_TILE_COUNT*8);
}
void localDraw(unsigned frame,const char *operation,const char *description) {
    int dive=ease(worldTime-76,15);
    int shade=96+(ease(worldTime,13)>>3);
    covered=dive>=996;
    if (covered) shade=255;
    slColOffsetA(-shade,-shade,-shade);
    int fade=-(dive>>2);
    slColOffsetB(fade,fade,fade);
    int drift=ease(worldTime,WORLD_FRAMES);
    card(LANDSCAPE+32,LANDSCAPE/8,0xc8,0x1458,-7-(drift>>5),
         1-(drift>>6),352+(drift>>4),201+(drift>>5),506);
    stars(worldTime);
    deploymentWorld(worldBiome,worldMaterials,worldTime,frame);
    filmMatte(worldTime,WORLD_FRAMES);
    uiText(12,6,191,UI_TITLE,UI_LEFT,locales[worldBiome]);
    uiText(205,7,103,UI_LABEL,UI_RIGHT,worldAction<0?"RETURNING":"PLANETFALL");
    uiText(12,191,177,UI_LABEL,UI_LEFT,operation);
    uiText(193,191,115,UI_HINT,UI_RIGHT,"B Back   Start Skip");
    uiText(12,206,296,UI_BODY,UI_LEFT,description);
}
