#ifndef TERRAIN_STORE_H
#define TERRAIN_STORE_H

/* Call before starting music. Returns nonzero only after the full disc file
   is resident; repeated calls return the first result without disc access. */
int terrainStoreInit(void);
const unsigned int *orbitalMatte(void);
enum { WORLD_TILE_COUNT=24*12, WORLD_PALETTES=6*8*32,
       WORLD_TEX_BYTES=WORLD_PALETTES+32*WORLD_TILE_COUNT, WORLD_RECORD=WORLD_TEX_BYTES+WORLD_TILE_COUNT };
const unsigned char *worldPlate(int theater);
/* Returns the resident race record (36 coordinate bytes followed by its LZ
   plate payload), or null for an invalid race or terrain load failure. */
const unsigned char *campaignAtlas(int race);

/* One site is 132 data sectors. Metadata, then 1024 x 256 8bpp texels. */
enum { FIELD_BASE=0x00280000, FIELD_SECTORS=132, FIELD_SITES=36,
       FIELD_RECORD=FIELD_SECTORS*2048, FIELD_META=8192 };
#define FIELD_DATA ((const unsigned char *)FIELD_BASE)
void requestObject(int race,int port);
void requestSurface(int site);
int pageTick(void);
void cancelPage(void);
int surfaceLoad(int site,int biome);

/* Big-endian CD directory; each record describes a native 4bpp crop. */
typedef struct {
    unsigned int offset;
    unsigned char x,y,w,h;
} MotionClip;
enum { MOTION_POSES=32 };
#define FORT_MOTION_DATA ((const unsigned char *)0x00250000)
/* A single Solstice surface, including its light tracks, ends
   below this address. SatLink retains 0x002e0000 through 0x002fffff. */
#define BEARING_BASE 0x002c2000
#define BEARING_DATA ((const unsigned char *)BEARING_BASE)
#define NEUTRAL_MOTION_DATA ((const unsigned char *)0x0026a000)

#endif
