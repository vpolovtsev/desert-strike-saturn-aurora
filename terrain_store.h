#ifndef TERRAIN_STORE_H
#define TERRAIN_STORE_H

/* Call before starting music. Returns nonzero only after the full disc file
   is resident; repeated calls return the first result without disc access. */
int terrainStoreInit(void);
/* Returns the resident race record (36 coordinate bytes followed by its LZ
   plate payload), or null for an invalid race or terrain load failure. */
const unsigned char *campaignAtlas(int race);

/* Big-endian CD directory; each record describes a native 4bpp crop. */
typedef struct {
    unsigned int offset;
    unsigned char x,y,w,h;
} MotionClip;
enum { MOTION_POSES=32 };
#define FORT_MOTION_DATA ((const unsigned char *)0x00250000)
/* The terrain relief staging plane and the 7 KiB panel scratch end
   below this address. SatLink retains 0x002e0000 through 0x002fffff. */
#define BEARING_BASE 0x002c2000
#define BEARING_DATA ((const unsigned char *)BEARING_BASE)
#define NEUTRAL_MOTION_DATA ((const unsigned char *)0x0026a000)

#endif
