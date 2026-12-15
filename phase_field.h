#ifndef PHASE_FIELD_H
#define PHASE_FIELD_H

/* NBG1 512x256, 8-bit pixels, 256 words per row. Even X is the high
 * byte, odd X the low byte. The visible 320x224 uses indices 1..255.
 * Contents outside that rectangle are preserved. */
void phaseMap(int race, volatile unsigned short *bitmap);
/* Writes all 256 RGB555 entries for a flight tick in 0..111. */
void phaseColors(int race, unsigned tick, volatile unsigned short *palette);

#endif
