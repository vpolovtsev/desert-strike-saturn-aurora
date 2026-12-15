/* Presentation-only articulation. Include after quad(), before drawVehicle().
   The caller supplies the already selected resident cel and its actual CLUT. */

/* One turn, sampled at 32 positions. The extra half-cycle on the breathing
   clock makes the return stroke just as gradual as the outward stroke. */
static const signed char livingSin[32]={
     0, 3, 6, 9,11,13,15,16,16,16,15,13,11, 9, 6, 3,
     0,-3,-6,-9,-11,-13,-15,-16,-16,-16,-15,-13,-11,-9,-6,-3
};
static int livingScale(int value,int amplitude) {
    int n=value*amplitude;
    return n<0 ? -((-n+8)/16) : (n+8)/16;
}

static const unsigned char livingLift[3][KINDS]={
    {3,1,1,3,1}, {2,2,2,2,2}, {2,2,1,4,2}
};
static const unsigned char livingSkew[3][KINDS]={
    {2,1,1,2,1}, {1,2,1,2,1}, {1,2,1,3,2}
};
/* Re-address the original pose, not a copied or repacked image. Each half
   keeps PMOD/COLR/flip; an even split makes the lower source eight-byte
   aligned even when the width is an odd number of eight-pixel cells. */
static void restingBody(const SPRITE *base,int race,int k,int side,int i,
                        unsigned frame,int depth) {
    int width=((base->SIZE>>8)&63)*8, height=base->SIZE&255;
    int split=(height/2)&~1;
    unsigned phase=(frame+(unsigned)(i*11+k*7+side*23+race*13))&63;
    int wave=livingSin[phase>>1];
    int rise=livingScale(wave,livingLift[race][k]);
    int lean=livingScale(livingSin[((phase+16)&63)>>1],livingSkew[race][k]);
    int seamX=livingScale(wave,1);
    int seamY=livingScale(wave,1);
    int x=base->XA,y=base->YA,mirror=(base->CTRL&0x10)?-1:1;
    SPRITE upper=*base,lower=*base;
    /* Both commands use the very same two seam vertices. The foot edge is
       fixed, including on the heavy grounded chassis. */
    upper.CTRL=(base->CTRL&~7)|2;
    upper.SIZE=(base->SIZE&0xff00)|split;
    upper.XA=x+mirror*lean;       upper.YA=y-rise;
    upper.XB=x+width-1+mirror*lean; upper.YB=y-rise;
    upper.XC=x+width-1+mirror*seamX; upper.YC=y+split-seamY;
    upper.XD=x+mirror*seamX;       upper.YD=y+split-seamY;
    lower.CTRL=upper.CTRL;
    lower.SIZE=(base->SIZE&0xff00)|(height-split);
    lower.SRCA=base->SRCA+(split*width/2)/8;
    lower.XA=upper.XD; lower.YA=upper.YD;
    lower.XB=upper.XC; lower.YB=upper.YC;
    lower.XC=x+width-1; lower.YC=y+height-1;
    lower.XD=x;         lower.YD=y+height-1;
    slSetSprite(&upper,depth*65536);
    slSetSprite(&lower,depth*65536);
}
