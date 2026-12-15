#ifndef DISPLAY_H
#define DISPLAY_H
#include <sgl.h>
#include "battle.h"
enum { ART_PHASE=12, ART_CHART=15 };
/* Lower depth draws later. Keep every effect behind the map (81..92). */
enum { Z_MAP_BACK=92, Z_CHARGE=94, Z_SWEEP=95, Z_PILOT=96, Z_PARTICLE=97 };
/* Type-0 VDP2: PR=1 selects priority 3, CC=1..4 selects the weight.
   Direct RGB chassis keep PR=0 (priority 4). */
enum {
    PLANET_CONTACT_BANK=0x4a80, PLANET_GLASS_SHADOW=0x4a81,
    PLANET_GLASS_WAKE=0x5282, PLANET_GLASS_GRID=0x4a83,
    PLANET_LIGHT_BASE=0x7be20, PLANET_LIGHT_TEX=PLANET_LIGHT_BASE+3*32,
    PLANET_LIGHT_END=PLANET_LIGHT_TEX+256
};
void crewPortrait(int race,int station,int x,int y,int pose);
void bridgeInstruments(int race);
void prepareHud(void);
void groundLight(Point floor,int race,int radius);
extern int camera, cameraV;
void holdHudForRebuild(void);
void art(int id);
/* Select menu compositing for the next presentation, independently of art. */
void menuAlpha(int active);
void landscape(int site,int locale);
/* Step is 0..43+stamp count; the final value means the plane is ready. */
extern int reliefStageSite, reliefStageBiome, reliefStageStep;
void landscapePrewarm(int site,int biome);
void backdropMotion(unsigned frame);
void present(void);
void paintUnits(void);
void arena(unsigned frame);
void arenaForPilot(unsigned frame,int pilot);
void deploymentGrid(int column,int row,int kind,int variant,int moving);
void tacticalMap(Point target,int selected,int skirmish);
void fieldCursor(Point target,int selected,int wing);
void panel(int x, int y, int w, int h, int accent);
void clearText(void);
void meter(int x, int y, int w, int value, int max, int color);
extern const Uint16 accent[3];
Point project(int u, int v, int z);
/* Unbroken grade for the rim of a depression; project() includes its depth. */
Point projectSurface(int u,int v,int z);
int terrainDent(int u,int v);
void terrainScarsDraw(void);
void terrainScarsPalette(const volatile Uint16 *stone);
int depthAt(Point p);
void portrait(int race, int kind, int variant);
const Uint16 *acePalette(int race);
void armoryPresent(void);
void armoryCard(int race, int kind, int variant, int view, int pose, int facing);
void routeChart(int race, int chapter);
void radar(void);
void effectsInit(void);
void effectsBefore(void);
void effectsAfter(void);
void effectsDraw(int advance);
void commandKeys(int engaged);
#endif
