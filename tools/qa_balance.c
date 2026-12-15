/*
 * Full-skirmish balance study, one CSV row per match.
 *
 *   cl /nologo /O2 /std:c11 /I. tools\qa_balance.c battle.c tactics.c /Febuild\qa_balance.exe
 *   build\qa_balance.exe as-played 3 > build\qa_as_played.csv
 *   build\qa_balance.exe paired 3 > build\qa_paired.csv
 *
 * As-played uses newMatch, including the CPU's real first muster and its
 * home terrain. Paired drafts give each fleet the same 16-credit allowance
 * and apply each assigned doctrine at every subsequent planning phase.
 * Combat, hulls, relay pay, fort bounties, income and deployment are the
 * same simulation. Neither fleet issues manual field orders.
 *
 * Each doctrine mixes every arm but weights it differently. Kind 0 is the
 * light screen, 1 the line, 2 the reach/burst arm, 3 support and 4 assault.
 * Choir alternates sacrificial burst and a slower repeating Bombard kit;
 * labels describe the shopping emphasis, not equivalent unit roles or a
 * guarantee of all five arms in a 16-credit opening.
 * No synthetic RNG is used: samples are different deterministic placement
 * scans, paired across sides and matchups, not independent random trials.
 * Starting layouts and final compositions are emitted so that actual threats
 * and alternative responses can be inspected instead of assumed from labels.
 *
 * Stormfront includes mirror matches and tracks both relay scores.
 * storm-paired removes the adaptive shop and compares all three doctrines
 * at a shared 16-credit opening with both sides and all seven placements.
 * Ordinary match results are core outcomes only; tick/wave limits are stalls, never
 * draws. Wave lengths include the terminal partial wave. A copied-match
 * continuation is compared in the opening of every match.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../battle.h"

#define DOCTRINES 3
#define MAX_WAVES 48
#define MAX_TICKS 8000
#define MAX_SAMPLES 7
#define EXTRA_SAMPLES 18
static int alternate;

static const char *doctrine_name[] = {"line","reach_burst","assault_support","eel_screen","stag_wing"};
static const int weights[][KINDS] = {
    {2,4,2,1,1}, {2,1,4,1,1}, {2,1,1,3,4},
    {4,8,1,1,1}, {1,4,1,2,7}
};

/* Scan all cells in a permutation; offset changes the deployment, not combat. */
static int place(int side, int kind, int sample, int *col, int *row) {
    static const int origin[MAX_SAMPLES]={0,27,58,44,13,35,71};
    /* Separate starting cells and six coprime strides challenge the
       purchasing plans outside the original placement family. */
    static const int extra[EXTRA_SAMPLES]={3,8,11,14,19,22,26,30,37,41,48,50,57,61,66,69,73,78};
    static const int strides[6]={7,11,17,21,29,33};
    int start=alternate?extra[sample]:origin[sample];
    int stride=alternate?strides[sample%6]:13;
    for (int i = 0; i < COLUMNS * ROWS; ++i) {
        int n = (start + stride * i) % (COLUMNS * ROWS);
        int c=n%COLUMNS,r=n/COLUMNS;
        if (fitsCell(side, c, r, kind)) {
            *col = c;
            *row = r;
            return 1;
        }
    }
    return 0;
}

/* Select the least represented arm relative to its doctrine weight. */
static void shop(int side, int doctrine, int sample) {
    while (game.slots[side] < CAPACITY) {
        int count[KINDS] = {0}, best = -1, best_c = 0, best_r = 0;
        for (int i = 0; i < game.slots[side]; ++i)
            ++count[game.roster[side][i].kind];
        for (int k = 0; k < KINDS; ++k) {
            int c, r;
            if (!place(side,k,sample,&c,&r)) continue;
            if (best < 0 || (count[k] + 1) * weights[doctrine][best] <
                            (count[best] + 1) * weights[doctrine][k]) {
                best = k;
                best_c = c;
                best_r = r;
            }
        }
        /* Saving is legal. Replacing every unaffordable Lance or Ram with
           a cheap hull every wave makes the supposed doctrine disappear. */
        if (best<0 || unitCost(game.race[side],best,0)>game.credits[side]) break;
        /* Some specialist kits, priced normally; no forced free variants. */
        int variant = (count[best] + doctrine) % 2 == 1 &&
                      unitCost(game.race[side], best, 1) <= game.credits[side];
        int old_slots = game.slots[side];
        recruit(side, best_c, best_r, best, variant);
        if (game.slots[side] != old_slots + 1) {
            fprintf(stderr, "Unexpected recruit failure, side %d kind %d\n", side, best);
            exit(1);
        }
    }
}

static void layout(const Slot *slots, int count) {
    for (int i = 0; i < count; ++i) {
        if (i) putchar('|');
        printf("%d:%d:%d:%d", slots[i].kind, slots[i].variant,
               slots[i].column, slots[i].row);
    }
}

static void composition(int side) {
    int count[KINDS] = {0}, kits[KINDS] = {0};
    for (int i = 0; i < game.slots[side]; ++i) {
        Slot *p = &game.roster[side][i];
        ++count[p->kind];
        kits[p->kind] += p->variant;
    }
    for (int k = 0; k < KINDS; ++k) {
        if (k) putchar('|');
        printf("%d:%d", count[k], kits[k]);
    }
}

/* Optional host-only crowding probe. Sample one in 32 combat ticks.
   Count bodies with a friendly foot <8px across and <5px down on the
   flat 2:1 projection. Height relief, masks and draw order are deliberately
   excluded. Use formation_proof.py to measure the real on-screen pixels. */
#ifdef QA_SPACING
static unsigned long samplesByZone[2],nearFoot[2];
static void measureSpacing(void) {
    for (int s=0;s<2;s++) for (int i=0;i<game.count[s];i++) {
        const Vehicle *v=&game.field[s][i];
        if (v->hp<=0) continue;
        int close=-1;
        for (int j=0;j<game.count[1-s];j++) {
            const Vehicle *other=&game.field[1-s][j];
            if (other->hp<=0) continue;
            int du=v->position.u-other->position.u,dv=v->position.v-other->position.v;
            close=du*du+dv*dv<=64*64;
            if (close) break;
        }
        if (close<0) continue;
        samplesByZone[close]++;
        for (int j=0;j<game.count[s];j++) {
            const Vehicle *other=&game.field[s][j];
            if (i==j || other->hp<=0) continue;
            int du=v->position.u-other->position.u,dv=v->position.v-other->position.v;
            if (abs(du-dv)<8 && abs(du+dv)<10) {
                nearFoot[close]++;
                break;
            }
        }
    }
}
#endif

static int doctrines[2],placement,storm;
static void draft(void) {
    shop(0,doctrines[0],placement);
    shop(1,doctrines[1],placement);
}
static void study(int a, int b, int locale, int da, int db, int sample, int paired) {
    int durations[MAX_WAVES], wave_count = 0, total_ticks = 0;
    const char *status = "wave_limit";
    Slot initial[2][CAPACITY];
    int initial_count[2], initial_credits[2];

    if (paired) {
        operation(a,locale,b,-1,KINDS,31);
        if (storm) game.seals[0]=game.seals[1]=1;
        for (int s=0;s<2;s++) {
            game.slots[s]=game.count[s]=0;
            game.credits[s]=16;
        }
        doctrines[0]=da;doctrines[1]=db;placement=sample;
        draft();
    } else {
        if (storm) newStorm(a,locale,b); else newMatch(a,locale);
        shop(0,da,sample);
    }
    for (int s = 0; s < 2; ++s) {
        initial_count[s] = game.slots[s];
        initial_credits[s] = game.credits[s];
        memcpy(initial[s], game.roster[s], sizeof initial[s]);
    }

    while (wave_count < MAX_WAVES && !outcome()) {
        int ticks = 0;
        game.fighting = 1;
        /* Exercise continuation from an actual deployed Match, not an RNG seed. */
        if (!wave_count) {
            Match saved = game, expected;
            for (int i = 0; i < 30 && game.fighting; ++i) battle();
            expected = game;
            game = saved;
            for (int i = 0; i < 30 && game.fighting; ++i) battle();
            if (memcmp(&game, &expected, sizeof game)) {
                fprintf(stderr, "Non-deterministic continuation: %d/%d terrain %d doctrine %d sample %d\n",
                        a, b, locale, da, sample);
                exit(1);
            }
            game = saved;
        }
        while (game.fighting && ticks < MAX_TICKS) {
            if (paired) battleWithProcurement(draft);
            else battle();
            ++ticks;
#ifdef QA_SPACING
            if (game.fighting && (ticks&31)==8) measureSpacing();
#endif
        }
        durations[wave_count++] = ticks;
        total_ticks += ticks;
        if (outcome()) {
            status = outcome() == 1 ? "side0_win" : outcome() == -1 ? "side1_win" : "draw";
            break;
        }
        if (game.fighting) {
            status = "tick_limit";
            break;
        }
        if (!paired && wave_count < MAX_WAVES) shop(0,da,sample);
    }

    printf("%d,%d,%d,%s,%s,%d,%s,%d,%d,", a, b, locale,
           doctrine_name[da], paired ? doctrine_name[db] : "cpu", sample, status, wave_count, total_ticks);
    for (int i = 0; i < wave_count; ++i) printf("%s%d", i ? "|" : "", durations[i]);
    printf(",%d,%d,%d,%d,", game.base[0], game.base[1], initial_credits[0], initial_credits[1]);
    layout(initial[0], initial_count[0]);
    putchar(',');
    layout(initial[1], initial_count[1]);
    putchar(',');
    composition(0);
    putchar(',');
    composition(1);
    printf(",%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d",
           game.credits[0], game.credits[1], game.income[0], game.income[1],
           game.tech[0][0], game.tech[1][0], game.tech[0][1], game.tech[1][1],
           game.fort[0][0].level, game.fort[1][0].level,
           game.fort[0][1].level, game.fort[1][1].level);
    if (storm) printf(",%d,%d",game.seals[0]-1,game.seals[1]-1);
    putchar('\n');
}

int main(int argc, char **argv) {
    int samples = 3, mode;
    if (argc < 2 || argc > 3) {
        fprintf(stderr, "Usage: qa_balance {as-played|paired|court-line|storm|storm-paired} [deployment_samples: 1-%d | --alternate]\n", MAX_SAMPLES);
        return 2;
    }
    if (!strcmp(argv[1], "as-played")) mode = 0;
    else if (!strcmp(argv[1],"storm")) { storm=1; mode=0; }
    else if (!strcmp(argv[1],"storm-paired")) { storm=1; mode=1; }
    else if (!strcmp(argv[1], "paired")) mode = 1;
    else if (!strcmp(argv[1],"court-line")) mode=2;
    else {
        fprintf(stderr, "Unknown experiment mode: %s\n", argv[1]);
        return 2;
    }
    if (argc == 3 && !strcmp(argv[2],"--alternate")) {
        alternate=1;
        samples=EXTRA_SAMPLES;
    } else if (argc == 3) {
        char *end;
        long n = strtol(argv[2], &end, 10);
        if (!argv[2][0] || *end || n < 1 || n > MAX_SAMPLES) {
            fprintf(stderr, "deployment_samples must be 1-%d\n", MAX_SAMPLES);
            return 2;
        }
        samples = (int)n;
    }
    printf("race0,race1,terrain,doctrine0,doctrine1,sample,result,waves,total_ticks,wave_ticks,core0,core1,opening_credits0,opening_credits1,opening_layout0,opening_layout1,final_composition0,final_composition1,credits0,credits1,income0,income1,hull0,hull1,cycle0,cycle1,fort0_level0,fort0_level1,fort1_level0,fort1_level1%s\n",storm?",locks0,locks1":"");
    /* Probe the hardest aggregate threat without adding specialist picks to
       the all-fleet matrix or counting its games as an independent sample. */
    if (mode==2) {
        for (int locale=0;locale<3;locale++) for (int d=3;d<=4;d++)
            for (int s=0;s<samples;s++) {
                study(2,1,locale,d,0,s,1);
                study(1,2,locale,0,d,s,1);
            }
        return ferror(stdout)?1:0;
    }
    for (int a = 0; a < 3; ++a)
        for (int b = 0; b < 3; ++b) if (a != b || (storm && !mode))
            for (int locale = 0; locale < 3; ++locale) if (storm || mode || locale==b)
                for (int da = 0; da < DOCTRINES; ++da)
                    for (int db = 0; db < (mode?DOCTRINES:1); ++db)
                        for (int sample = 0; sample < samples; ++sample)
                            study(a,b,locale,da,db,sample,mode);
#ifdef QA_SPACING
    fprintf(stderr,"%lu %lu %lu %lu\n",samplesByZone[0],nearFoot[0],samplesByZone[1],nearFoot[1]);
#endif
    return ferror(stdout) ? 1 : 0;
}
