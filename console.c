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
static volatile Uint16 *const hud = (volatile Uint16 *)VDP2_VRAM_B0;
static int radarFresh, cardPose = -1, sealX = -1, sealY = -1;
static int fieldKeysDrawn, focusX, focusY, focusW, focusH, studyKey = -1;
static int chartKey = -1;
/* The bridge stations occupy fixed, disjoint rectangles on NBG0. */
static int stationKey[2]={-1,-1};
extern const Uint32 bridgeCrew[];

typedef struct { Uint16 paper, edge, trim, ink, muted, alert; } CockpitPalette;
static const CockpitPalette palettes[3] = {
    {RGB(3, 8, 9), RGB(7, 15, 15), RGB(23, 17, 7),
     RGB(30, 29, 24), RGB(21, 23, 19), RGB(31, 12, 8)},
    {RGB(5, 5, 12), RGB(11, 11, 20), RGB(25, 20, 10),
     RGB(29, 29, 26), RGB(21, 22, 25), RGB(31, 12, 10)},
    {RGB(9, 4, 10), RGB(17, 9, 17), RGB(14, 23, 18),
     RGB(29, 29, 24), RGB(19, 25, 20), RGB(31, 13, 10)}
};

void cockpitFaction(int race) {
    theme = race >= 0 && race < 3 ? race : 0;
}

Uint16 uiInk(int role) {
    const CockpitPalette *p = &palettes[theme];
    if (role == UI_ALERT) return p->alert;
    if (role == UI_HINT) return p->muted;
    if (role == UI_TITLE || role == UI_VALUE) return p->ink;
    return role == UI_LABEL ? p->muted : p->ink;
}
static void pixel(int x, int y, Uint16 color) {
    if (x >= 0 && x < 320 && y >= 0 && y < 224)
        hud[y * 512 + x] = color;
}

void cockpitSeal(int x, int y) {
    if (x == sealX && y == sealY) return;
    sealX = x; sealY = y;
    Uint16 ink = palettes[theme].trim;
    for (int j = 0; j < 17; j++) for (int i = 0; i < 17; i++) {
        int a = i > 8 ? i - 8 : 8 - i;
        int b = j > 8 ? j - 8 : 8 - j;
        int mark;
        if (theme == 0)
            mark = (a + b == 7) || (i == 8 && b <= 8) ||
                   (j == 8 && a <= 8) || (b == 3 && a >= 5);
        else if (theme == 1)
            mark = (a + b == 7) || (a == 0 && b <= 8) ||
                   (j == 4 && a <= 5) || (j < 4 && a == 5 - j) ||
                   (j == 12 && a <= 5);
        else
            mark = (a + b == 6 && j >= 7) || (i == 8 && j >= 4) ||
                   (j < 8 && a == (8 - j) / 2 + 2) ||
                   (j >= 10 && a == (j - 10) / 2 + 4);
        if (mark) pixel(x + i, y + j, ink);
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

/* Detail is confined to the mast and the empty right side of the large
   command paper. These regions are also used by install's span fast path. */
static int detailed(const Panel *p, int dx, int dy) {
    if (p->cap) return 0;
    if (p->x == 7 && p->y == 4 && p->w == 306 && p->h == 28)
        return (dx >= 4 && dx <= 30) || dx >= 207;
    if (p->x == 16 && p->y == 39 && p->w == 288 && p->h == 178)
        return dx >= 210 && dx < 272 && dy >= 53 && dy < 111;
    return 0;
}

static Uint16 detail(const Panel *p, int dx, int dy) {
    const CockpitPalette *c = &palettes[theme];
    if (p->y == 4) {
        /* The seal sits in a raised plaque, clear of its 17-pixel glyph. */
        if (dx >= 4 && dx <= 30 && dy >= 2 && dy <= 25) {
            int px = dx - 4, py = dy - 2;
            if ((px < 3 || px > 23) && (py < 3 || py > 20)) return c->paper;
            if (px == 0 || px == 26 || py == 0 || py == 23) return c->trim;
            if (px == 1 || px == 25 || py == 1 || py == 22) return c->edge;
            return c->paper;
        }
        /* Cartouche ends stop outside the station's text rectangle. */
        if (dx >= 207 && dx <= 299 && dy >= 3 && dy <= 24) {
            int left = dx - 207, right = 299 - dx;
            if (theme == 0) {
                if (left == 0 || right == 0 || dy == 3 || dy == 24) return c->trim;
                if (left < 4 && dy >= 6 && dy <= 21 &&
                    ((dy + left) % 5 == 0)) return c->trim;
            } else if (theme == 1) {
                if (left == 0 || right == 0 || dy == 3 || dy == 24) return c->trim;
                if (left < 4 && (dy == 6 + left || dy == 21 - left)) return c->trim;
            } else {
                if ((dy == 3 || dy == 24) && left >= 3 && right >= 3) return c->trim;
                if ((left == 0 || right == 0) && dy >= 7 && dy <= 20) return c->trim;
                if ((left == 1 || right == 1) &&
                    (dy == 5 || dy == 6 || dy == 21 || dy == 22)) return c->trim;
            }
            /* Shoulders frame the station without entering its label strip. */
            if (dy >= 4 && dy <= 7) {
                if (theme == 0 && left < 17 && left + 2 * dy < 23) return c->trim;
                if (theme == 1 && left < 16 && left / 4 + dy <= 9) return c->trim;
                if (theme == 2 && left < 16 && left + (7 - dy) * 3 < 16) return c->trim;
                return c->edge;
            }
            if (dy >= 19 && dy <= 23) {
                if (theme == 0 && right < 17 && right + 2 * (24 - dy) < 23) return c->trim;
                if (theme == 1 && right < 16 && right / 4 + 24 - dy <= 9) return c->trim;
                if (theme == 2 && right < 16 && right + (dy - 19) * 3 < 16) return c->trim;
                return c->edge;
            }
            return c->paper;
        }
        return c->paper;
    }
    /* A single large embossed device, interrupted wherever work-list values
       can appear. Its low relief remains below the text's contrast. */
    int u = dx - 210, v = dy - 53;
    int a = u > 29 ? u - 29 : 29 - u;
    int b = v > 28 ? v - 28 : 28 - v;
    int screenY = p->y + dy;
    if ((screenY >= 98 && screenY <= 106) ||
        (screenY >= 115 && screenY <= 123) ||
        (screenY >= 132 && screenY <= 140)) return c->paper;
    int mark;
    if (theme == 0)
        mark = (a + b >= 25 && a + b <= 27) ||
               (a <= 1 && b <= 27) || (b <= 1 && a <= 27);
    else if (theme == 1)
        mark = (a + b >= 25 && a + b <= 27) ||
               (a <= 1 && b <= 27) ||
               (v >= 10 && v <= 12 && a <= 20);
    else
        mark = (a + b >= 24 && a + b <= 26 && v >= 18) ||
               (a <= 1 && v >= 8) ||
               (v < 28 && a >= (28 - v) / 2 + 8 &&
                a <= (28 - v) / 2 + 10);
    if (!mark) return c->paper;
    return theme == 0 ? RGB(5, 11, 12) :
           theme == 1 ? RGB(8, 8, 15) : RGB(12, 7, 13);
}
/* The same local-coordinate function paints and reconstructs every static
   surface. Zero is a cut-out, so earlier overlapping surfaces show through. */
static Uint16 surface(const Panel *p, int x, int y) {
    const CockpitPalette *c = &palettes[theme];
    int dx = x - p->x, dy = y - p->y;
    if (dx < 0 || dy < 0 || dx >= p->w || dy >= p->h) return 0;
    if (p->cap >= 2) {
        if (dx >= 7 && dx < 12 && dy >= 5 && dy < 11)
            return p->cap == 2 ? RGB(7, 28, 23) : RGB(31, 9, 8);
        return c->paper;
    }
    int rx = p->w - 1 - dx, by = p->h - 1 - dy;
    int side = dx < rx ? dx : rx, end = dy < by ? dy : by;
    if (theme == 0) {
        /* Clipped industrial corners and short survey ticks. */
        if (side + end < 3) return 0;
        if (side + end == 3 || side == 0 || end == 0) return c->trim;
        if (side == 1 || end == 1) return c->edge;
        if (!p->cap && end == 2 && dx >= 8 && rx >= 8 && dx % 16 == 0)
            return c->trim;
    } else if (theme == 1) {
        /* Mirrored stepped ogee corners, with a gilt lozenge frieze. */
        if (end == 0 && side < 5) return 0;
        if (end == 1 && side < 3) return 0;
        if (end == 2 && side < 1) return 0;
        if (side == 0 || end == 0 ||
            (end == 1 && side == 3) || (end == 2 && side == 1))
            return c->trim;
        if (side == 1 || end == 1) return c->edge;
        if (!p->cap && end >= 2 && end <= 3 && side >= 7 &&
            ((side % 18 == 0 && end == 2) ||
             ((side % 18 == 1 || side % 18 == 17) && end == 3)))
            return c->trim;
    } else {
        /* Scalloped ends and paired branching marks in the outer rail. */
        if (end == 0 && side < 4) return 0;
        if (!p->cap && end == 0 && side >= 7 &&
            side % 16 >= 5 && side % 16 <= 10) return 0;
        if (end == 1 && side < 2) return 0;
        if (side == 0 || end == 0 || (end == 1 && side == 2))
            return c->trim;
        if (side == 1 || end == 1) return c->edge;
        if (!p->cap && end >= 2 && end <= 4 && side >= 7 &&
            (side % 20 == 0 || (end == 3 && (side % 20 == 1 || side % 20 == 19))))
            return c->trim;
    }
    if (detailed(p, dx, dy)) return detail(p, dx, dy);
    if (end == 2 || side == 2)
        return dy < p->h / 2 && dx < p->w - 3 ? c->edge :
               theme == 0 ? RGB(1, 4, 5) : theme == 1 ? RGB(2, 2, 6) : RGB(4, 2, 5);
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
static void install(Panel p) {
    if (panels >= 16) return;
    drawn[panels++] = p;
    int x0 = p.x < 0 ? 0 : p.x, y0 = p.y < 0 ? 0 : p.y;
    int x1 = p.x + p.w > 320 ? 320 : p.x + p.w;
    int y1 = p.y + p.h > 224 ? 224 : p.y + p.h;
    int mast=p.x==7 && p.y==4 && p.w==306 && p.h==28;
    int command=p.x==16 && p.y==39 && p.w==288 && p.h==178;
    for (int y = y0; y < y1; y++) {
        int inner = y >= p.y + 5 && y < p.y + p.h - 5 && p.w > 10;
        int left = inner && p.x + 5 < x1 ? p.x + 5 : x1;
        int right = inner && p.x + p.w - 5 > x0 ? p.x + p.w - 5 : x1;
        if (left < x0) left = x0;
        if (right > x1) right = x1;
        for (int x = x0; x < left; x++) {
            Uint16 c = surface(&p, x, y);
            if (c) hud[y * 512 + x] = c;
        }
        if (inner) {
            if (mast) {
                for (int x=left;x<right;x++)
                    hud[y*512+x]=detailed(&p,x-p.x,y-p.y)?detail(&p,x-p.x,y-p.y):palettes[theme].paper;
            } else if (command && y>=p.y+53 && y<p.y+111) {
                span(y,left,p.x+210,palettes[theme].paper);
                for (int dx=210;dx<272;dx++) hud[y*512+p.x+dx]=detail(&p,dx,y-p.y);
                span(y,p.x+272,right,palettes[theme].paper);
            } else {
                span(y,left,right,palettes[theme].paper);
                if (p.cap>=2 && y>=p.y+5 && y<p.y+11)
                    span(y,p.x+7,p.x+12,p.cap==2?RGB(7,28,23):RGB(31,9,8));
            }
            for (int x = right; x < x1; x++) {
                Uint16 c = surface(&p, x, y);
                if (c) hud[y * 512 + x] = c;
            }
        }
    }
}

static int hudClear;
void clearText(void) {
    holdHudForRebuild();
    radarFresh = 1;
    panels = 0;
    portraitKey = -1;
    stationKey[0]=stationKey[1]=-1;
    cardPose = -1;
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
void meter(int x, int y, int w, int value, int max, int color) {
    int filled = value > 0 && max > 0 ? (value * w + max - 1) / max : 0;
    if (filled > w) filled = w;
    for (int i = 0; i < w; i++)
        for (int j = 0; j < 3; j++)
            pixel(x + i, y + j, i % 8 == 7 ? palettes[theme].paper
                  : i < filled ? color : palettes[theme].edge);
}
extern const Uint32 bridgeConsoles[];
void bridgeInstruments(int race) {
    const unsigned char *base=(const unsigned char *)bridgeConsoles;
    const Uint32 *record=bridgeConsoles+9*race;
    const Uint16 *inks=(const Uint16 *)(base+record[0]);
    for (int strip=0;strip<8;strip++) {
        unpackCel(base+record[strip+1],celScratch,1280);
        const unsigned char *s=(const unsigned char *)celScratch;
        for (int y=0;y<8;y++) {
            volatile Uint16 *d=hud+(120+strip*8+y)*512;
            for (int x=0;x<320;x+=2) {
                unsigned b=*s++;
                if (b>>4) d[x]=inks[b>>4];
                if (b&15) d[x+1]=inks[b&15];
            }
        }
    }
}
void crewPortrait(int race,int station,int x,int y,int pose) {
    int id=race*2+station,key=id*2+pose;
    if (stationKey[station]==key) return;
    stationKey[station]=key;
    const Uint16 *record=(const Uint16 *)((const unsigned char *)bridgeCrew+bridgeCrew[id]);
    unpackCel((const unsigned char *)record+record[16+pose],celScratch,2048);
    const unsigned char *src=(const unsigned char *)celScratch;
    for (int row=0;row<64;row++) {
        volatile Uint16 *dst=hud+(y+row)*512+x;
        for (int col=0;col<32;col++) {
            int b=*src++; *dst++=record[b>>4]; *dst++=record[b&15];
        }
    }
}
static const Uint16 *allyPalette(int race,int kind,int variant) {
    return (game.kits&ACE_LICENSE) && !kind && !variant ? acePalette(race) : unitPalette(race,kind,variant);
}
void portrait(int race, int kind, int variant) {
    int key = chassisIndex(race,kind)*2 + variant;
    if (portraitKey == key)
        return;
    portraitKey = key;
    const Uint16 *clut = allyPalette(race,kind,variant);
    const unsigned char *src = (const unsigned char *)loadFieldPose(chassisPalette(race,kind),0);
    for (int y = 0; y < 32; y++)
        for (int x = 0; x < 39; x++) {
            Uint16 c = chassisPixel(clut,src,(y * 40 / 32) * 48 + x * 48 / 39);
            if (!c)
                c = (x == 0 || y == 0 || x == 38 || y == 31)
                        ? accent[race]
                        : ((x % 8 == 0 || y % 8 == 0) ? palettes[theme].edge : palettes[theme].paper);
            pixel(5 + x, 169 + y, c);
        }
}
void armoryCard(int race, int kind, int variant, int view, int pose) {
    int key = 3*KINDS*2 + chassisIndex(race,kind)*2 + variant;
    int changed = key != portraitKey;
    int image = view ? view : 5+pose;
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
        src=(const unsigned char *)loadFieldPose(chassisPalette(race,kind),pose);
    }
    /* A quiet matte and fine grid appear only through transparent pixels. */
    Uint16 matte = theme==0 ? RGB(6,10,10) : theme==1 ? RGB(8,8,13) : RGB(12,7,11);
    Uint16 grid = theme==0 ? RGB(7,11,11) : theme==1 ? RGB(9,9,14) : RGB(13,8,12);
    for (int y=0; y<80; y++) {
        volatile Uint16 *out = hud + (42+y)*512 + 16;
        for (int x=0; x<96; x++) {
            int c = view ? chassisPixel(clut,src,96*y+x)
                         : chassisPixel(clut,src,48*(y/2)+x/2);
            out[x] = c ? c : ((x%16==0 || y%16==0) ? grid : matte);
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

void routeChart(int race, int chapter) {
    if (race < 0 || race >= 3 || chapter < 0 || chapter >= 3) return;
    int key = race * 3 + chapter;
    if (chartKey == key) return;
    chartKey = key;
    const TacGate *g = tacGates[race][chapter];
    /* Plate x218..303, y41..77; map interior x220..301, y43..75. */
    for (int y=41; y<=77; y++) for (int x=218; x<=303; x++) {
        Uint16 color;
        if (x==218 || x==303 || y==41 || y==77)
            color=RGB(9,18,18);
        else if (x==219 || x==302 || y==42 || y==76)
            color=RGB(4,11,12);
        else {
            int u=(x-220)*1079/81, v=(y-43)*79/32;
            int blocked=gateBlocked(&g[0],u,v) || gateBlocked(&g[1],u,v);
            color=blocked ? RGB(8,15,17) :
                (((x-220)%10==0 || (y-43)%8==0) ? RGB(5,11,12) : RGB(2,7,8));
            /* Start and exit remain distinct even on a dark shoulder. */
            int westbound=race==1 && chapter==1;
            int start=westbound?298:223, exit=westbound?223:298;
            if (y>=57 && y<=59 && x>=start-1 && x<=start+1)
                color=RGB(10,27,22);
            if (y>=57 && y<=59 && x>=exit-1 && x<=exit+1)
                color=RGB(29,23,9);
        }
        pixel(x,y,color);
    }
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
void cockpitKey(int x, int y, int w, int h, const char *text) {
    int i;
    for (i=0;i<panels;i++)
        if (drawn[i].cap==1 && drawn[i].x==x && drawn[i].y==y &&
            drawn[i].w==w && drawn[i].h==h) break;
    if (i==panels) install((Panel){x,y,w,h,1});
    uiCaption(x + 4, y + 2, w - 8, h - 4, UI_VALUE, text);
}

/* Only the two five-pixel end reservations belong to the focus indicator. */
static void focusPaint(int x, int y, int w, int h, int restore) {
    for (int j = 0; j < h; j++)
        for (int i = 0; i < 5; i++) {
            if (i != 0 && j != 0 && j != h - 1) continue;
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
    static const char *const labels[3][4] = {{"A BUY", "B TYPE", "X WORKS", "START GO"},
        {"L / R PAN", "Y PAUSE", "ALLY", "FOE"},{"A POST","B AUTO","C UNIT","X FLIGHT"}};
    /* Entering deployment, starting a wave and settling one all clear NBG0.
       These fittings and their text never change within a field phase. */
    if (fieldKeysDrawn) return;
    fieldKeysDrawn = 1;
    int state=engaged;
    for (int i = 0; i < 4; i++) {
        int x = 8 + i * 76;
        if (state!=1 || i<2) cockpitKey(x,206,74,16,labels[state][i]);
        else {
            install((Panel){x, 206, 74, 16, i});
            uiCaption(x + 16, 208, 54, 12, UI_VALUE, labels[state][i]);
        }
    }
}
