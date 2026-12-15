#ifndef CHASSIS_ART_H
#define CHASSIS_ART_H

/* Packed records expand to uncropped 48x40 frames for CPU-side consumers. */
#include "display.h"
enum { FRAME_BYTES = 48*40/2, FIELD_POSES = 16, CHASSIS_VRAM = 0x11000 };
enum { SPECIALIST_VRAM = 0x69a20, SPECIALIST_BYTES = 3*KINDS*32 };
extern const Uint32 wingFrames[];
/* Five orthographic views reflected into eight headings. Keep at least
   64 KiB for SGL's command table plus 4 KiB clear before the first CLUT. */
enum { CHASSIS_COUNT = 3*KINDS, BEARINGS = CHASSIS_COUNT*5 };
/* Three 75-bearing commission layouts: 01, 02, 12. A zero width is absent.
   Active record: L/T/W/H, then BE16 address and stride in eight-byte units. */
extern const unsigned char fieldCuts[];
extern const Uint32 studioViews[];
extern const Uint16 specialistCluts[];
/* Shared by mutually exclusive asset installation and UI expansion.
   Saturn VRAM is word-written; the LZ window is always ordinary work RAM. */
extern Uint16 celScratch[(32+3*56*48/2)/2];
void unpackCel(const unsigned char *p,Uint16 *dst,int bytes);
const Uint16 *studyBearing(int race,int kind,int facing,int pose);
const Uint16 *loadFieldPose(const Uint16 *record,int pose);
static inline int chassisIndex(int race, int kind) { return race*KINDS + kind; }
static inline const Uint16 *chassisPalette(int race, int kind) {
    return (const Uint16 *)((const unsigned char *)wingFrames +
                            wingFrames[chassisIndex(race,kind)]);
}
static inline const Uint16 *unitPalette(int race, int kind, int variant) {
    return variant ? specialistCluts + chassisIndex(race,kind)*16 : chassisPalette(race,kind);
}
static inline Uint16 chassisPixel(const Uint16 *clut, const unsigned char *frame, int pixel) {
    int n = frame[pixel>>1];
    return clut[(pixel & 1) ? n & 15 : n >> 4];
}
#endif
