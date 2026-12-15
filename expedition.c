#include "expedition.h"
#include "tactics.h"
#include "campaign.h"
#include "display.h"
#include "cockpit.h"
#include "sound.h"
#include "typography.h"
#include "sector.h"
#include "transit.h"
void musicPlay(int);
char *saveLog(void);

/* Flight desk, live command, suspension and debrief belong to the same
   short sortie. Leaving it never replaces the player's battle checkpoint. */
enum { DESK, LIVE, SUSPENDED, DEBRIEF, APPROACH };
static int mode, fleet, chapter, course, result;
static int lastCharge;
static int reveal;
static unsigned fieldFrame, berthStart;
static const char *notice;
typedef struct { const char *call, *signal, *task, *type, *action, *payoff; } Dispatch;
static const Dispatch orders[3][3] = {
    {{"Blue Lantern","Two homesteads are calling on dead air.","Reach each mast. Tap A nearby to restore it.","REPAIR","A / Repair mast","Eleven lamps answer the survey ship."},
     {"The Water Train","The pump hauler is the last water supply.","Keep the amber hauler alive. Dock it at both wells.","CONVOY","Dock the hauler","Water flows past the company meter."},
     {"Aurora Treaty","Toll guns divide the salt quarry.","Break the two marked guns in order. Choose a flank.","SIEGE","Break marked gun","The settlers paint your Kite in dawn colors."}},
    {{"Names in Glass","The exiles' names survive in the nave.","Hold two living allies together on each seal.","CHORUS","Pair on the seal","The lost names are sung at first light."},
     {"The Quiet Bell","Carry one unbroken note west to the pilgrims.","Hold in altar light. A shields you through darkness.","VIGIL","Hold altar light","Its true note opens the pilgrims' stores."},
     {"No Crown","The false regent has barred the cloister.","Defeat each pair of wardens, then occupy the court.","RECLAIM","Clear and occupy","The freed glassblowers forge a new halo."}},
    {{"Small Voices","A clutch calls from the far bank.","Gather the clutch, return it to the nest, then exit.","BROOD","Gather the clutch","The hatchlings return their mother's song."},
     {"Pale Ferry","Two hunting packs circle the nursery.","Track both moving packs. Leave no hunter alive.","HUNT","Hunt marked pack","The living ferry opens a nursery channel."},
     {"The Second Mouth","Buried teeth pin the deep shut.","Bring the lead to each root; tap A to rupture it.","RUPTURE","A / Rend the root","The freed brood molts into ember armor."}}
};
static const char *const boon[]={"Supply cache: +2 opening requisition", "Supply route: +2 income per wave", "Ace pattern: +2 hull and +1 shot"};
static const char *const skill[]={"Field repair", "Prism ward", "Brood rupture"};
static void box(int x,int y,int w,int h) { panel(x,y,w,h,accent[fleet]); }
static void text(int x,int y,int w,int role,const char *s) { uiText(x,y,w,role,UI_LEFT,s); }
static void label(int x,int y,int w,int h,int role,const char *s) { uiCaption(x,y,w,h,role,s); }
static void page(int next) {
    /* clearText latches one presentation before the new panels are painted. */
    if ((mode==LIVE && next==SUSPENDED) || (mode==SUSPENDED && next==LIVE)) {
        backdropMotion(fieldFrame); arena(fieldFrame); effectsDraw(0);
    }
    mode=next; notice=0; lastCharge=-1;
    menuAlpha(next!=LIVE && next!=APPROACH);
    clearText();
}
static void desk(void) {
    chapter=expeditionRank(fleet); if (chapter>2) chapter=2;
    art(7+fleet); page(DESK); musicPlay(0);
}
void expeditionOpen(int race,unsigned berthEpoch) {
    fleet=race; berthStart=berthEpoch; desk();
}
static void launch(void) {
    tacStart(fleet,chapter); course=0; result=0;
    camera=game.field[0][tac.lead].position.u;
    cameraV=WIDTH/2;
    if (camera<85) camera=85; else if (camera>TAC_LENGTH-85) camera=TAC_LENGTH-85;
    landscape(24+fleet*3+chapter,game.locale); musicPlay(1+fleet); page(LIVE);
}
static int sign(int n) { return (n>0)-(n<0); }
int expeditionInput(Uint16 down,Uint16 press) {
    if (mode==DESK) {
        if (press & (PER_DGT_KL|PER_DGT_KU)) { chapter=(chapter+2)%3; notice=0; }
        if (press & (PER_DGT_KR|PER_DGT_KD)) { chapter=(chapter+1)%3; notice=0; }
        if (press & PER_DGT_TB) return 1;
        if (press & (PER_DGT_ST|PER_DGT_TA)) {
            if (chapter>expeditionRank(fleet)) notice="Clear the previous expedition first";
            else {
                page(APPROACH);
                localBegin((fleet+chapter)%3,24+fleet*3+chapter);
            }
        }
    } else if (mode==APPROACH) {
        int state=localTick(press);
        if (state<0) { page(DESK); musicPlay(0); }
        else if (state>0) { launch(); lensRelease(); }
    } else if (mode==SUSPENDED) {
        if (press & PER_DGT_TB) desk();
        else if (press & (PER_DGT_ST|PER_DGT_TY|PER_DGT_TA)) page(LIVE);
    } else if (mode==DEBRIEF) {
        if (result>0 && notice && (press&PER_DGT_TA)) notice=saveLog();
        else if (result<0 && (press&PER_DGT_TA)) launch();
        else if (press & (PER_DGT_ST|PER_DGT_TB)) desk();
    } else {
        if (press & (PER_DGT_ST|PER_DGT_TY)) { page(SUSPENDED); return 0; }
        int u=!!(down&PER_DGT_KR)-!!(down&PER_DGT_KL), v=!!(down&PER_DGT_KD)-!!(down&PER_DGT_KU);
        int previous=tac.stage, lead=tac.lead;
        if (press&PER_DGT_TC) course=!course;
        if (u || v || (press&PER_DGT_TB)) course=0;
        if (course) {
            Point p=game.field[0][lead].position, aim=tacOrderPoint();
            u=sign(aim.u-p.u); v=sign(aim.v-p.v);
        }
        effectsBefore(); result=tacStep(u,v,!!(press&PER_DGT_TB),!!(press&PER_DGT_TA)); effectsAfter();
        if (previous!=tac.stage || lead!=tac.lead) course=0;
        if (previous!=tac.stage) playFx(SFX_CONFIRM);
        int aim=game.field[0][tac.lead].position.u;
        if (aim<85) aim=85; else if (aim>TAC_LENGTH-85) aim=TAC_LENGTH-85;
        int d=aim-camera; camera+=d>5?5:d< -5?-5:d;
        if (result) {
            page(DEBRIEF); reveal=24; musicPlay(result>0?4:5);
            if (result>0) { logExpedition(fleet,chapter); notice=saveLog(); }
        }
    }
    return 0;
}
static void catalog(unsigned frame) {
    const Dispatch *op=&orders[fleet][chapter]; int rank=expeditionRank(fleet);
    registryPlate(0,28);
    cockpitSeal(10,5);
    text(35,9,102,UI_TITLE,"Prism Front");
    text(152,10,55,UI_HINT,"Blocked");
    uiText(211,10,98,UI_LABEL,UI_RIGHT,locales[(fleet+chapter)%3]);
    routeChart(fleet,chapter,frame);
    registryPlate(108,116);
    for (int i=0;i<3;i++) {
        int x=10+i*101;
        cockpitChoice(x,113,98,15,i>rank?"Locked":orders[fleet][i].type,i==chapter);
        if (i==chapter) cockpitFocus(x,113,98,15);
    }
    text(12,133,190,UI_TITLE,op->call);
    uiText(204,134,104,chapter>rank?UI_HOT:UI_LABEL,UI_RIGHT,
           chapter<rank?"CLEARED":chapter>rank?"LOCKED":op->type);
    text(12,147,296,UI_HINT,op->signal);
    text(12,159,296,UI_BODY,op->task);
    text(12,172,296,notice?UI_HOT:UI_LABEL,notice?notice:boon[chapter]);
    text(12,185,296,UI_HINT,"D-pad helm     B change lead     C plot through pass");
    cockpitKey(10,199,96,17,"D-pad Scan");
    cockpitChoice(111,199,98,17,chapter>rank?"Locked":"A Deploy",chapter<=rank);
    cockpitKey(214,199,96,17,"B Back");
}
static void telemetry(void) {
    Vehicle *v=&game.field[0][tac.lead]; int stage=tac.stage;
    const Dispatch *op=&orders[fleet][chapter];
    int trigger=(!fleet && !chapter) || (fleet==2 && chapter==2);
    int hunt=fleet==2 && chapter==1;
    int value=tac.charge,max=60;
    if (stage==2) { value=0;max=1; }
    else if (trigger) { max=240;value=240-tac.pulse; }
    else if (!fleet && chapter==2) max=100;
    else if (hunt) { max=2;value=(game.field[1][stage*2].hp<=0)+(game.field[1][stage*2+1].hp<=0); }
    box(0,0,320,26); text(8,5,135,UI_TITLE,op->call);
    text(148,6,80,UI_LABEL,stage==2?"EXTRACTION":op->type);
    text(236,6,44,UI_LABEL,"SITE"); uiNumber(282,6,26,stage+1,UI_VALUE);
    if (lastCharge!=value) { meter(9,19,302,value,max,accent[fleet]); lastCharge=value; }
    box(0,164,320,60); portrait(fleet,v->kind,v->variant); radar();
    text(51,168,145,UI_TITLE,units[fleet][v->kind].name);
    text(193,169,19,UI_LABEL,"HP"); uiNumber(211,169,25,v->hp,UI_VALUE);
    const char *action=stage==2?"Reach extraction":fleet==2 && !chapter && stage?"Return to nest":
        fleet==1 && chapter==1 && game.tick%240>=120 && !v->shield?"A / Ward or wait":op->action;
    text(51,183,121,UI_BODY,action);
    text(173,183,66,UI_VALUE,course?"On course":"Helm free");
    text(51,196,119,UI_HINT,skill[fleet]); text(175,196,61,UI_LABEL,tac.pulse?"Charging":"Ready");
    label(6,205,308,17,UI_HINT,"D-pad helm    A ability    B lead    C order    Start pause");
}
void expeditionDraw(unsigned frame) {
    if (mode!=SUSPENDED) fieldFrame=frame;
    backdropMotion(fieldFrame);
    if (mode==APPROACH) {
        localStage(fleet,(fleet+1+chapter%2)%3);
        localDraw(frame,orders[fleet][chapter].call,orders[fleet][chapter].signal);
        return;
    }
    if (mode==DESK) { catalog(frame-berthStart); return; }
    arena(fieldFrame);
    effectsDraw(mode!=SUSPENDED);
    if (mode==LIVE) { telemetry(); return; }
    if (mode==DEBRIEF && reveal>0) { reveal--; return; }
    const Dispatch *op=&orders[fleet][chapter];
    registryPlate(0,28);
    cockpitSeal(10,5);
    text(35,9,169,UI_TITLE,op->call);
    uiText(206,10,102,UI_LABEL,UI_RIGHT,locales[game.locale]);
    registryPlate(116,108);
    pilotPortrait(fleet,10,125);
    if (mode==SUSPENDED) {
        text(71,126,237,UI_TITLE,"Holding position");
        text(71,143,237,UI_BODY,"Go back to abandon this sortie.");
        text(71,159,237,UI_HINT,"Your battle checkpoint will stay intact.");
        text(71,177,237,UI_LABEL,skill[fleet]);
        cockpitChoice(10,199,148,17,"Start Resume",1);
        cockpitKey(162,199,148,17,"B Abort sortie");
        return;
    }
    text(71,125,155,UI_TITLE,result>0?"Signal recovered":"Signal lost");
    uiText(229,126,79,UI_LABEL,UI_RIGHT,op->type);
    text(71,142,237,UI_BODY,result>0?op->payoff:
         !fleet && chapter==1?"The hauler did not reach safe harbor.":
         fleet==1 && !chapter?"One voice cannot hold the chorus.":"The wing went dark before extraction.");
    text(71,160,237,UI_VALUE,result>0?(chapter==2?aceName[fleet]:boon[chapter]):"Switch lead or use your wing ability.");
    text(71,177,237,notice?UI_ALERT:UI_LABEL,
         notice?notice:result>0?"Wing record saved":"Reinforcements await your command.");
    cockpitChoice(10,199,300,17,result<0?"A Retry      Start Flight desk":
                  notice?"A Retry save      Start Flight desk":"Start   Flight desk",1);
}
