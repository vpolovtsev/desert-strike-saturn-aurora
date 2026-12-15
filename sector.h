#ifndef SECTOR_H
#define SECTOR_H
#include "campaign.h"
enum { FLIGHT_FRAMES = 112, CINE_FRAMES = 150 };
enum { SORTIE_RELEASE=42, SORTIE_CLEAR=100, SORTIE_FRAMES=196 };
enum { BRIDGE_FRAMES=150, LANDING_FRAMES=150, REVEAL_FRAMES=32 };
enum { WORLD_VRAM=0x11000, WORLD_FRAMES=92 };
void deploymentWorld(int theater,const unsigned char *material,int tick,unsigned frame);
void transitBridge(int race, unsigned tick);
void transitLanding(int race, int u, int v, unsigned tick);
void transitReveal(int race, unsigned tick);
void plotRoute(int race, int dock, int target, int travel, unsigned frame);
void fleetShip(int race, unsigned frame);
void openingPatrol(unsigned tick);
void cinematic(int race, int scene, unsigned tick);
#endif
