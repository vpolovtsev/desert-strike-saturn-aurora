/* Solstice. NBG1 carries 191 stable pigments plus 64 independent
   animation tracks. VDP1 covers the ground with translucent weather.
   The diaphragm, actor silhouettes and HUD never inherit the sky tint. */
enum {
    SKY_INK=0x68000, SKY_SHEET=SKY_INK+5*32, FIELD_LIGHT=SKY_SHEET+2048,
    LOCK_LIGHT=0x775e0, LOCK_WAVE=LOCK_LIGHT+32*64/2,
    AIR_INK=0x77c20, AIR_BANK=AIR_INK+32, AIR_WAKE=AIR_BANK+6144,
    AIR_BLOOM=AIR_WAKE+512
};
typedef char SkyFits[(FIELD_LIGHT+40*8<=PROP_A && LOCK_WAVE+32*32/2<=AIR_INK &&
    AIR_BLOOM+512==FOUNDATION_CLUT)?1:-1];
extern const Uint16 weatherArt[];
static int skyAbs(int x) { return x<0?-x:x; }
enum { SKY_CLEAR, SKY_DAWN, SKY_RAIN, SKY_DUSK, SKY_MOON, SKY_ECLIPSE };
static void skyInstall(int b) {
    static const Uint16 colors[3][5]={
        {RGB(29,18,9),RGB(6,3,8),RGB(31,19,10),RGB(22,9,5),RGB(28,16,6)},
        {RGB(18,26,31),RGB(1,1,6),RGB(15,24,31),RGB(25,15,29),RGB(30,23,13)},
        {RGB(14,27,24),RGB(1,2,7),RGB(11,25,23),RGB(20,14,23),RGB(12,21,24)}
    };
    static const unsigned char weight[]={0,3,1,2,4};
    const Uint16 *shore=(const Uint16 *)(FIELD_DATA+7488);
    for (int k=0;k<6;k++) {
        int address=k<3?PROP_A+k*PROP_BYTES:PROP_B+(k-3)*PROP_BYTES;
        volatile Uint16 *dst=(volatile Uint16 *)(SpriteVRAM+address);
        for (int i=0;i<16;i++) *dst++=*shore++;
    }
    volatile Uint16 *ink=(volatile Uint16 *)VDP2_COLRAM+0x290;
    ink[0]=colors[b][0]; ink[1]=colors[b][1];
    ink[2]=RGB(31,22,6); ink[3]=RGB(5,31,24); ink[4]=RGB(31,7,4);
    for (int i=0;i<3;i++) ink[5+i]=colors[b][i+2];
    static const Uint16 sky[6][4]={
        {0,0,0,0},
        {RGB(31,23,15),RGB(31,22,12),RGB(28,16,15),RGB(30,20,10)},
        {RGB(17,22,29),RGB(15,21,28),RGB(16,23,28),RGB(15,24,24)},
        {RGB(30,16,21),RGB(29,17,18),RGB(23,11,21),RGB(30,21,11)},
        {RGB(15,22,28),RGB(10,19,29),RGB(14,12,26),RGB(10,24,24)},
        {RGB(30,17,15),RGB(25,14,13),RGB(19,10,21),RGB(31,19,10)}
    };
    int light=FIELD_DATA[7];
    if (light) {
        ink[0]=sky[light][0];
        for (int j=1;j<4;j++) ink[4+j]=sky[light][j];
    }
    volatile Uint16 *out=(volatile Uint16 *)(SpriteVRAM+AIR_INK);
    for (int j=0;j<16;j++) {
        int n=j&3;
        *out++=n && j<12 ? 0x4000|(weight[n]<<11)|(0x295+(j>>2)) : 0;
    }
    const Uint16 *sheet=weatherArt+b*4608;
    for (int j=1024;j<4608;j++) *out++=sheet[j];
    out=(volatile Uint16 *)(SpriteVRAM+SKY_INK);
    for (int i=0;i<5;i++) {
        for (int j=0;j<16;j++)
            *out++=j && j<5 ? 0x4000|(weight[j]<<11)|(0x290+i) : 0;
    }
    for (int i=0;i<1024;i++) *out++=sheet[i];
    /* 8 levels each of ambient, left/right discharge and left/right
       beacon reflection. Keep the gradients horizontal so both halves of
       a flexing idle cel meet at the same color. RGB offset 16 is neutral. */
    static const unsigned char tint[3][3]={{8,5,2},{3,6,8},{3,8,5}};
    for (int mode=0;mode<5;mode++) for (int n=0;n<8;n++)
        for (int k=0;k<4;k++) {
            int left=k==0 || k==3;
            int light=mode==0 ? n+(left?2:0) : left==(mode&1)?n+(n>>1):n/3;
            int fill=FIELD_DATA[7];
            int hue=mode==1 || mode==2 ? 0 : mode>2?1:
                    fill==SKY_MOON || fill==SKY_RAIN?1:fill==SKY_ECLIPSE?0:b;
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
static int fieldStorm,wakeCount[2],wakeBudget;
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
    if (w<2 || h<2) return;
    s.CTRL=2; s.PMOD=0x88; s.COLR=(tex==AIR_BANK?AIR_INK:SKY_INK+32*palette)/8;
    s.SRCA=tex/8;
    s.SIZE=tex==AIR_BANK?0x1060:tex==SKY_SHEET?0x840:tex==LOCK_LIGHT?0x440:0x420;
    s.XA=x+lean-160; s.XB=s.XA+w; s.XC=x+w-160; s.XD=x-160;
    s.YA=s.YB=y-112; s.YC=s.YD=y+h-112;
    slSetSprite(&s,depth*65536);
}
/* Tiny parts inherit the exact address at which their source was baked.
   Reverse the SCX line shear using the visible image of Y. Without this
   step a lantern would jump by 128 px on each vertical seam. */
static void landLine(int x,int y,int dx,int dy,int col,int depth) {
    SPRITE p={0};
    p.CTRL=6; p.PMOD=0xc0; p.COLR=col;
    p.XA=x-160; p.XB=p.XA+dx; p.YA=y-112; p.YB=p.YA+dy;
    slSetSprite(&p,depth*65536);
}
static void attachments(int ox,int oy,unsigned frame) {
    const unsigned char *entry=SUN_FOOT;
    int count=FIELD_DATA[6];
    for (int i=0;i<count;i++,entry+=8) {
        int y=((entry[2]-oy+16)&255)-16;
        if (y<4 || y>=204) continue;
        int x=(((entry[0]<<8)+entry[1]-((oy+y)>>1)-ox+22)&1023)-22;
        if (x< -16 || x>335) continue;
        unsigned t=frame+entry[5];
        int a=livingSin[(t>>1)&31],c=livingSin[((t>>1)+8)&31];
        switch (entry[3]) {
        case 0:
            if ((t&63)<18) {
                landLine(x-1,y,2,0,RGB(31,15,3),483);
                landLine(x,y-1,0,2,RGB(31,24,13),482);
            }
            break;
        case 1: {
            int h=a>>3;
            landLine(x,y,6,h,RGB(31,17,6),484);
            landLine(x,y+1,6,h,RGB(23,9,3),484);
            landLine(x+6,y+h,5,c>>3,RGB(28,11,4),483);
            break;
        }
        case 2:
            if ((t&127)<37) {
                int size=8+livingScale(a,3);
                skyLayer(AIR_BLOOM,0,x-size,y-size,size*2,size*2,0,486);
                landLine(x,y-2,0,3,RGB(27,29,31),483);
            }
            break;
        case 3: {
            int r=entry[4];
            int dx=livingScale(a,r),dy=livingScale(c,r==14?12:2);
            landLine(x+dx-1,y+dy,2,0,RGB(31,26,13),484);
            landLine(x+dx,y+dy-1,0,2,RGB(31,30,23),483);
            if (r==14) landLine(x-dx-1,y-dy,2,0,RGB(22,26,31),483);
            break;
        }
        case 4:
            if (a>0) {
                int w=7+(a>>1);
                skyLayer(AIR_BLOOM,0,x-w,y-w,2*w,2*w,0,486);
                landLine(x-1,y,2,0,RGB(24,31,23),483);
            }
            break;
        case 5:
            if (a>2) landLine(x,y,1,0,RGB(30,14+(a>>1),20),483);
            if ((t&127)<29) {
                int r=4+(t&31)/3;
                skyLayer(AIR_WAKE,0,x-r,y+4-(r>>1),r*2,r,0,486);
            }
            break;
        case 6: {
            /* Two free-moving marsh lights on each drooping bough. */
            int dx=livingScale(c,9)+(a>>2),dy=livingSin[((t>>2)+7)&31]>>1;
            if (a>-4) landLine(x+dx,y+dy,1,0,RGB(22+a/2,30,13),484);
            if (c>3) landLine(x-dx,y+6-dy,0,0,RGB(18,25,10),484);
            break;
        }
        case 7: {
            /* Fixed-point rotor foils. The oblique axle foreshortens X. */
            for (int j=0;j<3;j++) {
                int r=entry[4],b=(t>>1)+j*11;
                int u=livingSin[b&31],v=livingSin[(b+8)&31];
                int dx=livingScale(u,r-2),dy=livingScale(v,r);
                Point root={x+(dx>>2),y+(dy>>2)};
                Point end={x+dx,y+dy};
                Point edge={end.u-(v>>3),end.v+(u>>3)};
                Point base={root.u-livingScale(v,3),root.v+livingScale(u,3)};
                quad(root,end,edge,base,RGB(13,6,6),485);
                landLine(x,y,dx,dy,v>0?RGB(22,10,5):RGB(31,20,11),484);
                landLine(base.u,base.v,edge.u-base.u,edge.v-base.v,RGB(26,12,6),484);
            }
            landLine(x-1,y,2,0,RGB(31,22,10),482);
            break;
        }
        case 8: {
            /* Silk is pinned along the top rail, free at the forked hem. */
            int q=c>>3,d=(a>>2)+1,h=entry[4];
            Point l={x,y},r={x+8,y+2},m={x+q,y+8},n={x+8+q,y+10};
            Point b={x+d,y+h},e={x+8+d,y+h+2};
            quad(l,r,n,m,RGB(18,5,10),485);
            quad(m,n,e,b,RGB(13+(a>>3),3,9),485);
            landLine(l.u,l.v,q,8,RGB(29,19,9),484);
            landLine(m.u,m.v,d-q,h-8,RGB(25,13,7),484);
            landLine(m.u+2,m.v-1,2,3,RGB(31,21,11),483);
            landLine(m.u+4,m.v+2,2,-3,RGB(30,17,8),483);
            landLine(b.u,b.v,8,2,RGB(26,16,8),484);
            break;
        }
        case 9: {
            int dx=livingScale(a,entry[4]),dy=c>>2;
            landLine(x-dx,y-dy,2*dx,2*dy,RGB(30,21,11),484);
            landLine(x+dx,y+dy,0,1,RGB(28,31,31),483);
            break;
        }
        }
    }
}
static void surfaceLight(unsigned frame) {
    /* NBG1 colour RAM is double buffered, just like the flight tunnel.
       Do not race the last submitted select, even if VBlank is late. */
    unsigned tick=(frame>>2)&31;
    if (phaseTick==tick || (phasePending && phaseVblank==phaseSelectedAt)) return;
    phaseBank^=1;
    const Uint16 *from=SUN_WATER+tick*64;
    volatile Uint16 *to=(volatile Uint16 *)VDP2_COLRAM+phaseBank*256+192;
    for (int i=0;i<64;i++) to[i]=from[i];
    slBMPaletteNbg1(phaseBank);
    phaseSelectedAt=phaseVblank; phasePending=1;
    phaseTick=tick;
}
static void weather(int b,unsigned frame) {
    unsigned t=frame+fieldSite*83;
    int ox=scrollX(),oy=scrollY();
    int phase=(t>>4)&31, sun=livingSin[phase];
    int gust=livingSin[((t>>3)+fieldSite)&31];
    int storm=fieldStorm=stormMode();
    int sky=FIELD_DATA[7];
    int rain=sky==SKY_RAIN;
    int height=game.mission==-2 ? 160 : 166;
    if (storm) {
        Point site=activeRelay();
        fieldLamp=project(site.u,site.v,0);
    }
    wakeCount[0]=wakeCount[1]=0;
    wakeBudget=game.count[0]+game.count[1]>48?6:12;
    surfaceLight(t);
    /* Light falls from upper-left, leaving the silhouettes readable below
       every cloud. Transform only the landscape, never the UI or crests. */
    int shade=(sun>>1)-(storm?8:2);
    if (rain) {
        /* Distant sheet lightning is a slow, single bloom on the land.
           Envelope rises over 18 steps and falls for another 36. */
        int age=t&255, crest=age<18?age:age<54?(54-age)>>1:0;
        slColOffsetA(shade-6+crest,shade-1+crest,shade+5+crest+(crest>>1));
    } else if (sky==SKY_ECLIPSE) {
        int penumbra=livingSin[((t>>3)+(ox>>6))&31];
        slColOffsetA(shade+penumbra+6,shade-9+(penumbra>>1),shade-4);
    } else if (sky==SKY_MOON) slColOffsetA(shade-11,shade-2,shade+7);
    else if (!b) slColOffsetA(shade+2,shade-7,shade-8-(sun>>1));
    else if (b==1) slColOffsetA(shade-10,shade-8,shade);
    else slColOffsetA(shade-11,shade-7,shade-3);
    attachments(ox,oy,frame);
    /* Long shadows travel at ground speed. Higher air has its own wind,
       plus a small extra parallax when the pilot pans. */
    for (int i=0;i<3;i++) {
        unsigned u=t+71*i;
        int x=((i*193+(int)(t>>1)-ox+241)&511)-180;
        int y=((94*i+(u>>4)-oy+132)&255)-88;
        int size=137+livingSin[(u>>3)&31];
        skyLayer(SKY_SHEET,1,x,y,size,63,24,504);
    }
    int strength=storm || rain?3:2;
    for (int i=0;i<strength;i++) {
        unsigned u=t+107*i;
        int a=livingSin[(u>>2)&31];
        int sx=ox+(ox>>3), sy=oy+(oy>>3);
        int x=((i*226+(b==0?t*2:b==1?t>>2:t>>1)-sx+193)&511)-180;
        int y=((i*119+(b==1?24:t>>3)-sy+140)&255)-91;
        int w=b==0?169+(a>>1):b==1?89:162+a;
        int h=b==0?67:b==1?192:86+(a>>1);
        int lean=b==0?17+a:b==1?110+(gust>>1):-19+(a>>1);
        for (int j=y-256;j<height;j+=256)
            for (int k=x-512;k<=320;k+=512)
                skyLayer(AIR_BANK,0,k,j,w,h,lean,498);
    }
    /* Discrete local events. The last and first frame of each trajectory
       are transparent. Use an actual crest-safe group behind the vehicles. */
    if (b==0 && !rain) {
        int age=t&255;
        if (age<112) {
            int fade=age<56?age:112-age;
            int w=fade<16?fade:16;
            int x=45+(age<<1)+(gust>>1), y=146+(sun>>1)-age/3;
            int h=w*(storm?3:2);
            skyLayer(AIR_WAKE,0,x-w,y-h,w*2,h,9+(gust>>2),496);
            int rim=3*w;
            skyLayer(AIR_BLOOM,0,x-rim/2,y-h-3,rim,w,4-(gust>>2),495);
            for (int i=0;i<4 && w>=8;i++) {
                int k=(t*3+i*9)&31;
                int r=3+i*3;
                int dx=livingScale(livingSin[k],r);
                int dy=(livingSin[(k+8)&31]>>2)-i*(h>>2);
                landLine(x+dx+2*i,y+dy,2,0,RGB(29,18,9),494);
            }
        }
    } else if (b==2) {
        for (int i=0;i<4;i++) {
            int a=(t+19*i)&63;
            int x=((71+i*93-ox+32)&511)-32;
            int y=((44+i*71-oy+12)&255)-12;
            if (a<33 && inChannel((Point){(y+oy-91)+((x+ox-200)>>1),
                                          (y+oy-91)-((x+ox-200)>>1)})) {
                int w=7+(a>>1);
                skyLayer(AIR_WAKE,0,x-w,y-(w>>1),2*w,w,0,494);
            }
        }
    }
    /* A moving front, with shorter bright intervals in ordinary matches. */
    static const Uint16 sparks[3][2]={
        {RGB(20,10,6),RGB(31,22,11)}, {RGB(15,19,24),RGB(25,29,31)},
        {RGB(9,20,18),RGB(23,31,14)}
    };
    if (rain) {
        /* Two depths of streaks with different angular velocity. All are
           underneath gauges, fortifications and vehicles. */
        int count=game.count[0]+game.count[1]>48 ? 31 : 58;
        for (int i=0;i<count;i++) {
            unsigned q=i*7753+i*i*37;
            int far=i&1, speed=far?4:7, drift=far?1:2;
            int x=((q-ox-t*drift+(gust>>2))&511)-8;
            int y=(((q>>5)-oy+t*speed)&255)-12;
            if (x<2 || x>320 || y<17 || y>191) continue;
            landLine(x,y,-drift,speed,far?RGB(12,17,22):RGB(18,22,26),490);
            if (!(i&7) && y>135) {
                landLine(x-2,y+speed,2,-2,RGB(15,20,23),489);
                landLine(x-2,y+speed,-2,-1,RGB(11,18,22),489);
            }
        }
    }
    int n=rain?10:storm?45:24;
    for (int i=0;i<n;i++) {
        unsigned q=i*7919+i*i*29;
        unsigned age=(t+q)&127;
        int a=livingSin[((t>>1)+i*5)&31];
        int x=((q-ox+(b==0?t*3:b==1?0-(t>>1)+(a>>2):t/3+(a>>1)))&511)-16;
        int y=(((q>>5)-oy+(b==0?a>>1:b==1?t*2:0-t/2))&255)-10;
        if (x<0 || x>319 || y<16 || y>196 || age<12) continue;
        int bright=a>11,dx=b==0?2+(i&3):b==1?-1:1;
        if (b==2 && bright) skyLayer(AIR_BLOOM,0,x-5,y-5,11,11,0,493);
        if (b==1 && bright && (i&1))
            skyLayer(AIR_WAKE,0,x-6,y-6,12,12,0,493);
        landLine(x,y,dx,b==1?2+(i&3):0,sparks[b][bright],486);
    }
}
static void signalColumn(Point p,int owner,unsigned frame) {
    int r=11+((frame>>1)&31);
    int h=54+(livingSin[(frame>>1)&31]>>1);
    skyLayer(LOCK_WAVE,2+owner,p.u-r,p.v-r/2,r*2,r,0,489);
    skyLayer(LOCK_LIGHT,2+owner,p.u-12,p.v-14-h,24,h,0,488);
}
