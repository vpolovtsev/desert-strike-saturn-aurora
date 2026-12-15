/* Court procession. Project the gate as an open, near-clipped arcade.
   The split hands are facets of a three-dimensional clockwork orrery. */
static Vertex courtPolar(int a,int rx,int ry,int z) {
    return P(shipSin(a+2048)*rx/256,shipSin(a)*ry/256,z);
}
static void courtBerth(int t) {
    int release=t>SORTIE_RELEASE?t-SORTIE_RELEASE:0;
    int rise=ease(t,SORTIE_RELEASE),launch=ease(release,SORTIE_CLEAR-SORTIE_RELEASE-1);
    int travel=(rise>>4)+release*release/11;
    camX=22-(rise>>4)-(launch>>4);
    camY=8-(rise>>5)-(launch>>6);
    camRoll=22-(rise>>4)-shipSin(launch*16)/9;
    for (int j=0;j<4;j++) {
        int z=84+j*134-travel;
        if (z+134<64) continue;
        for (int s=-1;s<=1;s+=2) {
            /* Real thickness at the feet. A dark return lets the gold
               moulding of the next arch separate from the clerestory. */
            static const signed char ax[]={108,108,93,62,30,0};
            static const signed char ay[]={69,-14,-46,-64,-70,-86};
            int light=((t/5+j)&3)==2;
            for (int k=0;k<5;k++) {
                int x=ax[k],y=ay[k],u=ax[k+1],v=ay[k+1];
                cineQuad(P(s*x,y,z),P(s*u,v,z),P(s*(u+6),v-5,z),P(s*(x+6),y-5,z),
                         k==4?RGB(31,26,11):RGB(24,14+k*2,6),-1);
                if (k<4)
                    cineQuad(P(s*(x+7),y-5,z+4),P(s*(u+7),v-5,z+4),
                             P(s*(u+20),v-13,z+4),P(s*(x+20),y-13,z+4),
                             RGB(15,9,20),CHAMPLEVE);
                cineQuad(P(s*x,y,z),P(s*u,v,z),P(s*u,v,z+23),P(s*x,y,z+23),RGB(10,6,9),-1);
                if (k<2)
                    cineQuad(P(s*(x+6),y,z+24),P(s*(u+6),v,z+24),
                             P(s*(u+15),v+4,z+130),P(s*(x+15),y+4,z+130),
                             RGB(9,8,24),CHAMPLEVE);
            }
            /* Inlaid walkways curve inward to the launch axis. */
            int a=s*60;
            cineQuad(P(a,53,z),P(s*121,53,z),P(s*121,52,z+134),P(a,52,z+134),
                     RGB(15,11,21),CHAMPLEVE);
            cineQuad(P(a,52,z),P(a+s*4,52,z),P(a+s*4,51,z+134),P(a,51,z+134),
                     light?RGB(31,27,15):RGB(20,12,5),-1);
            beacon(s*91,-43,z-2,light?3:1,light?RGB(30,30,24):RGB(24,18,9));
            /* Suspended setting, divided into lit and shaded faces. */
            int px=s*87,py=shipSin(t*50+j*330)/37;
            int weight=light?RGB(24,28,31):RGB(10,15,27);
            cineQuad(P(px,py-14,z+13),P(px+8,py,z+13),P(px,py+14,z+13),P(px-8,py,z+13),
                     weight,-1);
            cineQuad(P(px,py-14,z+12),P(px,py+1,z+12),P(px,py+14,z+12),P(px-8,py,z+12),
                     RGB(14,22,31),-1);
        }
    }
    /* Two rotating open irises. Alternating raised keys release with
       the last chime, and the camera passes through the actual aperture. */
    int unlock=ease(t-19,45);
    for (int j=0;j<2;j++) {
        int z=258+j*123-travel;
        if (z<64) continue;
        int spin=(j?-1:1)*(t*20+unlock*4);
        int inner=20+(unlock>>2),outer=91+(unlock>>4);
        for (int i=0;i<12;i++) {
            int a=i*8192/12+spin,b=(i+1)*8192/12+spin;
            Vertex p=courtPolar(a,inner,inner,z),q=courtPolar(a,outer,outer,z);
            Vertex r=courtPolar(b,outer,outer,z),s=courtPolar(b+144,inner,inner,z);
            cineQuad(q,r,s,p,RGB(12,10,20),CHAMPLEVE);
            cineQuad(p,s,P(s.x,s.y,z+9),P(p.x,p.y,z+9),
                     (i&1)?RGB(30,22,7):RGB(16,11,5),-1);
            if (!(i&1)) beacon(q.x,q.y,z-2,2,RGB(31,28,18));
        }
    }
    int x=147+(rise>>4)+(launch>>4);
    int y=129-(rise>>4)-(launch>>3)-shipSin(launch*16)/24;
    int yaw=606-rise*4-launch*6;
    int scale=508+(rise>>3)-(launch*5>>2);
    launchCraft(1,x,y,scale,yaw,-20+shipSin(t*84)/6,
                t<26?0:8+(rise>>6)+(launch>>4),t);
}

/* The belfry has a stone drum, a continuous glass clerestory and an onion
   roof. It is on the aft rim; the procession can fly through the centre. */
static void belfry(const View *parent,int x,int y,int scale) {
    static const signed char radius[]={13,14,10,11,14,9,3,0};
    static const signed char height[]={1,7,11,22,25,33,38,50};
    static const Uint16 lit[]={RGB(24,19,12),RGB(28,24,18),RGB(12,18,27),
        RGB(29,22,10),RGB(30,28,25),RGB(23,21,25),RGB(31,26,14)};
    static const Uint16 dim[]={RGB(13,9,12),RGB(16,13,15),RGB(6,9,17),
        RGB(19,13,7),RGB(22,18,21),RGB(15,12,18),RGB(23,18,11)};
    View v=component(parent,x,y,4);
    Vertex rings[2][8];
    for (int j=0;j<8;j++) {
        Vertex *q=rings[j&1],*p=rings[(j+1)&1];
        int rr=(radius[j]*scale+128)>>8,hh=(height[j]*scale+128)>>8;
        for (int k=0;k<8;k++) q[k]=projectShip(&v,sine[(k*4+8)&31]*rr/256,
                                               sine[k*4]*rr/256,hh);
        if (!j) continue;
        for (int k=0;k<8;k++) {
            int n=(k+1)&7;
            if (area(p[k],p[n],q[n],q[k])<=0) continue;
            int depth=260-(p[k].z+p[n].z+q[n].z+q[k].z)/8;
            face(p[k],p[n],q[n],q[k],k<3 || k==7?lit[j-1]:dim[j-1],depth);
            if (j==3) stroke(p[k].x,p[k].y,q[k].x,q[k].y,RGB(24,20,12),depth-1);
        }
    }
}

static void courtCarrier(int t,unsigned tick) {
    /* The Corona is an open bell tower in orbit. Its double gold gallery
       rotates beneath three cupolas while the counter-moving inner dots
       travel on their own orbit around the open centre. */
    int u=ease(t,SORTIE_FRAMES-SORTIE_CLEAR-1);
    int yaw=-1232+u*3;
    View v={155-u/16,113-u/32,shipSin(yaw+2048),shipSin(yaw),292-u/7,13,-280};
    static const Rib organ[]={{-97,0,-7,4,5},{-90,0,-6,8,8},{-72,0,-5,10,9},
        {-54,0,-4,9,10},{-30,0,-2,7,7},{-14,0,0,3,2}};
    for (int s=-1;s<=1;s+=2) {
        hull(&v,organ,6,s*29,skin[1],SKIN1);
        surface(&v,-97,s*29-3,-5,-97,s*29+3,-5,-106,s*29,-7,-109,s*29,-7,RGB(21,15,30));
    }
    for (int i=0;i<16;i++) {
        int a=i*512,b=(i+1)*512;
        Vertex oa=courtPolar(a,88,57,6),ob=courtPolar(b,88,57,6);
        Vertex la=courtPolar(a,82,53,-10),lb=courtPolar(b,82,53,-10);
        int ra=(i&1)?42:48,rb=(i&1)?48:42;
        int ya=(i&1)?27:32,yb=(i&1)?32:27;
        Vertex ia=courtPolar(a,ra,ya,6),ib=courtPolar(b,rb,yb,6);
        Vertex ja=courtPolar(a,ra,ya,-5),jb=courtPolar(b,rb,yb,-5);
        /* Face the cut glass toward the sky. A dark inner wall keeps the
           upper lip distinct even against the lit planet beyond it. */
        if (i&1) clad(&v,CHAMPLEVE,oa,ob,ib,ia);
        else surface(&v,oa.x,oa.y,6,ob.x,ob.y,6,ib.x,ib.y,6,ia.x,ia.y,6,
                     i&2?RGB(23,19,20):RGB(29,25,20));
        surface(&v,oa.x,oa.y,6,ob.x,ob.y,6,lb.x,lb.y,-10,la.x,la.y,-10,
                i&1?RGB(16,9,4):RGB(25,16,4));
        surface(&v,ia.x,ia.y,6,ja.x,ja.y,-5,jb.x,jb.y,-5,ib.x,ib.y,6,RGB(8,5,13));
        Vertex wa=courtPolar(a+39,87,57,0),wb=courtPolar(b-39,87,57,0);
        surface(&v,wa.x,wa.y,1,wb.x,wb.y,1,wb.x,wb.y,-4,wa.x,wa.y,-4,RGB(4,5,13));
        Vertex lamp=courtPolar(a+180,87,57,-1);
        surface(&v,wa.x,wa.y,0,lamp.x,lamp.y,0,lamp.x,lamp.y,-2,wa.x,wa.y,-2,RGB(17,27,29));
        Vertex ma=courtPolar(a,ra+5,ya+4,8),mb=courtPolar(b,rb+5,yb+4,8);
        surface(&v,ma.x,ma.y,8,mb.x,mb.y,8,ib.x,ib.y,8,ia.x,ia.y,8,RGB(31,24,8));
        /* Advance one ring while the small markers overtake it backwards. */
        int rot=a+t*14;
        Vertex pa=courtPolar(rot,78,49,10),pb=courtPolar(rot+457,78,49,10);
        Vertex qa=courtPolar(rot,72,45,10),qb=courtPolar(rot+457,72,45,10);
        surface(&v,pa.x,pa.y,10,pb.x,pb.y,10,qb.x,qb.y,10,qa.x,qa.y,10,
                i&3?RGB(24,16,5):RGB(31,29,19));
        if (i&1) {
            Vertex g=courtPolar(a-t*23,57,37,13);
            Vertex key=projectShip(&v,g.x,g.y,g.z);
            glint(key.x,key.y,i&2?1:2,RGB(29,27,31),258-key.z/2);
        }
    }
    belfry(&v,-64,0,275);
    belfry(&v,30,-40,170);belfry(&v,30,40,170);
    for (int s=-1;s<=1;s+=2) for (int j=0;j<2;j++) {
        int x=-31+j*24,y=s*44;
        surface(&v,x-7,y,6,x-5,y,6,x-3,y,19,x-5,y,19,RGB(24,16,5));
        surface(&v,x-5,y,19,x-3,y,19,x,y,26,x,y,22,RGB(31,24,10));
        surface(&v,x,y,22,x,y,26,x+3,y,19,x+5,y,19,RGB(31,24,10));
        surface(&v,x+3,y,19,x+5,y,19,x+7,y,6,x+5,y,6,RGB(19,11,5));
    }
    int rise=ease(t,68),bank=ease(t-34,61);
    int x=152+(27*rise+47*bank)/256,y=116-(rise>>3)-(bank>>5);
    launchCraft(1,x,y,148+(rise>>2)+bank*3/4,-1200+rise*3+bank*3,
                -32+shipSin(u*17)/6,13+(u>>4),tick);
}
