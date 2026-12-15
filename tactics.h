#ifndef TACTICS_H
#define TACTICS_H
#include "battle.h"
#define TAC_LENGTH 1080
#define ACE_LICENSE 32
#define TAC_ALLIES 3
#define TAC_ENEMIES 6
typedef struct { short u0, u1; unsigned char lo, hi; unsigned char split; } TacGate;
extern const TacGate tacGates[3][3][2];
extern const Point tacRoutes[3][3][3];
Point tacOrderPoint(void);
extern struct TacState { int lead, stage, charge, pulse; Point site; int chapter; } tac;
void tacStart(int race, int chapter);
int tacStep(int du, int dv, int switchLead, int burst);
#endif
