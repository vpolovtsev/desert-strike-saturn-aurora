"""Cut the field guide's silent previews from isolated Saturn recordings.

Use PNG anchors, not wall clock timings. Each clip is a contiguous excerpt.
Only crop the border and scale by an integer. No animation is synthesised.
"""
import argparse
from collections import deque
import json
from pathlib import Path
import subprocess
from zlib import crc32

import cv2
import numpy as np

from solstice_film import transcode, ffmpeg, check, OUTPUT
from terrain_proof import native
from planetfall_optics import evaluate


def cuts(group):
    if group=='orbits':
        for i in range(24):
            label='%d-%d'%divmod(i,8)
            yield 'course-'+label,'route-'+label,'orbit-'+label,0,10
    if group=='storm':
        for name in ('mesa','vault','fen'):
            yield 'crossing-'+name,name+'-home',name+'-enemy',35,5
    if group=='dense':
        yield 'engagement','01-dense-approach','04-base-pan',10,10
    if group=='worlds':
        for n in '012':
            yield 'globe-'+n,'world-'+n,'home-'+n,72,8


def open_encoder(dest):
    args=[str(ffmpeg()),'-nostdin','-y','-loglevel','error','-f','rawvideo',
          '-pix_fmt','bgr24','-s','320x224','-framerate','60000/1001','-i','-',
          '-vf','scale=640:448:flags=neighbor,setsar=1','-an','-c:v','libx264',
          '-preset','medium','-threads','3','-crf','17','-pix_fmt','yuv420p',
          '-movflags','+faststart',str(dest)]
    return subprocess.Popen(args,stdin=subprocess.PIPE)


def clip_group(group,run,source):
    v=cv2.VideoCapture(str(source))
    check(v.isOpened() and abs(v.get(cv2.CAP_PROP_FPS)-59.94)<.1,
          'Expected NTSC movie')
    position=-1
    rows=[]
    for name,left,right,before,extra in cuts(group):
        dest=OUTPUT/(name+'.mp4')
        a,b=(native(cv2.imread(str(run/(s+'.png')))) for s in (left,right))
        ca,cb=crc32(a.tobytes()),crc32(b.tobytes())
        history=deque(maxlen=before+1)
        begin=stop=proc=None
        views=set()
        try:
            while True:
                ok,pic=v.read()
                if not ok:
                    # Allow the last capture to coincide with the last recorded picture.
                    check(stop is not None and position+extra>=stop,name+': missing PNG anchor in movie')
                    break
                position+=1
                code=crc32(pic.tobytes())
                if proc is None:
                    history.append(pic)
                    if code!=ca or not np.array_equal(pic,a):
                        continue
                    begin=position-len(history)+1
                    proc=open_encoder(dest)
                    for old in list(history)[:-1]:
                        proc.stdin.write(old.tobytes())
                    history.clear()
                if group=='orbits' and stop is not None:
                    check(np.array_equal(pic[190:217,10:190],b[190:217,10:190]),
                          name+': approach cut through a return to the chart')
                views.add(crc32(pic[36:151].tobytes()))
                proc.stdin.write(pic.tobytes())
                if stop is None and code==cb and np.array_equal(pic,b):
                    stop=position+extra
                if position==stop:
                    break
        finally:
            if proc:
                proc.stdin.close()
                check(proc.wait()==0,'Failed encoding '+name)
        cap=cv2.VideoCapture(str(dest))
        count=int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        cap.release()
        check(count==position-begin+1,name+': frame count mismatch')
        check(len(views)>=90 if group=='orbits' else len(views)>30,
              name+': insufficient motion')
        rows.append(dict(name=name,begin=begin,end=position+1,frames=count,views=len(views),
                         bytes=dest.stat().st_size))
    v.release()
    return rows


def lighting(run,rows):
    # The PNG button press supplies the approximate anchor. Align the
    # read-only state to an actual video field using opaque actors alone.
    checks=[]
    for (_,label,_,before,_),row in zip(cuts('storm'),rows):
        sample=evaluate(run,label,row['begin']+before)
        check(sample['opaque_rgb_matches']>2000 and sample['bare_pixels']>15000,
              label+': insufficient actor or terrain coverage')
        check(sample['bare_matches']==sample['bare_pixels'],label+': NBG1 grade mismatch')
        for name,effect in sample['effects'].items():
            check(effect['blend_matches']==effect['distinguishable'],
                  f'{label}: colour calculation mismatch in {name}')
        for category in ('air','contact','grid'):
            hits=sum(e['blend_matches'] for k,e in sample['effects'].items() if k.startswith(category))
            check(hits>=100,f'{label}: too few visible {category} samples')
        checks.append(sample)
    check(len(checks)==3,'Expected all three weather records')
    report=dict(run=str(run),captures=checks)
    (OUTPUT/'optics-aligned.json').write_text(json.dumps(report,indent=2)+'\n')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('group',choices=['orbits','worlds','storm','dense'])
    p.add_argument('report',type=Path)
    args=p.parse_args()
    run=Path(json.loads(args.report.read_text(encoding='utf-8-sig'))['run'])
    rows=clip_group(args.group,run,transcode(run))
    if args.group=='storm':
        lighting(run,rows)
    out=dict(run=str(run),clips=rows)
    (OUTPUT/(args.group+'-clips.json')).write_text(json.dumps(out,indent=2)+'\n')
    print(args.group,len(rows),'clips,',sum(q['frames'] for q in rows),'frames,',
          sum(q['bytes'] for q in rows),'bytes')


if __name__=='__main__':
    main()
