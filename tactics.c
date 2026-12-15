#include "tactics.h"

struct TacState tac;
/* Gates describe the actual shoulders as well as the plotted route. */
const TacGate tacGates[3][3][2] = {
    {{{160,230,0,43,0},{470,550,36,79,0}},{{190,250,30,73,0},{470,560,4,47,0}},{{160,230,29,50,1},{495,575,0,43,0}}},
    {{{180,250,2,45,0},{475,555,34,77,0}},{{170,250,34,77,0},{470,580,2,45,0}},{{190,270,4,47,0},{510,590,29,50,1}}},
    {{{155,225,32,75,0},{475,555,4,47,0}},{{175,250,29,50,1},{485,570,29,50,1}},{{175,245,30,73,0},{500,590,2,45,0}}}
};
const Point tacRoutes[3][3][3] = {
    {{{310,22},{620,60},{970,40}},{{320,55},{650,20},{970,35}},{{300,60},{650,22},{970,45}}},
    {{{320,22},{640,58},{970,35}},{{710,58},{360,22},{90,45}},{{330,22},{670,58},{970,40}}},
    {{{650,22},{100,40},{970,40}},{{330,20},{670,60},{970,35}},{{310,55},{660,22},{970,45}}}
};
static const unsigned char squad[3][3][3] = {
    {{1,2,4}, {2,4,1}, {4,1,2}},
    {{4,1,2}, {1,2,4}, {2,4,1}},
    {{4,1,3}, {1,4,3}, {4,3,1}}
};

static int absval(int n) { return n < 0 ? -n : n; }
static int distance(Point a, Point b) {
    int u = a.u - b.u, v = a.v - b.v;
    return u * u + v * v;
}
/* Escort cargo plating also reinforces the rest of its escort squad. */
static int tacHull(int side, int index) {
    Vehicle *v = &game.field[side][index];
    int hull = fleetRatings(side, v->kind, v->variant).hull;
    if (!side && game.race[0] == 0 && tac.chapter == 1) hull += index == 2 ? 8 : 3;
    return hull;
}
static int direction(int u, int v) {
    if (absval(u) > 2 * absval(v)) return u > 0 ? 0 : 4;
    if (absval(v) > 2 * absval(u)) return v > 0 ? 2 : 6;
    return u >= 0 ? (v >= 0 ? 1 : 7) : (v >= 0 ? 3 : 5);
}
static int floorAt(Point p) {
    const TacGate *g = tacGates[game.race[0]][tac.chapter];
    if (p.u < 0 || p.u >= TAC_LENGTH || p.v < 0 || p.v >= WIDTH) return 0;
    for (int i = 0; i < 2; i++)
        if (p.u >= g[i].u0 && p.u <= g[i].u1 &&
            (g[i].split ? (p.v >= g[i].lo && p.v <= g[i].hi) :
                          (p.v < g[i].lo || p.v > g[i].hi))) return 0;
    return 1;
}
static Point waypoint(Point from, Point goal) {
    const TacGate *g = tacGates[game.race[0]][tac.chapter];
    int forward = goal.u > from.u;
    for (int n = 0; n < 2; n++) {
        int i = forward ? n : 1 - n;
        if (goal.u >= g[i].u0 && goal.u <= g[i].u1) {
            if (g[i].split && goal.v >= g[i].lo && goal.v <= g[i].hi)
                goal.v = absval(from.v - (g[i].lo - 1)) <= absval(from.v - (g[i].hi + 1)) ?
                    g[i].lo - 1 : g[i].hi + 1;
            else if (!g[i].split) {
                if (goal.v < g[i].lo) goal.v = g[i].lo;
                if (goal.v > g[i].hi) goal.v = g[i].hi;
            }
        }
        if (g[i].split && from.u >= g[i].u0 && from.u <= g[i].u1 &&
            goal.u >= g[i].u0 && goal.u <= g[i].u1 &&
            ((from.v < g[i].lo && goal.v > g[i].hi) ||
             (from.v > g[i].hi && goal.v < g[i].lo))) {
            Point exit;
            exit.u = from.u - g[i].u0 <= g[i].u1 - from.u ? g[i].u0 - 1 : g[i].u1 + 1;
            exit.v = from.v;
            return exit;
        }
        if ((forward && from.u <= g[i].u1 && goal.u >= g[i].u0) ||
            (!forward && from.u >= g[i].u0 && goal.u <= g[i].u1)) {
            Point p;
            p.u = forward ? g[i].u1 + 1 : g[i].u0 - 1;
            p.v = g[i].split ? (from.v <= (g[i].lo + g[i].hi) / 2 ?
                (g[i].lo - 1) / 2 : (g[i].hi + WIDTH) / 2) :
                (g[i].lo + g[i].hi) / 2;
            if ((forward && goal.u <= g[i].u1) || (!forward && goal.u >= g[i].u0)) {
                p.u = goal.u;
                p.v = goal.v;
            }
            if (from.u < g[i].u0 || from.u > g[i].u1) {
                if (absval(from.v - p.v) > 2) p.u = forward ? g[i].u0 - 1 : g[i].u1 + 1;
            }
            return p;
        }
    }
    return goal;
}
Point tacOrderPoint(void) {
    return waypoint(game.field[0][tac.lead].position, tac.site);
}
static void move(Vehicle *v, int du, int dv) {
    Point p = v->position, q;
    if (du || dv) v->facing = direction(du, dv);
    q.u = p.u + (du > 0) - (du < 0);
    q.v = p.v + (dv > 0) - (dv < 0);
    if (floorAt(q)) v->position = q;
    else {
        q.u = p.u;
        if (floorAt(q)) v->position = q;
        else { q.u = p.u + (du > 0) - (du < 0); q.v = p.v; if (floorAt(q)) v->position = q; }
    }
}
static void publish(void) {
    int race = game.race[0];
    tac.site = tacRoutes[race][tac.chapter][tac.stage < 2 ? tac.stage : 2];
    if (race == 2 && tac.chapter == 1 && tac.stage < 2) {
        int first = tac.stage * 2;
        if (first < game.count[1] && game.field[1][first].hp > 0)
            tac.site = game.field[1][first].position;
        else if (first + 1 < game.count[1] && game.field[1][first + 1].hp > 0)
            tac.site = game.field[1][first + 1].position;
    }
}
void tacStart(int race, int chapter) {
    struct TacState initial = {0};
    tac = initial;
    tac.chapter = chapter;
    operation(race, (race + chapter) % 3, (race + 1 + chapter % 2) % 3, -2, KINDS, 0);
    game.count[0] = TAC_ALLIES;
    game.count[1] = TAC_ENEMIES;
    game.fighting = 1;
    for (int s = 0; s < 2; s++) {
        for (int i = 0; i < MAX_UNITS; i++) pursuing[s][i] = 0;
        for (int i = 0; i < game.count[s]; i++) {
            Vehicle v = {0};
            v.kind = s ? ((i + chapter) % 2) : squad[race][chapter][i];
            if (s) {
                Point p = tacRoutes[race][chapter][i / 2];
                v.position.u = p.u + (race == 0 && chapter == 2 && i < 4 && !(i & 1) ? 0 : 25 + (i % 2) * 24);
                v.position.v = p.v + (race == 0 && chapter == 2 && i < 4 && !(i & 1) ? 0 : (i % 2 ? 12 : -12));
                if (v.position.v < 0) v.position.v = 0;
                if (v.position.v >= WIDTH) v.position.v = WIDTH - 1;
                v.facing = 4;
                v.cooldown = 30 + (i % 2) * 20;
            } else {
                v.position.u = race == 1 && chapter == 1 ? 1020 + i * 8 : 35 - i * 8;
                v.position.v = 40 + (i - 1) * 10;
                if (race == 1 && chapter == 1) v.facing = 4;
            }
            game.field[s][i] = v;
            game.field[s][i].hp = tacHull(s, i);
            if (s && race == 0 && chapter == 2 && i < 4 && !(i & 1)) game.field[s][i].hp += 8;
            game.field[s][i].aim = v.position;
        }
    }
    publish();
}
int tacStep(int du, int dv, int switchLead, int burst) {
    int damage[2][TAC_ENEMIES] = {{0}};
    int lead, alive = 0, fired = 0;
    if (game.result || !game.fighting) { publish(); return game.result; }
    /* Expedition fields are bounded independently of the normal-match roster. */
    if (game.count[0] < 1 || game.count[0] > TAC_ALLIES ||
        game.count[1] < 0 || game.count[1] > TAC_ENEMIES ||
        tac.lead < 0 || tac.lead >= game.count[0] ||
        (game.race[0] == 0 && tac.chapter == 1 && game.count[0] != TAC_ALLIES)) {
        game.result = -1;
        game.fighting = 0;
        publish();
        return -1;
    }
    game.tick++;
    lead = tac.lead;
    if (switchLead || game.field[0][lead].hp <= 0) {
        int i = lead;
        for (int n = 0; n < game.count[0]; n++) {
            if (++i == game.count[0]) i = 0;
            if (game.field[0][i].hp > 0) { lead = i; break; }
        }
    }
    tac.lead = lead;
    if (tac.pulse > 0) tac.pulse--;
    if (burst && !tac.pulse && game.field[0][lead].hp > 0) {
        Point p = game.field[0][lead].position;
        fired = 1;
        tac.pulse = 240;
        if (game.race[0] == 2) {
            for (int i = 0; i < game.count[1]; i++)
                if (game.field[1][i].hp > 0 && distance(p, game.field[1][i].position) <= 55 * 55)
                    damage[1][i] += 4;
        } else {
            for (int i = 0; i < game.count[0]; i++) {
                Vehicle *v = &game.field[0][i];
                if (v->hp <= 0 || distance(p, v->position) > 55 * 55) continue;
                if (game.race[0] == 0) {
                    int maxhp = tacHull(0, i);
                    v->hp += 3;
                    if (v->hp > maxhp) v->hp = maxhp;
                } else {
                    v->shield += 4;
                    if (v->shield > 8) v->shield = 8;
                }
            }
        }
    }
    /* All targeting and attacks use the pre-movement, pre-damage positions. */
    for (int s = 0; s < 2; s++) for (int i = 0; i < game.count[s]; i++) {
        Vehicle *v = &game.field[s][i];
        int target = -1, best = 0;
        pursuing[s][i] = 0;
        if (v->flash > 0) v->flash--;
        if (v->hp <= 0) continue;
        if (v->cooldown > 0) v->cooldown--;
        if (v->cooldown) continue;
        for (int j = 0; j < game.count[1-s]; j++) {
            Vehicle *enemy = &game.field[1-s][j];
            int d;
            if (enemy->hp <= 0) continue;
            d = distance(v->position, enemy->position);
            if (target < 0 || d < best) { target = j; best = d; }
        }
        if (target >= 0) {
            Ratings r = fleetRatings(s, v->kind, v->variant);
            if (best <= r.reach * r.reach) {
                Vehicle *enemy = &game.field[1-s][target];
                v->aim = enemy->position;
                v->flash = 6;
                v->volleys++;
                v->cooldown = r.cycle * (s ? 5 : 1);
                damage[1-s][target] += r.shot;
            }
        }
    }
    /* A nearby living escort lets a support craft tend the formation, including
       itself. Isolated support cannot out-heal an undefended attack forever. */
    if (!(game.tick % 60)) for (int i = 0; i < game.count[0]; i++) {
        Vehicle *support = &game.field[0][i];
        int accompanied = 0;
        if (support->hp <= 0 || support->kind != 3) continue;
        for (int j = 0; j < game.count[0]; j++)
            if (j != i && game.field[0][j].hp > 0 &&
                distance(support->position, game.field[0][j].position) <= 32 * 32)
                accompanied = 1;
        if (!accompanied) continue;
        for (int j = 0; j < game.count[0]; j++) {
            Vehicle *ally = &game.field[0][j];
            if (ally->hp > 0 && ally->hp < tacHull(0, j) &&
                distance(support->position, ally->position) <= 32 * 32)
                ally->hp++;
        }
    }
    for (int s = 0; s < 2; s++) for (int i = 0; i < game.count[s]; i++) {
        Vehicle *v = &game.field[s][i];
        int hit, absorbed;
        if (v->hp <= 0) continue;
        hit = damage[s][i];
        if (s == 1 && game.race[0] == 0 && tac.chapter == 2 && i == 2 && tac.stage == 0) hit = 0;
        absorbed = v->shield < hit ? v->shield : hit;
        v->shield -= absorbed;
        v->hp -= hit - absorbed;
    }
    for (int i = 0; i < game.count[0]; i++) if (game.field[0][i].hp > 0) alive++;
    if (!alive || (game.race[0] == 0 && tac.chapter == 1 && game.field[0][2].hp <= 0) ||
        (game.race[0] == 1 && tac.chapter == 0 && tac.stage < 2 && alive < 2)) {
        game.result = -1; game.fighting = 0; publish(); return -1;
    }
    if (game.field[0][lead].hp <= 0) {
        for (lead = 0; lead < game.count[0] && game.field[0][lead].hp <= 0; lead++);
        tac.lead = lead;
    }
    for (int s = 0; s < 2; s++) for (int i = 0; i < game.count[s]; i++) {
        Vehicle *v = &game.field[s][i], *leader = &game.field[0][lead];
        Point before = v->position;
        if (v->hp <= 0) continue;
        if (!s && i == lead) {
            if (game.race[0] != 0 || tac.chapter != 1 || i != 2 || !(game.tick & 1)) move(v, du, dv);
            pursuing[s][i] = v->position.u != before.u || v->position.v != before.v;
        } else if (!s && (game.race[0] != 0 || tac.chapter != 1 || i != 2 || !(game.tick & 1))) {
            int rear = game.race[0] == 0 && tac.chapter == 1 && lead != 2 ? i == 2 : (i < lead ? i : i - 1) == 0;
            Point goal = leader->position;
            int stepU, stepV;
            goal.u += rear ? -17 : 12;
            goal.v += rear ? 12 : -16;
            if (goal.u < 0) goal.u = 0;
            if (goal.u >= TAC_LENGTH) goal.u = TAC_LENGTH - 1;
            if (goal.v < 0) goal.v = 0;
            if (goal.v >= WIDTH) goal.v = WIDTH - 1;
            goal = waypoint(v->position, goal);
            stepU = goal.u - v->position.u;
            stepV = goal.v - v->position.v;
            /* A waypoint can be exactly one step beyond a blocked shoulder.
               A formation deadband there strands the courier on the lip. */
            if (stepU || stepV) {
                move(v,stepU,stepV);
                pursuing[s][i]=v->position.u!=before.u || v->position.v!=before.v;
            }
        } else if (s && !(game.race[0] == 0 && tac.chapter == 2 && i < 4 && !(i & 1)) &&
                   !(game.tick & 1) && distance(v->position, leader->position) < 110 * 110) {
            int target = -1, best = 0;
            for (int j = 0; j < game.count[0]; j++) if (game.field[0][j].hp > 0) {
                int d = distance(v->position, game.field[0][j].position);
                if (target < 0 || d < best) { target = j; best = d; }
            }
            if (target >= 0) {
                Ratings r = fleetRatings(s, v->kind, v->variant);
                if (best > r.reach * r.reach) {
                    Point p = waypoint(v->position, game.field[0][target].position);
                    pursuing[s][i] = 1;
                    move(v, p.u - v->position.u, p.v - v->position.v);
                }
            }
        } else if (s && game.race[0] == 2 && tac.chapter == 1 && i < 4 && !(game.tick & 1)) {
            Point home = tacRoutes[2][1][i / 2];
            int patrol = (game.tick / 100) & 1 ? -1 : 1;
            if (v->position.u < home.u - 35) patrol = 1;
            if (v->position.u > home.u + 70) patrol = -1;
            move(v, patrol, 0);
        }
        if (v->position.u == before.u && v->position.v == before.v && v->flash == 6) {
            int aimU = v->aim.u - before.u, aimV = v->aim.v - before.v;
            if (aimU || aimV) v->facing = direction(aimU, aimV);
        }
    }
    if (tac.stage < 2) {
        int race = game.race[0], chapter = tac.chapter, complete = 0;
        Point p = tacRoutes[race][chapter][tac.stage];
        Point leader = game.field[0][lead].position;
        int near = distance(leader, p) <= 24 * 24;
        if (race == 0 && chapter == 2) {
            Vehicle *emitter = &game.field[1][tac.stage * 2];
            int maxhp = fleetRatings(1, emitter->kind, emitter->variant).hull + 8;
            complete = emitter->hp <= 0;
            tac.charge = 100 * (maxhp - (emitter->hp > 0 ? emitter->hp : 0)) / maxhp;
        } else if ((race == 0 && chapter == 0) || (race == 2 && chapter == 2)) {
            complete = near && fired;
        } else if (race == 2 && chapter == 1) {
            int first = tac.stage * 2;
            complete = first + 1 < game.count[1] &&
                game.field[1][first].hp <= 0 && game.field[1][first + 1].hp <= 0;
        } else {
            int active = near;
            if (race == 0 && chapter == 1)
                active = distance(game.field[0][2].position, p) <= 24 * 24;
            if (race == 1 && chapter == 0) {
                int present = 0;
                for (int i = 0; i < game.count[0]; i++)
                    if (game.field[0][i].hp > 0 && distance(game.field[0][i].position, p) <= 24 * 24) present++;
                active = present >= 2;
            }
            if (race == 1 && chapter == 1)
                active = near && (game.tick % 240 < 120 || game.field[0][lead].shield > 0);
            if (race == 1 && chapter == 2) {
                int first = tac.stage * 2;
                active = near && first + 1 < game.count[1] &&
                    game.field[1][first].hp <= 0 && game.field[1][first + 1].hp <= 0;
            }
            if (active) { if (++tac.charge >= 60) complete = 1; }
            else tac.charge = 0;
        }
        if (complete) { tac.stage++; tac.charge = 0; }
    } else if (distance(game.field[0][game.race[0] == 0 && tac.chapter == 1 ? 2 : lead].position,
                        tacRoutes[game.race[0]][tac.chapter][2]) <= 24 * 24) {
        game.result = 1;
        game.fighting = 0;
    }
    publish();
    return game.result;
}
