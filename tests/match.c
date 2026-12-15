#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "../battle.h"
#include "../campaign.h"
extern void testCampaign(void);
extern void testTactics(void);

static void tickWave(void) {
    game.fighting = 1;
    for (int i = 0; i < 8000 && game.fighting; i++)
        battle();
    if (game.fighting)
        fprintf(stderr,"Wave timeout: race %d/%d mission %d wave %d tick %u forts %d/%d:%d/%d counts %d/%d\n",
            game.race[0],game.race[1],game.mission,game.wave,game.tick,
            game.fort[0][0].hp,game.fort[0][1].hp,game.fort[1][0].hp,game.fort[1][1].hp,game.count[0],game.count[1]);
    assert(!game.fighting);
}
static void economy(void) {
    newMatch(2, 0);
    assert(game.count[0] == 4);
    int before = game.credits[0];
    buy(0, 0, 0, 0);
    assert(game.count[0] == 6 && game.credits[0] == before - 2);
    buy(0, 0, 0, 0);
    assert(game.count[0] == 6 && game.credits[0] == before - 2);
    improve(0, 2);
    assert(game.income[0] == 1);
    before = game.credits[0];
    game.count[0] = game.count[1] = 0;
    tickWave();
    assert(game.wave == 2 && game.credits[0] == before + 8);
}
static void structureLayout(void) {
    static const int legacyU[3] = {42, 23, 7};
    for (int site = 0; site < 27; site++) {
        if (site < 24)
            operation(site / 8, 0, 0, site % 8, KINDS, 31);
        else
            newMatch(0, site - 24);
        for (int side = 0; side < 2; side++) {
            Point prev = {0, 0};
            for (int t = 0; t < 3; t++) {
                Point p = building(side, t);
                int radius = t == 2 ? 11 : 6;
                int u = side ? LENGTH - p.u : p.u;
                int v = side ? FIELD_WIDTH - p.v : p.v;
                assert(p.u >= 0 && p.u <= LENGTH);
                assert(p.v >= 0 && p.v <= FIELD_WIDTH);
                assert(u + radius <= 72 || v - radius >= 168 || v + radius <= 8);
                if (t == 0)
                    assert(v - radius >= 168);
                else {
                    assert(u < prev.u && u + v < prev.u + prev.v);
                    assert(u - v == prev.u - prev.v);
                    assert(u + radius <= 72);
                }
                prev = (Point){u, v};
            }
            assert(cell(side, 0, 0).u == (side ? LENGTH - 80 : 80));
        }
    }
    game.mission = -2;
    for (int t = 0; t < 3; t++) {
        Point a = building(0, t), b = building(1, t);
        assert(a.u == legacyU[t] && a.v == WIDTH / 2);
        assert(b.u == LENGTH - a.u && b.v == a.v);
    }
    assert(cell(0, 0, 0).u == 54 && cell(1, 0, 0).u == LENGTH - 54);
}
static void structures(void) {
    for (int owner = 0; owner < 2; owner++) {
        newMatch(0, 0);
        int attacker = 1 - owner;
        game.credits[owner] = 99;
        improve(owner, 0);
        assert(game.fort[owner][0].level == 2);
        for (int tier = 0; tier < 3; tier++) {
            game.count[owner] = 0;
            game.count[attacker] = 2;
            Vehicle *v = &game.field[attacker][0];
            v->position = building(owner, tier);
            v->hp = 10;
            v->cooldown = 0;
            v->kind = 2;
            /* A distant survivor keeps the wave open for accounting checks. */
            game.field[attacker][1].position = building(attacker, 2);
            game.field[attacker][1].hp = 10;
            int before = game.credits[attacker];
            if (tier < 2)
                game.fort[owner][tier].hp = 1;
            else
                game.base[owner] = 1;
            game.fighting = 1;
            battle();
            if (tier < 2) {
                assert(game.fort[owner][tier].hp <= 0 && game.base[owner] == 24);
                assert(game.credits[attacker] ==
                       before + 2 * (tier + 1) + 2 * game.fort[owner][tier].level);
            } else
                assert(game.base[owner] <= 0 && !game.fighting);
        }
    }
}

static void breachOrder(void) {
    for (int owner = 0; owner < 2; owner++) {
        int attacker = 1 - owner;
        newMatch(0, 0);
        game.count[owner] = 0;
        game.count[attacker] = 2;
        for (int i = 0; i < 2; i++) {
            Vehicle *v = &game.field[attacker][i];
            memset(v, 0, sizeof *v);
            v->kind = 4;
            v->hp = 100;
            v->position = building(owner, i ? 0 : 2);
        }
        game.fort[owner][0].hp = 1;
        game.fighting = 1;
        if (!attacker) fieldOrder(0, building(owner, 2));
        Match saved = game;
        battle();
        Match after = game;
        assert(game.fort[owner][0].hp <= 0);
        assert(game.fort[owner][1].hp == 15 && game.base[owner] == 24);
        assert(game.field[attacker][0].volleys == 0);
        game = saved;
        battle();
        assert(!memcmp(&game, &after, sizeof game));

        Vehicle *v = &game.field[attacker][0];
        v->position = building(owner, 1);
        v->cooldown = 0;
        game.fort[owner][1].hp = 1;
        battle();
        assert(game.fort[owner][1].hp <= 0 && game.base[owner] == 24);
        v->position = building(owner, 2);
        v->hp = 100;
        v->cooldown = 0;
        battle();
        assert(game.base[owner] < 24);
    }
}
static unsigned rng = 1;
static unsigned pick(unsigned n) {
    rng = rng * 1664525u + 1013904223u;
    return (rng >> 8) % n;
}
static void skirmish(int a, int b, int *score) {
    newMatch(a, b);
    for (int s = 0; s < 2; s++) {
        game.slots[s] = 0;
        game.credits[s] = 24;
        for (int i = 0; i < 120; i++) {
            int c = pick(COLUMNS), r = pick(ROWS), k = pick(3);
            buy(s, c, r, k);
        }
    }
    Match start = game;
    game.fighting = 1;
    for (int i = 0; i < 220; i++)
        battle();
    Match snapshot = game;
    for (int i = 0; i < 60; i++)
        battle();
    Match expected = game;
    game = snapshot;
    for (int i = 0; i < 60; i++)
        battle();
    assert(!memcmp(&game, &expected, sizeof(game)));
    game = start;
    tickWave();
    int damage[2];
    for (int s = 0; s < 2; s++) {
        damage[s] = start.base[s] - game.base[s];
        for (int t = 0; t < 2; t++)
            damage[s] += start.fort[s][t].hp - game.fort[s][t].hp;
    }
    score[damage[0] == damage[1] ? 2 : damage[0] > damage[1] ? 1 : 0]++;
}
static void setupAndTerrain(void) {
    game.mission = -2;
    Point p = {200, 31};
    assert(terrainAt(0, p) && terrainAt(1, p));
    p.v = 32; assert(!terrainAt(0, p) && terrainAt(1, p));
    p.v = 52; assert(terrainAt(1, p) && terrainAt(2, p));
    p.v = 53; assert(!terrainAt(1, p) && terrainAt(2, p));
    p.u = 199; assert(!terrainAt(2, p));
    p.u = 400; assert(terrainAt(2, p));
    p.u = 401; assert(!terrainAt(2, p));
    operation(0, 2, 1, 0, 2, 1);
    assert(game.locale == 2 && game.race[1] == 1 && !outcome());
    int credits = game.credits[0], slots = game.slots[0];
    recruit(0, 0, 0, 2, 0);
    recruit(0, 0, 0, 1, 1);
    assert(game.credits[0] == credits && game.slots[0] == slots);
    recruit(0, 0, 0, 0, 1);
    assert(game.slots[0] == slots + 1 && game.credits[0] == credits - unitCost(0, 0, 1));
    assert(game.roster[0][slots].variant == 1);
    credits = game.credits[0];
    relocate(0, 0, 0, 2, 1);
    assert(game.credits[0] == credits && game.roster[0][slots].column == 2);
    assert(game.roster[0][0].column == 0 && game.roster[0][0].row == 0);
    Match copy = game;
    relocate(0, 2, 1, 3, 4);
    Match moved = game;
    game = copy;
    relocate(0, 2, 1, 3, 4);
    assert(!memcmp(&game, &moved, sizeof(game)));
    operation(2, 0, 1, 0, 3, 7);
    int count = game.count[0];
    credits = game.credits[0];
    refit(0, 2, 1, 1, 1);
    assert(game.credits[0] == credits - 4 && game.count[0] == count - 1);
    assert(game.roster[0][0].kind == 1 && game.roster[0][0].variant == 1);
    credits = game.credits[0];
    refit(0, 2, 1, 1, 1);
    assert(game.credits[0] == credits);
    refit(0, 2, 1, 0, 0);
    assert(game.credits[0] == credits - 2 && game.count[0] == count);
    credits = game.credits[0];
    refit(0, 0, 0, 0, 0);
    assert(game.credits[0] == credits);
    for (int race = 0; race < 3; race++)
        for (int k = 0; k < KINDS; k++) {
            assert(unitCost(race, k, 1) > unitCost(race, k, 0));
            assert(kitName[race][k] && kitInfo[race][k]);
        }
}
static void missionGoals(void) {
    for (int mission = 0; mission < 5; mission++) {
        operation(0, 0, 1, mission, 3, 7);
        if (mission == 0) game.fort[1][0].hp = 0;
        else if (mission == 1 || mission == 4) game.fort[1][1].hp = 0;
        else if (mission == 2) game.base[1] = 0;
        else game.result = 1;
        assert(outcome() == 1);
        if (mission != 3) {
            game.base[0] = 0;
            assert(outcome() == 2);
        }
        game.fighting = 1;
        unsigned tick = game.tick;
        battle();
        assert(!game.fighting && game.tick == tick);
    }
}
static void survivalDestroyedCore(void) {
    operation(0, 0, 1, 3, 3, 7);
    game.base[1] = 0;
    assert(!outcome());
    for (int wave = 1; wave <= 3; wave++) {
        game.count[0] = game.count[1] = 0;
        tickWave();
        if (wave < 3) assert(!outcome() && game.wave == wave + 1);
    }
    assert(outcome() == 1 && game.wave == 3);
}
static void terrainCombat(void) {
    int damage[2], cooldown[2], movement[2];
    for (int zone = 0; zone < 2; zone++) {
        operation(0, 0, 0, -1, 3, 7);
        game.count[0] = game.count[1] = 1;
        Vehicle *a = &game.field[0][0], *b = &game.field[1][0];
        a->kind = 2; a->variant = 0; a->position.u = 280; a->position.v = zone ? 20 : 80;
        a->cooldown = 0; a->hp = 20;
        b->kind = 0; b->variant = 0; b->position.u = 300; b->position.v = a->position.v;
        b->cooldown = 100; b->hp = 20;
        game.fighting = 1;
        battle();
        damage[zone] = 20 - b->hp;
    }
    assert(damage[0] == damage[1] + 1);
    for (int zone = 0; zone < 2; zone++) {
        operation(0, 1, 0, -1, 3, 7);
        game.count[0] = 1; game.count[1] = 0;
        Vehicle *v = &game.field[0][0];
        v->position.u = 300; v->position.v = zone ? 88 : 10;
        v->cooldown = 10; v->hp = 20;
        game.fighting = 1; battle();
        cooldown[zone] = v->cooldown;
    }
    assert(cooldown[0] == cooldown[1] + 1);
    for (int zone = 0; zone < 2; zone++) {
        operation(0, 2, 0, -1, 3, 7);
        game.count[0] = 1; game.count[1] = 0;
        Vehicle *v = &game.field[0][0];
        v->kind = 1; v->position.u = 300; v->position.v = zone ? 120 : 80;
        v->cooldown = 10; v->hp = 20; game.tick = 1;
        game.fighting = 1; battle();
        movement[zone] = v->position.u;
    }
    assert(movement[0] == 301 && movement[1] == 300);
}
static void denseRoster(void) {
    newMatch(2, 0);
    game.credits[0] = 100;
    for (int n = 0; n < CAPACITY; n++)
        if (!occupied(0, n % COLUMNS, n / COLUMNS))
            recruit(0, n % COLUMNS, n / COLUMNS, 0, 0);
    assert(game.slots[0] == CAPACITY && game.count[0] == MAX_UNITS);
    Match saved = game;
    game.fighting = 1;
    for (int i = 0; i < 500 && game.fighting; i++) battle();
    Match expected = game;
    game = saved; game.fighting = 1;
    for (int i = 0; i < 500 && game.fighting; i++) battle();
    assert(!memcmp(&game, &expected, sizeof(game)));
}
static void relay(void) {
    for (int locale = 0; locale < 3; locale++) {
        for (int owner = 0; owner < 2; owner++) {
            newMatch(0, locale);
            Point p=relaySite(locale);
            assert(!stormMode() && activeRelay().u == p.u && activeRelay().v == p.v);
            assert(terrainAt(locale,p));
            assert(game.relayOwner == -1 && game.relayCharge == 0);
            game.count[0] = game.count[1] = 1;
            for (int s = 0; s < 2; s++) {
                Vehicle *v = &game.field[s][0];
                v->hp = 1000; v->cooldown = 1000;
                v->position = p;
            }
            game.field[owner][0].position.u += 24;
            game.field[1-owner][0].position.u += 25;
            game.fighting = 1;
            int credits = game.credits[owner];
            for (int i = 0; i < 29; i++) {
                game.field[owner][0].position.u = p.u + 24;
                game.field[1-owner][0].position.u = p.u + 25;
                battle();
            }
            assert(game.relayCharge == (owner ? -29 : 29) && game.relayOwner == -1);
            game.field[owner][0].position = p;
            game.field[1-owner][0].position = p;
            battle();
            assert(game.relayCharge == (owner ? -29 : 29));
            game.field[owner][0].position.u = p.u + 25;
            game.field[1-owner][0].position.u = p.u + 25;
            battle();
            assert(game.relayCharge == (owner ? -29 : 29));
            game.field[owner][0].position = p;
            game.field[1-owner][0].position.u = p.u + 25;
            Match saved = game;
            battle();
            Match expected = game;
            assert(game.relayOwner == owner && game.credits[owner] == credits + 2);
            game = saved; battle();
            assert(!memcmp(&game, &expected, sizeof(game)));
            for (int i = 0; i < 35; i++) {
                game.field[owner][0].position = p;
                game.field[1-owner][0].position.u = p.u + 25;
                battle();
            }
            assert(game.credits[owner] == credits + 2 && game.relayOwner == owner);
            assert(!game.seals[0] && !game.seals[1]);
            game.fighting = 0;
            recruit(0, 0, 0, 0, 0);
            refit(0, 0, 0, 0, 1);
            assert(game.relayOwner == owner);
            game.count[0] = game.count[1] = 0;
            tickWave();
            assert(game.relayOwner == -1 && game.relayCharge == 0);
        }
    }
}
static void noPurchases(void) {}
static void clearApproach(void) {
    for (int race=0;race<3;race++) {
        operation(race,0,race,-1,KINDS,31);
        for (int s=0;s<=1;s++) {
            assert(slotAt(s,2,1) && slotAt(s,race==2?1:3+race,race==2?3:6));
            assert(game.credits[s]==16-2*unitCost(race,0,0));
            for (int k=0;k<KINDS;k++) assert(fitsCell(s,2,4,k));
        }
        operation(race,0,race,0,KINDS,31);
        assert(slotAt(0,1,3));
    }
    /* Start on exactly coincident coordinates. Staggered steers must
       split the pairs symmetrically without losing forward progress. */
    operation(0,0,0,-1,KINDS,31);
    game.fighting=1;
    for (int s=0;s<=1;s++) for (int i=0;i<2;i++)
        game.field[s][i].position=(Point){s?500:100,88};
    Match start=game;
    for (int t=1;t<=12;t++) {
        battle();
        for (int i=0;i<2;i++) {
            Point a=game.field[0][i].position,b=game.field[1][i].position;
            assert(a.u==100+t && b.u==500-t);
            assert(a.v+b.v==FIELD_WIDTH);
        }
    }
    assert(game.field[0][0].position.v-game.field[0][1].position.v>=8);
    game=start;
    fieldOrder(0,(Point){108,88});
    for (int t=0;t<8;t++) battle();
    assert(game.field[0][0].position.u==108 && game.field[0][0].position.v==88);
    for (int line=0;line<=FIELD_WIDTH;line+=FIELD_WIDTH) {
        game=start;
        for (int i=0;i<2;i++) game.field[0][i].position.v=line;
        for (int t=0;t<48;t++) {
            battle();
            for (int i=0;i<2;i++)
                assert((unsigned)game.field[0][i].position.v<=FIELD_WIDTH);
        }
    }
}
static void spreadRadius(void) {
    /* Neighbors on the new boundary take damage. One step past is safe.
       The same gap still clears the older campaign effect. */
    for (int race=1;race<=2;race++) for (int mode=0;mode<3;mode++) {
        operation(race,1,0,mode==2?0:-1,KINDS,31);
        if (mode==1) game.seals[0]=game.seals[1]=1;
        game.count[0]=1;game.count[1]=3;game.fighting=1;
        Vehicle *v=game.field[0], *other=game.field[1];
        v->kind=race; v->variant=race==2; v->position=(Point){260,80};
        for (int i=0;i<3;i++) {
            other[i].position=(Point){273+(i?(race==1?24:19)+i-1:0),80};
            other[i].hp=10;other[i].cooldown=60;
        }
        battle();
        assert(other[0].hp<10 && other[2].hp==10);
        assert((other[1].hp<10)==(mode!=2));
    }
}
static void freeOpening(void) {
    newMatch(1,0);
    assert(openingShield(1,0,1)==8 && openingShield(1,4,0)==4);
    assert(openingShield(2,2,1)==2 && openingShield(2,2,0)==0);
    game.credits[0]=12;
    int n=game.count[0];
    recruit(0,4,5,4,0);
    assert(game.count[0]==n+1 && game.field[0][n].shield==4);
    newStorm(1,0,2);
    assert(openingShield(1,4,1)==0 && openingShield(2,2,1)==0);
    operation(1,0,2,1,KINDS,31);
    assert(openingShield(1,4,1)==0 && openingShield(2,2,1)==0);
    for (int storm=0;storm<=1;storm++) {
        operation(1,2,0,-1,KINDS,31);
        if (storm) game.seals[0]=game.seals[1]=1;
        game.fighting=1;
        game.count[0]=1; game.count[1]=3;
        Vehicle *harp=&game.field[0][0];
        harp->hp=10; harp->kind=1; harp->position=(Point){260,80};
        for (int j=0;j<3;j++) {
            Vehicle *kite=&game.field[1][j];
            kite->position=(Point){276+j*5,80};
            kite->cooldown=60; kite->hp=6;
        }
        battle();
        assert(harp->volleys==1 && game.field[1][0].hp==3);
        assert(game.field[1][1].hp==(storm?3:4) && game.field[1][2].hp==(storm?3:5));
        assert(harpLinks[0][0][0]==2 && harpLinks[0][0][1]==3);
        assert(barrierDelay[1][0]==BOLT_TICKS && barrierDelay[1][1]==BOLT_TICKS);
        assert(barrierDelay[1][2]==BOLT_TICKS+BOUNCE_TICKS);
        battle();
        assert(!harpLinks[0][0][0] && !harpLinks[0][0][1]);
        assert(!barrierDelay[1][0] && !barrierDelay[1][1] && !barrierDelay[1][2]);
    }
}
static void stormfront(void) {
    /* The Court can contest the first site without surrendering its
       slower post-volley pace. Both teams use the same rule. */
    newStorm(1,0,1);
    game.count[0]=game.count[1]=1;
    game.fighting=1;
    for (int s=0;s<2;s++)
        game.field[s][0].position=(Point){s?500:100,64};
    battle();
    assert(game.field[0][0].position.u==101 && game.field[1][0].position.u==499);
    game.field[0][0].volleys=game.field[1][0].volleys=1;
    battle();
    battle();
    assert(game.field[0][0].position.u==102 && game.field[1][0].position.u==498);
    newMatch(1,0);
    game.count[0]=1; game.count[1]=0; game.fighting=1;
    game.field[0][0].position=(Point){100,64};
    battle();
    assert(game.field[0][0].position.u==100);
    for (int locale = 0; locale < 3; locale++) {
        for (int side = 0; side < 2; side++) {
            newStorm(0, locale, locale);
            Point p = relaySite(locale);
            assert(stormMode() && activeRelay().u == p.u && activeRelay().v == p.v);
            assert(game.seals[0] == 1 && game.seals[1] == 1);
            game.count[side] = 1;
            game.count[1-side] = 0;
            game.field[side][0].position = p;
            game.fighting = 1;
            int credits = game.credits[side];
            for (int n = 0; n < 30; n++) battle();
            int sign = side ? -1 : 1;
            assert(game.relayOwner == side && game.relayCharge == sign * STORM_HOLD);
            assert(game.seals[side] == 2 && game.credits[side] == credits + 2);
            for (int n = 1; n < STORM_HOLD; n++) battle();
            assert(game.relayOwner == side && game.relayCharge == sign);
            assert(activeRelay().v == p.v);
            Match saved = game;
            battle();
            assert(game.relayOwner == -1 && !game.relayCharge);
            int flank = locale == 2 ? 32 : FIELD_WIDTH - 32;
            assert(activeRelay().v == flank);
            assert(game.wave == 2 && !game.fighting);
            Match end = game;
            game = saved;
            battleWithProcurement(noPurchases);
            assert(game.credits[side]==saved.credits[side]+6);
            assert(game.credits[1-side]==saved.credits[1-side]+10);
            game = saved;
            battle();
            assert(!memcmp(&game, &end, sizeof game));
            /* When both crews still have a ship, release changes flanks
               in place. The runner must reach the far bank under its own
               power. At match point a capture ends the game immediately. */
            game = saved;
            game.count[1-side] = 1;
            game.field[1-side][0].hp = 4;
            game.field[1-side][0].position = (Point){side?50:550,88};
            battle();
            assert(game.fighting && game.wave==1 && activeRelay().v==flank);
            game.count[1-side] = 0;
            for (int i=0;i<450 && game.relayOwner<0;i++) battle();
            assert(game.relayOwner==side && game.seals[side]==3);
            game.relayCharge = sign;
            battle();
            assert(game.wave==2 && !game.fighting);
            game.count[1-side]=0;
            tickWave();
            assert(outcome()==sign && game.seals[side]==4);
            assert(activeRelay().v==FIELD_WIDTH-flank);
            game = saved;
            game.relayCharge = sign * 50;
            game.count[side] = 0;
            tickWave();
            assert(game.wave == 2 && game.seals[side] == 2 && game.relayOwner == -1);
            assert(game.relayCharge == 0 && activeRelay().v == flank);
        }
    }
    newStorm(0, 0, 0);
    Point p = activeRelay();
    game.count[0] = 2;
    game.count[1] = 0;
    game.fighting = 1;
    game.field[0][0].position = (Point){p.u + 25, p.v};
    game.field[0][1].position = (Point){p.u + 55, p.v};
    fieldOrder(0, (Point){p.u + 80, p.v});
    battle();
    assert(game.field[0][0].position.u == p.u + 26);
    assert(game.field[0][1].position.u == p.u + 54);
    /* A final capture and the loss of the last core hull on a mutual
       overtime wipe are simultaneous. The result must be a draw. */
    newStorm(0, 0, 0);
    game.wave = 12;
    game.seals[0] = 3;
    game.relayCharge = 29;
    game.fort[0][0].hp = game.fort[0][1].hp = 0;
    game.base[0] = 2;
    for (int s = 0; s < 2; s++) {
        game.count[s] = 1;
        Vehicle *v = &game.field[s][0];
        v->kind = 2;
        v->hp = 1;
        v->position = activeRelay();
        v->position.u += s * 36;
    }
    game.fighting = 1;
    battle();
    assert(game.seals[0] == 4 && game.base[0] == 0 && outcome() == 2);
    for (int race = 0; race < 3; race++)
        for (int locale = 0; locale < 3; locale++)
        for (int rival = 0; rival < 3; rival++) {
            newStorm(race, locale, rival);
            assert(game.race[1]==rival && game.locale==locale);
            for (int w = 0; w < 40 && !outcome(); w++) tickWave();
            assert(outcome() && stormMode());
        }
}
static void overtime(void) {
    newMatch(0, 0);
    /* Isolate siege wear from the rival's purchasable post-wave repairs. */
    game.fort[1][0].level=workLimit(0);
    game.fort[1][1].level=workLimit(1);
    game.wave = 11;
    game.base[0] = game.base[1] = 4;
    game.count[0] = game.count[1] = 0;
    tickWave();
    assert(game.wave == 12 && game.base[0] == 4 && game.base[1] == 4);
    assert(game.fort[0][0].hp == 11 && game.fort[1][0].hp == 11);
    game.fort[0][0].hp = game.fort[1][0].hp = 1;
    game.count[0] = game.count[1] = 0;
    game.fighting = 1;
    int credits = game.credits[0];
    Match saved = game;
    battle();
    Match after = game;
    assert(game.wave == 13 && game.base[0] == 4 && game.base[1] == 4);
    assert(game.fort[0][0].hp <= 0 && game.fort[1][0].hp <= 0);
    assert(game.fort[0][1].hp == 15 && game.fort[1][1].hp == 15);
    assert(game.credits[0] == credits + (2+2*workLimit(0)) + 6);
    game = saved; battle();
    assert(!memcmp(&game, &after, sizeof game));
    game.fort[0][1].hp = game.fort[1][1].hp = 1;
    game.count[0] = game.count[1] = 0;
    credits = game.credits[0];
    tickWave();
    assert(game.fort[0][1].hp <= 0 && game.fort[1][1].hp <= 0);
    assert(game.base[0] == 4 && game.base[1] == 4);
    assert(game.credits[0] == credits + (4+2*workLimit(1)) + 6);
    game.count[0] = game.count[1] = 0;
    tickWave();
    assert(game.base[0] == 2 && game.base[1] == 2);
    game.count[0] = game.count[1] = 0;
    tickWave();
    assert(outcome() == 2 && game.base[0] == 0 && game.base[1] == 0);
    /* The last volley and pressure share the tier selected before either hits. */
    newMatch(0, 0);
    game.wave = 12;
    game.count[0] = 1;
    game.count[1] = 0;
    Vehicle *v = &game.field[0][0];
    memset(v, 0, sizeof *v);
    v->kind = 4;
    v->hp = 10;
    v->position = building(1, 0);
    game.fort[1][0].hp = 1;
    game.fighting = 1;
    credits = game.credits[0];
    battle();
    assert(game.fort[1][0].hp <= 0 && game.fort[1][1].hp == 15);
    assert(game.fort[0][0].hp == 9 && game.base[0] == 24 && game.base[1] == 24);
    assert(game.credits[0] == credits + 4 + 6);
    for (int mission = -2; mission <= 3; mission += 5) {
        operation(0, 0, 0, mission, KINDS, 31);
        game.wave = 12;
        game.count[0] = game.count[1] = 0;
        tickWave();
        assert(game.fort[0][0].hp == 11 && game.fort[1][0].hp == 11);
        assert(game.base[0] == 24 && game.base[1] == 24);
    }
}
static void denseFullSkirmish(void) {
    for (int race = 0; race < 3; race++) {
        operation(race, race, race, -1, KINDS, 31);
        for (int s = 0; s < 2; s++) {
            game.credits[s] = 1000;
            for (int n=0;n<COLUMNS*ROWS && game.slots[s]<CAPACITY;n++)
                if (!occupied(s, n % COLUMNS, n / COLUMNS))
                    recruit(s, n % COLUMNS, n / COLUMNS, n % KINDS, n & 1);
            assert(game.slots[s] == CAPACITY);
        }
        game.wave = 12;
        Match saved = game;
        for (int w = 0; w < 30 && !outcome(); w++) tickWave();
        assert(outcome() != 0);
        Match expected = game;
        game = saved;
        for (int w = 0; w < 30 && !outcome(); w++) tickWave();
        assert(!memcmp(&game, &expected, sizeof(game)));
    }
}
/* Purchases use the normal economy; report full outcomes, not wave damage. */
static void fullOperations(void) {
    for (int route = 0; route < 2; route++)
      for (int race = 0; race < 3; race++) {
        static const int itinerary[] = {0, 3, 1, 4, 2, 5, 6, 7};
        static const int story[] = {0, 1, 2, 5, 7};
        logbook.cleared[race] = 0;
        for (int stop = 0; stop < (route ? 5 : 8); stop++) {
            int mission = route ? story[stop] : itinerary[stop];
            assert(portOpen(race, mission));
            operation(race, theaterFor(race, mission), defenderFor(race, mission),
                      mission, rosterKinds(race), rosterKits(race));
            for (int wave = 0; wave < 48 && !outcome(); wave++) {
                /* The flagship pulse rewards a hull purchase before making
                   more light scouts. Choir sustains the front with two ranks. */
                if (mission==BLACK_IRIS && game.tech[0][0]<(race==2?2:1))
                    improve(0, 3);
                for (int n=0;n<COLUMNS*ROWS && game.slots[0]<CAPACITY;n++) {
                    int c = n % COLUMNS, r = n / COLUMNS;
                    if (!occupied(0, c, r)) {
                        int k = mission == 4 ? 0 :
                                race == 2 && mission == 7 ? 1 :
                                race == 2 && mission == 2 ? n % 3 : (n + wave) % game.kinds;
                        int variant = mission != 4 && !(race == 2 && mission == 2) &&
                                      (game.kits & (1 << k)) && (n & 1);
                        recruit(0, c, r, k, variant);
                    }
                }
                game.fighting = 1;
                for (int tick = 0; tick < 8000 && game.fighting; tick++) {
                    if (tick == 300) {
                        Match saved = game;
                        for (int j = 0; j < 30 && game.fighting; j++) battle();
                        Match expected = game;
                        game = saved;
                        for (int j = 0; j < 30 && game.fighting; j++) battle();
                        assert(!memcmp(&game, &expected, sizeof(game)));
                    }
                    battle();
                }
                assert(!game.fighting);
            }
            printf("Operation faction %d node %d: result %d wave %d, rosters %d/%d\n",
                   race, mission, outcome(), game.wave, game.slots[0], game.slots[1]);
            fflush(stdout);
            assert(outcome() == 1);
            logVictory(race, mission);
        }
    }
}
/* Both routes to Black Iris: support kits may be entirely unlicensed. */
static void choirFlagship(void) {
    for (int kits = 0; kits <= 31; kits += 31) {
        operation(2, theaterFor(2, 7), defenderFor(2, 7), 7, KINDS, kits);
        assert(game.base[1] == 48);
        for (int wave = 0; wave < 20 && !outcome(); wave++) {
            if (game.tech[0][0] < 2) improve(0, 3);
            for (int n=0;n<COLUMNS*ROWS && game.slots[0]<CAPACITY;n++)
                if (!occupied(0, n % COLUMNS, n / COLUMNS))
                    recruit(0, n % COLUMNS, n / COLUMNS, 1, kits && (n & 1));
            tickWave();
        }
        assert(outcome() == 1 && game.base[1] <= 0);
    }
}
/* Isolated volleys exercise actual effects, including copied-match continuation. */
static void expansionCombat(void) {
    for (int race = 0; race < 3; race++) {
        for (int variant = 0; variant < 2; variant++) {
            operation(race, 0, 0, -1, KINDS, 31);
            game.count[0] = 3; game.count[1] = 1;
            for (int i = 0; i < 3; i++) {
                Vehicle *v = &game.field[0][i];
                memset(v, 0, sizeof(*v));
                v->kind = i ? 1 : 3; v->variant = i ? 0 : variant;
                v->position.u = 280; v->position.v = 40 + i;
                v->hp = i ? 2 : units[race][3].hp;
                v->cooldown = i ? 100 : 0;
            }
            Vehicle *enemy = &game.field[1][0];
            memset(enemy, 0, sizeof(*enemy));
            enemy->position.u = 290; enemy->position.v = 40;
            enemy->hp = 100; enemy->cooldown = 100;
            game.fighting = 1;
            Match saved = game;
            battle();
            Match expected = game;
            if (race == 0) {
                assert(game.field[0][1].hp == 2 + 3 + 2 * variant);
                assert(game.field[0][2].hp == 2);
            } else if (race == 1) {
                assert(game.field[0][1].shield == 2 + variant);
                assert(game.field[0][2].shield == 2 + variant);
            } else {
                assert(game.field[0][1].hp == 3 + variant);
                assert(game.field[0][2].hp == 3 + variant);
            }
            game = saved; battle();
            assert(!memcmp(&game, &expected, sizeof(game)));
        }
    }
    for (int race = 0; race < 3; race++) {
        int hit[2];
        for (int special = 0; special < 2; special++) {
            operation(race, 1, 0, -1, KINDS, 31);
            game.count[0] = game.count[1] = 1;
            Vehicle *a = &game.field[0][0], *b = &game.field[1][0];
            memset(a, 0, sizeof(*a)); memset(b, 0, sizeof(*b));
            a->kind = 4; a->hp = 100; a->position.u = 280; a->position.v = 40;
            a->volleys = race == 2 && special ? 2 : 0;
            b->hp = 100; b->position.u = 288; b->position.v = 40; b->cooldown = 100;
            if (race == 1 && special) b->shield = 1;
            if (race == 0) {
                game.count[1] = 0;
                a->position = building(1, 0);
                a->volleys = special ? 3 : 0;
                int hp = game.fort[1][0].hp;
                game.fighting = 1; battle();
                hit[special] = hp - game.fort[1][0].hp;
            } else {
                game.fighting = 1; battle();
                hit[special] = 100 - b->hp;
            }
        }
        assert(hit[1] > hit[0]);
    }
}
static void expansionWorksAndGoals(void) {
    operation(0, 0, 1, 5, KINDS, 31);
    game.credits[0] = 100;
    int hp = game.field[0][0].hp;
    improve(0, 3); improve(0, 3);
    assert(game.tech[0][0] == 2 && game.field[0][0].hp == hp + 4);
    improve(0, 3); assert(game.tech[0][0] == 2);
    improve(0, 4); improve(0, 4);
    assert(game.tech[0][1] == 2);
    game.count[0] = game.count[1] = 1;
    game.field[0][0].kind = 1; game.field[0][0].variant = 0;
    game.field[0][0].position.u = 280; game.field[0][0].position.v = 40;
    game.field[1][0].position.u = 290; game.field[1][0].position.v = 40;
    game.field[0][0].cooldown = 0; game.field[1][0].cooldown = 100;
    game.field[0][0].hp = game.field[1][0].hp = 100;
    game.fighting = 1; battle();
    assert(game.field[0][0].cooldown == units[0][1].delay - 4);
    game.fighting = 0;
    game.count[0] = game.count[1] = 1;
    game.field[0][0].position = relaySite(0);
    game.field[1][0].position.u = 500;
    game.field[0][0].cooldown = game.field[1][0].cooldown = 100;
    game.fighting = 1;
    for (int i = 0; i < 30; i++) { game.field[0][0].position = relaySite(0); battle(); }
    assert(game.seals[0] == 1 && !outcome());
    for (int i = 0; i < 30; i++) { game.field[0][0].position = relaySite(0); battle(); }
    assert(game.seals[0] == 1);
    game.count[0] = game.count[1] = 0; tickWave();
    game.count[0] = 1; game.count[1] = 0;
    game.field[0][0].position = relaySite(0);
    game.field[0][0].hp = 100; game.field[0][0].cooldown = 100;
    game.fighting = 1;
    for (int i = 0; i < 30; i++) { game.field[0][0].position = relaySite(0); battle(); }
    assert(game.seals[0] == 2 && outcome() == 1);
    operation(0, 0, 1, 6, KINDS, 31);
    game.count[0] = 3; game.count[1] = 0;
    for (int i = 0; i < 3; i++) {
        game.field[0][i].hp = 10; game.field[0][i].cooldown = 0;
        game.field[0][i].position = building(1, 0);
    }
    game.fighting = 1; battle();
    assert(game.seals[0] == 3 && outcome() == 1);
    operation(0, 0, 1, 6, KINDS, 31);
    game.wave = 5; game.count[0] = game.count[1] = 0; tickWave();
    assert(outcome() == -1);
    operation(0, 0, 1, 7, KINDS, 31);
    int assault=0;
    for (int i=0;i<game.slots[1];i++) assault+=game.roster[1][i].kind==4;
    assert(game.base[1]==48 && assault>0);
    game.count[0] = 1; game.count[1] = 0;
    game.field[0][0].position.u = PULSE_MIN_U;
    game.field[0][0].position.v = 40;
    game.field[0][0].hp = 20; game.field[0][0].cooldown = 100;
    game.tick = PULSE_PERIOD - 1; game.fighting = 1; battle();
    assert(game.field[0][0].hp == 20 - PULSE_DAMAGE);
}
static void requisitionQuotes(void) {
    for (int side = 0; side < 2; side++) {
        newMatch(0, 0);
        game.credits[side] = 100;
        for (int item = 0; item < 2; item++) {
            game.fort[side][item].hp = item ? -3 : 2;
            WorkStats q = workStats(side, item, 0, 0);
            assert(q.now[0] == (item ? 0 : 2));
            assert(q.now[1] == (item ? 0 : workRank(side, item) + item));
            assert(q.now[2] == (item ? 0 : 30 + 8 * item + 4 * workRank(side, item)));
            int cost = price(side, item), before = game.credits[side];
            improve(side, item);
            WorkStats after = workStats(side, item, 0, 0);
            assert(game.credits[side] == before - cost);
            for (int i = 0; i < 3; i++) assert(q.next[i] == after.now[i]);
            while (workRank(side, item) < workLimit(item)) improve(side, item);
            game.fort[side][item].hp = -1;
            q = workStats(side, item, 0, 0);
            for (int i = 0; i < 3; i++) assert(q.now[i] == 0 && q.next[i] == 0);
            before = game.credits[side];
            assert(!strcmp(improve(side, item), "Maximum level"));
            assert(game.credits[side] == before);
        }
        WorkStats relay = workStats(side, 2, 0, 0);
        assert(relay.now[0] == 6 + 2 * game.income[side]);
        assert(!relay.now[1] && !relay.now[2] && !relay.next[1] && !relay.next[2]);
        improve(side, 2);
        assert(workStats(side, 2, 0, 0).now[0] == relay.next[0]);
        if (side == 0) {
            game.count[0] = game.count[1] = 0;
            int before = game.credits[side];
            tickWave();
            assert(game.credits[side] == before + relay.next[0]);
        }
    }
    newMatch(0, 0);
    game.credits[0] = 100;
    for (int item = 3; item <= 4; item++) {
        while (workRank(0, item) < workLimit(item)) {
            Slot chosen = game.roster[0][0];
            WorkStats q = workStats(0, item, chosen.kind, chosen.variant);
            Ratings current = fleetRatings(0, chosen.kind, chosen.variant);
            assert(q.now[0] == current.hull && q.now[1] == current.cycle && q.now[2] == current.shot);
            int before = game.credits[0], cost = price(0, item);
            improve(0, item);
            Ratings after = fleetRatings(0, chosen.kind, chosen.variant);
            assert(game.credits[0] == before - cost);
            assert(q.next[0] == after.hull && q.next[1] == after.cycle && q.next[2] == after.shot);
            assert(game.field[0][0].hp == after.hull);
        }
        WorkStats q = workStats(0, item, 0, 0);
        for (int i = 0; i < 3; i++) assert(q.next[i] == q.now[i]);
    }
    game.tech[0][1] = 20;
    assert(fleetRatings(0, 0, 0).cycle == 6);
    assert(workStats(0, 4, 0, 0).now[1] == 6);
    game.count[0] = game.count[1] = 1;
    game.field[0][0].position.u = 280;
    game.field[0][0].position.v = 40;
    game.field[1][0].position.u = 290;
    game.field[1][0].position.v = 40;
    game.field[0][0].kind = game.field[0][0].variant = 0;
    game.field[0][0].hp = game.field[1][0].hp = 100;
    game.field[0][0].cooldown = 0;
    game.field[1][0].cooldown = 100;
    game.fighting = 1;
    battle();
    assert(game.field[0][0].cooldown == 6);
    newMatch(0, 0);
    Slot original = game.roster[0][0];
    int c = original.column, r = original.row;
    const Slot *from = slotAt(0, c, r);
    assert(from && refitFee(0, from, original.kind, original.variant) == 0);
    assert(refitFee(0, 0, 0, 0) == -1);
    int kind = (original.kind + 1) % KINDS;
    int fee = refitFee(0, from, kind, 1);
    assert(fee == 2 + (unitCost(0, kind, 1) > unitCost(0, original.kind, original.variant) ?
                       unitCost(0, kind, 1) - unitCost(0, original.kind, original.variant) : 0));
    game.credits[0] = fee - 1;
    Match saved = game;
    assert(!strcmp(refit(0, c, r, kind, 1), "Need more requisition"));
    assert(!memcmp(&saved, &game, sizeof game));
    game.credits[0] = fee;
    saved = game;
    assert(!strcmp(refit(0, c, r, kind, 1), "Chassis refitted"));
    Match purchased = game;
    assert(game.credits[0] == 0 && slotAt(0, c, r)->kind == kind && slotAt(0, c, r)->variant == 1);
    game = saved;
    assert(refitFee(0, slotAt(0, c, r), kind, 1) == fee);
    refit(0, c, r, kind, 1);
    assert(!memcmp(&purchased, &game, sizeof game));
    game.credits[0] = 0;
    saved = game;
    assert(!strcmp(improve(0, 3), "Need more requisition"));
    assert(!memcmp(&saved, &game, sizeof game));
}
static void fieldCommand(void) {
    newMatch(0, 0);
    game.credits[0] = 100;
    assert(footprint(0, 2).u == 2 && footprint(0, 2).v == 2);
    assert(!fitsCell(0, 7, 9, 2));
    assert(!strcmp(recruit(0, 4, 4, 2, 0), "Formation reinforced"));
    assert(slotAt(0, 5, 5) == slotAt(0, 4, 4));
    assert(!fitsCell(0, 5, 5, 0));
    assert(!fitsMove(0, 5, 5, 7, 9));
    assert(fitsMove(0, 5, 5, 6, 7));
    Match before = game;
    assert(!strcmp(relocate(0, 5, 5, 7, 9), "Position occupied"));
    assert(!memcmp(&before, &game, sizeof game));
    game.credits[0] = 0;
    before = game;
    assert(!strcmp(recruit(0, 0, 8, 0, 0), "Need more requisition"));
    assert(!memcmp(&before, &game, sizeof game));
    game.fighting = 1;
    Point target = {310, 150};
    fieldOrder(-1, target);
    assert(game.orderU[0] && game.orderU[1]);
    assert(game.orderV[0] >= 0 && game.orderV[0] <= FIELD_WIDTH);
    assert(game.orderU[0] != game.orderU[1]);
    before = game;
    for (int i = 0; i < 60; i++) battle();
    Match after = game;
    game = before;
    for (int i = 0; i < 60; i++) battle();
    assert(!memcmp(&after, &game, sizeof game));
    fieldRelease(-1);
    assert(!game.orderU[0] && !game.orderU[1]);
    operation(0, 0, 0, 0, KINDS, 31);
    game.fighting = 1;
    fieldOrder(-1, target);
    assert(!game.orderU[0]);
    newMatch(0,0); game.fighting=1;
    Vehicle *unit=&game.field[0][0];
    Point post={unit->position.u-5,unit->position.v+14};
    fieldOrder(0,post);
    for (int i=0;i<25;i++) battle();
    assert(unit->position.u==post.u && unit->position.v==post.v);
    fieldRelease(0); battle();
    assert(unit->position.u>post.u);

    newMatch(0, 0);
    game.slots[0] = 20;
    game.count[0] = 20;
    for (int i = 0; i < 20; i++) {
        Slot *p = &game.roster[0][i];
        p->column = i % 4; p->row = i / 4; p->kind = 2; p->variant = 0;
        game.field[0][i].position = (Point){54 + 16 * p->column, 8 + 16 * p->row};
        game.field[0][i].hp = 7;
    }
    game.tick = 123;
    restoreFormation(1);
    assert(game.slots[0] == 20 && game.tick == 123);
    for (int i = 0; i < 20; i++) {
        Slot *p = &game.roster[0][i];
        assert(p->column == 2 * (i % 4) && p->row == 2 * (i / 4));
        assert(slotAt(0, p->column + 1, p->row + 1) == p);
        assert(game.field[0][i].hp == 7);
    }
    /* A planning v4 from the earlier apron keeps its purchases and lines
       up with the new bays. A live v4 must never be snapped to those bays. */
    newMatch(2,2);
    Match aligned=game;
    for (int s=0;s<2;s++) for (int i=0;i<game.count[s];i++) {
        game.field[s][i].position.u+=s?26:-26;
        game.field[s][i].aim=game.field[s][i].position;
    }
    restoreFormation(0);
    assert(!memcmp(&game,&aligned,sizeof game));
    game.fighting=1; game.field[0][0].position=(Point){345,49};
    fieldOrder(0,(Point){410,56}); aligned=game;
    restoreFormation(0);
    assert(!memcmp(&game,&aligned,sizeof game));
}

static void contactScreen(void) {
    newMatch(0, 1);
    game.count[0] = 1; game.count[1] = 2;
    Vehicle *melee = &game.field[0][0], *front = &game.field[1][0], *back = &game.field[1][1];
    memset(melee, 0, sizeof *melee); memset(front, 0, sizeof *front); memset(back, 0, sizeof *back);
    melee->kind = 4; melee->hp = 100; melee->position = (Point){280, 88};
    front->kind = 0; front->hp = 100; front->position = (Point){288, 88};
    back->kind = 2; back->hp = 100; back->position = (Point){296, 88};
    front->cooldown = back->cooldown = 100;
    game.fighting = 1;
    Match copy = game;
    battle();
    assert(front->hp == 95 && back->hp == 100);
    Match result = game;
    game = copy; battle();
    assert(!memcmp(&result, &game, sizeof game));
    assert(isMelee(0, 4) && isMelee(1, 4) && isMelee(2, 4));
    /* A long heavy hull on the same line is reachable before a light hull.
       Both snapshots get the same fleet, weapon, center and cooldown. */
    game=copy; game.count[1]=1; front->position.u=296; front->kind=2;
    battle(); assert(front->hp<100);
    game=copy; game.count[1]=1; front->position.u=296;
    battle(); assert(front->hp==100);
}


static void adaptiveShopping(void) {
    for (int side = 0; side < 2; side++) for (int threat = 0; threat < 3; threat++) {
        int enemy = 1 - side;
        operation(side ? 0 : 1, 0, side ? 1 : 0, -1, KINDS, 31);
        game.slots[side] = 3;
        game.roster[side][0] = (Slot){0, 0, 0, 0};
        game.roster[side][1] = (Slot){0, 2, 0, 0};
        game.roster[side][2] = (Slot){0, 4, 3, 0};
        game.slots[enemy] = 2;
        game.roster[enemy][0] = (Slot){0, 0, threat == 0 ? 0 : threat == 1 ? 1 : 2, 0};
        game.roster[enemy][1] = (Slot){0, 2, threat == 0 ? 0 : threat == 1 ? 1 : 2, 0};
        game.credits[side] = 20;
        Match saved = game, expected;
        skirmishShop(side);
        assert(game.slots[side]>3 && game.credits[side]<unitCost(1,0,0));
        Slot choice = game.roster[side][3];
        if (threat == 0) assert(choice.kind == 1 && !choice.variant);
        if (threat == 1) assert(choice.kind == 2 && !choice.variant);
        if (threat == 2) assert(choice.kind == 2 && choice.variant);
        expected = game;
        game = saved;
        skirmishShop(side);
        assert(!memcmp(&game, &expected, sizeof game));
        if (threat != 0) {
            game = saved;
            game.roster[side][3] = (Slot){0, 6, 2, 0};
            game.slots[side] = 4;
            skirmishShop(side);
            assert(game.slots[side]>4 && game.roster[side][4].kind==4);
            assert(game.roster[side][4].variant == (threat == 1));
        }
        game = saved;
        game.credits[side] = 0;
        skirmishShop(side);
        assert(game.slots[side] == 3 && game.credits[side] == 0);
    }
}

static void broodBombard(void) {
    for (int kit=0;kit<2;kit++) {
        operation(2,1,0,-1,KINDS,31);
        game.count[0]=1;game.count[1]=2;
        Vehicle *gun=&game.field[0][0],*enemy=game.field[1];
        gun->kind=2;gun->variant=kit;gun->hp=6;gun->position=(Point){300,80};
        for (int j=0;j<2;j++) {
            enemy[j].hp=40;enemy[j].cooldown=1000;
            enemy[j].position=(Point){308,80+j*5};
        }
        game.fighting=1;battle();
        assert(enemy[0].hp<40 && enemy[1].hp<40);
        if (!kit) { assert(gun->hp<=0);continue; }
        assert(gun->hp>0);
        int hull=enemy[0].hp+enemy[1].hp;
        for (int t=0;t<80 && gun->volleys<2;t++) battle();
        assert(gun->volleys==2 && enemy[0].hp+enemy[1].hp<hull);
    }
}

int main(void) {
    clearApproach();
    spreadRadius();
    broodBombard();
    testCampaign();
    testTactics();
    adaptiveShopping();
    fieldCommand();
    contactScreen();
    requisitionQuotes();
    expansionCombat();
    expansionWorksAndGoals();
    choirFlagship();
    setupAndTerrain();
    missionGoals();
    survivalDestroyedCore();
    terrainCombat();
    denseRoster();
    relay();
    freeOpening();
    stormfront();
    overtime();
    denseFullSkirmish();
    fullOperations();
    economy();
    structureLayout();
    structures();
    breachOrder();
    for (int a = 0; a < 3; a++)
        for (int b = a + 1; b < 3; b++) {
            int score[3] = {0};
            for (int i = 0; i < 60; i++)
                skirmish(a, b, score);
            printf("%s / %s: %d / %d / %d tied waves\n", factions[a], factions[b], score[0],
                   score[1], score[2]);
        }
    puts("Economy, defense bounties, HQ outcomes and deterministic combat passed.");
    return 0;
}
