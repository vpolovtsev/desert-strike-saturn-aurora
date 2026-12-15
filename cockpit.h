#ifndef COCKPIT_H
#define COCKPIT_H
#include <sgl.h>

/* Select before clearing and installing a new screen. */
void cockpitFaction(int race);
void filmMatte(int t,int length);
void signalBars(int x,int t);
void modeRibbon(int mode);
void registryPlate(int y,int h);
void fleetTabs(int race);
void portMeter(int x,int y,int completed,int port);
/* Draw a faction sigil in a reserved 17 by 17 pixel margin. */
void cockpitSeal(int x, int y);
/* Install a faction keycap with its label centered in the full cap. */
void cockpitChoice(int x, int y, int w, int h, const char *text, int selected);
void cockpitKey(int x, int y, int w, int h, const char *text);
/* Move focus brackets within the reserved outer five pixels of a row. */
void cockpitFocus(int x, int y, int w, int h);
/* Draw the selected Works study in the reserved 62 by 52 picture area. */
void worksStudy(int race, int item, int kind, int variant);
/* Two 2-pixel lanes plus separator: previous above, proposal below. */
void comparisonBar(int x, int y, int w, int a, int b, int scale, int lowerBetter);
enum GaugeIcon { GAUGE_HULL, GAUGE_SHOT, GAUGE_REACH, GAUGE_CYCLE,
                 GAUGE_CREDIT, GAUGE_BATTERY, GAUGE_RELAY, GAUGE_DOCTRINE,
                 GAUGE_PRICE, GAUGE_LEVEL };
/* 15 by 15 pixels; direction is positive for an advantage, negative for a
   drawback, zero for no change. */
void cockpitGaugeIcon(int x, int y, int icon, int direction);
/* Reconstruct the installed static panel or key-cap surface, or transparency. */
Uint16 uiPaper(int x, int y);
Uint16 uiInk(int role);
#endif
