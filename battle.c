#include "battle.h"
#include "tactics.h"
#include <string.h>
#include "garrison_pads.inc"
Match game;
unsigned char pursuing[2][MAX_UNITS];
unsigned char harpLinks[2][MAX_UNITS][2];
unsigned char barrierDelay[2][MAX_UNITS];
char *factions[] = {"Meridian Union", "Aurelian Court", "Marrow Choir"};
char *locales[] = {"Copper Mesa", "The Gilded Vault", "Suture Fen"};
const Unit units[3][KINDS] = {
    {{"Survey Kite", "Twin-burst hover scout", 3, 6, 2, 22, 30, 1},
     {"Anchor Rig", "Plated industrial walker", 5, 15, 3, 27, 30, 2},
     {"Horizon Array", "Long-range coil / siege bonus", 6, 8, 4, 47, 39, 2},
     {"Patchwing", "Repairs a nearby damaged ally", 5, 9, 1, 25, 30, 1},
     {"Beacon Ram", "Contact ram / stacking siege impact", 7, 17, 3, 8, 32, 1}},
    {{"Halo Guard", "Glaive / opening shield", 5, 10, 3, 25, 25, 2},
     {"Vesper Harp", "Arc / jumps to two neighbors", 6, 10, 3, 36, 33, 2},
     {"Crown Lance", "Prism / charged critical", 9, 17, 5, 44, 43, 2},
     {"Chime Warden", "Replenishes nearby shields", 6, 10, 2, 28, 34, 2},
     {"Prism Fang", "Contact blades / pierces plating", 6, 14, 4, 8, 29, 1}},
    {{"Tick Twins", "Two hatchlings per cell", 2, 3, 1, 12, 19, 1},
     {"Briar Eel", "Corrosive spit / regeneration", 3, 7, 2, 30, 26, 1},
     {"Blister Pod", "Burst / sacrificial splash", 3, 6, 6, 19, 22, 1},
     {"Nurse Moth", "Regenerates nearby allies", 5, 8, 1, 22, 35, 1},
     {"Rift Stag", "Contact charge / third strike surge", 6, 14, 3, 8, 27, 1}}};
const char *kitName[3][KINDS] = {{"Interceptor", "Bulwark", "Breacher", "Trauma Wing", "Demolition Ram"},
    {"Vanguard", "Conductor", "Sunlance", "Resonator", "Hardlight Fang"},
    {"Rippers", "Spitter", "Bombard", "Brood Nurse", "Stampede"}};
const char *kitInfo[3][KINDS] = {{"Breaks shields, less armor", "More armor, slower fire", "More siege power, shorter range", "Stronger repair, slower fire", "More siege, less hull"},
    {"Double opening shield, less hull", "More arc power, shorter range", "Longer range, less armor", "Stronger shields, less hull", "More anti-armor, shorter range"},
    {"Punishes plating, slower", "Longer range, less armor", "Repeating lob / smaller blast", "Stronger regeneration, slower fire", "Stronger charge, less hull"}};
/* Specialist deltas: price, health, power, range, delay, movement period. */
static const signed char kitStats[3][KINDS][6] = {
    {{1,-2,0,0,0,0}, {1,5,0,0,8,0}, {1,0,2,-10,0,0}, {1,0,0,0,8,0}, {1,-4,0,0,0,0}},
    {{1,-2,0,0,6,0}, {1,0,1,-8,0,0}, {1,-5,0,8,0,0}, {1,-3,0,0,0,0}, {1,0,0,-2,0,0}},
    {{1,0,0,0,0,1}, {1,-2,0,8,0,0}, {1,-1,-3,15,18,1}, {1,0,0,0,8,0}, {1,-3,0,0,0,0}}};
int isMelee(int race, int kind) {
    return race >= 0 && race < 3 && kind == 4;
}
static int stat(int race, int kind, int variant, int which) {
    const Unit *u = &units[race][kind];
    int base = which == 0 ? u->cost : which == 1 ? u->hp : which == 2 ? u->power :
               which == 3 ? u->range : which == 4 ? u->delay : u->pace;
    return base + (variant ? kitStats[race][kind][which] : 0);
}
int unitCost(int race, int kind, int variant) {
    if (race < 0 || race >= 3 || kind < 0 || kind >= KINDS || variant < 0 || variant > 1)
        return 0;
    return stat(race, kind, variant, 0);
}
Ratings ratings(int race, int kind, int variant) {
    Ratings r = {stat(race,kind,variant,1), stat(race,kind,variant,2),
                 stat(race,kind,variant,3), stat(race,kind,variant,4)};
    return r;
}
static int fleetHull(int race, int kind, int variant, int rank) {
    return stat(race, kind, variant, 1) + 2 * rank;
}
static int fleetCycle(int race, int kind, int variant, int rank) {
    int cycle = stat(race, kind, variant, 4) - 2 * rank;
    return cycle < 6 ? 6 : cycle;
}
static int ace(int side,int kind,int variant) {
    return !side && !kind && !variant && (game.kits&ACE_LICENSE) && game.mission!=-2;
}
static int currentHull(int side,int kind,int variant) {
    return fleetHull(game.race[side],kind,variant,game.tech[side][0])+2*ace(side,kind,variant);
}
static int currentShot(int side,int kind,int variant) {
    return stat(game.race[side],kind,variant,2)+ace(side,kind,variant);
}
Ratings fleetRatings(int side, int kind, int variant) {
    int race = game.race[side];
    Ratings r;
    r.hull = currentHull(side,kind,variant);
    r.shot = currentShot(side,kind,variant);
    r.reach = stat(race,kind,variant,3);
    r.cycle = fleetCycle(race, kind, variant, game.tech[side][1]);
    return r;
}
static int defenseHull(int item, int rank) { return 7 + item * 4 + 4 * rank; }
static int defenseShot(int item, int rank) { return rank + item; }
static int defenseReach(int item, int rank) { return 30 + 8 * item + 4 * rank; }
static int wavePay(int rank) { return 6 + 2 * rank; }
int workRank(int side, int item) {
    return item >= 3 ? game.tech[side][item - 3] :
           item == 2 ? game.income[side] : game.fort[side][item].level;
}
int workLimit(int item) { return item >= 3 ? 2 : 3; }
WorkStats workStats(int side, int item, int kind, int variant) {
    WorkStats result = {{0, 0, 0}, {0, 0, 0}};
    int rank = workRank(side, item), next = rank < workLimit(item) ? rank + 1 : rank;
    if (item < 2) {
        Defense *d = &game.fort[side][item];
        result.now[0] = d->hp > 0 ? d->hp : 0;
        if (d->hp > 0) {
            result.now[1] = defenseShot(item, rank);
            result.now[2] = defenseReach(item, rank);
        }
        if (next != rank) {
            result.next[0] = defenseHull(item, next);
            result.next[1] = defenseShot(item, next);
            result.next[2] = defenseReach(item, next);
        } else {
            for (int i = 0; i < 3; i++) result.next[i] = result.now[i];
        }
    } else if (item == 2) {
        result.now[0] = wavePay(rank);
        result.next[0] = wavePay(next);
    } else {
        int race = game.race[side];
        Ratings r = fleetRatings(side, kind, variant);
        result.now[0] = result.next[0] = r.hull;
        result.now[1] = result.next[1] = r.cycle;
        result.now[2] = result.next[2] = r.shot;
        if (item == 3) result.next[0] = r.hull + 2 * (next - rank);
        else result.next[1] = fleetCycle(race, kind, variant, next);
    }
    return result;
}
int terrainAt(int locale, Point p) {
    if (p.u < 200 || p.u > 400) return 0;
    if (game.mission == -2)
        return locale == 0 ? p.v < 32 : locale == 1 ? p.v >= 28 && p.v <= 52 :
               locale == 2 ? p.v >= 48 : 0;
    return locale == 0 ? p.v < 70 : locale == 1 ? p.v >= 61 && p.v <= 114 :
           locale == 2 ? p.v >= 105 : 0;
}
const Point heading[8] = {{8, 0}, {6, 6}, {0, 8}, {-6, 6}, {-8, 0}, {-6, -6}, {0, -8}, {6, -6}};
Point cell(int side, int c, int r) {
    Point p = {(game.mission == -2 ? 54 : 80) + c * 16, 16 + r * 16};
    if (side)
        p.u = LENGTH - p.u;
    return p;
}
Point relaySite(int locale) {
    Point p = {300, (game.mission == -2 ? 16 : 64) + 24 * locale};
    return p;
}
/* In v4 ordinary skirmishes always leave both campaign counters zero.
   A positive pair records one plus each Stormfront score. */
int stormMode(void) {
    return game.mission == -1 && game.seals[0] > 0 && game.seals[1] > 0;
}
Point activeRelay(void) {
    Point p = relaySite(game.locale);
    if (stormMode()) {
        /* The just-scored site stays lit until the lock expires. */
        int step = (game.seals[0] + game.seals[1] - 2 - (game.relayOwner >= 0)) % 3;
        if (step) p.v = (step == 1) != (game.locale == 2) ? FIELD_WIDTH - 32 : 32;
    }
    return p;
}
/* Expeditions retain their original narrow-field geometry. */
Point building(int side, int tier) {
    Point p;
    if (game.mission == -2) {
        p.u = tier == 0 ? 42 : tier == 1 ? 23 : 7;
        p.v = WIDTH / 2;
        if (side) p.u = LENGTH - p.u;
    } else {
        int site = game.mission < 0 ? 24 + game.locale : game.race[0] * 8 + game.mission;
        const unsigned char *row = garrisonPads[site][side];
        p.u = row[tier];
        p.v = 174 - row[0] + p.u;
        if (side) {
            p.u = LENGTH - p.u;
            p.v = FIELD_WIDTH - p.v;
        }
    }
    return p;
}
static int sq(Point a, Point b) {
    int u = a.u - b.u, v = a.v - b.v;
    return u * u + v * v;
}
static int mag(int a) { return a < 0 ? -a : a; }
Point footprint(int race, int kind) {
    static const unsigned char sizes[3][KINDS][2] = {
        {{1,1},{2,1},{2,2},{1,2},{2,2}},
        {{1,1},{1,2},{2,2},{1,2},{2,1}},
        {{1,1},{1,2},{2,2},{1,2},{2,1}}
    };
    Point p = {1, 1};
    if (race >= 0 && race < 3 && kind >= 0 && kind < KINDS) {
        p.u = sizes[race][kind][0]; p.v = sizes[race][kind][1];
    }
    return p;
}
static int slotIndex(int s, int c, int r) {
    if (s < 0 || s > 1 || c < 0 || c >= COLUMNS || r < 0 || r >= ROWS) return -1;
    for (int i = 0; i < game.slots[s]; i++) {
        Slot *p = &game.roster[s][i];
        Point size = footprint(game.race[s], p->kind);
        if (c >= p->column && c < p->column + size.u &&
            r >= p->row && r < p->row + size.v) return i;
    }
    return -1;
}
const Slot *slotAt(int s, int c, int r) {
    int i = slotIndex(s, c, r);
    return i < 0 ? 0 : &game.roster[s][i];
}
int occupied(int s, int c, int r) { return slotAt(s, c, r) != 0; }
static int fitExcept(int s, int c, int r, int kind, int a, int b) {
    Point size = footprint(game.race[s], kind);
    if (c < 0 || r < 0 || c + size.u > COLUMNS || r + size.v > ROWS) return 0;
    for (int i = 0; i < game.slots[s]; i++) {
        Slot *p = &game.roster[s][i];
        Point other = footprint(game.race[s], p->kind);
        if (i != a && i != b && c < p->column + other.u && c + size.u > p->column &&
            r < p->row + other.v && r + size.v > p->row) return 0;
    }
    return 1;
}
int fitsCell(int s, int c, int r, int kind) {
    return s >= 0 && s < 2 && kind >= 0 && kind < KINDS &&
           fitExcept(s, c, r, kind, -1, -1);
}
static Point slotCenter(int s, const Slot *slot) {
    Point p = cell(s, slot->column, slot->row);
    Point size = footprint(game.race[s], slot->kind);
    p.u += (s ? -8 : 8) * (size.u - 1);
    p.v += 8 * (size.v - 1);
    return p;
}
static int clamp(int n, int lo, int hi) {
    return n < lo ? lo : n > hi ? hi : n;
}
void restoreFormation(int oldGrid) {
    /* Current-grid checkpoints already contain live positions and orders.
       In planning, roster cells are authoritative even on an older pressing. */
    if (!oldGrid && (game.fighting || game.mission==-2 || outcome())) return;
    if (oldGrid)
        for (int i = 0; i < MAX_UNITS; i++) game.orderU[i] = game.orderV[i] = 0;
    for (int s = 0; s < 2; s++) {
        if (game.fighting) {
            /* Translate an encounter as a whole. Scaling the fronts according
               to their old home cells would move opponents out of contact. */
            int dv=(FIELD_WIDTH-WIDTH)/2;
            for (int i=0;i<game.count[s];i++) {
                game.field[s][i].position.v+=dv;
                game.field[s][i].aim.v+=dv;
            }
            for (int t=0;t<2;t++) game.fort[s][t].aim.v+=dv;
        }
        int body = 0;
        for (int i = 0; i < game.slots[s]; i++) {
            Slot *slot = &game.roster[s][i];
            if (oldGrid) {
                slot->column *= 2;
                slot->row *= 2;
            }
            if (game.fighting) continue;
            Point now = slotCenter(s, slot);
            int copies = game.race[s] == 2 && slot->kind == 0 ? 2 : 1;
            for (int n = 0; n < copies && body < game.count[s]; n++, body++) {
                Vehicle *v = &game.field[s][body];
                v->position=now;
                if (copies==2) v->position.v+=n?3:-3;
                v->aim=v->position;
            }
        }
    }
}
void fieldOrder(int index, Point target) {
    if (game.mission != -1 || !game.fighting || index < -1 || index >= game.count[0]) return;
    target.u = clamp(target.u, 0, LENGTH);
    target.v = clamp(target.v, 0, FIELD_WIDTH);
    int rank = 0, total = 0;
    if (index < 0)
        for (int i = 0; i < game.count[0]; i++) total += game.field[0][i].hp > 0;
    for (int i = 0; i < game.count[0]; i++) {
        if ((index >= 0 && i != index) || game.field[0][i].hp <= 0) continue;
        int columns = total < 5 ? total : 5;
        int du = index < 0 ? (2 * (rank % columns) - (columns - 1)) * 6 : 0;
        int dv = index < 0 ? (2 * (rank / columns) - ((total - 1) / columns)) * 6 : 0;
        game.orderU[i] = clamp(target.u + du, 0, LENGTH) + 1;
        game.orderV[i] = clamp(target.v + dv, 0, FIELD_WIDTH);
        rank++;
    }
}
void fieldRelease(int index) {
    if (game.mission != -1 || index < -1 || index >= game.count[0]) return;
    for (int i = 0; i < game.count[0]; i++)
        if (index < 0 || i == index) game.orderU[i] = game.orderV[i] = 0;
}
int refitFee(int race, const Slot *from, int kind, int variant) {
    if (!from) return -1;
    if (from->kind == kind && from->variant == variant) return 0;
    int difference = unitCost(race, kind, variant) -
                     unitCost(race, from->kind, from->variant);
    return 2 + (difference > 0 ? difference : 0);
}
int openingShield(int race,int kind,int variant) {
    if (race==1 && kind==0) return variant?8:4;
    /* Free skirmish only. Protect the Fang during its approach and let
       the slow Bombard survive light fire without raising its hull. */
    if (game.mission==-1 && !stormMode()) {
        if (race==1 && kind==4) return 4;
        if (race==2 && kind==2 && variant) return 2;
    }
    return 0;
}
static void deploy(void) {
    for (int i = 0; i < MAX_UNITS; i++) game.orderU[i] = game.orderV[i] = 0;
    for (int s = 0; s < 2; s++) {
        game.count[s] = 0;
        for (int i = 0; i < game.slots[s]; i++) {
            Slot slot = game.roster[s][i];
            int race = game.race[s], k = slot.kind;
            int copies = race == 2 && k == 0 ? 2 : 1;
            for (int n = 0; n < copies; n++) {
                Vehicle v = {0};
                v.position = slotCenter(s, &slot);
                if (copies == 2)
                    v.position.v += n ? 3 : -3;
                v.kind = k;
                v.variant = slot.variant;
                v.hp = fleetRatings(s, k, slot.variant).hull;
                v.facing = s * 4;
                v.shield = openingShield(race,k,slot.variant);
                v.aim = v.position;
                game.field[s][game.count[s]++] = v;
            }
        }
    }
}
char *recruit(int s, int c, int r, int k, int variant) {
    if (s < 0 || s > 1 || game.fighting || c < 0 || c >= COLUMNS || r < 0 ||
        r >= ROWS || k < 0 || k >= KINDS || variant < 0 || variant > 1 ||
        (s == 0 && (k >= game.kinds || (variant && !(game.kits & (1 << k))))))
        return "Unavailable";
    if (game.slots[s] >= CAPACITY || !fitsCell(s, c, r, k))
        return "Position occupied";
    int cost = unitCost(game.race[s], k, variant);
    if (game.credits[s] < cost)
        return "Need more requisition";
    Slot p = {c, r, k, variant};
    game.roster[s][game.slots[s]++] = p;
    game.credits[s] -= cost;
    deploy();
    return "Formation reinforced";
}
char *buy(int s, int c, int r, int k) { return recruit(s, c, r, k, 0); }
int fitsMove(int s, int fromC, int fromR, int toC, int toR) {
    if (s < 0 || s > 1 || game.fighting || fromC < 0 || fromC >= COLUMNS ||
        fromR < 0 || fromR >= ROWS || toC < 0 || toC >= COLUMNS || toR < 0 || toR >= ROWS)
        return 0;
    int from = slotIndex(s, fromC, fromR), to = slotIndex(s, toC, toR);
    if (from < 0) return 0;
    if (to == from) return 1;
    Slot *a = &game.roster[s][from];
    int ac = a->column, ar = a->row;
    int bc = to >= 0 ? game.roster[s][to].column : toC;
    int br = to >= 0 ? game.roster[s][to].row : toR;
    if (!fitExcept(s, bc, br, a->kind, from, to)) return 0;
    if (to >= 0) {
        Slot *b = &game.roster[s][to];
        Point x = footprint(game.race[s], a->kind), y = footprint(game.race[s], b->kind);
        if (!fitExcept(s, ac, ar, b->kind, from, to) ||
            (bc < ac + y.u && bc + x.u > ac && br < ar + y.v && br + x.v > ar))
            return 0;
    }
    return 1;
}
char *relocate(int s, int fromC, int fromR, int toC, int toR) {
    if (s < 0 || s > 1 || game.fighting || fromC < 0 || fromC >= COLUMNS ||
        fromR < 0 || fromR >= ROWS || toC < 0 || toC >= COLUMNS || toR < 0 || toR >= ROWS)
        return "Unavailable";
    int from = slotIndex(s, fromC, fromR), to = slotIndex(s, toC, toR);
    if (from < 0) return "No unit there";
    if (to == from) return "Formation rearranged";
    Slot *a = &game.roster[s][from];
    int ac = a->column, ar = a->row;
    int bc = to >= 0 ? game.roster[s][to].column : toC;
    int br = to >= 0 ? game.roster[s][to].row : toR;
    if (!fitsMove(s, fromC, fromR, toC, toR)) return "Position occupied";
    if (to >= 0) {
        Slot *b = &game.roster[s][to];
        b->column = ac; b->row = ar;
    }
    a->column = bc; a->row = br;
    deploy();
    return "Formation rearranged";
}
char *refit(int s, int c, int r, int k, int variant) {
    if (s < 0 || s > 1 || game.fighting || c < 0 || c >= COLUMNS || r < 0 ||
        r >= ROWS || k < 0 || k >= KINDS || variant < 0 || variant > 1 ||
        (s == 0 && (k >= game.kinds || (variant && !(game.kits & (1 << k))))))
        return "Unavailable";
    int i = slotIndex(s, c, r);
    if (i < 0) return "No unit there";
    Slot *p = &game.roster[s][i];
    int cost = refitFee(game.race[s], p, k, variant);
    if (!cost) return "Already equipped";
    if (!fitExcept(s, p->column, p->row, k, i, -1)) return "Position occupied";
    if (game.credits[s] < cost) return "Need more requisition";
    game.credits[s] -= cost;
    p->kind = k;
    p->variant = variant;
    deploy();
    return "Chassis refitted";
}
int price(int s, int item) {
    if (s < 0 || s > 1 || item < 0 || item > 4) return 0;
    int rank = workRank(s, item);
    if (item >= 3) return 6 + 4 * rank;
    return item == 2 ? 6 + 3 * rank : 4 + 2 * item + 2 * rank;
}
char *improve(int s, int item) {
    if (s < 0 || s > 1 || game.fighting || item < 0 || item > 4)
        return "Unavailable";
    int level = workRank(s, item);
    if (level >= workLimit(item)) return "Maximum level";
    int cost = price(s, item);
    if (game.credits[s] < cost) return "Need more requisition";
    game.credits[s] -= cost;
    if (item >= 3) {
        game.tech[s][item - 3]++;
        deploy();
        return "Base works upgraded";
    }
    if (item == 2) game.income[s]++;
    else {
        Defense *d = &game.fort[s][item];
        d->level++;
        d->hp = defenseHull(item, d->level);
    }
    return item == 2 ? "Round income increased" : "Defense upgraded and restored";
}
void operation(int race, int locale, int defender, int mission, int kinds, int kits) {
    memset(&game,0,sizeof game);
    game.race[0] = race;
    game.race[1] = defender;
    game.locale = locale;
    game.mission = mission;
    game.kinds = kinds;
    game.kits = kits;
    game.wave = 1;
    game.relayOwner = -1;
    for (int s = 0; s < 2; s++) {
        game.base[s] = 24;
        game.credits[s] = 16;
        for (int t = 0; t < 2; t++) {
            game.fort[s][t].level = 1;
            game.fort[s][t].hp = 11 + 4 * t;
        }
        buy(s, 2, 1, 0);
        /* A split opening gives the two patrols room to turn. Keep
           the Choir broods together and preserve all story formations. */
        if (mission==-1 && game.race[s]!=2)
            buy(s,3+game.race[s],6,0);
        else buy(s,1,3,0);
    }
    /* The timed breach supplies an offensive reserve, not extra income. */
    if (mission == 4) game.credits[0] += 12;
    /* Later operations open with a more developed defender. */
    if (mission >= 1) buy(1, 4, 3, 1);
    if (mission == 7) {
        game.base[1] = 48;
        game.credits[1] += unitCost(defender, 4, 0);
        buy(1, 5, 1, 4);
    }
    if (mission == 2 || mission == 4) buy(1, 4, 6, 2);
}
void newMatch(int race, int locale) {
    operation(race,locale,locale,-1,KINDS,31);
    skirmishShop(1);
    deploy();
}
void newStorm(int race, int locale, int defender) {
    operation(race,locale,defender,-1,KINDS,31);
    game.seals[0] = game.seals[1] = 1;
    skirmishShop(1);
    deploy();
}
int outcome(void) {
    int lose = game.base[0] <= 0;
    int win = game.mission == 0 ? game.fort[1][0].hp <= 0 :
              game.mission == 1 || game.mission == 4 ? game.fort[1][1].hp <= 0 :
              game.mission == 3 ? 0 :
              game.base[1] <= 0 || (game.mission == 5 && game.seals[0] >= 2) ||
              (game.mission == 6 && game.seals[0] >= 3);
    if (game.result) return game.result;
    if (stormMode()) {
        win |= game.seals[0] > STORM_GOAL;
        lose |= game.seals[1] > STORM_GOAL;
    }
    return win && lose ? 2 : win ? 1 : lose ? -1 : 0;
}
/* Skirmish procurement runs only at muster. Prices, legal footprints and
   treasury are real; the caller deploys the finished orders once. */
void skirmishShop(int side) {
    static const unsigned char counters[3][3][2][2] = {
        {{{0,0},{1,0}}, {{0,1},{2,0}}, {{4,0},{2,0}}},
        {{{1,0},{0,0}}, {{4,1},{2,0}}, {{4,0},{2,1}}},
        {{{2,1},{2,0}}, {{0,1},{1,0}}, {{4,0},{1,1}}}
    };
    int own[KINDS] = {0}, threat[3] = {0}, enemy, race;
    int storm=stormMode();
    if (side < 0 || side > 1 || game.mission != -1 || game.fighting) return;
    enemy = 1 - side;
    race = game.race[side];
    for (int i = 0; i < game.slots[side]; i++)
        own[game.roster[side][i].kind]++;
    for (int i = 0; i < game.slots[enemy]; i++) {
        Slot *p = &game.roster[enemy][i];
        int er = game.race[enemy], screened = 0, packed = 0;
        for (int j = 0; j < game.slots[enemy]; j++) {
            Slot *q = &game.roster[enemy][j];
            if (i == j) continue;
            if (q->kind == 0 && mag((int)p->column - q->column) <= 2 &&
                mag((int)p->row - q->row) <= 2) packed = 1;
            if ((q->kind == 0 || q->kind == 1 || q->kind == 4) &&
                q->column > p->column && mag((int)p->row - q->row) <= 2)
                screened = 1;
        }
        if (p->kind == 0 && packed) threat[0] += er == 2 ? 2 : 1;
        if ((er == 0 && p->kind == 1) || (er == 1 && (p->kind == 0 || p->kind == 3)))
            threat[1]++;
        if (!screened && units[er][p->kind].range >= 36) threat[2]++;
    }
    /* Invest only with a developed, numerically adequate fleet. */
    if (game.slots[side] >= 6 && game.slots[side] >= game.slots[enemy] &&
        game.wave % 4 == 0 && workRank(side, 3) < workLimit(3) &&
        game.credits[side] >= price(side, 3) + unitCost(race, 0, 0)) {
        improve(side,3);
    }
    while (game.slots[side]<CAPACITY) {
        int best=-1,bestVariant=0,bestScore=-10000,bestC=0,bestR=0;
        for (int k=0;k<KINDS;k++) {
            int score=12-own[k]*5,kit=0;
            if ((!side && k>=game.kinds) || unitCost(race,k,0)>game.credits[side]) continue;
            if (k==3 && !own[3] && game.slots[side]>=3) score+=8;
            if ((k==0 || k==1 || k==4) && own[0]+own[1]+own[4]<2) score+=10;
            int bonus[2]={0,0};
            for (int t=0;t<3;t++) if (threat[t]>=2)
                for (int n=0;n<2;n++) if (counters[race][t][n][0]==k)
                    bonus[counters[race][t][n][1]]+=10+(threat[t]<5?threat[t]:5);
            if (bonus[1]>bonus[0] && (side || (game.kits&(1<<k))) &&
                unitCost(race,k,1)<=game.credits[side]) kit=1;
            score+=bonus[kit];
            if (score<=bestScore) continue;
            for (int x=0;x<COLUMNS && score>bestScore;x++) {
                /* The sprint needs a screen near its support. Stagger
                   scouts and assault, then line, then ranged and repair.
                   Wrap the scan so a full rank never strands a purchase. */
                static const unsigned char rank[KINDS]={5,4,2,2,5};
                int col=storm ? (rank[k]+COLUMNS-x)%COLUMNS :
                        (k==0 || k==1 || k==4)?COLUMNS-1-x:x;
                for (int y=0;y<ROWS;y++) {
                    int row=(game.wave*3+game.slots[side]*2+y*3)%ROWS;
                    if (!fitsCell(side,col,row,k)) continue;
                    best=k; bestVariant=kit; bestScore=score; bestC=col; bestR=row;
                    break;
                }
            }
        }
        if (best<0) break;
        game.roster[side][game.slots[side]++]=(Slot){bestC,bestR,best,bestVariant};
        game.credits[side]-=unitCost(race,best,bestVariant);
        own[best]++;
    }
}

static void enemyShop(void) {
    int s = 1, w = game.wave;
    if (w % 4 == 0)
        improve(s, 2);
    if (w % 3 == 0)
        improve(s, (w / 3) % 2);
    if ((game.mission < 0 || game.mission >= 5) && w % 3 == 1)
        improve(s, 3 + (w / 3) % 2);
    for (int i = 0; i < COLUMNS * ROWS; i++) {
        int n=(w*7+i*13)%(COLUMNS*ROWS), c=n%COLUMNS, r=n/COLUMNS;
        int modern = game.mission < 0 || game.mission >= 5;
        int k = (w + i) % (modern ? KINDS : 3);
        int variant = modern && (w + i) % 3 == 0;
        if (unitCost(game.race[s], k, variant) > game.credits[s]) {
            k = 0; variant = 0;
        }
        if (unitCost(game.race[s], k, variant) > game.credits[s]) break;
        if (!fitsCell(s, c, r, k)) continue;
        recruit(s, c, r, k, variant);
        break;
    }
}
static int dir(int u, int v) {
    if (mag(u) > 2 * mag(v))
        return u > 0 ? 0 : 4;
    if (mag(v) > 2 * mag(u))
        return v > 0 ? 2 : 6;
    return u >= 0 ? (v >= 0 ? 1 : 7) : (v >= 0 ? 3 : 5);
}
static Point advance(Vehicle *v, Point goal) {
    Point p = v->position;
    int du = goal.u - p.u, dv = goal.v - p.v;
    int a = mag(du), b = mag(dv), su = (du > 0) - (du < 0), sv = (dv > 0) - (dv < 0);
    if (a >= b) {
        p.u += su;
        v->stepError += b;
        if (v->stepError >= a) {
            p.v += sv;
            v->stepError -= a;
        }
    } else {
        p.v += sv;
        v->stepError += a;
        if (v->stepError >= b) {
            p.u += su;
            v->stepError -= b;
        }
    }
    return p;
}
/* In skirmishes, peel a pursuing unit off a nearby friendly hull.
   Only the minor step changes. The major step always closes on the
   target, so a packed line cannot block the march. Consult the previous
   positions and stagger checks over pairs of ticks for speed-2 walkers. */
static int passAlly(int s, int i) {
    const Vehicle *v=&game.field[s][i];
    int side=0, limit=16;
    for (int n=0;n<game.count[s];n++) {
        const Vehicle *ally=&game.field[s][n];
        if (i==n || ally->hp<=0) continue;
        if (mag(v->position.u-ally->position.u)>=14) continue;
        int dy=v->position.v-ally->position.v;
        if (mag(dy)>=limit) continue;
        limit=mag(dy);
        /* Mirror the tie break for two coincident hulls on the far side. */
        side=dy ? (dy<0?-1:1) : ((i<n)==s?-1:1);
    }
    if (v->position.v+side<0 || v->position.v+side>FIELD_WIDTH) return 0;
    return side;
}
static int closest(int s, Point p) {
    int best = -1, dist = 0;
    for (int j = 0; j < game.count[s]; j++) {
        Vehicle *v = &game.field[s][j];
        if (v->hp <= 0)
            continue;
        int d = sq(p, v->position);
        if (best < 0 || d < dist) {
            best = j;
            dist = d;
        }
    }
    return best;
}
/* Weapon reach starts at the edge of a chassis, not the middle of the
   neighboring deployment cell. Narrow hulls are the baseline point target. */
static int hullGap(Point a,Point b,Point extent) {
    int u=mag(a.u-b.u)-extent.u, v=mag(a.v-b.v)-extent.v;
    if (u<0) u=0;
    if (v<0) v=0;
    return u*u+v*v;
}
/* The hull and shield still resolve on this tick. For the visual ring
   only, remember which of several shots will reach this target first. */
static void impact(int side,int index,int *damage,int power,int ticks) {
    if (!damage[index] || ticks<barrierDelay[side][index])
        barrierDelay[side][index]=ticks;
    damage[index]+=power;
}
static void hitUnit(int s,int i,int target,int *damage,int gap) {
    Vehicle *v = &game.field[s][i];
    int race = game.race[s], k = v->kind;
    int power = currentShot(s,k,v->variant);
    Vehicle *victim = &game.field[1 - s][target];
    /* Contact specialists punish exposed guns; ranged chassis struggle in contact. */
    if (isMelee(race, k) && !isMelee(game.race[1 - s], victim->kind)) power += 2;
    if (!isMelee(race, k) && isMelee(game.race[1 - s], victim->kind) &&
        gap<=64 && power>1) power--;
    if (race == 1 && k == 2 && v->volleys % 3 == 0) power += 4;
    if (race == 1 && k == 4 && (victim->shield > 0 ||
        (game.race[1 - s] == 0 && victim->kind == 1)))
        power += 3 + 2 * v->variant;
    if (race == 2 && k == 4 && v->volleys % 3 == 0)
        power += 4 + 2 * v->variant;
    if (v->variant && k == 0 && race == 0 && victim->shield > 0) power += 2;
    if (race==2 && k==1 && (victim->shield>0 || (game.race[1-s]==0 && victim->kind==1)))
        power++; /* Acid etches a plated rig or a charged shield, not bare flesh. */
    if (v->variant && k == 0 && race == 2 &&
        game.race[1 - s] == 0 && victim->kind == 1) power += 2;
    if (game.locale == 0 && terrainAt(0, victim->position) &&
        stat(race, k, v->variant, 3) > 20 && power > 1)
        power--;
    impact(1-s,target,damage,power,k==3 || k==4 ? 0 : BOLT_TICKS);
    if (race == 0 && k == 0 && (v->volleys & 1))
        v->cooldown = 6;
    if ((race == 1 && k == 1) || (race == 2 && k == 2)) {
        int arcs = 0;
        /* Skirmish formations now spread around each other. Keep a
           second rank inside the Harp chain and Pod impact radius. */
        int radius=game.mission==-1 ? (race==1?24:19) : (race==1?20:15);
        for (int j = 0; j < game.count[1 - s]; j++) {
            Vehicle *other = &game.field[1 - s][j];
            if (j == target || other->hp <= 0 ||
                sq(v->aim, other->position) > radius*radius)
                continue;
            int splash=race==1 ? 3+v->variant : v->variant ? 2 : 4;
            if (race==1) {
                /* Record the actual pair before the simultaneous damage
                   pass moves or retires it. Only Free uses a fading chain. */
                harpLinks[s][i][arcs]=j+1;
                if (game.mission==-1 && !stormMode()) splash-=arcs+1;
            }
            if (game.locale == 0 && terrainAt(0, other->position) &&
                stat(race, k, v->variant, 3) > 20 && splash > 1) splash--;
            impact(1-s,j,damage,splash,BOLT_TICKS+(race==1?arcs*BOUNCE_TICKS:0));
            if (race == 1 && ++arcs == 2)
                break;
        }
    }
}
static int targetTier(int side) {
    return game.fort[side][0].hp > 0 ? 0 : game.fort[side][1].hp > 0 ? 1 : 2;
}

/* Resolve damage after targeting so a simultaneous volley is fair to both sides. */
void battleWithProcurement(void (*procure)(void)) {
    int damage[2][MAX_UNITS] = {{0}}, siege[2][3] = {{0}}, alive = 0;
    int healing[2][MAX_UNITS] = {{0}}, shielding[2][MAX_UNITS] = {{0}};
    Point next[2][MAX_UNITS];
    int nearest[2][MAX_UNITS], distance[2][MAX_UNITS];
    Point hull[2][MAX_UNITS];
    int presence[2] = {0, 0}, paceReady[5], tier[2];
    if (!game.fighting || outcome()) {
        game.fighting = 0;
        return;
    }
    memset(harpLinks,0,sizeof harpLinks);
    memset(barrierDelay,0,sizeof barrierDelay);
    tier[0] = targetTier(0);
    tier[1] = targetTier(1);
    int overtime=game.mission==-1 && game.wave>=12;
    game.tick++;
    for (int p = 1; p <= 4; p++) paceReady[p] = !(game.tick % p);
    int storm = stormMode(), held = storm && game.relayOwner >= 0;
    int runner[2] = {-1, -1}, best[2];
    Point relay = activeRelay();
    for (int s = 0; s < 2; s++)
        for (int i = 0; i < game.count[s]; i++) {
            nearest[s][i] = -1;
            Point f=footprint(game.race[s],game.field[s][i].kind);
            hull[s][i]=(Point){(f.u-1)*4,(f.v-1)*4};
            if (game.field[s][i].hp <= 0) continue;
            int d = sq(game.field[s][i].position, relay);
            if (d <= 24 * 24) presence[s] = 1;
            /* Send one free chassis. The rest screen it and press the base. */
            if (storm && !held && (s || !game.orderU[i]) &&
                (runner[s] < 0 || d < best[s])) {
                runner[s] = i;
                best[s] = d;
            }
        }
    for (int i = 0; i < game.count[0]; i++) {
        Vehicle *a = &game.field[0][i];
        if (a->hp <= 0) continue;
        for (int j = 0; j < game.count[1]; j++) {
            Vehicle *b = &game.field[1][j];
            if (b->hp <= 0) continue;
            Point extent={hull[0][i].u+hull[1][j].u,hull[0][i].v+hull[1][j].v};
            int d=hullGap(a->position,b->position,extent);
            if (nearest[0][i] < 0 || d < distance[0][i]) {
                nearest[0][i] = j;
                distance[0][i] = d;
            }
            if (nearest[1][j] < 0 || d < distance[1][j]) {
                nearest[1][j] = i;
                distance[1][j] = d;
            }
        }
    }
    if (game.relayOwner < 0 && presence[0] != presence[1]) {
        game.relayCharge += presence[0] ? 1 : -1;
        if (game.relayCharge == 30 || game.relayCharge == -30) {
            game.relayOwner = game.relayCharge > 0 ? 0 : 1;
            game.credits[game.relayOwner] += 2;
            if (game.mission == 5 || storm) game.seals[game.relayOwner]++;
            /* The signed meter becomes a signed countdown during a lock. */
            if (storm) game.relayCharge = game.relayOwner ? -STORM_HOLD : STORM_HOLD;
        }
    }
    if (game.noticeTime)
        game.noticeTime--;
    for (int s = 0; s < 2; s++) {
        int enemy = 1 - s;
        for (int t = 0; t < 2; t++) {
            Defense *d = &game.fort[s][t];
            if (d->flash)
                d->flash--;
            if (d->hp <= 0)
                continue;
            if (d->cooldown) {
                d->cooldown--;
                continue;
            }
            Point p = building(s, t);
            int j = closest(enemy, p);
            int range = defenseReach(t, d->level);
            if (j >= 0 && sq(p, game.field[enemy][j].position) <= range * range) {
                d->aim = game.field[enemy][j].position;
                impact(enemy,j,damage[enemy],defenseShot(t,d->level),BOLT_TICKS);
                d->cooldown = 32;
                d->flash = 5;
            }
        }
        for (int i = 0; i < game.count[s]; i++) {
            Vehicle *v = &game.field[s][i];
            next[s][i] = v->position;
            if (v->hp <= 0) {
                if (v->flash)
                    v->flash--;
                continue;
            }
            int race = game.race[s], k = v->kind;
            int range = stat(race, k, v->variant, 3);
            int pace = stat(race, k, v->variant, 5);
            /* Stormfront launch sprint. Every hull reaches the contest
               at scout pace until it fires. Fen drag still applies. */
            if (storm && !v->volleys) pace=1;
            if (game.locale == 2 && k != 0 && terrainAt(2, v->position)) pace++;
            if (game.mission == 7 && !(game.tick % PULSE_PERIOD) &&
                v->position.u >= PULSE_MIN_U && v->position.u <= PULSE_MAX_U)
                impact(s,i,damage[s],PULSE_DAMAGE,0);
            if (v->cooldown) {
                v->cooldown--;
                if (v->cooldown && game.locale == 1 && terrainAt(1, v->position))
                    v->cooldown--;
            }
            if (v->flash)
                v->flash--;
            /* A late skirmish can otherwise heal the same front forever.
               Reserves refresh on deployment; guns keep firing when dry. */
            int supplies=!overtime || v->volleys<32;
            if (supplies && race == 2 && k == 1 && !(game.tick % 65) &&
                v->hp < fleetRatings(s, k, v->variant).hull)
                v->hp++;
            int j = nearest[s][i];
            Point goal = j < 0 ? building(enemy, tier[enemy]) : game.field[enemy][j].position;
            int gap=j>=0?distance[s][i]:hullGap(v->position,goal,hull[s][i]);
            int inRange=gap<=range*range;
            Point movement = goal;
            int ordered = !s && game.mission == -1 && game.orderU[i];
            if (ordered) {
                movement.u = game.orderU[i] - 1;
                movement.v = game.orderV[i];
            } else if (i == runner[s] && game.relayOwner < 0 && !(presence[0] && presence[1])) {
                movement = relay;
                ordered = 1;
            }
            int du=movement.u-v->position.u,dv=movement.v-v->position.v;
            pursuing[s][i]=ordered?(du || dv):!inRange;
            if (!pursuing[s][i] || (inRange && !v->cooldown)) {
                du=goal.u-v->position.u; dv=goal.v-v->position.v;
            }
            if (du || dv) v->facing=dir(du,dv);
            if (pursuing[s][i] && paceReady[pace]) {
                /* Never deflect a posted unit, relay runner or siege run. */
                if (game.mission==-1 && !ordered && j>=0 && mag(du)>14 &&
                    mag(du)>mag(dv) && !(((game.tick>>1)+i)&1)) {
                    int side=passAlly(s,i);
                    if (side) movement.v=v->position.v+side*mag(du);
                }
                next[s][i] = advance(v, movement);
            }
            if (inRange && !v->cooldown) {
                v->aim = goal;
                v->flash = 6;
                v->cooldown = fleetCycle(race, k, v->variant, game.tech[s][1]);
                v->volleys++;
                if (k == 3 && supplies) {
                    int best = -1, missing = 0;
                    int radius = race == 0 ? 24 : race == 1 ? 20 : 30;
                    for (int a = 0; a < game.count[s]; a++) {
                        Vehicle *ally = &game.field[s][a];
                        if (a == i || ally->hp <= 0 || sq(v->position, ally->position) > radius * radius)
                            continue;
                        if (race == 1) {
                            if (ally->shield < 6) shielding[s][a] += 2 + v->variant;
                        } else {
                            int deficit = currentHull(s,ally->kind,ally->variant) - ally->hp;
                            if (deficit <= 0) continue;
                            if (race == 2) healing[s][a] += 1 + v->variant;
                            else if (deficit > missing) { best = a; missing = deficit; }
                        }
                    }
                    if (best >= 0) healing[s][best] += 3 + 2 * v->variant;
                }
                if (j >= 0)
                    hitUnit(s,i,j,damage[enemy],gap);
                else {
                    int bonus = race == 0 && k == 2 ? 3 : 0;
                    if (race == 0 && k == 4)
                        bonus += (v->volleys < 4 ? v->volleys : 4) + 2 * v->variant;
                    if (race == 2 && k == 4 && v->volleys % 3 == 0)
                        bonus += 4 + 2 * v->variant;
                    siege[enemy][tier[enemy]] += currentShot(s,k,v->variant) + bonus;
                    if (game.mission == 6) game.seals[s]++;
                    damage[s][i] += 90;
                }
                if (race==2 && k==2 && !v->variant)
                    damage[s][i] += 90;
            }
        }
    }
    for (int s = 0; s < 2; s++) {
        for (int i = 0; i < game.count[s]; i++) {
            Vehicle *v = &game.field[s][i];
            if (v->hp <= 0)
                continue;
            if (healing[s][i]) {
                int maxhp = currentHull(s,v->kind,v->variant);
                v->hp += healing[s][i];
                if (v->hp > maxhp) v->hp = maxhp;
            }
            v->shield += shielding[s][i];
            if (shielding[s][i] && v->shield > 6) v->shield = 6;
            int hit = damage[s][i], absorb = v->shield < hit ? v->shield : hit;
            v->shield -= absorb;
            hit -= absorb;
            if (hit>1 && hit<=4 && game.race[s]==0 && v->kind==1)
                hit--;
            v->position = next[s][i];
            v->hp -= hit;
            if (v->hp > 0) alive |= 1 << s;
        }
    }
    if (!alive && overtime)
        for (int s = 0; s < 2; s++)
            siege[s][tier[s]] += 2;
    for (int s = 0; s < 2; s++) {
        for (int t = 0; t < 2; t++) {
            Defense *d = &game.fort[s][t];
            if (d->hp <= 0)
                continue;
            d->hp -= siege[s][t];
            if (d->hp <= 0) {
                game.noticeValue = (t + 1) * 2 + d->level * 2;
                game.credits[1 - s] += game.noticeValue;
                game.noticeTier = t;
                game.noticeWinner = 1 - s;
                game.noticeTime = 150;
            }
        }
        game.base[s] -= siege[s][2];
    }
    if (held) {
        game.relayCharge += game.relayOwner ? 1 : -1;
        if (!game.relayCharge) game.relayOwner = -1;
    }
    if (outcome())
        game.fighting = 0;
    /* A lock grants time to press the siege. If one fleet is gone at
       release, give it a fresh muster before another relay can score. */
    else if (!alive || (held && game.relayOwner < 0 && alive != 3)) {
        game.fighting = 0;
        if (game.mission == 3 && game.wave == 3) {
            game.result = 1;
            return;
        }
        if (game.mission == 4 && game.wave == 5) {
            game.result = -1;
            return;
        }
        if (game.mission == 6 && game.wave >= 5) {
            game.result = -1;
            return;
        }
        game.wave++;
        game.relayCharge = 0;
        game.relayOwner = -1;
        for (int s = 0; s < 2; s++)
            game.credits[s] += wavePay(game.income[s]);
        if (storm && game.seals[0]!=game.seals[1]) {
            int trailing=game.seals[0]<game.seals[1]?0:1;
            game.credits[trailing]+=4;
        }
        procure();
        deploy();
    }
}

static void opposingOrders(void) {
    if (game.mission==-1) skirmishShop(1);
    else enemyShop();
}
void battle(void) { battleWithProcurement(opposingOrders); }
