/* Exercise the production scene reader on deterministic drive responses.
   This checks state transitions and cache ownership, not drive timing. */
#include "../terrain_store.h"
#include "../campaign.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

typedef unsigned char Uint8;
typedef int Sint32;
typedef int GfsHn;
static unsigned char data[FIELD_RECORD];
#undef FIELD_DATA
#define FIELD_DATA data
enum { GFS_SEEK_SET, GFS_SVR_ERROR=8 };
static unsigned char chart[36];
static int opened, stops, syncs, wait, sector, shortRead, wrong, syncLoads, cuts;
static void slSynch(void) { syncs++; }
static void musicDataCut(void) { cuts++; }
const unsigned char *campaignAtlas(int race) {
    assert((unsigned)race<3);
    return chart;
}
static void field(int index) {
    int b=index<24?theaterFor(index/8,index%8):index<33?((index-24)/3+index%3)%3:index-33;
    memcpy(data,"SOL1",4);
    data[4]=index; data[5]=(b+wrong)%3; data[6]=32; data[7]=3;
}
static int GFS_Load(int f,int start,void *dest,int bytes) {
    assert(f==1 && !opened && start%FIELD_SECTORS==0 && dest==data && bytes==FIELD_RECORD);
    syncLoads++;
    field(start/FIELD_SECTORS);
    return bytes-shortRead;
}
static int GFS_Open(int file) {
    assert(!opened && (file==1 || file==2));
    opened=file;
    return file;
}
static int GFS_Seek(int file,int start,int whence) {
    assert(opened==file && whence==GFS_SEEK_SET);
    sector=start;
    return 0;
}
static int GFS_NwFread(int file,int count,void *dest,int bytes) {
    assert(opened==file && count==FIELD_SECTORS && dest==data && bytes==FIELD_RECORD);
    wait=8;
    return 0;
}
static int GFS_NwExecOne(int file) {
    assert(opened==file && wait>0);
    if (!--wait) {
        int k=sector/FIELD_SECTORS;
        if (file==1) field(k);
        else {
            memcpy(data,"OBJ1",4);
            data[4]=k/8; data[5]=k%8; data[6]=chart[(k%8)*4+3];
        }
        sector+=FIELD_SECTORS-shortRead;
    }
    return 0;
}
static int GFS_NwIsComplete(int file) { assert(opened==file); return wait==0; }
static int GFS_Tell(int file) { assert(opened==file); return sector; }
static void GFS_NwStop(int file) { assert(opened==file); stops++; }
static void GFS_Close(int file) { assert(opened==file); opened=0; }

#include "../scene_stream.inc"
int main(void) {
    fieldFile=1; objectFile=2;
    for (int i=0;i<8;i++) chart[4*i+3]=15+i;
    for (int site=0;site<36;site++) {
        requestSurface(site);
        assert(pageTick()==0 && pending==site && loaded==-1);
        assert(pageTick()==1 && pending==-1 && loaded==site);
        assert(surfaceLoad(site,data[5]) && !syncLoads);
    }
    for (int k=0;k<24;k++) {
        requestObject(k/8,k%8);
        assert(!pageTick() && pageTick()==1 && loaded==FIELD_SITES+k);
        assert(recordValid(loaded));
        data[6]++;
        assert(!recordValid(loaded));
    }
    requestSurface(0);
    assert(!pageTick());
    cancelPage();
    assert(!opened && loaded==-1 && pending==-1 && stops==1 && pageTick()<0);
    requestSurface(1);
    requestObject(0,4);
    assert(stops==2 && pending==FIELD_SITES+4);
    requestSurface(5);
    assert(stops==3 && surfaceLoad(5,1) && syncs==1);
    /* Wrong-but-in-range biome, failed synchronous retry, then reseat. */
    wrong=1;
    requestSurface(0);
    assert(!pageTick() && pageTick()<0 && loaded==-1);
    assert(!surfaceLoad(0,0) && loaded==-1 && syncLoads==1);
    wrong=0;
    assert(surfaceLoad(0,0) && loaded==0 && syncLoads==2);
    data[5]=2;
    assert(!surfaceLoad(0,0) && loaded==-1);
    assert(surfaceLoad(0,0) && syncLoads==3);
    shortRead=1;
    requestSurface(2);
    assert(!pageTick() && pageTick()<0 && loaded==-1 && stops==4);
    assert(!surfaceLoad(2,2) && loaded==-1 && syncLoads==4);
    shortRead=0;
    assert(surfaceLoad(2,2));
    requestSurface(3);
    streamAge=899;
    assert(pageTick()<0 && !opened && loaded==-1 && stops==5);
    assert(!recordValid(-1) && !recordValid(FIELD_SITES+24) && cuts>60);
    puts("36 fields, 24 orbits, cancellation, timeout and disc retry passed.");
    return 0;
}
