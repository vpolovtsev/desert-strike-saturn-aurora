#include <sgl.h>
#include "build/gfs.h"
#include "build/terrain_size.h"
#include "terrain_store.h"
#include "sound.h"
#include "campaign.h"

/* Terrain occupies the bottom of low work RAM. GFS retains its manager and
   directory pointers, so its aligned workspace lives in the last 8 KiB of
   this reservation for the rest of the program. Backup RAM begins at
   0x00240000. One handle serves startup loads and the nonblocking scene stream. */
enum { TERRAIN_CAPACITY = 0x3e000, DIRECTORY_ENTRIES = 64 };
typedef struct {
    Uint32 manager[(GFS_WORK_SIZE(1) + 3) / 4];
    GfsDirName entries[DIRECTORY_ENTRIES];
    GfsDirTbl directory;
} TerrainGfsWork;
#define TERRAIN_DATA ((void *)0x00200000)
#define TERRAIN_GFS ((TerrainGfsWork *)0x0023e000)
typedef char TerrainWorkBounds[(sizeof(TerrainGfsWork) <= 0x2000) ? 1 : -1];
typedef char TerrainDataBounds[(TERRAIN_BYTES > 0 && TERRAIN_BYTES <= TERRAIN_CAPACITY) ? 1 : -1];
typedef char MotionDirectorySize[(sizeof(MotionClip)==8)?1:-1];
typedef char FortClipFits[(FORT_MOTION_BYTES>=9*8 && FORT_MOTION_BYTES<=0x1a000)?1:-1];
typedef char NeutralClipFits[(NEUTRAL_MOTION_BYTES>=6*8 && NEUTRAL_MOTION_BYTES<=0x16000)?1:-1];

typedef char BearingClipFits[(BEARING_BYTES>244 && BEARING_BASE+BEARING_BYTES<=0x002e0000)?1:-1];

static int bearingBankValid(void) {
    const Uint32 *dir=(const Uint32 *)BEARING_DATA;
    Uint32 checksum=0;
    if (dir[1]!=244) return 0;
    for (int i=1;i<=60;i++)
        if ((dir[i]&1) || dir[i]>=BEARING_BYTES || (i>1 && dir[i]<=dir[i-1])) return 0;
    for (int i=4;i<BEARING_BYTES;i++) checksum=checksum*33+BEARING_DATA[i];
    return checksum==dir[0];
}
static int loadFile(char *name,void *address,int size) {
    GfsDirId info;
    Sint32 fid=GFS_NameToId((Sint8 *)name);
    return fid>=0 && GFS_GetDirInfo(fid,&info)==GFS_ERR_OK &&
           !(GFS_DIR_ATR(&info)&GFS_ATR_DIR) && GFS_DIR_SIZE(&info)==size &&
           GFS_Load(fid,0,address,size)==size;
}

static int motionDirectoryValid(const unsigned char *data,unsigned bytes,
                                int count,int neutral) {
    const MotionClip *p=(const MotionClip *)data;
    unsigned end=count*sizeof(*p);
    for (int i=0;i<count;i++,p++) {
        unsigned width=neutral && i>=3 ? 32 : 56;
        unsigned height=neutral ? (i>=3 ? 32 : 64) : 48;
        if ((p->offset&3) || p->offset<end || p->offset>bytes ||
            ((p->x|p->w)&7) || !p->w || !p->h ||
            p->x+p->w>width || p->y+p->h>height) return 0;
        end=p->offset+MOTION_POSES*p->w*p->h/2;
        if (end>bytes) return 0;
    }
    return end==bytes;
}

static int atlasDirectoryValid(const volatile Uint32 *directory) {
    Uint32 previous = 0;
    int i;
    if (TERRAIN_ATLAS_BYTES < 12 + 3 * (36 + 512 + 1)) return 0;
    for (i = 0; i < 3; ++i) {
        Uint32 offset = directory[i];
        Uint32 end = i == 2 ? TERRAIN_ATLAS_BYTES : directory[i + 1];
        if ((offset & 3) || offset < 12 ||
            (i == 0 && offset != 12) || (i && offset <= previous) ||
            end < offset || end - offset < 36 + 512 + 1)
            return 0;
        previous = offset;
    }
    return 1;
}

const unsigned char *campaignAtlas(int race) {
    const volatile Uint32 *directory =
        (const volatile Uint32 *)((const unsigned char *)TERRAIN_DATA +
                                  TERRAIN_ATLAS_OFFSET);
    if (race < 0 || race >= 3) return 0;
    return (const unsigned char *)directory + directory[race];
}

const unsigned int *orbitalMatte(void) {
    return (const unsigned int *)((const unsigned char *)TERRAIN_DATA+TERRAIN_ATLAS_BYTES);
}

const unsigned char *worldPlate(int theater) {
    return (const unsigned char *)TERRAIN_DATA+TERRAIN_BYTES-(3-theater)*WORLD_RECORD;
}

#include "scene_stream.inc"

int terrainStoreInit(void) {
    static int result; /* 0: not attempted, -1: failed, 1: loaded */
    TerrainGfsWork *work = TERRAIN_GFS;
    Sint32 count;
    const volatile Uint32 *directory;
    if (result) return result > 0;
    result = -1;
    GFS_DIRTBL_TYPE(&work->directory) = GFS_DIR_NAME;
    GFS_DIRTBL_NDIR(&work->directory) = DIRECTORY_ENTRIES;
    GFS_DIRTBL_DIRNAME(&work->directory) = work->entries;
    count = GFS_Init(1, work->manager, &work->directory);
    if (count < 0 || count >= DIRECTORY_ENTRIES) return 0;
    if (!loadFile("TERRAIN.BIN",TERRAIN_DATA,TERRAIN_BYTES) ||
        !loadFile("FORTS.BIN",(void *)FORT_MOTION_DATA,FORT_MOTION_BYTES) ||
        !motionDirectoryValid(FORT_MOTION_DATA,FORT_MOTION_BYTES,9,0) ||
        !loadFile("NEUTRAL.BIN",(void *)NEUTRAL_MOTION_DATA,NEUTRAL_MOTION_BYTES) ||
        !motionDirectoryValid(NEUTRAL_MOTION_DATA,NEUTRAL_MOTION_BYTES,6,1) ||
        !loadFile("TURNS.BIN",(void *)BEARING_DATA,BEARING_BYTES) ||
        !bearingBankValid()) return 0;
    directory = (const volatile Uint32 *)((const unsigned char *)TERRAIN_DATA +
                                         TERRAIN_ATLAS_OFFSET);
    if (!atlasDirectoryValid(directory)) return 0;
    GfsDirId info;
    fieldFile=GFS_NameToId((Sint8 *)"FIELDS.BIN");
    if (fieldFile<0 || GFS_GetDirInfo(fieldFile,&info)!=GFS_ERR_OK ||
        (GFS_DIR_ATR(&info)&GFS_ATR_DIR) ||
        GFS_DIR_SIZE(&info)!=FIELD_SITES*FIELD_RECORD) return 0;
    objectFile=GFS_NameToId((Sint8 *)"OBJECTS.BIN");
    if (objectFile<0 || GFS_GetDirInfo(objectFile,&info)!=GFS_ERR_OK ||
        (GFS_DIR_ATR(&info)&GFS_ATR_DIR) ||
        GFS_DIR_SIZE(&info)!=24*FIELD_RECORD) return 0;
    result = 1;
    return 1;
}

