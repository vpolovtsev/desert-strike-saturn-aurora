#include "chassis_art.h"
#include "cockpit.h"
#include "typography.h"
#include "tactics.h"

extern const unsigned char fieldForts[];

/* Only installed geometry is retained; typography restores from these shapes,
   not from a second bitmap. Later panels and caps cover earlier ones. */
typedef struct { int x, y, w, h, cap; } Panel;
static Panel drawn[16];
static int panels, portraitKey = -1, theme;
static Uint16 studyRGB[80][96] __attribute__((aligned(4)));
static int studyPending;
static volatile Uint16 *const hud = (volatile Uint16 *)VDP2_VRAM_B0;
static int radarFresh, cardPose = -1, sealX = -1, sealY = -1;
static int fieldKeysDrawn, focusX, focusY, focusW, focusH, studyKey = -1;
static int chartKey = -1;
/* The bridge stations occupy fixed, disjoint rectangles on NBG0. */
static int pilotKey=-1;
extern const Uint16 solsticePilots[];

typedef struct { Uint16 paper, edge, trim, ink, muted, alert; } CockpitPalette;
static const CockpitPalette palettes[3] = {
    {RGB(1,3,6),RGB(5,10,14),RGB(5,29,28),RGB(31,31,30),RGB(22,26,29),RGB(31,13,10)},
    {RGB(3,3,8),RGB(9,9,16),RGB(31,24,9),RGB(31,31,30),RGB(24,24,30),RGB(31,13,10)},
    {RGB(5,2,6),RGB(12,6,11),RGB(14,31,19),RGB(31,31,30),RGB(30,23,26),RGB(31,13,10)}
};

void cockpitFaction(int race) {
    theme = race >= 0 && race < 3 ? race : 0;
}

Uint16 uiInk(int role) {
    const CockpitPalette *p = &palettes[theme];
    if (role == UI_TEAM) return RGB(9,31,25);
    if (role == UI_HOT) return RGB(31,24,10);
    if (role == UI_DARK) return RGB(1,2,4);
    if (role == UI_ALERT) return p->alert;
    if (role == UI_HINT) return p->muted;
    if (role == UI_TITLE || role == UI_VALUE) return p->ink;
    return role == UI_LABEL ? p->trim : p->ink;
}
static void pixel(int x, int y, Uint16 color) {
    if (x >= 0 && x < 320 && y >= 0 && y < 224)
        hud[y * 512 + x] = color;
}

void cockpitSeal(int x, int y) {
    if (x == sealX && y == sealY) return;
    sealX = x; sealY = y;
    /* Wing, coronet and three petals. Mirror around the central spine. */
    static const Uint16 badge[3][17]={
        {0,1,3,3,7,263,399,479,255,127,63,15,55,99,1,1,0},
        {1,3,7,3,257,387,455,495,511,253,120,63,63,0,31,15,0},
        {0,65,99,119,119,51,153,221,239,119,59,29,15,7,3,1,0}
    };
    for (int j=0;j<17;j++) for (int i=0;i<17;i++) {
        int a=i>8?i-8:8-i;
        if (badge[theme][j]&(1<<a))
            pixel(x+i,y+j,j<6?palettes[theme].ink:palettes[theme].trim);
    }
}
/* VDP2 memory accepts aligned longword writes. Deal with the end pixels
   separately so even an odd-width coat never touches the neighboring field. */
static void span(int y,int x,int end,Uint16 color) {
    if (x>=end) return;
    volatile Uint16 *p=hud+y*512+x;
    if (x&1) { *p++=color; x++; }
    Uint32 pair=((Uint32)color<<16)|color;
    volatile Uint32 *q=(volatile Uint32 *)p;
    for (;x+1<end;x+=2) *q++=pair;
    if (x<end) *(volatile Uint16 *)q=color;
}
static void solid(int x, int y, int w, int h, Uint16 color) {
    int x0 = x < 0 ? 0 : x, y0 = y < 0 ? 0 : y;
    int x1 = x + w > 320 ? 320 : x + w;
    int y1 = y + h > 224 ? 224 : y + h;
    for (int j=y0;j<y1;j++) span(j,x0,x1,color);
}

/* Static panel geometry also reconstructs the background of changed text.
   The interior is uniform except for the mast and field instruments. */
static Uint16 surface(const Panel *p,int x,int y) {
    const CockpitPalette *c=palettes+theme;
    int dx=x-p->x,dy=y-p->y,rx=p->w-1-dx,by=p->h-1-dy;
    if (dx<0 || dy<0 || rx<0 || by<0) return 0;
    if (p->cap==3 || p->cap==4) {
        int selected=p->cap==4;
        if (dx+dy<4 || rx+by<4) return 0;
        if (dx+dy==4 || rx+by==4 || !dx || !rx || !by || !dy)
            return selected?(by<1?RGB(23,12,4):RGB(31,28,15)):RGB(6,10,15);
        if (selected) {
            if (dy<3) return RGB(31,27,14);
            if (by<3) return RGB(30,15,5);
            return RGB(31,21,7);
        }
        return dy<=2?RGB(4,6,13):RGB(1,3,7);
    }
    if (p->cap==5) {
        int line=p->y?dy:by;
        if (line==0) return dx<50 || rx<50?c->trim:c->edge;
        if (line==1 && (dx<22 || rx<22)) return c->trim;
        if (line<4) return RGB(1,2,4);
        return c->paper;
    }
    if (p->cap==2) {
        int line=p->y?dy:by;
        if (line==0) return c->edge;
        if (line==1) return RGB(1,1,3);
        return RGB(1,1,2);
    }
    if (p->cap) {
        if (rx+by<2 || dx+dy<2) return 0;
        if (!dy || !by || !rx || !dx) return c->edge;
        if (dx<3) return c->trim;
        return theme==0?RGB(3,7,11):theme==1?RGB(6,6,13):RGB(9,4,9);
    }
    if (p->w==320 && ((!p->y && p->h==27) || (p->y==164 && p->h==60))) {
        if ((!p->y && !by) || (p->y && !dy))
            return dx<83?RGB(7,28,23):dx>=226?RGB(31,10,8):c->edge;
        if (!p->y && (dx==88 || dx==219) && dy>=5 && by>=4) return c->edge;
        if (p->y==164 && dy==40) return c->edge;
        return c->paper;
    }
    if (dx+dy<4 || rx+by<4) return 0;
    if (dx+dy==4 || rx+by==4 || !dx || !rx || !dy || !by) {
        if ((!dy && dx<39) || (!dx && dy<14) || (by==0 && rx<22)) return c->trim;
        return c->edge;
    }
    if (dy==1 && dx<39) return c->trim;
    if (p->y==4 && dx==29 && dy>4 && by>4) return c->edge;
    return c->paper;
}

Uint16 uiPaper(int x, int y) {
    Uint16 color = 0;
    for (int i = 0; i < panels; i++) {
        Uint16 next = surface(&drawn[i], x, y);
        if (next) color = next;
    }
    return color;
}

/* No panel-list lookup in this installation loop: the shape being installed
   supplies its own pixels, and cut-outs leave the previous surface alone. */
static void paintPanel(Panel p) {
    int x0 = p.x < 0 ? 0 : p.x, y0 = p.y < 0 ? 0 : p.y;
    int x1 = p.x + p.w > 320 ? 320 : p.x + p.w;
    int y1 = p.y + p.h > 224 ? 224 : p.y + p.h;
    for (int y=y0;y<y1;y++) {
        int dy=y-p.y;
        int flat=dy>=5 && dy<p.h-5 && p.w>12 &&
                 p.y!=4 && !(p.w==320 && ((!p.y && p.h==27) || (p.y==164 && dy==40)));
        int left=flat?p.x+5:x1, right=flat?p.x+p.w-5:x1;
        if (left<x0 || right>x1) left=right=x1;
        for (int x=x0;x<left;x++) {
            Uint16 color=surface(&p,x,y);
            if (color) hud[y*512+x]=color;
        }
        if (left<right) span(y,left,right,surface(&p,left,y));
        for (int x=right;x<x1;x++) {
            Uint16 color=surface(&p,x,y);
            if (color) hud[y*512+x]=color;
        }
    }
}

static void install(Panel p) {
    if (panels >= 16) return;
    drawn[panels++] = p;
    paintPanel(p);
}
void registryPlate(int y,int h) {
    for (int i=0;i<panels;i++)
        if (drawn[i].cap==5 && drawn[i].y==y) return;
    install((Panel){0,y,320,h,5});
}
void modeRibbon(int mode) {
    static const char *const label[]={"CAMPAIGN","SKIRMISH","STORMFRONT","PRISM FRONT"};
    static const int slot[]={6,81,155,235,314};
    if (!panels) {
        registryPlate(199,25);
        for (int i=0;i<4;i++) install((Panel){slot[i],175,slot[i+1]-slot[i]-1,23,3});
    }
    for (int i=0;i<4;i++) {
        Panel *p=drawn+1+i;
        int style=3+(i==mode);
        if (p->cap!=style) { p->cap=style; paintPanel(*p); }
        uiCaption(p->x+1,p->y,p->w-2,p->h,i==mode?UI_DARK:UI_BODY,label[i]);
    }
}
void fleetTabs(int race) {
    /* Distinct pointers and faces let uiText repair selection changes on the
       themed header without copying the whole 320x224 overlay. */
    static const char *const names[]={"Meridian","Court","Choir"};
    for (int i=0;i<3;i++) {
        int x=166+i*47;
        uiCaption(x,3,47,19,i==race?UI_LABEL:UI_HINT,names[i]);
        span(22,x+5,x+42,i==race?palettes[theme].trim:palettes[theme].edge);
    }
}
void portMeter(int x,int y,int completed,int port) {
    for (int i=0;i<8;i++) {
        int u=x+8*i;
        Uint16 ink=completed&(1<<i)?palettes[theme].trim:palettes[theme].edge;
        solid(u,y,6,3,ink);
        span(y+4,u,u+6,i==port?uiInk(UI_HOT):palettes[theme].paper);
    }
}
static int hudClear;
void clearText(void) {
    holdHudForRebuild();
    radarFresh = 1;
    panels = 0;
    portraitKey = -1;
    pilotKey=-1;
    cardPose = -1;
    studyPending = 0;
    studyKey = -1;
    sealX = sealY = -1;
    fieldKeysDrawn = 0;
    focusW = 0;
    chartKey = -1;
    uiTypeReset();
    hudClear=1;   /* multiple invalidations during a cut need one clear */
}
void prepareHud(void) {
    if (hudClear) {
        solid(0,0,320,224,0);
        hudClear=0;
    }
}

void panel(int x, int y, int w, int h, int color) {
    (void)color;
    for (int i = 0; i < panels; i++)
        if (!drawn[i].cap && drawn[i].x == x && drawn[i].y == y)
            return;
    install((Panel){x, y, w, h, 0});
}
/* A single shared 162-line CinemaScope aperture. Keep the caption on
   the opaque NBG0, with a quiet, advancing cut marker in the seam. */
void filmMatte(int t,int length) {
    if (!panels) {
        install((Panel){0,0,320,22,2});
        install((Panel){0,184,320,40,2});
        for (int side=0;side<2;side++) {
            int x=side?298:11;
            span(21,x,x+11,palettes[theme].trim);
        }
    }
    int marker=11+t*295/length;
    if (marker>306) marker=306;
    span(184,0,320,palettes[theme].edge);
    span(184,marker-7,marker,palettes[theme].trim);
    span(184,marker,marker+2,palettes[theme].ink);
}
void signalBars(int x,int t) {
    if (t==74) solid(275,171,34,12,0);
    for (int i=0;i<11;i++) {
        unsigned phase=7*i+3*t;
        int height=1+((phase^(phase>>2))&7);
        if (t>136) height>>=1;
        for (int j=0;j<10;j++) {
            Uint16 ink=j<height?palettes[theme].trim:j==height?palettes[theme].ink:0;
            pixel(x+i*3,181-j,ink);
            pixel(x+i*3+1,181-j,ink);
        }
    }
}
void meter(int x, int y, int w, int value, int max, int color) {
    int filled = value > 0 && max > 0 ? (value * w + max - 1) / max : 0;
    if (filled > w) filled = w;
    for (int i = 0; i < w; i++)
        for (int j = 0; j < 3; j++)
            pixel(x + i, y + j, w>30 && i % 10 == 9 ? palettes[theme].paper
                  : i < filled ? color : palettes[theme].edge);
}
void pilotPortrait(int race,int x,int y) {
    int key=(race<<20)|(y<<10)|x;
    if (pilotKey==key) return;
    pilotKey=key;
    const Uint16 *lut=solsticePilots+race*(64+52*68/2);
    const Uint8 *image=(const Uint8 *)(lut+64);
    for (int j=0;j<68;j++) {
        volatile Uint16 *line=hud+(j+y)*512+x;
        for (int i=0;i<52;i++) {
            int dx=i<26?i:51-i,dy=j<34?j:67-j;
            if (dx+dy>=4) line[i]=dx+dy==4?palettes[theme].trim:lut[image[j*52+i]];
        }
    }
}
static const Uint16 *allyPalette(int race,int kind,int variant) {
    return (game.kits&ACE_LICENSE) && !kind && !variant ? acePalette(race) : unitPalette(race,kind,variant);
}
void portrait(int race, int kind, int variant) {
    if (kind<0) {
        if (portraitKey!=-2) {
            portraitKey=-2;
            solid(5,169,39,32,palettes[theme].paper);
            cockpitSeal(16,176);
        }
        return;
    }
    int key = chassisIndex(race,kind)*2 + variant;
    if (portraitKey == key)
        return;
    portraitKey = key;
    const Uint16 *clut = allyPalette(race,kind,variant);
    const unsigned char *src = (const unsigned char *)loadFieldPose(chassisPalette(race,kind),0);
    for (int y = 0; y < 32; y++)
        for (int x = 0; x < 39; x++) {
            /* Retain the one-pixel silhouette at native resolution. */
            Uint16 c=chassisPixel(clut,src,(y+6)*48+x+5);
            if (!c) {
                int u=x>19?38-x:x,v=y>15?31-y:y;
                c=(!u && v<5) || (!v && u<5)?palettes[theme].trim:
                    (u+v>13?palettes[theme].edge:palettes[theme].paper);
            }
            pixel(5 + x, 169 + y, c);
        }
}
void armoryCard(int race, int kind, int variant, int view, int pose, int facing) {
    int key = 3*KINDS*2 + chassisIndex(race,kind)*2 + variant;
    int changed = key != portraitKey;
    int image = view ? view : 5+pose+16*facing;
    if (!changed && cardPose == image) return;
    portraitKey = key;
    cardPose = image;
    const Uint16 *clut = allyPalette(race,kind,variant);
    const unsigned char *src;
    if (view) {
        const unsigned char *p = (const unsigned char *)studioViews +
                                 studioViews[chassisIndex(race,kind)*4+view-1];
        unpackCel(p,celScratch,96*80/2);
        src = (const unsigned char *)celScratch;
    } else {
        src=(const unsigned char *)studyBearing(race,kind,facing,pose);
    }
    int flip=facing>=2 && facing<=4;
    /* Paint the instrument dial only on a model or pose change. */
    Uint16 matte = theme==0 ? RGB(2,5,8) : theme==1 ? RGB(5,4,10) : RGB(8,3,8);
    Uint16 grid = matte+RGB(1,2,2)-RGB(0,0,0);
    Uint16 rim = palettes[theme].edge;
    for (int y=0; y<80; y++) {
        Uint16 *out = studyRGB[y];
        for (int x=0; x<96; x++) {
            int c = view ? chassisPixel(clut,src,96*y+x)
                         : chassisPixel(clut,src,48*(y/2)+(flip?47-x/2:x/2));
            if (!c) {
                int u=x<48?47-x:x-48, v=y<40?39-y:y-40;
                int r=u*u+v*v;
                c=(r>=1130 && r<1196) || (u==0 && v>=32) || (v==0 && u>=32 && u<=39)
                  ? rim : (r<1030 || !(x&15) || !(y&15)) ? grid : matte;
            }
            out[x] = c;
        }
    }
    studyPending=1;
}

/* The 96x80 dial takes longer to shade than to copy. Keep the old
   portrait complete throughout drawing and publish the new one in
   aligned bursts after sync, starting at the first visible row. */
void armoryPresent(void) {
    if (!studyPending) return;
    studyPending=0;
    for (int y=0;y<80;y++) {
        volatile Uint32 *d=(volatile Uint32 *)(hud+(42+y)*512+16);
        const Uint32 *s=(const Uint32 *)studyRGB[y];
        for (int i=0;i<6;i++,s+=8,d+=8) {
            d[0]=s[0]; d[1]=s[1]; d[2]=s[2]; d[3]=s[3];
            d[4]=s[4]; d[5]=s[5]; d[6]=s[6]; d[7]=s[7];
        }
    }
}

void worksStudy(int race, int item, int kind, int variant) {
    int key = (((race * 5 + item) * KINDS + kind) * 2 + variant);
    if (studyKey == key) return;
    studyKey = key;

    const unsigned char *src;
    const Uint16 *clut;
    int width, height;
    if (item < 3) {
        const unsigned char *record = fieldForts;
        for (int i = 0; i < 3 * race + item; i++)
            record += 2 + ((record[0] << 8) | record[1]);
        unpackCel(record + 2, celScratch, 32 + 3 * 56 * 48 / 2);
        clut = celScratch;
        src = (const unsigned char *)(celScratch + 16);
        width = 56; height = 48;
    } else {
        const unsigned char *record = (const unsigned char *)studioViews +
            studioViews[chassisIndex(race,kind)*4];
        unpackCel(record, celScratch, 96 * 80 / 2);
        clut = allyPalette(race,kind,variant);
        src = (const unsigned char *)celScratch;
        width = 96; height = 80;
    }

    Uint16 matte = theme == 0 ? RGB(6,10,10) : theme == 1 ? RGB(8,8,13) : RGB(12,7,11);
    Uint16 grid = palettes[theme].edge, ink = palettes[theme].trim;
    /* Frame the smaller installations at inspection scale rather than
       including all their transparent battlefield padding. */
    static const struct { int x,y,step; } lens[4]={
        {7,15,172}, {5,9,194}, {-3,-2,256}, {0,0,396}
    };
    int lensId=item<3?item:3, step=lens[lensId].step;
    for (int y = 0; y < 52; y++) {
        volatile Uint16 *out = hud + (43 + y) * 512 + 155;
        int sy=lens[lensId].y+(y*step>>8);
        int row=sy*width, inside=sy>=0 && sy<height;
        int fx=lens[lensId].x*256;
        for (int x=0;x<62;x++,fx+=step) {
            int sx=fx>>8;
            Uint16 c=inside && sx>=0 && sx<width ? chassisPixel(clut,src,row+sx) : 0;
            out[x] = c ? c : ((x % 12 == 0 || y % 12 == 0) ? grid : matte);
        }
    }
    /* Registration marks and diagrams stay within the picture, never the panel. */
    for (int i = 0; i < 6; i++) {
        pixel(155 + i, 43, ink); pixel(155, 43 + i, ink);
        pixel(216 - i, 94, ink); pixel(216, 94 - i, ink);
    }
    if (item == 2) {
        for (int i = 0; i < 9; i++) {
            pixel(180 + i, 46 + (i < 4 ? 4 - i : i - 4) / 2, ink);
            pixel(177 + i, 49 + (i < 4 ? 4 - i : i - 4) / 2, ink);
        }
    } else if (item == 3) {
        for (int i = 0; i < 17; i++) {
            pixel(159 + i, 88 - i / 3, ink);
            if (i < 7) pixel(176 + i, 83, ink);
        }
        for (int i = 0; i < 8; i++) pixel(159 + i, 90, ink);
    } else if (item == 4) {
        for (int i = -6; i <= 6; i++) {
            if (i < -2 || i > 2) {
                pixel(186 + i, 68, ink);
                pixel(186, 68 + i, ink);
            }
        }
        pixel(182, 64, ink); pixel(190, 64, ink);
        pixel(182, 72, ink); pixel(190, 72, ink);
    }
}

void comparisonBar(int x, int y, int w, int a, int b, int scale, int lowerBetter) {
    if (w <= 0) return;
    if (scale<=0) { solid(x,y,w,5,palettes[theme].paper); return; }
    int worse = lowerBetter ? b > a : b < a;
    int oldWidth = 0, newWidth = 0;
    if (a > scale) a = scale;
    if (b > scale) b = scale;
    if (a > 0) oldWidth = a * w / scale;
    if (b > 0) newWidth = b * w / scale;
    Uint16 proposed = worse ? palettes[theme].alert : accent[theme];
    solid(x, y, w, 5, palettes[theme].edge);
    solid(x, y + 2, w, 1, palettes[theme].paper);
    solid(x, y, oldWidth, 2, palettes[theme].muted);
    solid(x, y + 3, newWidth, 2, proposed);
    if (worse)
        for (int i = 3; i < newWidth; i += 4)
            solid(x + i, y + 3, 1, 1, palettes[theme].edge);
}
/* A 15-pixel instrument has a nine-pixel pictogram and a separate
   direction indicator. Shapes, not just colors, convey the comparison. */
void cockpitGaugeIcon(int x, int y, int icon, int direction) {
    static const unsigned short glyph[][9] = {
        {0x07c,0x082,0x101,0x101,0x101,0x101,0x082,0x044,0x038}, /* hull */
        {0x010,0x018,0x01c,0x1ff,0x1ff,0x1ff,0x01c,0x018,0x010}, /* shot */
        {0x000,0x082,0x101,0x000,0x1ff,0x000,0x101,0x082,0x000}, /* reach */
        {0x07c,0x082,0x101,0x111,0x119,0x101,0x101,0x082,0x07c}, /* cycle */
        {0x07c,0x082,0x139,0x121,0x139,0x109,0x139,0x082,0x07c}, /* credit */
        {0x010,0x038,0x054,0x092,0x010,0x038,0x07c,0x0fe,0x1ff}, /* battery */
        {0x101,0x082,0x054,0x038,0x010,0x010,0x038,0x054,0x092}, /* relay */
        {0x010,0x038,0x07c,0x0fe,0x1ff,0x010,0x010,0x038,0x07c}, /* doctrine */
        {0x070,0x088,0x104,0x122,0x151,0x0a2,0x044,0x028,0x010}, /* price */
        {0x010,0x038,0x054,0x092,0x111,0x010,0x010,0x010,0x07c}  /* level */
    };
    const CockpitPalette *p=&palettes[theme];
    if (icon<0) {
        for (int j=0;j<15;j++) for (int i=0;i<15;i++)
            pixel(x+i,y+j,uiPaper(x+i,y+j));
        return;
    }
    solid(x,y,15,15,p->paper);
    for (int j=0;j<15;j++) for (int i=0;i<15;i++) {
        int edge = theme==0 ? (i==0 || i==14 || j==0 || j==14) && i+j>=2 && i+14-j>=2 && 14-i+j>=2 && 28-i-j>=2 :
                   theme==1 ? (j==0 || j==14) && i>=2 && i<=12 || (i==0 || i==14) && j>=2 && j<=12 :
                   (j==0 || j==14) && i>=4 && i<=10 || (i==0 || i==14) && j>=4 && j<=10 ||
                   (i==1 || i==13) && (j==2 || j==12);
        if (edge) pixel(x+i,y+j,p->edge);
    }
    if (icon>=0 && icon<10)
        for (int j=0;j<9;j++) for (int i=0;i<9;i++)
            if (glyph[icon][j] & (1 << (8-i))) pixel(x+1+i,y+3+j,p->trim);
    if (direction>0) {
        pixel(x+12,y+3,p->ink);
        solid(x+11,y+4,3,1,p->ink);
        solid(x+12,y+5,1,5,p->ink);
    } else if (direction<0) {
        solid(x+12,y+4,1,5,p->ink);
        solid(x+11,y+9,3,1,p->ink);
        pixel(x+12,y+10,p->ink);
    } else {
        solid(x+11,y+6,3,1,p->muted);
        solid(x+11,y+8,3,1,p->muted);
    }
}
/* Sample the same inclusive gate bounds used by tactical movement. */
static int gateBlocked(const TacGate *g, int u, int v) {
    return u >= g->u0 && u <= g->u1 &&
        (g->split ? (v >= g->lo && v <= g->hi) :
                    (v < g->lo || v > g->hi));
}

/* One compact topographic strip per sortie, derived from the linked
   expedition surface. The gate and objective coordinates are the same
   tables the wing actually flies. A return leg can run westbound. */
extern const Uint8 sortieMaps[];
static Point deskCoordinate(Point p) {
    return (Point){16+p.u*288/TAC_LENGTH,36+p.v*64/WIDTH};
}
/* Count distance continuously through bends. The head of each pulse
   points along its leg, including a course that reverses direction. */
static int plotSpan(Point a,Point b,int ink,int phase) {
    int dx=b.u-a.u,dy=b.v-a.v;
    int n=dx<0?-dx:dx,h=dy<0?-dy:dy;
    if (h>n) n=h;
    if (!n) return phase;
    int u=(a.u<<8)+128,v=(a.v<<8)+128;
    dx=dx*256/n; dy=dy*256/n;
    for (int i=0;i<=n;i++,u+=dx,v+=dy) {
        int x=u>>8,y=v>>8;
        int c=(phase-i)&31;
        /* A repeating arrowhead on a hairline. Each pass repaints the
           dark outline to erase the last tip. */
        int edge=RGB(1,1,3);
        int arrow=h*2<n && i>2 && i<n-2;
        for (int j=1;j<=2;j++) {
            int stroke=c==j && arrow?RGB(31,31,29):edge;
            pixel(x,y-j,stroke);
            pixel(x,y+j,stroke);
        }
        pixel(x,y,c==0?RGB(31,31,29):arrow && c<=2?edge:ink);
    }
    return (phase-n)&31;
}
static void plotLeg(const TacGate *g,Point from,Point to,int ink,int phase) {
    int east=to.u>from.u;
    Point start=deskCoordinate(from);
    for (int i=0;i<2;i++) {
        const TacGate *q=g+(east?i:1-i);
        if (east?(from.u>=q->u1 || to.u<=q->u0):(from.u<=q->u0 || to.u>=q->u1)) continue;
        int center=(q->lo+q->hi)>>1;
        if (q->split) center=to.v<center?q->lo/2:(q->hi+WIDTH)/2;
        Point a=deskCoordinate((Point){east?q->u0-9:q->u1+9,center});
        Point b=deskCoordinate((Point){east?q->u1+9:q->u0-9,center});
        phase=plotSpan(start,a,ink,phase);
        phase=plotSpan(a,b,ink,phase);
        start=b;
    }
    plotSpan(start,deskCoordinate(to),ink,phase);
}
static void plotPin(Point p,int order,int light,int west) {
    static const unsigned char figure[][5]={
        {0,0,0,0,0},{2,6,2,2,7},{7,1,7,4,7},{0,0,0,0,0}
    };
    p=deskCoordinate(p);
    int aim=order==0 || order==3;
    int ink=light?RGB(31,31,30):order==0?RGB(5,31,25):
            order==3?RGB(18,31,12):RGB(31,22,7);
    for (int i=-7;i<=7;i++) for (int j=-7;j<=7;j++) {
        int x=i<0?-i:i,y=j<0?-j:j,d=x+y;
        if (!aim && (x>5 || y>5)) continue;
        if (d>7) continue;
        int mark=d==6 || (!aim && (x==4 || y==4) && d<6);
        if (!aim && y<=2 && x<=1) mark=figure[order][j+2]&(4>>(i+1));
        if (aim && x<=2 && y<=2)
            mark=order==0?((west?-i:i)+y==2 || (!j && i==0)):x+y<=2;
        pixel(p.u+i,p.v+j,mark?ink:RGB(1,2,4));
    }
}
void routeChart(int race, int chapter, unsigned frame) {
    static const Uint16 leg[3]={RGB(10,30,25),RGB(31,22,7),RGB(27,30,26)};
    static int pulse;
    if ((unsigned)race>=3 || (unsigned)chapter>=3) return;
    int key = race * 3 + chapter;
    int west=race==1 && chapter==1;
    Point home={west?1020:35,30};
    const Point *dest=tacRoutes[race][chapter];
    if (chartKey!=key) {
        chartKey=key; pulse=-1;
        const TacGate *g=tacGates[race][chapter];
        const Uint16 *tone=(const Uint16 *)sortieMaps+(race+chapter)%3*16;
        const Uint8 *motifs=sortieMaps+96;
        const Uint8 *image=motifs+2048+key*1152;
        for (int y=9;y<18;y++) for (int x=136;x<148;x++)
            pixel(x,y,((x+y)&3)?RGB(5,2,6):RGB(28,9,4));
        solid(12,32,296,72,RGB(1,2,4));
        for (int y=0;y<64;y++) {
            int v=y*WIDTH/64;
            volatile Uint16 *out=hud+(36+y)*512+16;
            for (int x=0;x<288;x++) {
                int u=x*15>>2;
                int block=image[(y>>2)*72+(x>>2)];
                int pair=motifs[block*8+2*(y&3)+((x>>1)&1)];
                int col=tone[(x&1)?pair&15:pair>>4];
                if (x%36==0 || y%16==0) col+=RGB(2,2,2)&32767;
                if (gateBlocked(g,u,v) || gateBlocked(g+1,u,v))
                    col=((x+y)&3)?RGB(5,2,6):RGB(28,9,4);
                out[x]=col;
            }
        }
        for (int y=35;y<=100;y++) {
            pixel(15,y,palettes[theme].edge);
            pixel(304,y,palettes[theme].edge);
        }
        for (int d=0;d<=1;d++) {
            int y=d?100:35;
            span(y,15,305,palettes[theme].edge);
            for (int x=16;x<=304;x+=36)
                span(y,x-1,x+1,palettes[theme].trim);
        }
    }
    int tick=(frame>>2)&31;
    int active=(frame>>5)&3;
    if (pulse==tick) return;
    pulse=tick;
    /* Make the active leg visible where a return path retraces the
       outbound one. Finish with the pins so the route never hides them. */
    for (int i=2;i>=0;i--) {
        int j=(i+active)%3;
        plotLeg(tacGates[race][chapter],j?dest[j-1]:home,dest[j],leg[j],tick);
    }
    for (int j=0;j<=3;j++) plotPin(j?dest[j-1]:home,j,j==active,west);
}

/* A column bit mask is cheaper than rewriting 1,914 VDP2 words every frame.
   Separate masks preserve overlapping blips when either side moves away. */
void radar(void) {
    enum { W=66, H=29 };
    static Uint32 last[4][W], terrain[W];
    static int terrainKey=-2;
    static int siteMission=-3, siteRace=-1, siteLocale=-1;
    static unsigned char siteX[2][3], siteY[2][3];
    Uint32 mask[2][W] = {{0}};
    int expedition=game.mission==-2, length=expedition?TAC_LENGTH:LENGTH;
    int key=expedition ? game.race[0]*3+tac.chapter : -1;
    int left=(camera-82)*W/length, right=(camera+82)*W/length;
    if (key!=terrainKey) {
        terrainKey=key;
        for (int x=0;x<W;x++) {
            Uint32 bits=0;
            if (expedition) {
                const TacGate *g=tacGates[game.race[0]][tac.chapter];
                int u=x*1079/(W-1);
                for (int y=0;y<H;y++) {
                    int v=y*79/(H-1);
                    if (gateBlocked(&g[0],u,v) || gateBlocked(&g[1],u,v))
                        bits|=1u<<y;
                }
            }
            terrain[x]=bits;
        }
        radarFresh=1;
    }
    if (!expedition && (siteMission!=game.mission || siteRace!=game.race[0] ||
                        siteLocale!=game.locale)) {
        siteMission=game.mission; siteRace=game.race[0]; siteLocale=game.locale;
        for (int s=0;s<2;s++) for (int t=0;t<3;t++) {
            Point p=building(s,t);
            int size=t+1;
            siteX[s][t]=p.u*(W-size)/LENGTH;
            siteY[s][t]=p.v*(H-size)/FIELD_WIDTH;
        }
    }
    if (left<0) left=0;
    if (right>=W) right=W-1;
    for (int s=0;s<2;s++) {
        if (!expedition) for (int t=0;t<3;t++) {
            int alive=t<2 ? game.fort[s][t].hp>0 : game.base[s]>0;
            if (alive) {
                int size=t+1, x=siteX[s][t], y=siteY[s][t];
                Uint32 bits=((1u<<size)-1)<<y;
                for (int dx=0;dx<size;dx++) mask[s][x+dx]|=bits;
            }
        }
        for (int i=0;i<game.count[s];i++) {
            Vehicle *v=&game.field[s][i];
            if (v->hp<=0) continue;
            int u=v->position.u, lane=v->position.v;
            if (u<0) u=0; else if (u>length) u=length;
            int width=expedition?WIDTH:FIELD_WIDTH;
            if (lane<0) lane=0; else if (lane>width) lane=width;
            int x=(u*(expedition?3884:6991))>>16, y=(lane*(expedition?22119:10054))>>16;
            Uint32 bits=3u<<y;
            mask[s][x]|=bits; mask[s][x+1]|=bits;
        }
    }
    int targetX=expedition?tac.site.u*(W-2)/TAC_LENGTH:-3;
    Uint32 targetY=expedition?7u<<(tac.site.v*(H-3)/WIDTH):0;
    int storm=stormMode();
    if (storm) {
        Point p=activeRelay();
        targetX=p.u*(W-1)/LENGTH-2;
        targetY=1u<<(p.v*(H-1)/FIELD_WIDTH-2);
    }
    const Uint32 all=(1u<<H)-1;
    for (int x=0;x<W;x++) {
        Uint32 a=mask[0][x], b=mask[1][x];
        Uint32 view=(x==left || x==right) ? all : x>left && x<right ? (1u<<(H-1))|1u : 0;
        Uint32 target=(x>=targetX && x<=targetX+2) ? targetY : 0;
        if (storm && x>=targetX && x<=targetX+4) {
            static const unsigned char ring[]={14,17,17,17,14};
            target=targetY*ring[x-targetX];
        }
        Uint32 dirty=radarFresh ? all : (a^last[0][x])|(b^last[1][x])|
            (view^last[2][x])|(target^last[3][x]);
        Uint32 oldA=last[0][x], oldB=last[1][x], oldView=last[2][x], oldTarget=last[3][x];
        Uint32 ground=terrain[x];
        last[0][x]=a; last[1][x]=b; last[2][x]=view; last[3][x]=target;
        for (int y=0;dirty;y++,dirty>>=1,a>>=1,b>>=1,view>>=1,target>>=1,ground>>=1,
             oldA>>=1,oldB>>=1,oldView>>=1,oldTarget>>=1) if (dirty & 1u) {
            Uint16 paper=(ground&1)?RGB(6,13,16):(!(x&7) || y%7==0)?RGB(4,10,10):RGB(2,7,7);
            Uint16 color=(b&1)?RGB(31,9,6):(a&1)?RGB(9,29,21):
                (target&1)?RGB(31,23,6):(view&1)?RGB(18,23,19):paper;
            Uint16 oldColor=(oldB&1)?RGB(31,9,6):(oldA&1)?RGB(9,29,21):
                (oldTarget&1)?RGB(31,23,6):(oldView&1)?RGB(18,23,19):paper;
            if (radarFresh || color!=oldColor) hud[(170+y)*512+247+x]=color;
        }
    }
    radarFresh=0;
}
void cockpitChoice(int x, int y, int w, int h, const char *text, int selected) {
    int i;
    for (i=0;i<panels;i++)
        if (drawn[i].cap==1 && drawn[i].x==x && drawn[i].y==y &&
            drawn[i].w==w && drawn[i].h==h) break;
    if (i==panels) install((Panel){x,y,w,h,1});
    uiCaption(x + 4, y + 2, w - 8, h - 4, selected?UI_HOT:UI_VALUE, text);
}
void cockpitKey(int x, int y, int w, int h, const char *text) {
    cockpitChoice(x,y,w,h,text,0);
}

/* Only the two five-pixel end reservations belong to the focus indicator. */
static void focusPaint(int x, int y, int w, int h, int restore) {
    for (int j = 0; j < h; j++)
        for (int i = 0; i < 5; i++) {
            int dy=j<h/2?h/2-1-j:j-h/2;
            if (dy+i>4) continue;
            int left = x + i, right = x + w - 1 - i;
            pixel(left, y + j, restore ? uiPaper(left, y + j) : palettes[theme].trim);
            pixel(right, y + j, restore ? uiPaper(right, y + j) : palettes[theme].trim);
        }
}

void cockpitFocus(int x, int y, int w, int h) {
    if (focusW == w && focusX == x && focusY == y && focusH == h) return;
    if (focusW) focusPaint(focusX, focusY, focusW, focusH, 1);
    if (w < 10 || h < 2) { focusW = 0; return; }
    focusX = x; focusY = y; focusW = w; focusH = h;
    focusPaint(x, y, w, h, 0);
}

void commandKeys(int engaged) {
    static const char *const key[3][5]={{"A","B","X","START"},{"L/R","Y","Z",0,0},{"A","B","C","X"}};
    static const char *const label[3][5]={{"Buy","Type","Works","Go"},{"Pan","Pause","Map","Ally","Enemy"},{"Post","Free","Unit","Wing"}};
    if (fieldKeysDrawn==engaged+1) return;
    if (fieldKeysDrawn) solid(0,205,320,19,palettes[theme].paper);
    fieldKeysDrawn=engaged+1;
    if (engaged==3) {
        uiCaption(7,206,306,16,UI_VALUE,"Awaiting next wave     Y / Command");
        return;
    }
    int stride=engaged==1?62:78;
    for (int i=0;i<(engaged==1?5:4);i++) {
        int x=7+stride*i;
        int badge=!key[engaged][i];
        int w=engaged==0 && i==3?35:engaged==1 && i==0?24:16;
        int color=badge?(i==3?RGB(8,31,23):RGB(31,12,9)):i==0?RGB(31,24,10):palettes[theme].trim;
        if (badge) {
            for (int j=0;j<5;j++) {
                int half=5-j;
                if (i==3) {
                    span(212+j,x+8-half,x+10-half,color);
                    span(212+j,x+7+half,x+9+half,color);
                } else span(212+j,x+8-half,x+9+half,color);
            }
            uiText(x+w+5,211,stride-9-w,UI_VALUE,UI_LEFT,label[engaged][i]);
            continue;
        }
        for (int j=0;j<13;j++) {
            int cut=j==0 || j==12?2:j==1 || j==11;
            span(208+j,x+cut,x+w-cut,color);
        }
        uiCaption(x,208,w,13,UI_DARK,key[engaged][i]);
        uiText(x+w+5,211,stride-9-w,UI_VALUE,UI_LEFT,label[engaged][i]);
    }
}
