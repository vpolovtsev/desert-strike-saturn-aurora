/* A live chart in map coordinates. The regular battlefield continues to
   advance underneath, so changing view neither consumes an order nor pauses
   a volley. Only marker positions change. No streaming or texture edits. */
enum { MAP_CLUT=0x7fe20, MAP_ART=MAP_CLUT+64 };
typedef char MapGlyphBounds[(MAP_CLUT==PROP_B+3*PROP_BYTES &&
    MAP_ART+KINDS*32<=GouraudRAM)?1:-1];

static void installMapGlyphs(void) {
    /* Screen, line, reach, support, assault. Dark keyline, faction color,
       highlight and a hollow cut keep symbols legible when colors coincide. */
    static const Uint32 masks[KINDS][8]={
        {0x01100000,0x01311000,0x01223100,0x00122310,0x01223100,0x01311000,0x01100000,0},
        {0x01111100,0x13222310,0x12111210,0x12131210,0x12111210,0x13222310,0x01111100,0},
        {0x00001100,0x00013210,0x00132210,0x01322100,0x01211000,0x12100000,0x11000000,0},
        {0x00111000,0x00131000,0x11121110,0x13222310,0x11121110,0x00131000,0x00111000,0},
        {0x00010000,0x00131000,0x01222100,0x12232210,0x01222100,0x00121000,0x00010000,0}
    };
    static const Uint16 clut[2][16]={
        {0,RGB(1,3,6),RGB(3,28,23),RGB(24,31,30)},
        {0,RGB(5,1,4),RGB(31,10,6),RGB(31,26,13)}
    };
    volatile Uint16 *palette=(volatile Uint16 *)(SpriteVRAM+MAP_CLUT);
    for (int s=0;s<2;s++) for (int i=0;i<16;i++) *palette++=clut[s][i];
    volatile Uint32 *glyph=(volatile Uint32 *)(SpriteVRAM+MAP_ART);
    for (int i=0;i<KINDS;i++) for (int row=0;row<8;row++) *glyph++=masks[i][row];
}

static Point mapPoint(Point p) { return (Point){10+(p.u>>1),51+(p.v>>1)}; }

static void mapUnit(int side, int kind, Point p,int z) {
    SPRITE s={0};
    s.CTRL=side?0x10:0;
    s.PMOD=0x88;
    s.COLR=(MAP_CLUT+32*side)/8;
    s.SRCA=(MAP_ART+32*kind)/8;
    s.SIZE=(1<<8)|8;
    s.XA=p.u-160-(side?4:3);
    s.YA=p.v-112-3;
    slSetSprite(&s,z*65536);
}

static void mapRing(Point p,int radius,Uint16 color,int z) {
    markerBar(p.u-radius,p.v-1,2,3,color,z);
    markerBar(p.u+radius-1,p.v-1,2,3,color,z);
    /* The header and controls live on NBG0 above this plot. Shorten
       crosshairs at a chart edge so they never run underneath the type. */
    int top=p.v-radius,bottom=p.v+radius-1;
    markerBar(p.u-1,top<49?49:top,3,2,color,z);
    markerBar(p.u-1,bottom>142?142:bottom,3,2,color,z);
}

void tacticalMap(Point target,int selected,int skirmish) {
    const Uint16 bright[2]={RGB(5,31,25),RGB(31,11,7)};
    const Uint16 gold=RGB(31,25,8),grid=RGB(4,9,13),dark=RGB(1,3,6);
    /* depthAt is at least 101 on the wide map. Reserve 81..92 for glass. */
    markerBar(4,32,312,127,dark,Z_MAP_BACK);
    markerBar(6,34,79,1,bright[0],91);
    markerBar(235,34,79,1,bright[1],91);
    markerBar(10,51,301,89,RGB(2,5,8),91);
    markerBar(10,51,38,89,RGB(2,8,9),90);
    markerBar(273,51,38,89,RGB(8,4,7),90);
    for (int u=10;u<=310;u+=25) markerBar(u,51,1,89,grid,89);
    for (int v=51;v<=139;v+=22) markerBar(10,v,301,1,grid,89);
    for (int v=53;v<139;v+=7) markerBar(159,v,2,3,RGB(9,14,16),88);
    Point relay=mapPoint(activeRelay());
    Uint16 lock=game.relayOwner<0?gold:bright[game.relayOwner];
    mapRing(relay,12,lock,87);
    quad((Point){relay.u,relay.v-4},(Point){relay.u+4,relay.v},
         (Point){relay.u,relay.v+4},(Point){relay.u-4,relay.v},lock,87);
    for (int s=0;s<2;s++) {
        for (int tier=0;tier<3;tier++) {
            Point p=mapPoint(building(s,tier));
            int hp=tier==2?game.base[s]:game.fort[s][tier].hp;
            int r=tier==2?5:3;
            markerBar(p.u-r,p.v-r,2*r+1,2*r+1,hp>0?bright[s]:grid,87);
            markerBar(p.u-r+2,p.v-r+2,2*r-3,2*r-3,dark,86);
            if (tier==2 && hp>0) markerBar(p.u-1,p.v-1,3,3,bright[s],85);
        }
        for (int i=0;i<game.count[s];i++) {
            const Vehicle *v=&game.field[s][i];
            if (v->hp>0) mapUnit(s,v->kind,mapPoint(v->position),!s && i==selected?83:84);
        }
    }
    if (!skirmish || selected<0) return;
    Point pilot=mapPoint(game.field[0][selected].position),cursor=mapPoint(target);
    /* The pilot's white corners remain visible through a screen of twins.
       The gold target sits outside them, even while tracking the pilot. */
    for (int i=-1;i<=1;i+=2) for (int j=-1;j<=1;j+=2) {
        int x=pilot.u+6*i,y=pilot.v+6*j;
        if (y<49) y=49;
        if (y>143) y=143;
        markerBar(x-(i>0?3:0),y,4,1,RGB(31,31,30),82);
        markerBar(x,y-(j>0?3:0),1,4,RGB(31,31,30),82);
    }
    if (game.orderU[selected]) {
        Point post=mapPoint((Point){game.orderU[selected]-1,game.orderV[selected]});
        for (int i=1;i<8;i++)
            markerBar(pilot.u+((post.u-pilot.u)*i>>3),pilot.v+((post.v-pilot.v)*i>>3),
                      2,2,bright[0],85);
        mapRing(post,5,bright[0],82);
    }
    mapRing(cursor,9,gold,81);
}
