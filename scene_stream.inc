/* Only one large read may own FIELD_DATA. The chart hand-off and jump
   approach keep drawing while GFS services it. The synchronous path also
   covers local matches, checkpoints and a skip before the first tick. */
static Sint32 fieldFile,objectFile;
static GfsHn stream;
static int pending=-1,loaded=-1,streamAge;
typedef char SurfaceFits[(FIELD_BASE+FIELD_RECORD==BEARING_BASE &&
    FIELD_RECORD-FIELD_META==1024*256)?1:-1];
static int recordValid(int key) {
    const Uint8 *p=FIELD_DATA;
    if ((unsigned)key>=FIELD_SITES+3*PORTS) return 0;
    if (key>=FIELD_SITES) {
        int id=key-FIELD_SITES;
        return p[0]=='O' && p[1]=='B' && p[2]=='J' && p[3]=='1' &&
               p[4]==id/8 && p[5]==id%8 &&
               p[6]==campaignAtlas(id/8)[4*(id%8)+3];
    }
    int biome=key<24?theaterFor(key/PORTS,key%PORTS):
              key<33?((key-24)/3+key%3)%3:key-33;
    return p[0]=='S' && p[1]=='O' && p[2]=='L' && p[3]=='1' &&
           p[4]==key && p[5]==biome && p[6]<=96 && p[7]<6;
}
static int endRead(int complete) {
    if (stream) {
        if (!complete) GFS_NwStop(stream);
        GFS_Close(stream);
        stream=0;
    }
    loaded=complete && recordValid(pending) ? pending : -1;
    pending=-1;
    return loaded<0 ? -1 : 1;
}
void cancelPage(void) {
    if (stream) endRead(0);
}
static void requestPage(int key) {
    int object=key>=FIELD_SITES;
    if (pending==key || loaded==key) return;
    if (stream) endRead(0);
    loaded=-1;
    pending=key;
    streamAge=0;
    int index=object?key-FIELD_SITES:key;
    musicDataCut();
    stream=GFS_Open(object?objectFile:fieldFile);
    if (!stream || GFS_Seek(stream,index*FIELD_SECTORS,GFS_SEEK_SET)<0 ||
        GFS_NwFread(stream,FIELD_SECTORS,(void *)FIELD_DATA,FIELD_RECORD)<0)
        endRead(0);
}
int pageTick(void) {
    if (!stream) return loaded>=0?1:-1;
    if (++streamAge>=900) return endRead(0);
    /* The GFS state machine has separate request, transfer and completion
       steps. Advance several per video field without waiting on the pickup. */
    for (int j=0;j<4;j++) {
        int result=GFS_NwExecOne(stream);
        if (result<0 || result==GFS_SVR_ERROR) return endRead(0);
        if (GFS_NwIsComplete(stream)) {
            int index=pending>=FIELD_SITES?pending-FIELD_SITES:pending;
            return endRead(GFS_Tell(stream)==(index+1)*FIELD_SECTORS);
        }
    }
    return 0;
}
void requestObject(int race,int port) {
    if ((unsigned)race<3 && (unsigned)port<8) requestPage(FIELD_SITES+race*8+port);
}
void requestSurface(int site) {
    if ((unsigned)site<FIELD_SITES) requestPage(site);
}
int surfaceLoad(int site,int biome) {
    if ((unsigned)site>=FIELD_SITES || (unsigned)biome>=3) return 0;
    if (pending==site)
        while (!pageTick()) slSynch();
    if (loaded!=site) {
        if (stream) endRead(0);
        musicDataCut();
        loaded=-1;
        if (GFS_Load(fieldFile,site*FIELD_SECTORS,(void *)FIELD_DATA,FIELD_RECORD)!=FIELD_RECORD ||
            !recordValid(site)) return 0;
        loaded=site;
    }
    /* A rejected record must never turn the Retry button into a
       permanent cache hit, including a mismatch after a completed read. */
    if (!recordValid(site) || FIELD_DATA[5]!=biome) {
        loaded=-1;
        return 0;
    }
    return 1;
}
