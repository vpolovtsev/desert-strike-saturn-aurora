#include "display.h"
#include "cockpit.h"
#include "typography.h"
#include "typeface.h"

/* Text keys are persistent; numeric fields retain the value, not stack text.
   A field is identified by its rectangle origin, not the position of its ink. */
typedef struct {
    const char *text;
    int value;
    short x,y,width,height;
    short start,top,count;
    short clipLeft,clipTop,clipRight,clipBottom;
    unsigned char dots,face,align,caption,used;
} Field;
static Field boxes[64];
static volatile Uint16 *const inkPlane=(volatile Uint16 *)VDP2_VRAM_B0;

void uiTypeReset(void) {
    for (unsigned i=0;i<64;i++) boxes[i].used=0;
}
static Field *boxAt(int x,int y) {
    unsigned i=((unsigned)x*17u+(unsigned)y*13u)&63u;
    for (unsigned n=0;n<64;n++,i=(i+1)&63u)
        if (!boxes[i].used || (boxes[i].x==x && boxes[i].y==y)) return &boxes[i];
    return 0;
}
static const Glyph *shape(unsigned char c,int face) {
    if (face==UI_VALUE && c>='0' && c<='9') return readout+c-'0';
    if (face==UI_TITLE) {
        if (c>='a' && c<='z') c-=32;
        if (c>='A' && c<='Z') return &deckCaps[c-'A'];
    }
    return c>=32 && c<127 && textFace[c-32].w ? &textFace[c-32] : &textFace['?'-32];
}
static int advance(const Glyph *g,int face,unsigned char c) {
    return face==UI_VALUE && c>='0' && c<='9' ? 6 : g->w+1;
}
static int bearingY(const Glyph *g,int face,unsigned char c) {
    /* Seven-row fallback characters share the nine-row capitals' baseline.
       Descenders and other taller fallback glyphs must remain inside the box. */
    return face==UI_TITLE && !((c>='A' && c<='Z') || (c>='a' && c<='z')) &&
           !g->row[7] && !g->row[8] ? 2 : 0;
}
static const char *fieldText(const Field *b,char *digits) {
    if (b->text) return b->text;
    char *p=digits+11; *p=0;
    unsigned n=b->value<0?0u-(unsigned)b->value:(unsigned)b->value;
    do { *--p=(char)('0'+n%10u); n/=10u; } while (n);
    if (b->value<0) *--p='-';
    return p;
}
typedef struct { int left,top,right,bottom; } Bounds;
enum InkPass { MEASURE, PAINT, RESTORE };

/* One glyph traversal handles measurement, drawing and exact ink restoration.
   Coordinates in measurement mode are relative to the unpositioned run. */
static void pixel(const Field *b,int x,int y,int mode,Uint16 ink,Bounds *bounds) {
    if (mode==MEASURE) {
        if (x<bounds->left) bounds->left=x;
        if (x>=bounds->right) bounds->right=x+1;
        if (y<bounds->top) bounds->top=y;
        if (y>=bounds->bottom) bounds->bottom=y+1;
    } else {
        x+=b->start; y+=b->top;
        if (x>=b->clipLeft && x<b->clipRight && y>=b->clipTop && y<b->clipBottom)
            inkPlane[y*512+x]=mode==PAINT?ink:uiPaper(x,y);
    }
}
static void run(const Field *b,const char *s,int mode,Bounds *bounds) {
    int pen=0;
    Uint16 ink=mode==PAINT?uiInk(b->face):0;
    for (int i=0;i<b->count;i++) {
        unsigned char c=s[i]; const Glyph *g=shape(c,b->face);
        int a=advance(g,b->face,c),gy=bearingY(g,b->face,c);
        for (int j=0;j<9;j++) {
            unsigned row=g->row[j];
            /* Rows are right-justified. On SH-2 a one-bit shift is native;
               avoid a variable shift and avoid scanning empty row/padding. */
            for (int x=pen+a-2;row;row>>=1,x--)
                if (row&1u) pixel(b,x,j+gy,mode,ink,bounds);
        }
        pen+=a;
    }
    for (int i=0;i<b->dots;i++)
        pixel(b,pen+2*i,b->face==UI_TITLE?8:6,mode,ink,bounds);
}
static int halfFloor(int n) { return n>=0?n/2:-((-n+1)/2); }
static void field(int x,int y,int w,int h,int face,int align,int caption,const char *key,int value) {
    /* A native field can straddle the viewport but is never larger than it. */
    if (x < -320 || y < -224 || x>=320 || y>=224 || w<0 || w>320 || h<0 || h>224) return;
    Field *b=boxAt(x,y);
    /* A full table must never turn an update into an infinite probe. */
    if (!b) return;
    if (b->used && b->text==key && b->value==value && b->face==face &&
        b->align==align && b->caption==caption && b->width==w && b->height==h) return;
    char digits[12];
    if (b->used) run(b,fieldText(b,digits),RESTORE,0);

    b->text=key; b->value=value; b->x=(short)x; b->y=(short)y;
    b->width=(short)w; b->height=(short)h;
    b->face=(unsigned char)face; b->align=(unsigned char)align; b->caption=(unsigned char)caption; b->used=1;
    b->count=0; b->dots=0;
    if (!w || !h || x+w<=0 || y+h<=0) return;
    b->clipLeft=(short)(x<0?0:x); b->clipTop=(short)(y<0?0:y);
    b->clipRight=(short)(x+w>320?320:x+w);
    b->clipBottom=(short)(y+h>224?224:y+h);

    const char *s=fieldText(b,digits);
    int width=0,count=0,dots=0;
    while (s[count]) {
        unsigned char c=s[count]; int a=advance(shape(c,face),face,c);
        if (width+a-1>w) {
            int dotWidth=w>=5?5:w>=3?3:1;
            while (count && width+dotWidth>w) {
                c=s[--count]; width-=advance(shape(c,face),face,c);
            }
            dots=(dotWidth+1)/2;
            break;
        }
        width+=a; count++;
    }
    int runWidth=dots?width+2*dots-1:width?width-1:0;
    b->count=(short)count; b->dots=(unsigned char)dots;
    b->start=(short)(x+(align==UI_RIGHT?w-runWidth:0));
    b->top=(short)y;
    if (caption) {
        Bounds bounds={32767,32767,-32767,-32767};
        run(b,s,MEASURE,&bounds);
        if (bounds.right>bounds.left) {
            b->start=(short)(x+halfFloor(w-(bounds.right-bounds.left))-bounds.left);
            b->top=(short)(y+halfFloor(h-(bounds.bottom-bounds.top))-bounds.top);
        }
    }
    run(b,s,PAINT,0);
}
void uiText(int x,int y,int w,int face,int align,const char *s) { field(x,y,w,9,face,align,0,s,0); }
void uiCaption(int x,int y,int w,int h,int face,const char *s) { field(x,y,w,h,face,UI_LEFT,1,s,0); }
void uiNumber(int x,int y,int w,int value,int face) { field(x,y,w,9,face,UI_RIGHT,0,0,value); }
