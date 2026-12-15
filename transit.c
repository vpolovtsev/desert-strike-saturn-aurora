#include "display.h"
#include "transit.h"
#include "terrain_store.h"
#include "chassis_art.h"

/* The approach lives entirely in the idle first chassis allocation.
   Transfer a pose at its first use. The next battle invalidates this
   binding and reinstalls the correct matchup, even for the same fleets. */
enum { LENS_SIDE=128, POSE_BYTES=LENS_SIDE*LENS_SIDE, LANDSCAPE=0x51000,
       NEBULA_BYTES=160*88/2+32, DUSK=LANDSCAPE+NEBULA_BYTES };
typedef char LensSpace[(CHASSIS_VRAM+16*POSE_BYTES==LANDSCAPE &&
                        DUSK+15*32<=0x5c380)?1:-1];
static int chartX,chartY,fleet,armed;
static unsigned poses;
static int active;
int lensActive(void) { return active; }
void lensRelease(void) { active=0; }
void lensCancel(void) {
    slColOffsetOff(NBG1ON|SPRON);
    slZoomNbg1(65536,65536);
    slScrPosNbg1(0,0);
    lensRelease();
}
void lensBegin(int race,int node) {
    const unsigned char *fix=campaignAtlas(race)+node*4;
    chartX=(fix[0]<<8)|fix[1]; chartY=fix[2];
    poses=0; fleet=race; armed=0; active=1;
    releaseFieldSheets();
    slSpriteType(0);
    slSpriteColMode(SPR_PAL_RGB);
    slPrioritySpr0(4);
    slColOffsetAUse(NBG1ON);
    slColOffsetA(0,0,0);
    slColOffsetBUse(SPRON);
    slColOffsetB(0,0,0);
    slColOffsetOn(NBG1ON|SPRON);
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
