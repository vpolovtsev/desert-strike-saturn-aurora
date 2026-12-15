#include "phase_field.h"
#include "phase_paint.inc"

/* A mirrored octagon and a six-sided chapel share their two diagonals.
   The living shell twists, so it needs two different paint samples. Return
   both as one pair of CRAM indices: SE/NW in the high byte, SW/NE below. */
static unsigned paintIndex(const unsigned char *row,const unsigned char *ramp,
                           unsigned u,unsigned phase) {
    unsigned ink=row[(u&63)>>1];
    ink=ramp[(u&1)?ink&15:ink>>4];
    return ink<64 ? ink : ink+phase;
}

static unsigned ray(int race,int x,int y,const unsigned short *inv) {
    static const unsigned char eye[36]={
        7,7,7,6,6,5,4,4,3,3,3,2,2,2,2,1,1,1,1,1,1,2,2,2,3,3,5,1,1,1,1,3,1,1,1,1
    };
    int hi=x>=y?x:y,lo=x>=y?y:x;
    int ratio=(lo*inv[hi]+128)>>8; /* 0..256, including a perfect diagonal */
    int a,r,d,u,v;
    if (race==0) {
        a=x>=y?angle[ratio]:128-angle[ratio];
        r=(x+y)*181>>8;
        if (r<hi) r=hi;
        d=(depth[r]+8)>>4;
        u=a+32; v=d;
    } else {
        a=x>=y?sextant[ratio]:96-sextant[ratio];
        if (race==1) {
            r=(x*7+y*4)>>3;
            if (r<y) r=y;
        } else r=(hi*shell[ratio])>>7;
        d=(depth[r]*3+32)>>6;
        u=race==1?a:a+(d>>2);
        v=race==1?d+6:d;
    }
    r>>=1;
    if (r<36) return eye[r]*257u;
    int level=(r-20)>>4;
    const unsigned char *ramp=inks[level>7?7:level];
    const unsigned char *row=paint[race]+((v&63)<<5);
    unsigned phase=(d>>1)&31;
    unsigned p=paintIndex(row,ramp,u,phase);
    if (race!=2) return p*257u;
    return (p<<8)|paintIndex(row,ramp,(d>>2)-a,phase);
}

void phaseMap(int race,volatile unsigned short *dst) {
    /* Rays hit texel centres around (187.5,98.5). The projection uses
       half-pixel distances, with the vertical component foreshortened.
       x <= 375, y <= 373. Even the widest shell radius fits depth[].
       Fold 23,500 rays across the vanishing point and write only native
       16-bit words. No byte accesses to VRAM or per-texel division. */
    unsigned short inv[376];
    for (int i=1;i<=375;i++) inv[i]=(unsigned short)(65535/i);
    for (int j=0;j<125;j++) {
        volatile unsigned short *lower=dst+(99+j)*256;
        volatile unsigned short *upper=j<99?dst+(98-j)*256:0;
        int y=3*j+1;
        for (int i=0;i<188;i+=2) {
            unsigned a=ray(race,2*i+1,y,inv),b=ray(race,2*i+3,y,inv);
            int left=93-(i>>1),right=94+(i>>1);
            lower[left]=(unsigned short)((b<<8)|(a&255));
            if (i<132) lower[right]=(unsigned short)((a&0xff00)|(b>>8));
            if (upper) {
                upper[left]=(unsigned short)((b&0xff00)|(a>>8));
                if (i<132) upper[right]=(unsigned short)((a<<8)|(b&255));
            }
        }
    }
}

/* All movement is through a bank of 256 RGB555 entries. The far aperture
   blooms first at arrival. Wall highlights remain readable as the pilot
   emerges, and the dark central recess sits behind the courier. */
#define RGB5(r,g,b) ((unsigned short)(0x8000u|(r)|((g)<<5)|((b)<<10)))
static unsigned short light(int r,int g,int b,int strength,int arrival,
                            const unsigned char *sky) {
    r=r*strength>>5; g=g*strength>>5; b=b*strength>>5;
    r+=((sky[0]-r)*arrival)>>5;
    g+=((sky[1]-g)*arrival)>>5;
    b+=((sky[2]-b)*arrival)>>5;
    return RGB5(r,g,b);
}

void phaseColors(int race,unsigned tick,volatile unsigned short *out) {
    static const unsigned char weight[8]={0,1,2,4,7,11,18,28};
    static const unsigned char lead[6]={6,3,0,7,4,10};
    const unsigned char *sky=gate[race];
    if (tick>111) tick=111;
    int strength=tick<20?12+(int)tick:32;
    int arrival=tick>85?(int)tick-85:0;
    unsigned shift=tick+(tick*tick>>7);
    out[0]=0x8000;
    for (int i=1;i<8;i++) {
        int k=(weight[i]+arrival)*strength;
        int r=sky[0]*k>>10,g=sky[1]*k>>10,b=sky[2]*k>>10;
        out[i]=RGB5(r>31?31:r,g>31?31:g,b>31?31:b);
    }
    for (int m=1;m<8;m++) {
        const unsigned char *c=tones[race][m];
        for (int l=0;l<8;l++) {
            int grade=4+l*4, veil=arrival-2*l;
            if (veil<0) veil=0;
            if (veil>24) veil=24;
            out[m*8+l]=light(c[0]*grade>>5,c[1]*grade>>5,c[2]*grade>>5,
                             strength,veil,sky);
        }
    }
    int veil=arrival/3;
    for (int m=0;m<6;m++) {
        const unsigned char *c=trough[race][m],*h=crest[race][m];
        int dr=h[0]-c[0],dg=h[1]-c[1],db=h[2]-c[2];
        unsigned time=shift+lead[m];
        for (int i=0;i<32;i++) {
            int k=pulse[(i*2+time)&63];
            out[64+m*32+i]=light(c[0]+(dr*k>>5),c[1]+(dg*k>>5),c[2]+(db*k>>5),
                                  strength,veil,sky);
        }
    }
}
