/* The Choir launches through a breathing mouth. Each pair of ribs shares
   the moving contour of its membrane, even at the near clipping plane. */
static void choirBerth(int t) {
    int release=t>SORTIE_RELEASE?t-SORTIE_RELEASE:0;
    int inhale=ease(t,SORTIE_RELEASE),exhale=ease(release,SORTIE_CLEAR-SORTIE_RELEASE-1);
    int travel=release*release/10;
    camX=shipSin(t*48)/16;
    camY=shipSin(t*57+512)/27;
    camRoll=shipSin(t*49)/12+exhale/12;
    for (int j=0;j<4;j++) {
        int z=85+j*132-travel;
        if (z+132<64) continue;
        int phase=t*87-j*850;
        int flex=(shipSin(phase)>>5)-(inhale>>5)+(exhale>>4);
        int rx=108+flex,ry=68+flex;
        for (int k=0;k<12;k++) {
            int a=k*8192/12+j*111,b=(k+1)*8192/12+j*111;
            int ax=shipSin(a+2048),ay=shipSin(a),bx=shipSin(b+2048),by=shipSin(b);
            int thick=10+(shipSin(phase+k*1024)>>6);
            Vertex p=P(ax*rx/256,ay*ry/256,z),q=P(bx*rx/256,by*ry/256,z);
            Vertex u=P(ax*(rx+thick)/256,ay*(ry+thick)/256,z);
            Vertex v=P(bx*(rx+thick)/256,by*(ry+thick)/256,z);
            /* Bone lips with a living rim. The interruption between the
               ribs exposes the far orbit and makes the depth easy to see. */
            cineQuad(p,q,v,u,k%3?RGB(19-j*2,11-j,10+j):RGB(25-j*2,16-j,14),-1);
            cineQuad(p,q,P(q.x,q.y,z+12),P(p.x,p.y,z+12),
                     RGB(6,16+(shipSin(phase)>>5),15),-1);
            if (k%3!=1) {
                Vertex r=P(bx*(rx+18)/256,by*(ry+9)/256,z+124);
                Vertex s=P(ax*(rx+18)/256,ay*(ry+9)/256,z+124);
                cineQuad(u,v,r,s,RGB(12,6,11),NACRE);
            }
            if (!(k&1)) beacon(p.x,p.y,z-2,1+(k==j),RGB(31,18+(shipSin(phase)>>6),8));
        }
    }
    /* A spiral of overlapping tongue-like folds opens out from the centre. */
    int stretch=ease(t-31,42);
    int front=416-travel,inner=14+(stretch*3>>2),outer=154+(stretch>>2);
    for (int k=0;k<12;k++) {
        int a=k*8192/12+stretch*2,b=(k+1)*8192/12+stretch*2;
        int q=a+320;
        Vertex p=P(shipSin(q+2048)*inner/256,shipSin(q)*inner/384,front);
        Vertex u=P(shipSin(a+2048)*outer/256,shipSin(a)*outer/384,front+32);
        Vertex v=P(shipSin(b+2048)*outer/256,shipSin(b)*outer/384,front+32);
        Vertex r=P(shipSin(b+2410)*inner/256,shipSin(b+362)*inner/384,front);
        cineQuad(u,v,r,p,(k&1)?RGB(16,9,16):RGB(8,6,13),NACRE);
        beacon(p.x,p.y,front-2,2,RGB(10,29,21));
    }
    /* Light pollen drifts out at a different velocity from the chamber. */
    for (int i=0;i<12;i++) {
        int z=481-((t*(3+i%4)+i*73)%395),a=t*28+i*1365;
        int r=86+(shipSin(a*3)>>4);
        beacon(shipSin(a+2048)*r/256,shipSin(a)*r/384,z,2,i&1?RGB(28,23,10):RGB(11,25,20));
    }
    int yaw=-640+inhale*2-exhale*7;
    int x=136+(inhale>>4)+(exhale>>4);
    int y=111+(shipSin(t*74)>>5)-(exhale>>4);
    launchCraft(2,x,y,568+(inhale>>2)-(exhale*3>>1),yaw,
                -16+shipSin(t*91)/4,release?10+(exhale>>4):0,t);
}

/* The bony rings grip the flexing mantle. A slow pulse travels aft
   from one articulation to the next, reaching the trailing ribbons last. */
static void choirRib(const View *v,int x,int width,int height,int phase) {
    int pulse=shipSin(phase)>>6;
    for (int s=-1;s<=1;s+=2) {
        surface(v,x-3,0,height,x+3,0,height,
                x+3,s*width/2,height-4,x-3,s*width/2,height-4,RGB(28,21,17));
        surface(v,x-3,s*width/2,height-4,x+3,s*width/2,height-4,
                x+2,s*width,height/3,x-2,s*width,height/3,RGB(20,13,14));
        surface(v,x-2,s*width,height/3,x+2,s*width,height/3,
                x+1,s*(width-3),-height/3,x-1,s*(width-3),-height/3,RGB(12,7,12));
        surface(v,x+2,s*width/2,height-4,x+4,s*width/2,height-4,
                x+4,s*width,height/3,x+2,s*width,height/3,RGB(8,22+pulse,18));
    }
}
static void choirCarrier(int t,unsigned tick) {
    static const Rib body[]={
        {-88,0,-1,7,5},{-70,0,1,12,8},{-45,0,4,15,10},
        {-15,0,6,17,12},{18,0,5,18,14},{48,0,3,18,12},
        {72,0,2,15,13},{88,0,0,12,9}};
    static const Rib shell[]={{-88,0,-2,11,7},{-66,0,1,18,12},{-40,0,4,25,16},
        {-14,0,6,27,17},{14,0,6,28,18},{41,0,4,25,17},{66,0,3,22,16},{85,0,2,15,13}};
    static const Finish flesh={RGB(15,5,13),RGB(10,4,12),RGB(4,2,7),RGB(7,3,9)};
    int u=ease(t,SORTIE_FRAMES-SORTIE_CLEAR-1);
    int yaw=-750+u*7/2;
    int phase=t*77;
    View v={166-u/32,112+u/30,shipSin(yaw+2048),shipSin(yaw),
            257-u/25,26+shipSin(phase)/20,-280};
    Rib mantle[8];
    hull(&v,body,8,0,flesh,-1);
    /* Each segment alters the next ring's width and height in local space. */
    for (int i=0;i<8;i++) {
        mantle[i]=shell[i];
        mantle[i].h+=shipSin(phase+i*566)>>7;
        mantle[i].w+=shipSin(phase+i*566+1024)>>7;
    }
    for (int s=-1;s<=1;s+=2) for (int j=0;j<7;j++) {
        const Rib *a=mantle+j,*b=a+1;
        clad(&v,NACRE,P(a->x,0,a->z+a->h),P(b->x,0,b->z+b->h),
             P(b->x,s*b->w,b->z+3),P(a->x,s*a->w,a->z+3));
    }
    for (int i=1;i<=6;i++) {
        const Rib *r=mantle+i;
        choirRib(&v,r->x,r->w+5,r->h+r->z+6,phase+i*566);
    }
    /* A tall dorsal sail is followed by a pair of articulated flukes. */
    int sail=shipSin(phase)>>5;
    surface(&v,-58,-8,13,-37,-10,21,-46,-27,42+sail,-75,-22,16,RGB(13,5,15));
    surface(&v,-58,-8,13,-46,-27,42+sail,-65,-20,20,-75,-22,16,RGB(24,13,15));
    surface(&v,-75,-22,16,-46,-27,42+sail,-50,-27,41+sail,-80,-22,17,RGB(10,27,21));
    for (int s=-1;s<=1;s+=2) {
        int z=(shipSin(phase+900)>>4)-4;
        surface(&v,-73,s*8,-4,-55,s*21,-4,-78,s*43,z,-98,s*30,z+3,RGB(14,6,15));
        surface(&v,-73,s*8,-3,-78,s*43,z,-85,s*30,z+4,-88,s*13,1,RGB(25,11,15));
        surface(&v,-78,s*43,z,-85,s*30,z+4,-92,s*45,z+5,-100,s*51,z+9,RGB(6,19,17));
        int reach=(s<0?45:37)+(shipSin(phase+320)>>6);
        surface(&v,70,s*12,4,86,s*12,7,99,s*25,14,88,s*23,10,RGB(24,16,15));
        surface(&v,88,s*23,10,99,s*25,14,105,s*reach,20,96,s*(reach-8),15,RGB(28,24,20));
        surface(&v,96,s*(reach-8),15,105,s*reach,20,98,s*(reach+9),26,96,s*reach,20,RGB(11,25,21));
        surface(&v,87,s*11,4,89,s*11,4,89,s*9,-5,87,s*9,-5,RGB(28,16,12));
    }
    surface(&v,89,-9,5,89,9,5,89,9,-5,89,-9,-5,RGB(4,1,5));
    surface(&v,90,-6,1,90,6,1,90,4,-3,90,-4,-3,RGB(28,7,7));

    /* Amber spawning sacs on the near flank. */
    static const Rib egg[]={{-8,0,-3,2,3},{-5,0,-2,5,8},{0,0,-1,7,10},{6,0,-2,5,7},{9,0,-2,1,2}};
    for (int j=0;j<4;j++) {
        int x=-51+j*27, glow=shipSin(phase+j*610)>>5;
        View sac=component(&v,x,23,-2+glow/4);
        hull(&sac,egg,5,0,glass[2],GLASS2);
        Vertex p=projectShip(&sac,1,7,1);
        glint(p.x,p.y,glow>0?2:1,RGB(31,22+glow/2,12),257-p.z/2);
    }
    for (int f=0;f<3;f++) {
        int py=(f-1)*10,pz=3-f*5,px=-78;
        for (int j=0;j<4;j++) {
            int nx=-94-j*14;
            int ny=(f-1)*(12+j*5)+shipSin(phase-j*520-f*630)*(j+1)/100;
            int nz=3-f*5+shipSin(phase-j*490-f*320)*(j+1)/145;
            int w=5-j;
            surface(&v,px,py-w,pz,px,py+w,pz,nx,ny+w-1,nz,nx,ny-w+1,nz,
                    j==3?RGB(9,26,21):j&1?RGB(22,8,14):RGB(26,14,14));
            px=nx; py=ny; pz=nz;
        }
    }

    /* The young craft climbs away over the living nursery. A second,
       slower drift carries its cast-off pollen behind the fast wake. */
    int arc=shipSin(u*16);
    int x=132+(u*95>>8),y=109+(arc>>5)-(u>>3);
    for (int j=0;j<8;j++) {
        int old=(t+j*5)%40,dx=old*2,dy=shipSin(old*96+j*955)>>4;
        glint(x-22-dx,y+dy+old/3,old<10?2:1,old<18?RGB(31,24,12):RGB(11,22,19),203+j);
    }
    launchCraft(2,x,y,152+(u*7>>3),-1050+u*4,shipSin(t*70)/5,13+(u>>4),tick);
}
