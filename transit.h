#ifndef TRANSIT_H
#define TRANSIT_H

/* Optical acquisition keeps running while the CD drive supplies the
   object. Render the next 96 presentations at the high-detail scale. */
enum { LENS_LOCK=82, LENS_DURATION=LENS_LOCK+96 };
void logoInstall(void);
void logoDraw(unsigned age);
void lensBegin(int race,int node);
int lensReady(void);
void lensDraw(int tick,unsigned frame);
void lensCabin(int size,int pose);
int lensActive(void);
void lensRelease(void);
/* Quick deployment overlaps the field read with a textured 3D globe. */
void localBegin(int biome,int site);
int localTick(unsigned press);
void localDraw(unsigned frame,const char *operation,const char *description);
void lensCancel(void);

#endif
