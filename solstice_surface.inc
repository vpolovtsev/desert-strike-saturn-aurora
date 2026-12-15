/* Solstice. A whole site is one completed CD record, retained while the
   menu glass, scar pass and actor sheets change. The optics store the
   projected screen coordinate (x + floor(y/2), y) on a 1024 by 256 torus.
   A hardware horizontal line table removes that shear at display time.
   This moves the closest copy of the lane beyond either playable bank. */
#define SUN_PALETTE ((const Uint16 *)(FIELD_DATA+32))
#define SUN_ROCK ((const Uint16 *)(FIELD_DATA+544))
#define SUN_HEIGHT (FIELD_DATA+576)
#define SUN_WATER ((const Uint16 *)(FIELD_DATA+1600))
#define SUN_FOOT (FIELD_DATA+5696)
#define SUN_TIDE (FIELD_DATA+6464)
static int inChannel(Point p) {
    int y=91+((p.u+p.v)>>1);
    int x=(200+p.u-p.v+(y>>1))&1023;
    int index=((y>>2)&63)*16+(x>>6);
    return SUN_TIDE[index]&(128>>((x>>3)&7));
}
static int reliefHeight(int x,int y) {
    x+=y>>1;
    int ix=(x>>4)&63,nx=(ix+1)&63,iy=(y>>4)&15,fx=x&15,fy=y&15;
    const unsigned char *p=SUN_HEIGHT+iy*64, *q=SUN_HEIGHT+((iy+1)&15)*64;
    int top=16*p[ix]+(p[nx]-p[ix])*fx;
    int bottom=16*q[ix]+(q[nx]-q[ix])*fx;
    return (16*top+(bottom-top)*fy)>>11;
}
static void surfaceStage(int site,int biome) {
    if (!surfaceLoad(site,biome)) {
        /* A rejected data record must never supply heights or animation
           pointers. The same retry works after the disc is reseated. */
        slTVOn();
        do {
            slPrint("FIELD DATA READ ERROR",slLocate(2,10));
            slPrint("PRESS START TO RETRY",slLocate(2,12));
            do slSynch(); while (Smpc_Peripheral[0].data&PER_DGT_ST);
        } while (!surfaceLoad(site,biome));
    }
}
static void surfaceScroll(Point scroll) {
    slLineScrollTable1((void *)(CANYON_LINES+(scroll.v&1)*256));
    slScrPosNbg1(((scroll.u+(scroll.v>>1))&1023)*65536,(scroll.v&255)*65536);
}
static void surfaceTransfer(void) {
    const Uint32 *src=(const Uint32 *)(FIELD_DATA+FIELD_META);
    volatile Uint32 *dst=(volatile Uint32 *)VDP2_VRAM_A0;
    for (int i=0;i<1024*256/4;i++) dst[i]=src[i];
    for (int i=0;i<2;i++) {
        volatile Uint16 *inks=(volatile Uint16 *)VDP2_COLRAM+i*256;
        for (int j=0;j<256;j++) inks[j]=SUN_PALETTE[j];
        for (int j=0;j<224;j++) CANYON_LINES[i*256+j]=((j+i)>>1)<<16;
    }
    slLineScrollModeNbg1(lineHScroll|lineSZ1);
    surfaceScroll(submittedScroll);
    displayedScroll=submittedScroll;
}
