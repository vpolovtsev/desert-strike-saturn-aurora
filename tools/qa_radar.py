#!/usr/bin/env python3
"""Measure radar HUD stores in a native dense-match simulation (not hardware FPS)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "qa"


def radar_source() -> str:
    source = (ROOT / "console.c").read_text(encoding="utf-8")
    start = source.index("void radar(void) {")
    brace = source.index("{", start)
    depth = 0
    for end in range(brace, len(source)):
        if source[end] == "{":
            depth += 1
        elif source[end] == "}":
            depth -= 1
            if depth == 0:
                break
    function = source[start:end + 1]
    pattern = r"hud\[\(170\+y\)\*512\+247\+x\]\s*=\s*(.*?);"
    function, count = re.subn(pattern, r"radar_write(x, y, \1);", function, count=1, flags=re.S)
    if count != 1:
        raise ValueError("could not identify sole radar HUD word assignment")
    return function


def harness() -> str:
    return r'''#include <stdio.h>
#include <stdlib.h>
#include "battle.h"
#include "tactics.h"
typedef unsigned short Uint16;
typedef unsigned int Uint32;
#define RGB(r,g,b) ((Uint16)(0x8000 | (r) | ((g)<<5) | ((b)<<10)))
int camera;
static int radarFresh=1;
static Uint16 screen[29][66];
static unsigned long stores;
static void radar_write(int x, int y, Uint16 color) {
    if (x<0 || x>=66 || y<0 || y>=29) { fprintf(stderr,"out of bounds: %d,%d\n",x,y); exit(2); }
    if (!radarFresh && screen[y][x]==color) { fprintf(stderr,"unchanged write: %d,%d\n",x,y); exit(2); }
    screen[y][x]=color; ++stores;
}
static int gateBlocked(const TacGate *g, int u, int v) {
    return u>=g->u0 && u<=g->u1 &&
        (g->split ? (v>=g->lo && v<=g->hi) : (v<g->lo || v>g->hi));
}
''' + radar_source() + r'''
static Uint16 oracle[29][66];
static int inside(int x, int y, int px, int py, int size) {
    return x>=px && x<px+size && y>=py && y<py+size;
}
static void reference(void) {
    int expedition=game.mission==-2, length=expedition?TAC_LENGTH:LENGTH;
    int left=(camera-82)*66/length, right=(camera+82)*66/length;
    if (left<0) left=0;
    if (right>=66) right=65;
    for (int y=0;y<29;y++) for (int x=0;x<66;x++) {
        int side[2]={0,0}, ground=0, target=0;
        for (int s=0;s<2;s++) {
            if (!expedition) for (int t=0;t<3;t++) {
                Point p=building(s,t);
                int size=t+1, px=p.u*(66-size)/LENGTH, py=p.v*(29-size)/FIELD_WIDTH;
                if (px<0 || py<0 || px+size>66 || py+size>29) {
                    fprintf(stderr,"building outside radar: %d,%d tier %d\n",px,py,t); exit(2);
                }
                if ((t<2 ? game.fort[s][t].hp>0 : game.base[s]>0) &&
                    inside(x,y,px,py,size)) side[s]=1;
            }
            for (int i=0;i<game.count[s];i++) {
                Vehicle *v=&game.field[s][i];
                int u=v->position.u, lane=v->position.v, width=expedition?WIDTH:FIELD_WIDTH;
                if (v->hp<=0) continue;
                if (u<0) u=0; else if (u>length) u=length;
                if (lane<0) lane=0; else if (lane>width) lane=width;
                int px=(u*(expedition?3884:6991))>>16;
                int py=(lane*(expedition?22119:10054))>>16;
                if (inside(x,y,px,py,2)) side[s]=1;
            }
        }
        if (expedition) {
            int u=x*1079/65, v=y*79/28;
            const TacGate *g=tacGates[game.race[0]][tac.chapter];
            ground=gateBlocked(&g[0],u,v) || gateBlocked(&g[1],u,v);
            target=inside(x,y,tac.site.u*64/TAC_LENGTH,tac.site.v*26/WIDTH,3);
        }
        if (stormMode()) {
            Point p=activeRelay();
            int dx=abs(x-p.u*65/LENGTH), dy=abs(y-p.v*28/FIELD_WIDTH);
            target=(dx==2 && dy<2) || (dy==2 && dx<2);
        }
        int view=x==left || x==right || (x>left && x<right && (y==0 || y==28));
        oracle[y][x]=side[1] ? RGB(31,9,6) : side[0] ? RGB(9,29,21) :
            target ? RGB(31,23,6) : view ? RGB(18,23,19) :
            ground ? RGB(6,13,16) : (x%8==0 || y%7==0) ? RGB(4,10,10) : RGB(2,7,7);
    }
}
static void compare(void) {
    reference();
    for (int y=0;y<29;y++) for (int x=0;x<66;x++) if (screen[y][x]!=oracle[y][x]) {
        fprintf(stderr,"radar mismatch %d,%d got %u expected %u\n",x,y,screen[y][x],oracle[y][x]); exit(2);
    }
}
static void scan(void) { radar(); compare(); }
int main(void) {
    camera=300;
    for (int race=0;race<3;race++) for (int mission=-1;mission<8;mission++)
        for (int locale=0;locale<3;locale++) {
            operation(race,locale,race,mission,KINDS,31);
            scan();
            for (int s=0;s<2;s++) for (int t=0;t<3;t++) {
                Point p=building(s,t);
                if (t==0 && p.v!=(s ? 2 : 174)) { fprintf(stderr,"sentry v=%d\n",p.v); return 3; }
                if (t==0 && p.v*28/FIELD_WIDTH!=(s ? 0 : 27)) {
                    fprintf(stderr,"sentry radar y out of range\n"); return 3;
                }
                game.count[s]=1;
                game.field[s][0].position=p;
                game.field[s][0].hp=1;
                scan();
                if (t<2) game.fort[s][t].hp=0; else game.base[s]=0;
                scan();
                game.count[s]=0;
                scan();
                if (t<2) game.fort[s][t].hp=1; else game.base[s]=1;
                scan();
            }
        }
    for (int locale=0;locale<3;locale++) {
        newStorm(0,locale,locale);
        for (int phase=1;phase<=3;phase++) {
            game.seals[0]=phase;
            scan();
            game.field[0][0].position=activeRelay();
            scan();
        }
    }
    for (int race=0;race<3;race++) for (int chapter=0;chapter<3;chapter++) {
        tacStart(race,chapter);
        scan();
        camera=700; scan(); camera=300;
    }
    newMatch(2,2);
    game.fighting=1;
    for (int s=0;s<2;s++) {
        game.count[s]=MAX_UNITS;
        for (int i=0;i<MAX_UNITS;i++) {
            Vehicle *v=&game.field[s][i];
            v->position.u=80+i*10; v->position.v=(i*17)%FIELD_WIDTH;
            v->hp=10; v->kind=0;
        }
    }
    radarFresh=1; unsigned long beforeFresh=stores; scan();
    unsigned long fresh=stores-beforeFresh, total=0, min=~0UL, max=0;
    for (int frame=0;frame<420;frame++) {
        if (frame) battle();
        camera=300 + (frame%120<60 ? frame%60 : 59-frame%60)*2;
        unsigned long before=stores; scan(); unsigned long writes=stores-before;
        if(writes<min)min=writes; if(writes>max)max=writes; total+=writes;
        if(frame==0 && writes!=0) { fprintf(stderr,"identical frame wrote %lu words\n",writes);return 5; }
        if(frame==1) { before=stores; scan(); if(stores!=before)return 6; }
    }
    printf("{\"frames\":420,\"radar_pixels\":1914,\"fresh_writes\":%lu,\"total_writes\":%lu,\"min_writes\":%lu,\"max_writes\":%lu,\"average_writes\":%.3f,\"naive_full_redraw_lower_bound\":%lu,\"note\":\"native host store counts; not hardware FPS\"}\n",fresh,total,min,max,(double)total/420,420UL*1914UL);
    return 0;
}
'''


def vcvars() -> Path | None:
    found = shutil.which("cl.exe")
    if found:
        return None
    candidates = [Path(os.environ.get("VSINSTALLDIR", "")) / "VC/Auxiliary/Build/vcvars64.bat"]
    for root in (Path(os.environ.get("ProgramFiles", r"C:\Program Files")), Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))):
        candidates.extend(root.glob("Microsoft Visual Studio/*/*/VC/Auxiliary/Build/vcvars64.bat"))
    return next((p for p in candidates if p.is_file()), None)


def main() -> int:
    work=OUT/'radar-host'
    work.mkdir(parents=True, exist_ok=True)
    source = work / "qa_radar.c"
    exe = work / "qa_radar.exe"
    source.write_text(harness(), encoding="utf-8")
    setup = vcvars()
    command = work / "measure_radar.cmd"
    command.write_text('@echo off\n' + (f'call "{setup}" >nul || exit /b 1\n' if setup else '')
                       + f'cl /nologo /O2 /std:c11 /I"{ROOT}" "{source}" "{ROOT/"battle.c"}" "{ROOT/"tactics.c"}" /Fe:"{exe}" || exit /b 1\n'
                       + f'"{exe}" > "{OUT/"radar-writes.json"}"\n',encoding="utf-8")
    subprocess.run(["cmd.exe","/d","/c",str(command)],cwd=work,check=True)
    report=json.loads((OUT/"radar-writes.json").read_text())
    print(json.dumps(report,indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
