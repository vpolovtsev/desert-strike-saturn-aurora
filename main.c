#include "display.h"
#include "sector.h"
#include "sound.h"
#include "cockpit.h"
#include "typography.h"
#include "expedition.h"
#include "tactics.h"
#include "terrain_store.h"
#include "transit.h"
void musicInit(void), musicPlay(int), musicTick(void);
char *saveMatch(void);
int loadMatch(void);
char *saveLog(void);
void loadLog(void);

enum Screen { TITLE, FLEET, CHART, BRIDGE, FLIGHT, LANDING, BRIEF, CINEMA, FIELD, LOADOUT, COMMAND, WORKS, RESULT, EXPEDITION, SURVEY, PLANETFALL };
/* Shoulder stops frame the full defensive column between the two HUD bands. */
enum { HOME_VIEW=78, RIVAL_VIEW=506, BASE_VIEW_V=80 };
static enum Screen screen;
static int race, locale, choice, skirmish, column, row, kind, destination, shoulderFrames;
static int rival, startMode, prismChoice;
static unsigned openingStart;
static int node, dock, travel, variant, moving = -1, dirtyLog;
static int manual, reel, reelPreview, skipSurvey, scorePending;
static int previousKind, previousVariant;
static int armoryView, armoryHeading, dossierDirty;
static int reveal;
static const char *message = "";
static unsigned frame,registryStart,heldFrame;
static int follow,panSpeed,inspectBase;
static int selected,wing,attached,chartOpen,chartLabels;
static Point cursor;
static int bound(int v,int low,int high) { return v<low?low:v>high?high:v; }
static void selectField(int first) {
    int n=game.count[0];
    selected=-1;
    for (int j=0;j<n;j++) {
        if (first>=n) first=0;
        if (game.field[0][first].hp>0) {
            selected=first;
            cursor=game.field[0][first].position;
            attached=1;
            break;
        }
        first++;
    }
}
static void helm(Uint16 down,Uint16 press) {
    if (selected<0 || selected>=game.count[0] || game.field[0][selected].hp<=0 ||
        (press&PER_DGT_TC)) selectField(selected+1);
    if (stormMode() && (press&PER_DGT_TR)) {
        cursor=activeRelay();
        attached=0;
    }
    if (selected<0) {
        if (stormMode()) { cursor=activeRelay(); attached=0; }
        else {
            /* Free skirmish can continue for a long siege after the last
               ally falls. Keep the foremost survivor and next gate in view. */
            int lead=LENGTH+1;
            for (int i=0;i<game.count[1];i++) {
                const Vehicle *enemy=&game.field[1][i];
                if (enemy->hp>0 && enemy->position.u<lead) {
                    lead=enemy->position.u;
                    cursor=enemy->position;
                    attached=1;
                }
            }
        }
        return;
    }
    if (press&PER_DGT_TX) wing=!wing;
    if (press&PER_DGT_TZ) attached=1;
    if (attached) cursor=game.field[0][selected].position;
    int dx=!!(down&PER_DGT_KR)-!!(down&PER_DGT_KL);
    int dy=!!(down&PER_DGT_KD)-!!(down&PER_DGT_KU);
    /* Inverse of the screen projection. Vertical aim covers as many native
       pixels as horizontal aim, not half as many along a map diagonal. */
    if (dx || dy) {
        attached=0;
        cursor.u=bound(cursor.u+(chartOpen?4*dx:dx+2*dy),0,LENGTH-1);
        cursor.v=bound(cursor.v+(chartOpen?4*dy:2*dy-dx),0,FIELD_WIDTH-1);
    }
    if (press&PER_DGT_TA) { fieldOrder(wing?-1:selected,cursor); attached=0; }
    if (press&PER_DGT_TB) { fieldRelease(wing?-1:selected); attached=1; }
}
static enum Screen expeditionReturn;
static unsigned resultStart;

static void change(enum Screen next) {
    screen = next;
    chartOpen=chartLabels=0;
    menuAlpha(next==TITLE || next==FLEET || next==CHART || next==BRIEF ||
              next==LOADOUT || next==WORKS || next==COMMAND || next==RESULT);
    choice = 0;
    dossierDirty = 1;
    message = "";
    cockpitFaction(race);
    clearText();
    slScrPosNbg0(0,0);
    slScrWindowModeNbg0(0);
}
/* NBG0 is the instrument glass, not a replacement for the VDP1 scene.
   Resubmit the held world even on the sync which pins the outgoing HUD. */
static void heldWorld(void) {
    backdropMotion(heldFrame);
    arenaForPilot(heldFrame,game.fighting && skirmish ? selected : -1);
    effectsDraw(0);
}
static void fieldOverlay(enum Screen next) {
    heldWorld();
    change(next);
}
static void enterField(void) {
    race = game.race[0];
    locale = game.locale;
    skirmish = stormMode()?2:game.mission<0;
    prismChoice=0;
    if (skirmish==2) rival=game.race[1];
    if (!skirmish) dock = node = game.mission;
    column=2; row=4;
    kind = 0;
    moving = -1;
    variant = 0;
    wing=0; selectField(0);
    if (selected<0 && skirmish) {
        attached=0;
        cursor=stormMode()?activeRelay():(Point){LENGTH/2,FIELD_WIDTH/2};
    }
    if (game.fighting && skirmish && selected>=0 && game.orderU[selected]) {
        cursor=(Point){game.orderU[selected]-1,game.orderV[selected]}; attached=0;
    }
    inspectBase=!game.fighting;
    camera=destination=game.fighting?(skirmish?cursor.u:LENGTH/2):HOME_VIEW;
    cameraV=game.fighting?(skirmish?cursor.v:FIELD_WIDTH/2):BASE_VIEW_V;
    panSpeed=shoulderFrames=0;
    follow=game.fighting;
    landscape(game.mission>=0 ? race*PORTS+game.mission : 33+locale,locale);
    musicPlay(game.mission==BLACK_IRIS ? 6 : 1+race);
    change(FIELD);
}
static void restore(void) {
    if (loadMatch()) {
        enterField();
        message = "Checkpoint restored";
    } else
        message = "No readable checkpoint";
}
static void cameraInput(Uint16 down, Uint16 press) {
    int left = down & PER_DGT_TL, right = down & PER_DGT_TR;
    if (left || right)
        follow = 0;
    if (game.fighting && skirmish) {
        if (attached) {
            destination=bound(cursor.u,35,LENGTH-35);
            cameraV+=bound(cursor.v-cameraV,-4,4);
        } else {
            Point s=project(cursor.u,cursor.v,0);
            int x=s.u-bound(s.u,82,238),y=s.v-bound(s.v,62,139);
            destination=bound(camera+(x>>1)+y,20,LENGTH-20);
            cameraV=bound(cameraV+bound(y-(x>>1),-4,4),0,FIELD_WIDTH);
        }
        follow=0; left=right=0;press=0;
    } else if (!game.fighting) {
        Point p=cell(0,column,row);
        if (down&(PER_DGT_KL|PER_DGT_KR|PER_DGT_KU|PER_DGT_KD|PER_DGT_TA)) {
            destination=p.u; inspectBase=0;
        }
        if (left || right) inspectBase=1;
        cameraV+=bound((inspectBase?BASE_VIEW_V:p.v)-cameraV,-4,4);
    } else {
        int sum=0,n=0;
        for (int s=0;s<2;s++) for (int i=0;i<game.count[s];i++) {
            Vehicle *v=&game.field[s][i];
            if (v->hp>0 && v->position.u>camera-100 && v->position.u<camera+100) {sum+=v->position.v;n++;}
        }
        if (n) cameraV+=bound(sum/n-cameraV,-3,3);
    }
    if (follow && game.fighting) {
        int front[2] = {-1, LENGTH + 1};
        for (int side = 0; side < 2; side++)
            for (int i = 0; i < game.count[side]; i++) {
                Vehicle *v = &game.field[side][i];
                if (v->hp > 0 && (side ? v->position.u < front[side] : v->position.u > front[side]))
                    front[side] = v->position.u;
            }
        if (front[0] >= 0 || front[1] <= LENGTH) {
            destination = front[0] < 0        ? front[1]
                          : front[1] > LENGTH ? front[0]
                                              : (front[0] + front[1]) / 2;
            destination=bound(destination,HOME_VIEW,RIVAL_VIEW);
        }
    }
    if (press & PER_DGT_TL)
        destination = camera > 322 ? 300 : HOME_VIEW;
    if (press & PER_DGT_TR)
        destination = camera < 278 ? 300 : RIVAL_VIEW;
    if (left || right) {
        if (++shoulderFrames > 14)
            destination = left ? HOME_VIEW : RIVAL_VIEW;
    } else
        shoulderFrames = 0;
    int d=destination-camera;
    int speed=d>0?(d+7)/8:(d-7)/8;
    if (speed>7) speed=7; else if (speed<-7) speed=-7;
    if (panSpeed<speed) panSpeed++;
    else if (panSpeed>speed) panSpeed--;
    if ((panSpeed>=0 && d>=0 && panSpeed>d) || (panSpeed<=0 && d<=0 && panSpeed<d))
        panSpeed=d;
    camera+=panSpeed;
}
static void title(void) {
    startMode=prismChoice?3:skirmish;
    openingStart=frame;
    art(0);
    change(TITLE);
    musicPlay(0);
}
static void fleet(void) {
    if (screen==EXPEDITION) fleetShip(race,frame-registryStart);
    else registryStart=frame;
    art(7+race);
    change(FLEET);
    musicPlay(0);
}
static void chart(int selectNext) {
    art(ART_CHART+race);
    change(CHART);
    musicPlay(0);
    if (selectNext) {
        node = dock < PORTS ? dock : 0;
        for (int i = 0; i < PORTS; i++)
            if (!(logbook.cleared[race] & (1 << i)) && portOpen(race, i)) { node = i; break; }
    }
}
static void writeLog(void) {
    char *err = saveLog();
    dirtyLog = err != 0;
    message = err ? err : "Pilot log saved";
}
static void toggleGuide(void) {
    logbook.quiet ^= 1 << race;
    writeLog();
    if (!dirtyLog) message = ""; /* Show the new channel state, not a generic save toast. */
}
static void landedWorld(void) {
    arena(frame);
    transitLanding(race,90,FIELD_WIDTH/2,LANDING_FRAMES);
}
static void briefing(void) {
    dock = node;
    manual = 0;
    reveal = REVEAL_FRAMES;
    /* The HUD handoff synchronizes once before painting. Give that
       presentation the landed world too; an empty list blinks every actor
       out of an otherwise continuous camera shot. */
    landedWorld();
    change(BRIEF);
}
static void beginLanding(void) {
    int rank=expeditionRank(race);
    operation(race,theaterFor(race,node),defenderFor(race,node),node,
              rosterKinds(race),rosterKits(race) | (rank>=3?ACE_LICENSE:0));
    if (rank>=1) game.credits[0]+=2;
    if (rank>=2) game.income[0]++;
    camera=30; cameraV=BASE_VIEW_V;
    landscape(race*PORTS+node,theaterFor(race,node));
    musicPlay(node==BLACK_IRIS ? 6 : 1+race);
    travel=0;
    change(LANDING);
}
static void beginFlight(void) {
    travel=0;
    art(ART_PHASE+race);
    requestSurface(race*PORTS+node);
    scorePending=1;
    change(FLIGHT);
}
static void startReel(int scene, int preview) {
    reel=scene; reelPreview=preview; travel=0;
    art(scene?6:race?9+race:5);
    change(CINEMA);
    playFx(scene?SFX_CONFIRM:SFX_LATCH+race*2);
}
static void afterSurvey(void) {
    if (dock==node) beginLanding();
    else if (node==0 || node==5 || node==BLACK_IRIS) startReel(0,0);
    else {
        travel=0;
        art(ART_BRIDGE+race);
        change(BRIDGE);
    }
    lensRelease();
}
static void deployOperation(void) {
    /* The operation was prepared before the terrain approach. */
    landedWorld();
    enterField();
    reveal=REVEAL_FRAMES;
}
static void selectKind(int delta) {
    kind = (kind + delta + game.kinds) % game.kinds;
    variant = 0;
    message = screen==LOADOUT ? "" : units[race][kind].ability;
}
static void control(Uint16 down, Uint16 press) {
    if (press && (screen==LOADOUT || screen==WORKS)) dossierDirty=1;
    if ((press & (PER_DGT_KL|PER_DGT_KR|PER_DGT_KU|PER_DGT_KD)) &&
        (screen != FIELD || !game.fighting)) playFx(SFX_NAV);
    if (press & PER_DGT_ST) playFx(SFX_CONFIRM);
    if (screen==EXPEDITION) {
        if (expeditionInput(down,press)) {
            if (expeditionReturn==CHART) chart(0); else fleet();
        }
        return;
    }
    if (((screen==FLEET || screen==CHART) && (press&PER_DGT_TY)) ||
        (screen==FLEET && prismChoice && (press&(PER_DGT_TA|PER_DGT_ST)))) {
        expeditionReturn=screen;
        art(7+race);
        if (screen==FLEET) fleetShip(race,frame-registryStart);
        else registryStart=frame;
        change(EXPEDITION); expeditionOpen(race,registryStart); return;
    }
    if (screen == TITLE) {
        if (press & (PER_DGT_KL|PER_DGT_KR|PER_DGT_KU|PER_DGT_KD)) {
            startMode=(startMode+((press&(PER_DGT_KR|PER_DGT_KD))?1:3))%4;
            message="";
        }
        if (press & PER_DGT_TC) restore();
        else if (press & (PER_DGT_ST|PER_DGT_TA)) {
            prismChoice=startMode==3;
            skirmish=prismChoice?0:startMode;
            fleet();
        }
    } else if (screen == FLEET) {
        if (press & (PER_DGT_KU | PER_DGT_KD)) {
            if (prismChoice) {
                skirmish=press&PER_DGT_KD?0:2;
                prismChoice=0;
            } else skirmish=(skirmish+((press&PER_DGT_KD)?1:2))%3;
            message="";
        }
        if (press & (PER_DGT_KL | PER_DGT_KR)) {
            race = (race + ((press & PER_DGT_KR) ? 1 : 2)) % 3;
            cockpitFaction(race);
            registryStart=frame;
            art(7+race);
            message = "";
        }
        if (skirmish && (press & (PER_DGT_TL | PER_DGT_TR))) {
            locale = (locale + ((press & PER_DGT_TR) ? 1 : 2)) % 3;
            message="";
        }
        if (skirmish!=2 && (press&PER_DGT_TB)) { title(); return; }
        if (skirmish==2 && (press&PER_DGT_TB)) {
            rival=(rival+1)%3;
            message="";
        }
        if (press & PER_DGT_TC) restore();
        else if (press & PER_DGT_TZ) startReel(0,1);
        else if (!prismChoice && skirmish!=2 && (press & PER_DGT_TX)) toggleGuide();
        else if (press & (PER_DGT_TA | PER_DGT_ST)) {
            if (skirmish) {
                change(PLANETFALL);
                localBegin(locale,33+locale);
            }
            else { dock = logbook.lastPort[race]; chart(1); }
        }
    } else if (screen == PLANETFALL) {
        int state=localTick(press);
        if (state<0) fleet();
        else if (state>0) {
            if (skirmish==2) newStorm(race,locale,rival);
            else newMatch(race,locale);
            enterField();
            lensRelease();
        }
    } else if (screen == CHART) {
        if (press & PER_DGT_KR) node = (node + 1) % PORTS;
        if (press & PER_DGT_KL) node = (node + PORTS - 1) % PORTS;
        if (press & (PER_DGT_KD | PER_DGT_KU))
            node = branchPort(node);
        if (press) message = "";
        if (press & PER_DGT_TB) fleet();
        else if (press & PER_DGT_TX) toggleGuide();
        else if (press & (PER_DGT_TA | PER_DGT_ST)) {
            if (!portOpen(race, node)) {
                message="Clear this first";
                playFx(SFX_INHALE);
            }
            else {
                travel=skipSurvey=0;
                scorePending=1;
                lensBegin(race,node);
                change(SURVEY);
                playFx(SFX_JUMP);
            }
        }
    } else if (screen == SURVEY) {
        int ready=lensReady();
        if (press&PER_DGT_ST) skipSurvey=1;
        if (press&PER_DGT_TB) skipSurvey=-1;
        if (skipSurvey<0) {
            lensCancel();
            chart(0);
            return;
        }
        int revisit=dock==node;
        int surface=ready>0 && revisit ? lensRevisit(race*PORTS+node) : 1;
        if (revisit && ready>0) lensStage(race,defenderFor(race,node),travel);
        if (ready && scorePending) {
            if (!revisit) musicPlay(0);
            scorePending=0;
        }
        if (ready<0 || (ready>0 && surface && (skipSurvey || travel>=LENS_DURATION-1)))
            afterSurvey();
        else if ((travel<LENS_LOCK-1 || ready>0) &&
                 (surface || travel<LENS_LOCK+72)) {
            if (++travel==LENS_LOCK) playFx(SFX_ASCENT);
        }
    } else if (screen == BRIDGE) {
        if (press & PER_DGT_ST) { if (travel<115) playFx(SFX_JUMP); beginFlight(); }
        else if (++travel>=BRIDGE_FRAMES) beginFlight();
        else if (travel==115) playFx(SFX_JUMP);
    } else if (screen == FLIGHT) {
        if (travel>3) stageUnits(race,defenderFor(race,node),0,0);
        if (scorePending && pageTick()>0) {
            musicPlay(node==BLACK_IRIS?6:1+race);
            scorePending=0;
        }
        if (++travel >= FLIGHT_FRAMES || (press & PER_DGT_ST)) beginLanding();
    } else if (screen == LANDING) {
        if (++travel>=LANDING_FRAMES || (press & PER_DGT_ST)) {
            camera=HOME_VIEW;
            briefing();
        } else {
            int left=LANDING_FRAMES-travel;
            camera=HOME_VIEW-(HOME_VIEW-30)*left*left/(LANDING_FRAMES*LANDING_FRAMES);
        }
    } else if (screen == BRIEF) {
        if (reveal) {
            if (!press) { --reveal; return; }
            reveal=0;
            if (press & PER_DGT_ST) return;
        }
        if (press & PER_DGT_TB) chart(0);
        else if (press & PER_DGT_TX) { toggleGuide(); manual=0; landedWorld(); clearText(); }
        else if (guidance(race) && (press & PER_DGT_TC)) { manual=!manual; landedWorld(); clearText(); }
        else if (press & (PER_DGT_TA | PER_DGT_ST)) {
            deployOperation();
        }
    } else if (screen == CINEMA) {
        if (++travel>=(reel?CINE_FRAMES:SORTIE_FRAMES) || (press & PER_DGT_ST)) {
            if (reelPreview) {
                if (!reel && (logbook.cleared[race] & (1<<BLACK_IRIS))) startReel(1,1);
                else fleet();
            } else if (reel) chart(1);
            else { travel=0; art(ART_BRIDGE+race); change(BRIDGE); }
        } else if (!reel && travel==SORTIE_RELEASE) playFx(SFX_IGNITION+race*2);
    } else if (screen == FIELD) {
        if (reveal) {
            if (!press) { --reveal; return; }
            reveal=0;
            if (press & PER_DGT_ST) return;
        }
        if ((press & PER_DGT_TY) || (game.fighting && (press & PER_DGT_ST))) {
            fieldOverlay(COMMAND);
            return;
        }
        if (game.fighting && (press&(skirmish?PER_DGT_TL:PER_DGT_TZ))) chartOpen=!chartOpen;
        if (skirmish && game.fighting) helm(down,press);
        cameraInput(down,press);
        if (game.fighting) {
            /* The map keeps accepting orders at display cadence. Only the
               deterministic battle clock and its particles run at 1/4. */
            if (chartOpen && (frame&3)) return;
            effectsBefore();
            battle();
            effectsAfter();
            if (skirmish && game.fighting && selected>=0 && game.field[0][selected].hp<=0)
                selectField(selected+1);
            if (!game.fighting) {
                chartOpen=chartLabels=0;
                heldFrame=frame;
                heldWorld();
                int result = outcome();
                if (result) {
                    resultStart=frame; change(RESULT);
                    musicPlay(result == 1 ? 4 : 5);
                    if (!skirmish && result == 1) {
                        logVictory(race, node);
                        writeLog();
                    }
                } else {
                    clearText();
                    destination=HOME_VIEW; inspectBase=1;
                    message = "Wave complete / income received";
                }
            }
        } else {
            if (press & PER_DGT_TC) {
                previousKind = kind;
                previousVariant = variant;
                armoryView = 1; armoryHeading=0;
                fieldOverlay(LOADOUT);
                return;
            }
            if (press & PER_DGT_TX) {
                fieldOverlay(WORKS);
                return;
            }
            if (press & PER_DGT_KL && column > 0)
                column--;
            if (press & PER_DGT_KR && column < COLUMNS - 1)
                column++;
            if (press & PER_DGT_KU && row > 0)
                row--;
            if (press & PER_DGT_KD && row < ROWS - 1)
                row++;
            if (press & (PER_DGT_KL | PER_DGT_KR | PER_DGT_KU | PER_DGT_KD)) {
                destination=cell(0,column,row).u;
                if (moving<0) message="";
            }
            if (press & PER_DGT_TB) selectKind(1);
            if (press & PER_DGT_TZ) {
                if (moving >= 0) {
                    message = relocate(0, moving % COLUMNS, moving / COLUMNS, column, row);
                    moving = -1;
                } else if (occupied(0,column,row)) {
                    const Slot *s=slotAt(0,column,row);
                    moving=s->row*COLUMNS+s->column;
                    message = "Unit held / D-pad then Z to swap";
                } else message = "Select an occupied cell to move";
            } else if (press & PER_DGT_TA) {
                destination=cell(0,column,row).u;
                moving = -1;
                int before = game.credits[0];
                message = recruit(0, column, row, kind, variant);
                if (game.credits[0] < before) playFx(SFX_BUY);
            }
            if (press & PER_DGT_ST) {
                moving = -1;
                clearText();
                follow = 1;
                game.fighting = 1;
                if (skirmish) selectField(0);
                destination = LENGTH / 2;
                message = "";
            }
        }
    } else if (screen == LOADOUT) {
        if (press & PER_DGT_KL) selectKind(-1);
        if (press & PER_DGT_KR) selectKind(1);
        if (press & (PER_DGT_KU | PER_DGT_KD)) {
            if (game.kits & (1 << kind)) { variant = !variant; message = ""; }
            else message = "Contract required for this kit";
        }
        if (press & PER_DGT_TZ) armoryView = (armoryView + 1) % 5;
        if (press & (PER_DGT_TL|PER_DGT_TR)) {
            armoryView=0;
            armoryHeading=(armoryHeading+((press&PER_DGT_TL)?7:1))&7;
        }
        if (press & PER_DGT_TX) {
            int before = game.credits[0];
            message = refit(0,column,row,kind,variant);
            if (game.credits[0] < before) playFx(SFX_BUY);
        }
        if (press & (PER_DGT_TA | PER_DGT_TB | PER_DGT_TC)) {
            if (!(press & PER_DGT_TA)) {
                kind = previousKind;
                variant = previousVariant;
            }
            fieldOverlay(FIELD);
            message = variant ? kitInfo[race][kind] : units[race][kind].ability;
        }
    } else if (screen == WORKS || screen == COMMAND) {
        int n = screen == WORKS ? 5 : 4;
        if (press & (PER_DGT_KU | PER_DGT_KD)) message="";
        if (press & PER_DGT_KU)
            choice = (choice + n - 1) % n;
        if (press & PER_DGT_KD)
            choice = (choice + 1) % n;
        if (press & (PER_DGT_TB | PER_DGT_TY)) {
            fieldOverlay(FIELD);
            return;
        }
        if (press & PER_DGT_TA) {
            if (screen == WORKS)
                message = improve(0, choice);
            else if (choice == 0)
                fieldOverlay(FIELD);
            else if (choice == 1)
                message = saveMatch();
            else if (choice == 2)
                restore();
            else {
                if (skirmish) fleet(); else chart(0);
            }
        }
    } else if (screen == RESULT) {
        if (dirtyLog && (press & PER_DGT_TA)) writeLog();
        if (press & PER_DGT_ST) {
            if (skirmish) fleet();
            else if (node==BLACK_IRIS && outcome()==1 && !dirtyLog) startReel(1,0);
            else chart(outcome() == 1);
        }
    }
}
/* Native-pixel rectangles, not character columns. Every field has one stable
   origin, sufficient space for its longest state and its own alignment. */
static void left(int x,int y,int w,int face,const char *s) { uiText(x,y,w,face,UI_LEFT,s); }
static void right(int x,int y,int w,int face,const char *s) { uiText(x,y,w,face,UI_RIGHT,s); }
static void box(int x,int y,int w,int h) { panel(x,y,w,h,accent[race]); }
static void mast(const char *name,const char *station) {
    box(7,4,306,28);
    cockpitSeal(16,9);
    /* The seal ends at 37; the framed station occupies 214..306. */
    uiCaption(38,4,176,28,UI_TITLE,name);
    uiCaption(218,7,85,22,UI_LABEL,station);
}
/* One rail fits inside both the wide story panels and the narrower pause
   console. A four-pixel gutter separates the independent control targets. */
static void actions(int y,const char *a,const char *b,const char *c) {
    int w=c?88:134;
    cockpitKey(24,y,w,17,a);
    cockpitKey(28+w,y,w,17,b);
    if (c) cockpitKey(208,y,w,17,c);
}
static void chartReadout(void) {
    if (!chartOpen && !chartLabels) return;
    chartLabels=chartOpen;
    int live[2]={0};
    if (chartOpen) for (int s=0;s<2;s++)
        for (int i=0;i<game.count[s];i++) live[s]+=game.field[s][i].hp>0;
    left(12,38,31,UI_TEAM,chartOpen?"ALLY":"");
    left(251,38,38,UI_ALERT,chartOpen?"ENEMY":"");
    if (chartOpen) {
        uiNumber(44,38,19,live[0],UI_VALUE);
        uiNumber(289,38,19,live[1],UI_VALUE);
    } else {
        right(44,38,19,UI_VALUE,"");
        right(289,38,19,UI_VALUE,"");
    }
    uiCaption(75,35,170,14,UI_TITLE,chartOpen?"Field map":"");
    uiCaption(9,145,302,12,UI_HINT,!chartOpen?"":
        !skirmish?"Z / Close     Diamond / Uplink     1/4 speed":
        selected<0?"L / Close     Diamond / Relay     1/4 speed":
        "L / Close     D-pad / Aim     A / Post     1/4 speed");
}
static void hud(void) {
    chartReadout();
    int live=game.fighting;
    box(0,0,320,27);
    left(9,7,49,UI_TEAM,"ALLY CORE");     uiNumber(60,7,21,game.base[0],UI_VALUE);
    left(98,7,34,UI_LABEL,"WAVE");         uiNumber(130,7,19,game.wave,UI_VALUE);
    left(163,7,27,UI_HOT,"REQ");         uiNumber(187,7,22,game.credits[0],UI_VALUE);
    left(226,7,58,UI_ALERT,"ENEMY CORE");  uiNumber(287,7,24,game.base[1],UI_VALUE);
    /* Read inward from the field: sentry pip, battery pip, then core hull. */
    meter(9,19,55,game.base[0],24,RGB(7,28,23));
    meter(67,19,8,game.fort[0][1].hp>0,1,RGB(14,25,24));
    meter(78,19,4,game.fort[0][0].hp>0,1,RGB(22,30,26));
    meter(226,19,4,game.fort[1][0].hp>0,1,RGB(31,24,14));
    meter(233,19,8,game.fort[1][1].hp>0,1,RGB(31,17,10));
    meter(244,19,67,game.base[1],game.mission==BLACK_IRIS?48:24,RGB(31,9,8));
    if (skirmish==2) {
        for (int i=0;i<STORM_GOAL;i++) {
            meter(98+i*13,19,11,game.seals[0]>i+1,1,RGB(8,31,23));
            meter(197-i*13,19,11,game.seals[1]>i+1,1,RGB(31,12,7));
        }
        int charge=game.relayCharge;
        meter(139,19,27,charge<0?-charge:charge,game.relayOwner<0?30:STORM_HOLD,
              charge<0?RGB(31,12,7):RGB(8,31,23));
    }
    const Slot *held=moving<0?0:slotAt(0,moving%COLUMNS,moving/COLUMNS);
    int k=held?held->kind:kind, alt=held?held->variant:variant;
    if (live && skirmish && selected>=0) {k=game.field[0][selected].kind; alt=game.field[0][selected].variant;}
    int watching=live && skirmish && selected<0;
    box(0,164,320,60); portrait(race,watching?-1:k,alt); radar();
    int shield=live?(skirmish && selected>=0?game.field[0][selected].shield:0):openingShield(race,k,alt);
    left(51,168,live && skirmish?109:132,UI_TITLE,live && !skirmish?"Battle report":
         watching?(skirmish==2?"Regrouping":"Spectating"):alt?kitName[race][k]:units[race][k].name);
    if (live && skirmish) {
        left(163,169,14,UI_TEAM,shield?"SH":"");
        if (shield) uiNumber(177,169,10,shield,UI_VALUE);
        else right(177,169,10,UI_VALUE,"");
        int hp=selected>=0?game.field[0][selected].hp:0;
        left(192,169,20,UI_LABEL,watching?"":"HP");
        if (watching) uiText(213,169,20,UI_VALUE,UI_RIGHT,"");
        else uiNumber(213,169,20,hp,UI_VALUE);
    }
    if (!live) {
        left(188,169,36,UI_TEAM,shield?"Shield":"");
        if (shield) uiNumber(224,169,10,shield,UI_VALUE);
        else right(224,169,10,UI_VALUE,"");
    }
    if (live && skirmish==2) {
        left(51,181,30,UI_TEAM,"ALLY");
        uiNumber(83,181,10,game.seals[0]-1,UI_VALUE);
        left(104,181,25,UI_ALERT,"FOE");
        uiNumber(131,181,10,game.seals[1]-1,UI_VALUE);
        left(150,181,89,UI_HOT,game.relayOwner==0?"Ally lock":
             game.relayOwner==1?"Enemy lock":game.relayCharge<0?"Foe claiming":
             game.relayCharge?"Claiming":"First to 3");
        left(51,194,188,UI_HINT,chartOpen?
             (watching?"Relay watch":wing?(game.orderU[selected]?"Flight posted   B release":"Flight free   A post   R relay"):
              game.orderU[selected]?"Posted   B release   R relay":"R relay   Z track   Y pause"):
             watching?"L map   Watching relay":wing?(game.orderU[selected]?"L map   Flight posted   B release":"L map   R relay   Flight free"):
             game.orderU[selected]?"L map   R relay   Holding":"L map   R relay   Z track   Y pause");
    } else if (live && skirmish) {
        left(51,180,188,UI_BODY,watching?"Following enemy advance":wing?(game.orderU[selected]?"Flight posted / guard formation":"Flight selected / free pursuit"):
             selected>=0 && game.orderU[selected]?"Unit posted / defend waypoint":"Unit selected / free pursuit");
        left(51,194,188,UI_HINT,watching?(chartOpen?"L close   Y pause":"L map   Y pause"):
             chartOpen?"White pilot   Gold cursor":game.wave>=12?
             "L map   Overtime / limited repair":"L map   D-pad aim   Z track   Y pause");
    } else if (live) {
        int warn=game.mission==BLACK_IRIS && game.tick%PULSE_PERIOD>=PULSE_PERIOD-PULSE_WARNING;
        left(51,180,188,warn?UI_ALERT:UI_BODY,warn?"Danger: pulse grid armed":
             game.relayOwner==0?"Uplink secured: ally +2":game.relayOwner==1?"Uplink secured: foe +2":
             game.relayCharge?"Uplink acquiring signal":"Uplink unclaimed");
        int value=game.noticeTime?game.noticeValue:game.seals[0];
        const char *status=game.noticeTime?(game.noticeWinner?
            (game.noticeTier?"Battery lost / foe bounty":"Sentry lost / foe bounty"):
            (game.noticeTier?"Battery down / bounty":"Sentry down / bounty")):
            game.mission==5?"Uplinks secured (need 2)":
            game.mission==6?"Siege hits by wave 5 (need 3)":
            skirmish?"Shoulders pan. Start or Y pauses.":objective[node];
        int count=game.noticeTime || game.mission==5 || game.mission==6;
        if (count) uiNumber(216,194,20,value,UI_VALUE);
        else uiText(216,194,20,UI_VALUE,UI_RIGHT,"");
        left(51,194,count?162:188,UI_HINT,status);
    } else {
        Point f=footprint(race,k);
        int cost=unitCost(race,k,alt);
        left(51,180,27,UI_HOT,"REQ");
        uiNumber(77,180,16,cost,!held && cost>game.credits[0]?UI_ALERT:UI_VALUE);
        left(101,181,25,UI_BODY,f.u==1?(f.v==1?"1x1":"1x2"):(f.v==1?"2x1":"2x2"));
        left(131,181,46,UI_BODY,isMelee(race,k)?"Contact":"Range");
        Ratings rating=fleetRatings(0,k,alt);
        uiNumber(167,181,18,rating.reach,UI_VALUE);
        left(194,181,16,UI_LABEL,"HP");
        uiNumber(214,181,19,rating.hull,UI_VALUE);
        const Slot *at=slotAt(0,column,row);
        if (at && !held && !*message) {
            left(51,194,94,UI_TEAM,at->variant?kitName[race][at->kind]:units[race][at->kind].name);
            right(146,194,93,UI_HINT,"C refit   Z move");
        } else {
            right(146,194,93,UI_HINT,"");
            left(51,194,188,UI_HINT,*message?message:skirmish==2?
                 "Sprint until first shot   C kits":"D-pad place   C kits   Z move");
        }
    }
    commandKeys(watching?3:live?(skirmish?2:1):0);
}
static void registry(void) {
    static const char *const doctrine[]={
        "Paired volleys and long-range support",
        "Armored vanguard and chaining fire",
        "Twin broods and living repair crews"};
    static const char *const prism[]={"Rescue the homesteads","Reclaim the nave","Lead the hatchlings"};
    static const char *const mode[]={"CAMPAIGN","SKIRMISH","STORMFRONT","PRISM FRONT"};
    int index=prismChoice?3:skirmish;
    fleetShip(race,frame-registryStart);
    registryPlate(0,28);
    cockpitSeal(10,5);
    left(35,9,129,UI_TITLE,factions[race]);
    fleetTabs(race);
    registryPlate(140,84);
    pilotPortrait(race,10,148);
    left(71,148,165,UI_TITLE,prismChoice?prism[race]:skirmish?locales[locale]:campaignName[race]);
    right(238,149,71,UI_LABEL,mode[index]);
    left(71,162,100,UI_LABEL,captain[race]);
    right(173,162,136,UI_BODY,skirmish==2?factions[rival]:fleetName[race]);
    left(71,175,238,UI_BODY,*message?message:doctrine[race]);
    left(71,189,238,UI_HINT,skirmish==2?"L/R Theater    B Rival    Up/Down Mode":
         skirmish?"L/R Theater    Up/Down Mode    X Guide":prismChoice?
         "Left/Right Fleet    Up/Down Mode    B Back":
         guidance(race)?"Left/Right Fleet    Up/Down Mode    X Mute":
                        "Left/Right Fleet    Up/Down Mode    X Guide");
    cockpitKey(70,201,78,17,prismChoice?"Start Sorties":skirmish?"Start Deploy":"Start Chart");
    cockpitKey(151,201,79,17,prismChoice?"B Title":"Y Prism Front");
    cockpitKey(233,201,77,17,"Z Cinema");
}
static void navigation(void) {
    static const char *const chartTitle[3]={"SURVEY CHART","CROWN ATLAS","SONG MAP"};
    int flying=screen==FLIGHT;
    plotRoute(race,dock,node,flying?travel:-1,frame);
    if (!flying) {
        registryPlate(0,28);
        cockpitSeal(10,5);
        left(35,9,173,UI_TITLE,campaignName[race]);
        right(212,5,96,UI_LABEL,chartTitle[race]);
        portMeter(246,16,logbook.cleared[race],node);
    }
    if (flying) {
        static const char *const drive[3]={"Induction transit","Prism transit","Veinfold transit"};
        filmMatte(travel,FLIGHT_FRAMES);
        left(12,6,191,UI_TITLE,dispatches[race][node].call);
        right(205,7,103,UI_LABEL,"IN TRANSIT");
        left(12,191,192,UI_LABEL,drive[race]);
        right(217,191,91,UI_HINT,"Start Skip");
        left(12,206,296,UI_BODY,locales[theaterFor(race,node)]);
        return;
    }
    static const int gate[]={0,0,1,0,1,2,5,5};
    static const char *const number[]={"01","02","03","04","05","06","07","08"};
    int open=portOpen(race,node), done=logbook.cleared[race]&(1<<node);
    registryPlate(150,74);
    left(11,158,17,UI_LABEL,number[node]);
    left(32,157,169,UI_TITLE,dispatches[race][node].call);
    right(202,158,106,!open?UI_HOT:done?UI_TEAM:UI_LABEL,
          !open?"LOCKED":done?"CLEARED":sideContract(node)?"CONTRACT":"STORY");
    left(11,172,194,UI_BODY,objective[node]);
    right(208,172,100,UI_HINT,locales[theaterFor(race,node)]);
    left(11,185,92,!open?UI_HOT:UI_LABEL,open?(done?"Earned":"Reward"):
         *message?"Clear this first":"First complete");
    left(106,185,202,UI_BODY,open?(*message?message:reward[node]):dispatches[race][gate[node]].call);
    cockpitKey(9,199,75,17,"D-pad Scan");
    cockpitChoice(87,199,76,17,open?"A Set course":"Locked",open);
    cockpitKey(166,199,74,17,"Y Sorties");
    cockpitKey(243,199,68,17,"B Fleet");
}
static void transmission(void) {
    static const char *const light[]={"DAYLIGHT","SUNRISE","RAINFALL","DUSK","MOONLIGHT","ECLIPSE"};
    int t=theaterFor(race,node),guide=guidance(race);
    registryPlate(0,28);
    cockpitSeal(10,5);
    left(35,9,161,UI_TITLE,manual?"Field manual":dispatches[race][node].call);
    right(198,10,111,UI_LABEL,locales[t]);
    if (manual) {
        static const char *const key[]={"D-pad","A / B","Z","Start","X / C","Breach","Uplink"};
        static const char *const guideText[]={
            "Move between deployment cells.",
            "Hire the selected unit / change chassis.",
            "Pick up a unit, then place it or swap.",
            "Launch. Units return next wave.",
            "Open Base Works / visit the armory.",
            "Take the sentry, battery and core in order.",
            "Hold the relay alone for 2 requisition."};
        registryPlate(59,165);
        for (int i=0;i<7;i++) {
            left(12,70+i*15,47,UI_LABEL,key[i]);
            left(63,70+i*15,245,UI_BODY,guideText[i]);
        }
        left(12,180,47,UI_HOT,"Terrain");
        left(63,180,245,UI_BODY,terrainNote[t]);
        cockpitKey(10,199,92,17,"C Briefing");
        cockpitChoice(108,199,102,17,"A Deploy",1);
        cockpitKey(216,199,94,17,"X Mute");
    } else {
        registryPlate(116,108);
        pilotPortrait(race,10,125);
        left(71,125,157,UI_LABEL,captain[race]);
        right(230,125,79,UI_HOT,light[FIELD_DATA[7]]);
        left(71,137,238,UI_BODY,dispatches[race][node].dispatch);
        left(71,149,238,UI_HINT,guide?dispatches[race][node].reply:terrainNote[t]);
        left(71,166,238,UI_TITLE,objective[node]);
        left(71,181,238,UI_HINT,*message?message:guide?terrainNote[t]:"Guidance muted");
        cockpitChoice(10,199,77,17,"A Deploy",1);
        cockpitKey(91,199,68,17,"B Orbit");
        cockpitKey(163,199,73,17,guide?"C Manual":"X Guide");
        if (guide) cockpitKey(240,199,70,17,"X Mute");
        else right(239,203,71,UI_HINT,"Guide off");
    }
}
static void armory(void) {
    static const char *const counters[3][KINDS]={
        {"Burst downs light scouts and broods","Plate blunts repeated light volleys","Range punishes slow siege lines","Pair with a plated frontline","Screen the Ram to build siege power"},
        {"Shield absorbs the opening barrage","Arcs punish a packed formation","Charged volleys crack plated units","Keep close to the opening shield wall","Bring against shields and plating"},
        {"Two bodies overwhelm single shots","Acid bites shields and plated Rigs","Splash trades up against a cluster","Keep wounded brood near the Moth","Every third strike breaks the line"}};
    static const char *const views[]={"","Z / Hero","Z / Flank","Z / Rear","Z / Action"};
    static const char *const live[]={"Z / Live SE","Z / Live S","Z / Live SW","Z / Live W",
                                    "Z / Live NW","Z / Live N","Z / Live NE","Z / Live E"};
    box(7,3,306,33); cockpitSeal(15,10);
    left(40,8,160,UI_TITLE,units[race][kind].name);
    right(202,9,100,UI_VALUE,variant?kitName[race][kind]:!kind && (game.kits&ACE_LICENSE)?aceName[race]:"Standard pattern");
    left(40,23,70,UI_LABEL,"ARMORY / HIRE"); uiNumber(111,23,19,unitCost(race,kind,variant),UI_VALUE);
    right(174,23,95,UI_LABEL,"TREASURY"); uiNumber(274,23,28,game.credits[0],UI_VALUE);
    /* One rest, ten travel and five action cels from the packed bearing. */
    box(8,39,112,86);box(124,39,188,86);
    armoryCard(race,kind,variant,armoryView,(frame>>3)&15,armoryHeading);
    if (!dossierDirty) return;
    dossierDirty=0;
    const Slot *installed=slotAt(0,column,row);
    Ratings old=fleetRatings(0,installed?installed->kind:kind,installed?installed->variant:0);
    Ratings offer=fleetRatings(0,kind,variant);
    int a[]={old.hull,old.shot,old.reach,old.cycle}, b[]={offer.hull,offer.shot,offer.reach,offer.cycle};
    static const unsigned char scales[]={32,10,60,50};
    static const char *const labels[]={"Hull","Shot","Reach","Cycle ticks"};
    left(131,44,72,UI_LABEL,"RATINGS");
    right(209,44,42,UI_LABEL,installed?"IN CELL":"STOCK");
    right(260,44,44,UI_LABEL,"VIEW");
    for (int i=0;i<4;i++) {
        int y=57+16*i;
        int direction=(b[i]>a[i])-(b[i]<a[i]);
        if (i==3) direction=-direction; /* Fewer ticks between shots is better. */
        cockpitGaugeIcon(131,y-2,i,direction);
        left(150,y,57,UI_BODY,labels[i]);
        uiNumber(213,y,38,a[i],UI_LABEL);
        uiNumber(266,y,38,b[i],UI_VALUE);
        comparisonBar(150,y+9,154,a[i],b[i],scales[i],i==3);
    }
    box(7,128,306,92);
    left(18,135,284,UI_BODY,variant?kitInfo[race][kind]:units[race][kind].ability);
    left(18,148,284,UI_HINT,counters[race][kind]);
    left(18,161,53,UI_LABEL,installed?"IN CELL":"EMPTY");
    left(73,161,121,UI_BODY,installed?(installed->variant?kitName[race][installed->kind]:
         units[race][installed->kind].name):"Stock comparison");
    int fee=refitFee(race,installed,kind,variant);
    right(197,161,78,UI_LABEL,fee<0?"Hire on field":fee==0?"Installed":"Refit cost");
    if (fee>0) uiNumber(278,161,24,fee,fee>game.credits[0]?UI_ALERT:UI_VALUE);
    else right(278,161,24,UI_VALUE,"");
    int shield=openingShield(race,kind,variant);
    right(229,176,73,UI_TEAM,shield==8?"Shield +8":shield==4?"Shield +4":shield==2?"Shield +2":"");
    left(18,176,205,UI_LABEL,*message?message:(game.kits&(1<<kind))?"Up/down: standard or specialist":
         kind>=3?"Kit locked: clear the gauntlet contract":kind==2?"Kit locked: clear the second contract":"Kit locked: clear the first contract");
    actions(186,"X / Refit cell","A / Equip","B / Return");
    left(18,205,102,UI_HINT,"Left/right browse");
    uiCaption(121,202,78,13,UI_LABEL,"L/R rotate");
    right(201,205,101,UI_HINT,armoryView?views[armoryView]:live[armoryHeading]);
}
static void procurement(void) {
    if (!dossierDirty) return;
    dossierDirty=0;
    static const char *const items[]={"Outer sentry","Inner battery","Req relay","Hull mesh","Fire control"};
    static const int itemIcon[]={GAUGE_BATTERY,GAUGE_BATTERY,GAUGE_RELAY,GAUGE_DOCTRINE,GAUGE_DOCTRINE};
    static const char *const note[]={"Restore hull and upgrade the gun.",
        "Restore hull and upgrade the gun.","More requisition after each wave."};
    mast("Base works","PROCUREMENT");
    box(7,37,138,135); box(149,37,164,135); box(7,175,306,45);
    left(17,46,72,UI_LABEL,"SYSTEM");
    cockpitGaugeIcon(102,42,GAUGE_LEVEL,0);
    right(119,46,15,UI_LABEL,"LV");
    for (int i=0;i<5;i++) {
        int y=64+20*i;
        cockpitGaugeIcon(18,y-3,itemIcon[i],0);
        left(36,y,80,i==choice?UI_HOT:UI_HINT,items[i]);
        uiNumber(120,y,13,workRank(0,i),UI_VALUE);
    }
    cockpitFocus(12,61+20*choice,128,14);
    worksStudy(race,choice,kind,variant);
    int funds=game.credits[0], cost=price(0,choice);
    int max=workRank(0,choice)==workLimit(choice);
    cockpitGaugeIcon(220,42,GAUGE_PRICE,0);
    left(237,46,39,UI_LABEL,"PRICE");
    if (max) right(277,46,27,UI_VALUE,"MAX"); else uiNumber(277,46,27,cost,UI_VALUE);
    cockpitGaugeIcon(220,58,GAUGE_CREDIT,0);
    left(237,62,39,UI_LABEL,"FUNDS"); uiNumber(277,62,27,funds,UI_VALUE);
    left(224,78,53,UI_LABEL,max?"":funds>=cost?"LEFT":"SHORT");
    if (max) right(277,78,27,UI_VALUE,"");
    else uiNumber(277,78,27,funds>=cost?funds-cost:cost-funds,funds>=cost?UI_VALUE:UI_ALERT);
    WorkStats quote=workStats(0,choice,kind,variant);
    static const char *const statName[][3]={{"Hull","Shot","Reach"},{"Wave pay","",""},{"Hull","Cycle","Shot"}};
    static const int statIcon[][3]={{GAUGE_HULL,GAUGE_SHOT,GAUGE_REACH},
        {GAUGE_CREDIT,-1,-1},{GAUGE_HULL,GAUGE_CYCLE,GAUGE_SHOT}};
    static const int statScale[][3]={{32,10,60},{16,0,0},{32,50,10}};
    int group=choice<2?0:choice==2?1:2;
    const char *const *names=statName[group];
    left(156,101,73,UI_LABEL,"EFFECT"); right(223,101,30,UI_LABEL,"NOW"); right(266,101,38,UI_LABEL,max?"AT MAX":"NEXT");
    for (int i=0;i<3;i++) {
        int y=116+17*i;
        int direction=(quote.next[i]>quote.now[i])-(quote.next[i]<quote.now[i]);
        if (group==2 && i==1) direction=-direction;
        cockpitGaugeIcon(156,y-2,statIcon[group][i],direction);
        left(174,y,49,UI_BODY,names[i]);
        if (*names[i]) uiNumber(228,y,25,quote.now[i],UI_LABEL);
        else right(228,y,25,UI_LABEL,"");
        if (*names[i] && !max) uiNumber(276,y,28,quote.next[i],UI_VALUE);
        else right(276,y,28,UI_VALUE,*names[i]?"-":"");
        comparisonBar(174,y+9,130,quote.now[i],quote.next[i],statScale[group][i],group==2 && i==1);
    }
    left(18,181,196,UI_BODY,*message?message:choice<3?note[choice]:
         variant?kitName[race][kind]:units[race][kind].name);
    right(215,181,87,UI_LABEL,choice>=3 && !*message?"Fleetwide sample":"");
    actions(198,max?"Max rank":cost>funds?"Need funds":"A / Upgrade","B / Deployment",0);
}
static void commands(void) {
    mast("Command",game.fighting?"WAVE PAUSED":"DEPLOYMENT");
    box(16,39,288,178);
    static const char *const orders[]={"Resume operation","Save checkpoint","Load checkpoint","Return to orbit"};
    static const char *const orderNote[]={
        "Continue with your current formation.","Record this formation and its wave.",
        "Restore the last saved battle.","Leave the operation. Unsaved orders are lost."};
    uiCaption(24,43,272,15,UI_LABEL,"FLIGHT COMMAND");
    for (int i=0;i<4;i++) cockpitChoice(78,61+18*i,164,16,orders[i],choice==i);
    cockpitFocus(70,62+18*choice,180,14);
    uiCaption(24,142,272,18,UI_BODY,orderNote[choice]);
    uiCaption(24,171,272,18,UI_BODY,*message?message:skirmish==2?
              "First to 3 relays. Trailing fleet gets +4 per wave.":"");
    actions(194,"A / Select","B / Resume",0);
}
static void flightDeck(void) {
    static const char *const carrierName[]={"Wayline Seven","Corona of Hours","Mother-of-Echoes"};
    static const char *const heading[][3]={{"BAY 07","CATAPULT","FLYBY"},
        {"VOTIVE GATE","ASCENSION","FLYBY"},{"BROOD THROAT","EXHALATION","FLYBY"}};
    static const char *const call[][3]={
        {"Clamps free.","Light the drive.","Wayline, we have the signal."},
        {"First bell.","The gates part.","May the Hours guide us home."},
        {"A breath.","Wings, unfold.","Mother, can you hear us?"}};
    static const char *const ending[][2]={
        {"The ring is breaking.","Eleven windows. Count them."},
        {"The crown is gone.","The choir sings for itself."},
        {"The dark is opening.","I hear the small ones."}};
    if (reel) {
        int glow=travel<73?travel-43:103-travel;
        glow=bound(glow,0,30);
        slColOffsetAUse(NBG1ON);
        slColOffsetA(glow*2,glow+(glow>>1),glow);
        slColOffsetOn(NBG1ON);
    }
    int beat=travel<SORTIE_RELEASE?0:travel<SORTIE_CLEAR?1:2;
    cinematic(race,reel,(unsigned)travel);
    filmMatte(travel,reel?CINE_FRAMES:SORTIE_FRAMES);
    left(12,6,191,UI_TITLE,reel?"Black Iris":carrierName[race]);
    right(205,7,103,UI_LABEL,reel?(travel<65?"COLLAPSE":"EXTRACTION"):heading[race][beat]);
    left(12,191,192,UI_LABEL,fleetName[race]);
    right(217,191,91,UI_HINT,"Start Skip");
    left(12,206,296,UI_BODY,reel?ending[race][travel>=65]:call[race][beat]);
}
static void bridgeDeck(void) {
    /* The navigator at the right window speaks first. The pilot at
       the left answers before the drive blooms over both figures. */
    static const char *const navigator[3]={"Chief Vale","The Custodian","Little Tide"};
    static const char *const calls[3][PORTS][2]={
        {{"One window lit.","We owe them ten."},
         {"Tanker on fumes.","Give them our berth."},
         {"Who owns this band?","Everyone does."},
         {"I hear a beacon.","Bring them home."},
         {"Five tides, Sen.","We only need four."},
         {"Two suns?","Check the shadows."},
         {"Convoy at the net.","Make a gap."},
         {"Sen, it blinked.","Take us inside."}},
        {{"The glass remembers.","Let it sing."},
         {"They call us thieves.","Hear them out."},
         {"Who takes the throne?","Leave it empty."},
         {"Pilgrims below.","Hold the light."},
         {"One bell left.","Ring it twice."},
         {"A forbidden chord.","Sing it with me."},
         {"I see the children.","Open every door."},
         {"He wears your crown.","Let him keep it."}},
        {{"Where are the small?","Listen beneath us."},
         {"The ice breathes.","Breathe with it."},
         {"It knows our song.","Change the key."},
         {"The eggs are cold.","Surround them."},
         {"One seed remains.","Give it room."},
         {"I hear two.","Answer them both."},
         {"The banks are dry.","Bring the tide."},
         {"Will it swallow us?","We will sing inside."}}
    };
    int beat=travel>=74;
    int lift=travel<32?travel:32;
    int shrink=travel<94?0:travel-94;
    if (shrink<24) lensCabin((38+lift*2)*(24-shrink)/24,travel*15/118);
    /* The jump peaks just before the cut. Settle to the exact stored
       deck colours before the next shot captures the previous picture. */
    int light=bound((travel-114)*2,0,34);
    if (travel>BRIDGE_FRAMES-16) light=bound((BRIDGE_FRAMES-2-travel)*3,0,34);
    slColOffsetAUse(NBG1ON);
    slColOffsetA(race==1?light*3:light,race==1?light*2:light*3,race==2?light*2:light*4);
    slColOffsetOn(NBG1ON);
    transitBridge(race,(unsigned)travel);
    filmMatte(travel,BRIDGE_FRAMES);
    left(12,6,191,UI_TITLE,fleetName[race]);
    right(205,7,103,UI_LABEL,"BRIDGE");
    left(12,191,192,UI_LABEL,beat?captain[race]:navigator[race]);
    right(217,191,91,UI_HINT,"Start Skip");
    left(12,206,296,UI_BODY,calls[race][node][beat]);
    /* Underline the active side of the window. */
    signalBars(beat?12:275,travel);
}
static void drawReveal(void) {
    static int active;
    if (reveal) {
        transitReveal(race,REVEAL_FRAMES-reveal);
        active=1;
    } else if (active) {
        transitReveal(race,REVEAL_FRAMES);
        active=0;
    }
}
static void draw(void) {
    if (screen==COMMAND || screen==LOADOUT || screen==WORKS) heldWorld();
    else if (screen!=EXPEDITION) backdropMotion(frame);
    switch (screen) {
    case EXPEDITION: expeditionDraw(frame); break;
    case TITLE:
        openingPatrol(frame-openingStart);
        logoDraw(frame-openingStart);
        modeRibbon(startMode);
        if (*message) {
            uiCaption(8,201,304,21,UI_ALERT,message);
        } else {
            uiCaption(8,201,304,21,UI_VALUE,"D-pad  Mode       Start  Select fleet       C  Restore");
        }
        break;
    case FLEET: registry();break;
    case PLANETFALL:
        localStage(race,skirmish==2?rival:locale);
        localDraw(frame,skirmish==2?"Stormfront":"Free Skirmish",terrainNote[locale]);
        break;
    case SURVEY:
        lensDraw(travel,frame);
        filmMatte(travel,LENS_DURATION);
        left(12,6,196,UI_TITLE,dispatches[race][node].call);
        right(212,7,96,UI_LABEL,skipSurvey<0?"RETURNING":
              travel<LENS_LOCK?"ACQUIRING":"ORBITAL LOCK");
        left(12,191,177,UI_LABEL,locales[theaterFor(race,node)]);
        right(193,191,115,UI_HINT,"B Chart   Start Skip");
        left(12,206,296,UI_BODY,dispatches[race][node].dispatch);
        break;
    case BRIDGE: bridgeDeck();break;
    case CHART: case FLIGHT: navigation();break;
    case LANDING:
        arena(frame);
        transitLanding(race,90,FIELD_WIDTH/2,(unsigned)travel);
        filmMatte(travel,LANDING_FRAMES);
        left(12,6,191,UI_TITLE,locales[theaterFor(race,node)]);
        right(205,7,103,UI_LABEL,travel<100?"DESCENT":"TOUCHDOWN");
        left(12,191,192,UI_LABEL,dispatches[race][node].call);
        right(217,191,91,UI_HINT,"Start Skip");
        left(12,206,296,UI_BODY,terrainNote[theaterFor(race,node)]);
        break;
    case BRIEF:
        landedWorld();
        drawReveal();
        transmission();
        break;
    case CINEMA: flightDeck();break;
    case LOADOUT: armory();break;
    case FIELD:
        heldFrame=frame;
        arenaForPilot(frame,game.fighting && skirmish && !chartOpen ? selected : -1);
        drawReveal();
        if (!game.fighting) deploymentGrid(column,row,kind,variant,moving);
        else if (chartOpen) tacticalMap(cursor,skirmish?selected:-1,skirmish);
        else if (skirmish) fieldCursor(cursor,selected,wing);
        effectsDraw(!chartOpen || !(frame&3));hud();
        break;
    case RESULT: {
        arena(frame); effectsDraw(1);
        if (frame-resultStart<24) break;
        int storm=skirmish==2,win=outcome()==1,draw=outcome()==2;
        registryPlate(0,28);
        cockpitSeal(10,5);
        left(35,9,164,UI_TITLE,skirmish?locales[locale]:dispatches[race][node].call);
        right(201,10,73,UI_LABEL,"WAVE");
        uiNumber(277,10,31,game.wave,UI_VALUE);
        registryPlate(116,108);
        pilotPortrait(race,10,125);
        left(71,125,167,UI_TITLE,win?"Operation complete":draw?"Mutual destruction":"Operation lost");
        right(240,126,69,win?UI_TEAM:draw?UI_HOT:UI_ALERT,win?"VICTORY":draw?"DRAW":"DEFEAT");
        left(71,141,238,UI_BODY,win&&!skirmish?dispatches[race][node].debrief:
             draw?"Neither side controls the field.":
             storm && game.seals[win?0:1]>STORM_GOAL?
             (win?"Three relays secured. The front is yours.":"The enemy secured three relays."):
             win?"Enemy command core destroyed.":"Regroup and revise your formation.");
        if (skirmish) {
            int ally=storm?game.seals[0]-1:game.base[0];
            int enemy=storm?game.seals[1]-1:game.base[1];
            left(71,164,74,UI_TEAM,storm?"ALLY LOCKS":"ALLY CORE");
            uiNumber(146,164,26,ally>0?ally:0,UI_VALUE);
            left(205,164,76,UI_ALERT,storm?"ENEMY LOCKS":"ENEMY CORE");
            uiNumber(282,164,26,enemy>0?enemy:0,UI_VALUE);
            if (storm) for (int i=0;i<STORM_GOAL;i++) {
                meter(71+35*i,180,31,ally>i,1,RGB(6,31,25));
                meter(277-35*i,180,31,enemy>i,1,RGB(31,11,7));
            } else {
                meter(71,180,103,ally>0?ally:0,24,RGB(6,31,25));
                meter(205,180,103,enemy>0?enemy:0,24,RGB(31,11,7));
            }
        } else {
            left(71,161,238,UI_VALUE,win?reward[node]:objective[node]);
            left(71,179,238,dirtyLog?UI_ALERT:UI_LABEL,message);
        }
        cockpitChoice(10,199,300,17,dirtyLog?"A Retry save      Start Return":
                      skirmish?"Start   Return to fleet":node==BLACK_IRIS && win?
                      "Start   Begin extraction":"Start   Return to orbit",1);
        break;
    }
    case WORKS: procurement();break;
    case COMMAND: commands();break;
    }
}
int main(void) {
    Uint16 previous = 0;
    slInitSystem(TV_320x224, 0, 1);
    slBack1ColSet((void *)0x25e7fffe, RGB(2, 3, 5));
    if (!terrainStoreInit()) {
        slPrint("FIELD DATA READ ERROR",slLocate(2,10));
        slPrint("CHECK DISC AND RESTART",slLocate(2,12));
        for (;;) slSynch();
    }
    musicInit();
    loadLog();
    title();
    for (;;) {
        Uint16 down = ~Smpc_Peripheral[0].data, press = down & ~previous;
        previous = down;
        control(down, press);
        prepareHud();
        draw();
        musicTick();
        frame++;
        present();
    }
}
