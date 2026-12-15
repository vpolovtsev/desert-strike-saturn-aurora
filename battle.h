#ifndef BATTLE_H
#define BATTLE_H
#define COLUMNS 8
#define ROWS 10
#define CAPACITY 20
#define KINDS 5
#define PULSE_PERIOD 240
#define PULSE_WARNING 45
#define PULSE_MIN_U 200
#define PULSE_MAX_U 400
#define PULSE_DAMAGE 3
#define MAX_UNITS 40
#define STORM_GOAL 3
#define STORM_HOLD 120
#define LENGTH 600
#define WIDTH 80
#define FIELD_WIDTH 176
typedef struct {
    int u, v;
} Point;
typedef struct {
    Point position, aim;
    short kind, variant, hp, facing, cooldown, flash, stepError, shield, volleys;
} Vehicle;
typedef struct {
    unsigned char column, row, kind, variant;
} Slot;
typedef struct {
    short hp, level, cooldown, flash;
    Point aim;
} Defense;
typedef struct {
    int race[2], credits[2], income[2], base[2], wave, fighting;
    int mission, locale, kinds, kits, result;
    unsigned tick;
    int noticeTime, noticeWinner, noticeTier, noticeValue;
    int relayCharge, relayOwner;
    int slots[2], count[2];
    Slot roster[2][CAPACITY];
    Vehicle field[2][MAX_UNITS];
    Defense fort[2][2];
    int tech[2][2], seals[2];
    short orderU[MAX_UNITS], orderV[MAX_UNITS];
} Match;
typedef struct {
    char *name, *ability;
    int cost, hp, power, range, delay, pace;
} Unit;
extern Match game;
/* Presentation only, overwritten on each battle tick; never journaled. */
extern unsigned char pursuing[2][MAX_UNITS];
/* Visual-only Harp bounces. Target slot plus one, or zero for no jump. */
extern unsigned char harpLinks[2][MAX_UNITS][2];
/* Visual arrival of the first hit in a simultaneous volley. */
enum { BOLT_TICKS=8, BOUNCE_TICKS=2 };
extern unsigned char barrierDelay[2][MAX_UNITS];
extern const Unit units[3][KINDS];
extern const Point heading[8];
extern const char *kitName[3][KINDS], *kitInfo[3][KINDS];
extern char *factions[3], *locales[3];
Point cell(int side, int c, int r);
Point footprint(int race, int kind);
int fitsCell(int side, int col, int row, int kind);
int fitsMove(int side, int fromC, int fromR, int toC, int toR);
int isMelee(int race, int kind);
void fieldOrder(int index, Point target);
void fieldRelease(int index);
void restoreFormation(int oldGrid);
Point building(int side, int tier);
Point relaySite(int locale);
Point activeRelay(void);
int stormMode(void);
int occupied(int side, int c, int r);
void newMatch(int race, int locale);
void newStorm(int race, int locale, int defender);
void operation(int race, int locale, int defender, int mission, int kinds, int kits);
int outcome(void);
int terrainAt(int locale, Point p);
int unitCost(int race, int kind, int variant);
typedef struct { short hull, shot, reach, cycle; } Ratings;
Ratings ratings(int race, int kind, int variant);
Ratings fleetRatings(int side, int kind, int variant);
int openingShield(int race,int kind,int variant);
typedef struct { int now[3], next[3]; } WorkStats;
int workRank(int side, int item);
int workLimit(int item);
WorkStats workStats(int side, int item, int kind, int variant);
const Slot *slotAt(int side, int c, int r);
int refitFee(int race, const Slot *from, int kind, int variant);
char *recruit(int side, int c, int r, int kind, int variant);
char *refit(int side, int c, int r, int kind, int variant);
char *relocate(int side, int fromC, int fromR, int toC, int toR);
char *buy(int side, int c, int r, int kind);
char *improve(int side, int item);
int price(int side, int item);
/* Planning orders modify the roster; deployment follows the purchasing phase. */
void skirmishShop(int side);
/* Full skirmish tournaments may provide both purchasing policies. Called
   only after a nonterminal wave pays income, before the new fleets deploy. */
void battleWithProcurement(void (*procure)(void));
void battle(void);
#endif
