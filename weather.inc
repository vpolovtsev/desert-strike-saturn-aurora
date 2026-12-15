/* Aurora. One theater-specific 4bpp sheet, plus a shared vertical column
   and an isometric wavefront. Generate at the covered scene cut, never
   while composing a live command list. The CLUTs select VDP2 mix weights
   exactly like groundLight; weather goes behind all tactical ink. */
enum {
    SKY_INK=0x68000, SKY_SHEET=SKY_INK+5*32, FIELD_LIGHT=SKY_SHEET+2048,
    LOCK_LIGHT=0x775e0, LOCK_WAVE=LOCK_LIGHT+32*64/2
};
typedef char SkyFits[(FIELD_LIGHT+40*8<=PROP_A && LOCK_WAVE+32*32/2<=0x77c20)?1:-1];
static int skyAbs(int x) { return x<0?-x:x; }
static int skyTexel(int b,int x,int y) {
    int u=x-32,v=y-32;
    int edge=1024-u*u-v*v;
    if (edge<=0) return 0;
    int a=livingSin[(x>>1)&31], c=livingSin[(x+5)&31];
    if (b==0) {
        /* Wind shears apart the sunward edge of each dust bank. */
        int d=4*v-a-(c>>1)-livingSin[(y+x*2)&31]/3;
        int band=skyAbs(d+34)<4 || skyAbs(d-14)<3;
        int f=edge-12*skyAbs(d)+((x*73+y*29+x*y*11)&127)-64;
        return band && edge>260 ? 3 : f>660 ? 2 : f>50 ? 1 : 0;
    }
    if (b==1) {
        /* Gaps in the vaulted roof cast parallel, broken bars of light. */
        int slit=(x+((y-32)>>4))&31;
        if (slit>12 && slit!=16 && slit!=24) return 0;
        int f=edge+(slit==0 || slit==16?300:slit>6?-290:0);
        return f>1070?3:f>720?2:f>230?1:0;
    }
    /* Intersecting ripples on the Fen. High crests catch the green light. */
    int h=livingSin[(y+(a>>2))&31]+livingSin[(x+(livingSin[y&31]>>2))&31];
    int d=skyAbs(h+((c+v)>>2));
    return edge<140?0:d<2 && edge>520?3:d<5?2:d<10?1:0;
}
static void skyInstall(int b) {
    static const Uint16 colors[3][2]={
        {RGB(31,19,8),RGB(20,8,4)}, {RGB(12,26,31),RGB(21,16,30)},
        {RGB(6,28,20),RGB(16,11,26)}
    };
    volatile Uint16 *ink=(volatile Uint16 *)VDP2_COLRAM+0x290;
    ink[0]=colors[b][0]; ink[1]=colors[b][1];
    ink[2]=RGB(31,22,6); ink[3]=RGB(5,31,24); ink[4]=RGB(31,7,4);
    volatile Uint16 *out=(volatile Uint16 *)(SpriteVRAM+SKY_INK);
    for (int i=0;i<5;i++) {
        static const unsigned char weight[]={0,3,1,2,4};
        for (int j=0;j<16;j++)
            *out++=j && j<5 ? 0x4000|(weight[j]<<11)|(0x290+i) : 0;
    }
    for (int y=0;y<64;y++) for (int x=0;x<64;x+=4) {
        int word=0;
        for (int j=0;j<4;j++) word=(word<<4)|skyTexel(b,x+j,y);
        *out++=word;
    }
    /* 8 levels each of ambient, left/right discharge and left/right
       beacon reflection. Keep the gradients horizontal so both halves of
       a flexing idle cel meet at the same color. RGB offset 16 is neutral. */
    static const unsigned char tint[3][3]={{8,5,2},{3,6,8},{3,8,5}};
    for (int mode=0;mode<5;mode++) for (int n=0;n<8;n++)
        for (int k=0;k<4;k++) {
            int left=k==0 || k==3;
            int light=mode==0 ? n+(left?2:0) : left==(mode&1)?n+(n>>1):n/3;
            int hue=mode==1 || mode==2 ? 0 : mode>2?1:b;
            int base=mode?16:14;
            *out++=RGB(base+((light*tint[hue][0])>>3),
                       base+((light*tint[hue][1])>>3),
                       base+((light*tint[hue][2])>>3));
        }
    out=(volatile Uint16 *)(SpriteVRAM+LOCK_LIGHT);
    for (int y=0;y<96;y++) for (int x=0;x<32;x+=4) {
        int word=0;
        for (int j=0;j<4;j++) {
            int dx=skyAbs(2*(x+j)-31), dy=2*y-159;
            int d=skyAbs(dx*dx+dy*dy-810);
            int level;
            if (y<64) {
                int f=2*y-5*dx;
                level=dx<3 && y>12 ? 4 : f>76?3:f>28?2:f>0?1:0;
            } else level=d<45?4:d<100?2:d<175?1:0;
            word=word*16+level;
        }
        *out++=word;
    }
}
static Point fieldLamp;
static int fieldStorm;
static void fieldLighting(SPRITE *s,Point p,unsigned frame,int flash,int left) {
    int a=livingSin[((frame>>2)-((p.u+scrollX())>>3))&31];
    int table=((a+16)*7)>>5;
    if (flash>0) table=(left?8:16)+(flash>7?7:flash);
    else if (fieldStorm) {
        Point lamp=fieldLamp;
        int d=skyAbs(lamp.u-p.u)+2*skyAbs(lamp.v-p.v);
        if (d<56) table=(lamp.u<p.u?24:32)+((56-d)>>3);
    }
    s->PMOD|=4;
    s->GRDA=FIELD_LIGHT/8+table;
}
static void skyLayer(int tex,int palette,int x,int y,int w,int h,int lean,int depth) {
    if (x+w+skyAbs(lean)<0 || x-skyAbs(lean)>319 || y+h<0 || y>223) return;
    SPRITE s={0};
    s.CTRL=2; s.PMOD=0x88; s.COLR=(SKY_INK+32*palette)/8;
    s.SRCA=tex/8;
    s.SIZE=tex==SKY_SHEET?0x840:tex==LOCK_LIGHT?0x440:0x420;
    s.XA=x+lean-160; s.XB=s.XA+w; s.XC=x+w-160; s.XD=x-160;
    s.YA=s.YB=y-112; s.YC=s.YD=y+h-112;
    slSetSprite(&s,depth*65536);
}
static void weather(int b,unsigned frame) {
    /* Slow palette drift on the bed alone. The sprites, text and radar
       keep their full contrast even in the darkest part of the cycle. */
    static const signed char dusk[3][3]={{0,-13,-16},{-17,-10,0},{-14,-5,-9}};
    unsigned t=frame+fieldSite*83;
    int wave=livingSin[(t>>4)&31];
    int storm=fieldStorm=stormMode();
    if (storm) {
        Point site=activeRelay();
        fieldLamp=project(site.u,site.v,0);
    }
    int shade=(wave>>2)-(storm?7:0);
    slColOffsetA(dusk[b][0]+shade,dusk[b][1]+shade,dusk[b][2]+shade);
    int ox=scrollX(),oy=scrollY();
    for (int i=0;i<4;i++) {
        int a=livingSin[((t>>2)+i*9)&31];
        int x=((i*137+(b==0?t:(t>>2))-ox-128)&511);
        int y=((i*71+(b==2?t>>3:0)-oy-48-(b==1?52:0))&255);
        int w=b==0?183+a:b==1?66:116+a;
        int h=b==0?45:b==1?168:57-(a>>1);
        int lean=b==0?a:b==1?87+a:-9;
        /* Draw the other end of a sheet crossing the torus seam. */
        for (int v=y;v+h>0;v-=256)
            for (int u=x;u+w+skyAbs(lean)>0;u-=512)
                skyLayer(SKY_SHEET,i&1,u,v,w,h,lean,501);
    }
    /* Windblown grit, falling ice streaks or rising luminous spores.
       One line per particle. Depth keeps the marks off the formations. */
    static const Uint16 sparks[3][2]={
        {RGB(24,14,6),RGB(31,24,13)}, {RGB(14,21,25),RGB(25,30,31)},
        {RGB(10,25,18),RGB(21,31,16)}
    };
    for (int i=0;i<(storm?48:22);i++) {
        unsigned q=i*7919+i*i*29;
        int a=livingSin[((t>>1)+i*5)&31];
        int x=((q-ox+(b==0?t*3:b==1?0-t:t/3+(a>>1)))&511)-16;
        int y=(((q>>5)-oy+(b==0?a>>2:b==1?t*3:0-t/2))&255)-10;
        if (x<0 || x>319 || y<12 || y>205) continue;
        SPRITE s={0}; s.CTRL=6; s.PMOD=0xc0; s.COLR=sparks[b][a>10];
        s.XA=x-160; s.YA=y-112;
        s.XB=s.XA+(b==0?3+(i&3):b==1?-2:1);
        s.YB=s.YA+(b==1?5+(i&3):0);
        slSetSprite(&s,486*65536);
    }
}
static void signalColumn(Point p,int owner,unsigned frame) {
    int r=11+((frame>>1)&31);
    int h=54+(livingSin[(frame>>1)&31]>>1);
    skyLayer(LOCK_WAVE,2+owner,p.u-r,p.v-r/2,r*2,r,0,489);
    skyLayer(LOCK_LIGHT,2+owner,p.u-12,p.v-14-h,24,h,0,488);
}
