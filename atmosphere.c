#include <sgl.h>
#include "atmosphere.h"
#include "display.h"

extern const Uint16 skyObjects[];
enum { FOLDED, TENDER, VEIL, GLIDER, SEED, LACEWING, SATELLITE, COMET };
static int triangle(unsigned t) {
    int n=t&127;
    return (n<64?n:127-n)-32;
}
static void sprite(int k,int x,int y,int w,int h,int lean,int roll,int flip,int depth) {
    if (x+w+8<0 || x-8>319 || y+h+8<0 || y-8>223) return;
    int addr=SKY_BASE+k*SKY_BYTES;
    SPRITE p={0};p.CTRL=2|(flip?0x10:0);p.PMOD=0x88;
    p.SRCA=(addr+32)/8;p.COLR=addr/8;p.SIZE=(8<<8)|32;
    p.XA=x-160+lean;p.YA=y-112-roll;p.XB=x+w-160+lean;p.YB=y-112+roll;
    p.XC=x+w-160;p.YC=y+h-112+roll;p.XD=x-160;p.YD=y+h-112-roll;
    slSetSprite(&p,depth*65536);
}
/* Each route wraps only after its sprite is entirely off screen. */
static int drift(unsigned t,int speed,unsigned offset) {return 383-(int)(((t>>speed)+offset)&511);}
static void stroke(int x, int y, int u, int v, Uint16 color) {
    SPRITE p = {0};
    p.CTRL = 6;
    p.PMOD = 0xc0;
    p.COLR = color;
    p.XA = x - 160;
    p.YA = y - 112;
    p.XB = u - 160;
    p.YB = v - 112;
    slSetSprite(&p, 511 * 65536);
}

/* A flight line at the far lip. The vehicle has its own path in map
   coordinates, including the vertical parallax of a two-axis pan. */
static void fieldTraffic(int biome,unsigned t,int view) {
    static const unsigned char span[]={31,27,21};
    int u=view+(((int)(100-(t>>1))-view+248)&511)-248;
    int w=span[biome];
    int f=triangle(t);
    Point p=projectSurface(u,3,7+(f>>3));
    if (p.u<-24 || p.u>343 || p.v<9 || p.v>115) return;
    int craft=!biome?TENDER:biome==1?(f>7?VEIL:GLIDER):((t&4)?LACEWING:FOLDED);
    sprite(craft,p.u-w/2,p.v-9,w,w>>1,0,f>>4,0,510);
    if (biome==2) {
        int x=p.u+22,y=p.v+4-(f>>2);
        sprite(t&4?FOLDED:LACEWING,x,y,13,7,1,-1,0,511);
    }
}
static void glint(int x,int y,unsigned phase,Uint16 hot,Uint16 cool) {
    int c=triangle(phase);
    if (c<2) return;
    stroke(x,y,x+1,y,c>18?hot:cool);
    if (c>27) {
        stroke(x-2,y,x+2,y,hot);
        stroke(x,y-2,x,y+2,hot);
    }
}
static void stars(int scene,unsigned t) {
    for (int i=0;i<14;i++) {
        unsigned phase=t+i*83;
        int x=352-(int)(((t>>(3+(i&1)))+i*71)&511);
        int y=29+((i*577)>>2)%121;
        if (x<0 || x>=320) continue;
        if (scene==5 && y>27+x*3/10) continue;
        if (scene==10 && (x>145 || y<94)) continue;
        if (scene==11 && (x<90 || x>281)) continue;
        glint(x,y,phase>>1,RGB(25,28,31),RGB(11,14,20));
    }
}
static void exterior(int scene,unsigned t) {
    int swing=triangle(t);
    stars(scene,t);
    if (scene==5) {
        /* The high orbit is crossed by a pair of solar relays. */
        int x=drift(t,1,106);
        sprite(SATELLITE,x,38+(swing>>3),40,20,1,swing>>4,0,511);
        sprite(SATELLITE,x+54,56+(swing>>2),19,10,-1,1,1,511);
        glint(43,47,t>>1,RGB(31,30,20),RGB(31,22,10));
        for (int i=0;i<6;i++) {
            int u=12+i*37;
            int y=112+u/4+(i*3&15);
            glint(u,y,(t>>1)+i*79,RGB(31,19,6),RGB(23,11,3));
        }
    } else if (scene==10) {
        int x=drift(t,1,264);
        /* Two sails bank through the opening beneath the ring. */
        sprite(swing>0?VEIL:GLIDER,x,99+(swing>>3),28,14,0,swing>>4,0,511);
        sprite(swing<0?VEIL:GLIDER,x+34,97+(swing>>2),16,8,0,-1,0,511);
        for (int i=0;i<10;i++) {
            int u=(i*43+(t>>1))%112;
            int y=75-((u-38)*(u-38)>>7);
            glint(u+5,y,t+i*53,RGB(31,26,19),RGB(24,16,19));
        }
    } else {
        int x=drift(t,1,161);
        sprite(SEED,x,71-(swing>>2),33,19,1,swing>>4,0,511);
        sprite(SEED,x+37,77-(swing>>3),19,11,1,-1,0,511);
        for (int i=0;i<11;i++) {
            int u=320-(((t>>1)+i*53)&255);
            int y=204-u/4+(triangle(t+i*19)>>2);
            glint(u,y,t+i*67,RGB(30,22,31),RGB(19,12,23));
        }
    }
}
static void blackIris(unsigned t) {
    /* The rear band disappears behind a 56px event horizon. The near
       side cuts the screen at a 0.29 slope through the foot of the iris. */
    static const signed char sin16[]={0,49,90,117,127,117,90,49,0,-49,-90,-117,-127,-117,-90,-49};
    for (int k=0;k<22;k++) {
        int a=(t*(k%3+1)+41*k)&255, i=a>>4, f=a&15;
        int co=sin16[(i+4)&15]+(((sin16[(i+5)&15]-sin16[(i+4)&15])*f)>>4);
        int si=sin16[i]+(((sin16[(i+1)&15]-sin16[i])*f)>>4);
        int r=75+(k&3)*21;
        int x=co*r>>7,y=(si*14>>7)+(x*9>>5)+29;
        if (si<0 && x*x+y*y<59*59) continue;
        int dx=si>>(k&1?5:4);
        stroke(221+x,87+y,221+x+dx,87+y+((dx*9)>>5),
               si<0?RGB(27,12,7):RGB(31,24-(k&3),14));
    }
    for (int i=0;i<7;i++) {
        int x=166+i*17;
        int y=36+((x-222)*(x-222)>>6);
        glint(x,y,(t>>1)+i*19,RGB(31,31,24),RGB(30,17,6));
    }
    sprite(COMET,drift(t,0,254),36+t/10,37,13,1,-2,0,511);
}
static void harbor(int artId,unsigned t) {
    int x=drift(t,2,154), lift=triangle(t>>1);
    if (artId==7) {
        sprite(TENDER,x,58+(lift>>4),43,19,0,0,0,510);
        sprite(TENDER,drift(t,3,303),89,21,10,1,0,1,511);
        /* Rain, pier marker reflections and crane lamps. */
        for (int i=0;i<68;i++) {
            unsigned q=1907*i+i*i*37;
            int u=(q-t)&511,v=30+(((q>>5)+t*4)&127);
            if (u<3 || u>319 || v>132) continue;
            if (v<119) stroke(u,v,u-1,v+4,RGB(8,11,14));
            else stroke(u-2,v,u+2,v,RGB(12,13,16));
        }
        glint(81,36,t>>1,RGB(31,14,5),RGB(25,7,4));
        for (int i=0;i<5;i++) {
            int u= i==0?45:i==1?90:i==2?161:i==3?231:281;
            int f=(t+11*i)&15;
            stroke(u-2,123+f,u+1,123+f,RGB(23,12,5));
        }
    }
    if (artId==8) {
        sprite(lift>8?VEIL:GLIDER,x,48+lift/8,39,19,0,lift>>4,0,510);
        sprite(GLIDER,x+30,63+lift/12,21,11,0,1,0,511);
        for (int i=0;i<15;i++) {
            int u=14+(i*59)%293;
            int v=35+(i*47)%83;
            glint(u,v,(t>>1)+i*37,RGB(31,29,23),RGB(16,19,25));
        }
    }
    if (artId==9) {
        sprite(SEED,x,53+lift/7,36,21,lift/10,0,0,510);
        sprite(t&4?LACEWING:FOLDED,drift(t,1,286),89+lift/7,28,14,2,1,1,511);
        for (int i=0;i<21;i++) {
            int u=21+(i*83)%281+(triangle(t+i*7)>>2);
            int v=117-(((t>>1)+41*i)&63);
            glint(u,v,t+i*42,RGB(26,29,16),RGB(12,21,17));
        }
    }
}
void atmosphere(int artId,unsigned frame,int camera) {
    static int last=-1,resident;
    static unsigned since;
    if (last!=artId) { last=artId; since=frame; }
    if (artId<=0) return;
    if (!resident) {
        volatile Uint16 *dst=(volatile Uint16 *)(SpriteVRAM+SKY_BASE);
        for (int i=0;i<SKY_COUNT*SKY_BYTES/2;i++) dst[i]=skyObjects[i];
        resident=1;
    }
    unsigned t=frame-since;
    if (artId<=3) fieldTraffic(artId-1,t,camera);
    else if (artId==6) blackIris(t);
    else if (artId==5 || artId==10 || artId==11) exterior(artId,t);
    else if (artId>=7 && artId<=9) harbor(artId,t);
}
