"""Verify visible ink in native Mednafen captures from scenarios/letterpress.json.

Match complete glyphs, not just bounds: a centered ellipsis or a ghost from a
previous selection must not count as a centered, readable label.
"""
import ast
import json
import re
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
# Actual RGB555 pigments, expanded as in native Mednafen snapshots.
INK = [(248,248,240)] * 3
MUTED = [(40,232,224), (248,192,72), (112,248,152)]
TRIM = MUTED


def fonts():
    source = (ROOT/'typeface.h').read_text()
    body = {ast.literal_eval(k): (int(w), list(map(int, rows.split(','))))
            for k,w,rows in re.findall(r"G\(('(?:\\.|[^'\\])'),(\d+),([\d,]+)\)", source)}
    caps = {chr(65+i): (int(w),list(map(int, rows.split(','))))
            for i,(w,rows) in enumerate(re.findall(r'\{(\d+),\{([\d,]+)\}\}', source.split('deckCaps[26]')[1]))}
    return body,caps


def glyph_mask(text, body, caps, title):
    # No fitting or alignment code from the game. Lay out the complete string
    # at (0,0) and remove its transparent border before comparing shapes.
    pieces = []
    for ch in text.upper() if title else text:
        display = title and ch in caps
        w,rows = (caps if display else body)[ch]
        dy = 2 if title and not display and len(rows)<=7 else 0
        block = np.zeros((9,w+1),dtype=bool)
        for y,bits in enumerate(rows):
            for x in range(w): block[y+dy,x] = bool(bits & (1 << (w-1-x)))
        pieces.append(block)
    mask = np.hstack(pieces)
    y,x = np.where(mask)
    return mask[y.min():y.max()+1,x.min():x.max()+1]


def opening_frames(run, frame):
    """Find the first completed menu in the movie, then examine *every* frame
    back to the prior field HUD. Do not use host timestamps or assume a rate."""
    from collections import deque
    import cv2

    def probes(name, regions):
        a = frame(name) >> 3
        result = []
        for x,y,w,h,color in regions:
            region = np.s_[y:y+h,x:x+w]
            mask = np.all(a[region]==(np.array(color)>>3),axis=2)
            if mask.sum()<10: raise ValueError(f'{name}: missing reference ink at {x,y}')
            result.append((region,mask,np.array(color)>>3))
        return result

    v = cv2.VideoCapture(str(run/'display.mov'))
    result = {}
    for name,before,prev_label in [('works-sentry','court-deploy',8),('pause','court-live',84)]:
        fittings = ([(20,37,108,3,TRIM[1]),(20,64,95,10,INK[1]),(162,198,134,17,INK[1])]
                    if name=='works-sentry' else
                    [(40,39,240,3,TRIM[1]),(78,61,130,16,INK[1]),(162,194,134,17,INK[1])])
        regions = probes(name,[(38,8,176,17,INK[1]),*fittings])
        prior = probes(before,[(8,7,46,8,MUTED[1]),(prev_label,208,74,13,INK[1])])
        history = deque(maxlen=180)
        while True:
            ok,raw = v.read()
            if not ok: raise ValueError(f'{name}: no complete menu in movie')
            rgb = cv2.resize(raw,(330,240),interpolation=cv2.INTER_AREA)[8:232,5:325,::-1] >> 3
            def scores(p):
                return [float(np.all(rgb[r][mask]==col,axis=1).mean()) for r,mask,col in p]
            vis = scores(regions)
            old = min(scores(prior))==1
            scenery = rgb[44:150,:12].max()>8
            history.append((old,vis,scenery))
            if min(vis)==1: break
        end = int(v.get(cv2.CAP_PROP_POS_FRAMES))-1
        last = max((i for i,(old,vis,_) in enumerate(history) if old and max(vis)<.08),default=-1)
        if last<0: raise ValueError(f'{name}: no preceding intact field HUD')
        change = list(history)[last:]
        for i,(_,vis,scenery) in enumerate(change):
            if not scenery or (max(vis)>=.08 and min(vis)!=1):
                raise ValueError(f'{name}: incomplete overlay or lost scenery on frame {end-len(change)+1+i}: {vis}')
        result[name] = dict(last_field=end-len(change)+1,first_complete=end,
                            intervening_frames=len(change)-2,partially_painted=0)
    v.release()
    return result



def verify(run):
    body,caps = fonts()
    report = []
    @lru_cache(None)
    def frame(name):
        with Image.open(run/(name+'.png')) as im:
            if im.size!=(330,240): raise ValueError(f'{name}: expected native 330x240 capture')
            return np.array(im.convert('RGB').crop((5,8,325,232)))

    def caption(name,race,rect,text,style='ink'):
        x,y,w,h = rect
        observed = frame(name)[y:y+h,x:x+w]
        ink = (MUTED if style=='muted' else INK)[race]
        mask = np.all(observed==ink,axis=2)
        yy,xx = np.where(mask)
        if not len(xx): raise ValueError(f'{name}: no ink for {text!r} in {rect}')
        l,t,r,b = int(xx.min()),int(yy.min()),w-int(xx.max())-1,h-int(yy.max())-1
        shape = mask[t:h-b,l:w-r]
        if not np.array_equal(shape,glyph_mask(text,body,caps,style=='title')):
            raise ValueError(f'{name}: {text!r} missing, clipped or overprinted in {rect}')
        if abs(l-r)>1 or abs(t-b)>1: raise ValueError(f'{name}: {text!r} margins {l,t,r,b}')
        report.append(dict(frame=name,label=text,rect=rect,margins_LTRB=(l,t,r,b)))

    def mast(name,race,title,station):
        caption(name,race,(38,4,176,28),title,'title')
        caption(name,race,(214,7,93,22),station,'muted')

    def rail(name,race,y,labels):
        w = 88 if len(labels)==3 else 134
        for i,text in enumerate(labels): caption(name,race,(24+i*(w+4),y,w,17),text)

    caption('title',0,(57,194,206,26),'Black Iris / Press Start','title')
    for name,r,fleet,station in [('union',0,'Meridian Union','M-01 / SURVEY'),
            ('court',1,'Aurelian Court','A-02 / VOTIVE'), ('choir',2,'Marrow Choir','C-03 / CANTICLE')]:
        mast(name,r,fleet,station)
        rail(name,r,198,['Start / Chart','Z / Theatre','C / Restore'])
    rail('court-local',1,198,['Start / Deploy','Z / Theatre','C / Restore'])
    for name,r,title in [('union-chart',0,'The Last Mile'),('choir-chart',2,'A Voice for the Deep')]:
        mast(name,r,title,'STAR CHART'); rail(name,r,198,['D-pad / Scan','A / Plot course','B / Registry'])
    mast('approach',0,'The Last Mile','IN TRANSIT')
    caption('approach',0,(93,198,134,17),'Start / Skip approach')
    mast('brief',0,'Last Light','DISPATCH'); rail('brief',0,198,['A / Deploy','B / Return to orbit'])
    mast('manual',0,'Field manual','SIGNAL CHANNEL'); rail('manual',0,194,['C / Briefing','A / Deploy','X / Mute'])
    caption('carrier',0,(5,0,200,23),'Wayline Seven','title')
    caption('carrier',0,(210,3,104,17),'BAY 07','muted')
    rail('armory',1,186,['X / Refit cell','A / Equip','B / Return'])
    for name,r,live in [('union-deploy',0,False),('court-deploy',1,False),('settled',0,False),
                        ('union-live',0,True),('court-live',1,True)]:
        labels = ['L / R PAN','Y PAUSE','ALLY','FOE'] if live else ['A BUY','B TYPE','X WORKS','START GO']
        for i,text in enumerate(labels):
            x = 8+76*i
            if live and i>=2:
                color = (56,224,184) if i==2 else (248,72,64)
                if not np.all(frame(name)[211:217,x+7:x+12]==color): raise ValueError(f'{name}: {text} swatch')
                caption(name,r,(x+16,208,54,12),text)
            else: caption(name,r,(x,206,74,16),text)

    def focus(name,x,y,w,h,step,n,choice):
        for i in range(n):
            top = y+step*i
            for edge in (x,x+w-1):
                mask = np.all(frame(name)[top:top+h,edge]==TRIM[1],axis=1)
                if bool(mask.all())!=(i==choice): raise ValueError(f'{name}: focus at {edge}, row {i}')

    for name,choice in [('works-sentry',0),('works-relay',2),('works-mesh',3)]:
        mast(name,1,'Base works','PROCUREMENT')
        rail(name,1,198,['Need funds' if choice==3 else 'A / Upgrade','B / Deployment'])
        focus(name,12,61,128,14,20,5,choice)
    for name,choice in [('pause',0),('saved',1),('leave',3)]:
        mast(name,1,'Command','WAVE PAUSED'); rail(name,1,194,['A / Select','B / Resume'])
        for i,text in enumerate(['Resume operation','Save checkpoint','Load checkpoint','Return to orbit']):
            caption(name,1,(78,61+18*i,164,16),text)
        focus(name,70,62,180,14,18,4,choice)
    caption('saved',1,(24,171,272,18),'Checkpoint saved')
    caption('debrief',0,(47,60,249,21),'Operation complete','title')
    caption('debrief',0,(46,149,228,19),'Start / Return to orbit')
    out = run
    openings = opening_frames(run,frame)
    (out/'letterpress-ink.json').write_text(json.dumps({'run':str(run),'openings':openings,'captions':report},indent=2))
    sheet = Image.new('RGB',(960,448))
    for i,name in enumerate(['union','choir-chart','works-sentry','court-live','saved','debrief']):
        sheet.paste(Image.fromarray(frame(name)),(320*(i%3),224*(i//3)))
    sheet.save(out/'letterpress-ui.png')
    print(f'{len(report)} complete captions; opposing margins differ by at most one native pixel. Six focus states and four team swatches verified.')
    print(json.dumps(openings))


if __name__=='__main__': verify(Path(sys.argv[1]).resolve())
