/* Host regression test for the real typography renderer.
   MSVC: cl /nologo /O2 /std:c11 /Itests tests/typography.c /Fe:typography.exe && typography.exe
   GCC:  cc -std=c99 -O2 -Itests tests/typography.c -o typography && ./typography */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "sgl.h"

static Uint16 pixels[512 * 256];
#define VDP2_VRAM_B0 pixels
#include "../typography.c"
#include "../campaign.c"

static int failures;

Uint16 uiPaper(int x, int y) {
    return (Uint16)(0x1000u + (unsigned)(x * 37 + y * 101) % 0x6fffu);
}
Uint16 uiInk(int role) { (void)role; return 0x7fffu; }

static void check(int ok, const char *what) {
    if (!ok) { fprintf(stderr, "FAIL: %s\n", what); failures++; }
}
static void paperRect(int x, int y, int w, int h) {
    for (int j=y;j<y+h;j++) for (int i=x;i<x+w;i++) pixels[j*512+i]=uiPaper(i,j);
}
static void bounds(int x,int y,int w,int h,int *lx,int *ty,int *rx,int *by,int *n) {
    *lx=512;*ty=256;*rx=-1;*by=-1;*n=0;
    for(int j=y;j<y+h;j++) for(int i=x;i<x+w;i++) if(pixels[j*512+i]==uiInk(UI_BODY)) {
        if(i<*lx)*lx=i;
        if(i>*rx)*rx=i;
        if(j<*ty)*ty=j;
        if(j>*by)*by=j;
        (*n)++;
    }
}
static void centered(const char *label,int face,const char *text,int x,int y,int w,int h) {
    int lx,ty,rx,by,n;
    paperRect(x,y,w,h);
    uiCaption(x,y,w,h,face,text);
    bounds(x,y,w,h,&lx,&ty,&rx,&by,&n);
    check(n>0,label);
    if(n) {
        check(abs((lx-x)-(x+w-1-rx))<=1,label);
        check(abs((ty-y)-(y+h-1-by))<=1,label);
    }
}
static int allPaper(int x,int y,int w,int h) {
    for(int j=y;j<y+h;j++) for(int i=x;i<x+w;i++) if(pixels[j*512+i]!=uiPaper(i,j))return 0;
    return 1;
}
/* Use the SH-2 renderer's actual glyph widths. A line that fits on
   the chart can still truncate when set in the briefing capitals. */
static void fit(int w, int face, const char *text) {
    uiTypeReset();
    uiText(0,0,w,face,UI_LEFT,text);
    Field *b=boxAt(0,0);
    if (!b || !b->used || b->dots || b->count!=(short)strlen(text)) {
        fprintf(stderr,"FAIL: truncated at %dpx (face %d): %s\n",w,face,text);
        failures++;
    }
}
static void campaignCopy(void) {
    for (int p=0;p<PORTS;p++) {
        fit(194,UI_BODY,objective[p]);
        fit(238,UI_TITLE,objective[p]);
        fit(238,UI_VALUE,objective[p]);
        if (p!=5 && p!=6) fit(188,UI_HINT,objective[p]);
        fit(202,UI_BODY,reward[p]);
        fit(238,UI_VALUE,reward[p]);
    }
    for (int r=0;r<3;r++) {
        fit(165,UI_TITLE,campaignName[r]);
        fit(136,UI_BODY,fleetName[r]);
        fit(191,UI_TITLE,fleetName[r]);
        fit(100,UI_LABEL,captain[r]);
        fit(238,UI_HINT,terrainNote[r]);
        for (int p=0;p<PORTS;p++) {
            const Transmission *msg=&dispatches[r][p];
            fit(164,UI_TITLE,msg->call);
            fit(202,UI_BODY,msg->call);
            fit(238,UI_BODY,msg->dispatch);
            fit(238,UI_HINT,msg->reply);
            fit(238,UI_BODY,msg->debrief);
        }
    }
    uiTypeReset();
}
int main(void) {
    campaignCopy();
    centered("uppercase centered",UI_BODY,"FLIGHT",20,20,100,17);
    centered("descenders centered",UI_BODY,"gyp",20,45,50,15);
    centered("punctuation and numerals centered",UI_TITLE,"ALERT 12!",20,70,160,15);
    centered("leading and trailing spaces centered",UI_BODY,"  READY  ",20,95,100,15);
    centered("small-width ellipsis centered",UI_BODY,"TOO WIDE",20,120,13,15);
    centered("one-pixel ellipsis centered",UI_TITLE,"LONG",140,120,1,9);
    /* The display digit sits on the same baseline as the preceding cap. */
    paperRect(160,20,60,12);
    uiText(160,20,60,UI_TITLE,UI_LEFT,"A2");
    int lx,ty,rx,by,n;
    bounds(168,20,6,12,&lx,&ty,&rx,&by,&n);
    check(n && by==28,"title numeral shares the capital baseline");

    uiTypeReset();
    paperRect(30,150,100,15);
    uiCaption(30,150,100,15,UI_BODY,"WIDE LABEL 123");
    uiCaption(30,150,100,15,UI_BODY,"x");
    check(allPaper(30,150,100,15)==0,"short replacement retains new ink");
    uiCaption(30,150,100,15,UI_BODY,"");
    check(allPaper(30,150,100,15),"empty replacement restores nonuniform paper");

    uiTypeReset();
    paperRect(150,150,80,15);
    static const char unchanged[]="UNCHANGED";
    uiCaption(150,150,80,15,UI_BODY,unchanged);
    for(int j=150;j<165;j++) for(int i=150;i<230;i++) pixels[j*512+i]=0x2222;
    uiCaption(150,150,80,15,UI_BODY,unchanged);
    int retained=0;
    for(int j=150;j<165;j++) for(int i=150;i<230;i++) if(pixels[j*512+i]==0x2222)retained++;
    check(retained==80*15,"unchanged label is not redrawn");

    paperRect(40,180,120,15);
    for (int digit=0;digit<=9;digit++) {
        uiNumber(40,180,120,10+digit,UI_VALUE);
        bounds(40,180,120,15,&lx,&ty,&rx,&by,&n);
        check(n && rx==159,"every figure reaches the numeric right edge");
    }
    uiNumber(40,180,120,10,UI_VALUE);
    bounds(40,180,120,15,&lx,&ty,&rx,&by,&n);
    check(n && rx==159,"right-aligned double-digit value");
    uiNumber(40,180,120,1,UI_VALUE);
    bounds(40,180,120,15,&lx,&ty,&rx,&by,&n);
    check(n && rx==159 && lx>=155 && allPaper(40,180,114,15),"right-aligned 10-to-1 replacement");
    paperRect(40,198,120,15);
    uiText(40,198,120,UI_BODY,UI_LEFT,"Fleet");
    bounds(40,198,120,15,&lx,&ty,&rx,&by,&n);
    check(n && lx==40 && ty==198,"ordinary prose retains left edge and baseline");

    /* Both sides and scanlines outside the submitted rectangle are sentinels. */
    for(int j=0;j<256;j++) for(int i=0;i<512;i++) pixels[j*512+i]=0x3333;
    uiTypeReset();
    uiCaption(100,100,40,15,UI_BODY,"NEIGHBOR");
    int untouched=1;
    for(int j=0;j<256;j++) for(int i=0;i<512;i++)
        if((i<100||i>=140||j<100||j>=115)&&pixels[j*512+i]!=0x3333)untouched=0;
    check(untouched,"pixels neighboring caption remain untouched");
    if(failures) fprintf(stderr,"%d typography regression(s) failed\n",failures);
    else puts("typography regressions passed");
    return failures?1:0;
}
