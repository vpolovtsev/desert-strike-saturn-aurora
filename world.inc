/* Local theaters spin while their field pages stream. Each frame uses a
   pair of 24-vertex parallels and an alternate VDP1 Gouraud table. Latitude
   and longitude meet at shared integer vertices, including the polar caps.
   All motion and lighting are projected at run time by the SH-2. */
enum { WORLD_LIGHT=WORLD_VRAM+WORLD_TEX_BYTES, WORLD_LIGHT_BYTES=8*WORLD_TILE_COUNT };
typedef char WorldBounds[(WORLD_LIGHT+2*WORLD_LIGHT_BYTES<=0x5c380)?1:-1];
typedef struct { short x,y,z,light,rim; } Meridian;

static Uint16 airShade(Meridian p,int light,int theater) {
    /* A palette step adds roughly four red, three green and two blue
       levels in the sun on Mesa. Vary the residual per channel so the
       highlight meets the next patch on the same integer value. */
    int d=p.light-light;
    int haze=p.rim;
    int r=16+((d*(theater==0?12:5)+64)>>7)+(theater==0?haze:haze/3);
    int g=16+((d*(theater==2?10:8)+64)>>7)+(theater==2?haze:haze/2);
    int b=16+((d*(theater==0?3:8)+64)>>7)+(theater==0?haze/3:haze);
    return RGB(cineClamp(r,0,31),cineClamp(g,0,31),cineClamp(b,0,31));
}

static void tileFace(Meridian a,Meridian b,Meridian c,Meridian d,
                     int theater,int tile,int material,int table) {
    /* Test the entire quadrilateral. At either pole a side collapses. */
    if ((c.x-a.x)*(d.y-b.y)<=(c.y-a.y)*(d.x-b.x)) return;
    int level=(a.light+b.light+c.light+d.light+64)>>7;
    int base=level*32;
    int address=table+tile*8;
    volatile Uint16 *g=(volatile Uint16 *)(SpriteVRAM+address);
    g[0]=airShade(a,base,theater); g[1]=airShade(b,base,theater);
    g[2]=airShade(c,base,theater); g[3]=airShade(d,base,theater);
    SPRITE s={0};
    s.CTRL=2; s.PMOD=0xcc; s.SIZE=0x108;
    s.SRCA=(WORLD_VRAM+WORLD_PALETTES+tile*32)/8;
    s.COLR=(WORLD_VRAM+material*256+level*32)/8;
    s.GRDA=address/8;
    s.XA=a.x-160; s.YA=a.y-112; s.XB=b.x-160; s.YB=b.y-112;
    s.XC=c.x-160; s.YC=c.y-112; s.XD=d.x-160; s.YD=d.y-112;
    slSetSprite(&s,(348-((a.z+b.z+c.z+d.z)>>4))*65536);
}

static void lithosphere(int theater,int cx,int cy,int size,int spin,
                        const unsigned char *material,int table) {
    static const short tilt[]={-424,330,-750};
    static const short radii[]={0,66,128,181,222,247,256,247,222,181,128,66,0};
    int co=shipSin(tilt[theater]+2048),si=shipSin(tilt[theater]);
    Meridian ring[2][24];
    short sx[24],sz[24];
    for (int i=0;i<24;i++) {
        int phase=spin+(i*8192+12)/24;
        sx[i]=shipSin(phase);
        sz[i]=shipSin(phase+2048);
    }
    for (int j=0;j<=12;j++) {
        int parallel=radii[j];
        int y=j<6?-radii[6-j]:radii[j-6];
        Meridian *row=ring[j&1],*before=ring[1-(j&1)];
        for (int i=0;i<24;i++) {
            int x=(sx[i]*parallel+128)>>8,z=(sz[i]*parallel+128)>>8;
            int u=(x*co-y*si)>>8,v=(x*si+y*co)>>8;
            int lit=40+((-u*144-v*94+z*135)>>8);
            int rim=cineClamp(100-z,0,100);
            row[i]=(Meridian){cx+((u*size+128)>>8),cy+((v*size+128)>>8),z,
                              cineClamp(lit,0,224),(rim*rim)>>10};
        }
        if (j) for (int i=0;i<24;i++) {
            int next=i==23?0:i+1,tile=(j-1)*24+i;
            tileFace(before[i],before[next],row[next],row[i],theater,tile,material[tile],table);
        }
    }
}
static void corona(int theater,int x,int y,int size) {
    static const Uint16 limb[3]={RGB(31,21,10),RGB(17,24,31),RGB(11,29,26)};
    static const Uint16 gas[3]={RGB(14,7,5),RGB(7,10,20),RGB(4,14,16)};
    for (int i=0;i<64;i++) {
        int a=i*128,b=a+128;
        int l=shipSin(a+2048),u=shipSin(a),m=shipSin(b+2048),v=shipSin(b);
        for (int j=0;j<2;j++) {
            int r=size+2-j;
            int ink=j && (l+u)<122?limb[theater]:gas[theater];
            stroke(x+((l*r+128)>>8),y+((u*r+128)>>8),
                   x+((m*r+128)>>8),y+((v*r+128)>>8),ink,403-j);
        }
    }
}
static void vaultRings(int x,int y,int size,int t) {
    /* A narrow pair of brass armatures. Their far halves pass behind
       the tiled sphere. A moving tram rides the outer rail. */
    for (int i=0;i<48;i++) {
        int angle=(i*8192/48+t*19)&8191;
        int depth=shipSin(angle)>0?212:425;
        int q=angle+171;
        for (int j=0;j<2;j++) {
            int radius=size*(j?359:395)>>8;
            int a=shipSin(angle+2048)*radius>>8, b=shipSin(q+2048)*radius>>8;
            int h=y+(shipSin(angle)*radius>>10)+(a>>2);
            int k=y+(shipSin(q)*radius>>10)+(b>>2);
            int light=shipSin(angle+1370)>>6;
            int color=RGB(24+light,16+light,8+light);
            stroke(x+a,h,x+b,k,color,depth);
            if (i%4==0 && !j)
                stroke(x+a,h,x+a*10/11,y+(h-y)*10/11,RGB(19,14,8),depth);
            if (!(i%12) && !j) glint(x+a,h,2,RGB(31,30,20),depth-1);
        }
    }
}
void deploymentWorld(int theater,const unsigned char *material,int tick,unsigned frame) {
    int travel=ease(tick,74),dive=ease(tick-62,34);
    int size=21+(travel*47>>8)+(dive*46>>8);
    int x=151+((travel*11)>>8)+(dive>>3),y=104-(travel>>6)+(dive>>4);
    int spin=theater*1570+tick*27+5200;
    int table=WORLD_LIGHT+(frame&1)*WORLD_LIGHT_BYTES;
    /* A passing moon and a pale solar flare sit on opposite sides. */
    int moonX=236+(travel>>3),moonY=65-(travel>>4);
    int r=6+(travel>>6);
    if (theater!=1) {
        for (int i=0;i<16;i++) {
            int a=i*512,b=a+512;
            Vertex p={moonX+(shipSin(a+2048)*r>>8),moonY+(shipSin(a)*r>>8),0};
            Vertex q={moonX+(shipSin(b+2048)*r>>8),moonY+(shipSin(b)*r>>8),0};
            Vertex c={moonX,moonY,0};
            int sun=shipSin(a-4200)>>6;
            face(c,p,q,c,RGB(8+sun,9+sun,15+sun),440);
            if (i>5 && i<14) stroke(p.x,p.y,q.x,q.y,RGB(28,26,22),439);
        }
        glint(moonX-3,moonY-2,2,RGB(15,17,21),438);
        stroke(moonX-3,moonY+1,moonX,moonY+1,RGB(12,14,18),438);
    } else vaultRings(x,y,size,tick);
    corona(theater,x,y,size);
    lithosphere(theater,x,y,size,spin,material,table);
    int sx=x-(size*204>>8)-2,sy=y-(size*155>>8)-2;
    if (tick>18 && tick<66) {
        int pulse=1+(shipSin((tick-18)*171-2048)+256)/69;
        glint(sx,sy,pulse,RGB(31,30,22),197);
    }
}
