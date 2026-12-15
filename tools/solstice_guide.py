"""Make an offline Solstice flight guide from the verified retail-style CUE.

The comparison page appears only when the earlier Lantern captures exist.
The page embeds real footage and cropped emulator PNGs. It never emulates
a game, composites alternate art over the video or requests network access.
"""
import argparse
from base64 import b64encode
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

import cv2
import numpy as np
from PIL import Image

from solstice_film import FLEETS, OUTPUT, ROOT, check, ffmpeg
from solstice_layout import RECORD, _files
from solstice_proof import coff_symbols, verify_program
from terrain_proof import native

THEATERS=('mesa','vault','fen')
LIGHTS=('Daylight','Sunrise','Rainfall','Dusk','Moonlight','Eclipse')


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def run(name):
    report=read(OUTPUT/('disc-'+name+'.json'))
    check(Path(report['cue']).resolve()==(OUTPUT/'disc/game.cue').resolve(),
          name+': recording from wrong build')
    return Path(report['run'])


def table(source,symbol,count):
    text=source.split(symbol+'[',1)[1].split('};',1)[0]
    values=re.findall(r'"([^"]*)"',text)
    check(len(values)==count,f'{symbol}: expected {count} entries, saw {len(values)}')
    return values


def encoded(data):
    return b64encode(data).decode('ascii')


def png(image):
    ok,buffer=cv2.imencode('.png',image,[cv2.IMWRITE_PNG_COMPRESSION,6])
    check(ok,'Cannot encode PNG')
    return 'data:image/png;base64,'+encoded(buffer)


def still(directory,key):
    path=directory/(key+'.png')
    shot=cv2.imread(str(path))
    check(shot is not None and shot.shape[:2]==(240,330),'Wrong native dimensions '+str(path))
    return png(native(shot))


def wordmark():
    # Read the same 8-bit logo and RGB555 inks linked into the game.
    raw=(ROOT/'assets/solstice-type.bin').read_bytes()
    indices=np.frombuffer(raw,'u1',offset=512).reshape(96,192)
    ink=np.frombuffer(raw,'>u2',count=256)[indices]
    channels=[8*((ink>>k)&31) for k in (10,5,0)]
    return png(np.dstack([*channels,(indices>0)*255]).astype('u1'))


def picture_pairs(disc):
    previous=OUTPUT.parent/'lantern'
    items=[
        ('Title','story','title','menu','title'),
        ('Fleet','story','fleet','menu','union'),
        ('Chart','story','chart','brief','chart'),
        ('Briefing','story','brief','brief','brief'),
        ('Sorties','flight','r0-desk','wings','r0-c0-desk'),
        ('Copper Mesa','tour','mesa-mid','storm','mesa-mid'),
        ('Gilded Vault','tour','vault-mid','storm','vault-mid'),
        ('Suture Fen','tour','fen-mid','storm','fen-mid'),
        ('Formation','crowd','02-dense-engagement','dense','02-dense-engagement'),
        ('Victory','win','result','win','result')]
    if not all((previous/('release-'+k+'.json')).is_file() for _,k,*_ in items):
        return []
    pairs=[]
    for name,old,first,current,last in items:
        path=Path(read(previous/('release-'+old+'.json'))['run'])
        if not (path/(first+'.png')).exists():
            return []
        pairs.append(dict(label=name,before=still(path,first),after=still(disc[current],last)))
    return pairs


def assemble():
    src=(ROOT/'campaign.c').read_text(encoding='utf8')
    combat=(ROOT/'battle.c').read_text(encoding='utf8')
    orders=table((ROOT/'expedition.c').read_text(encoding='utf8'),'orders',54)
    factions=table(combat,'factions',3)
    scripts=table(src,'dispatches',96)
    campaigns=table(src,'campaignName',3)
    crews=table(src,'captain',3)
    ships=table(src,'fleetName',3)
    notes=table(src,'terrainNote',3)
    objectives=table(src,'objective',8)
    rewards=table(src,'reward',8)
    terrain=table(combat,'locales',3)
    atlas=(ROOT/'assets/route-atlas.bin').read_bytes()
    fields=(ROOT/'assets/solstice-fields.bin').read_bytes()
    archive=read(OUTPUT/'release.json')
    digest=hashlib.sha256((ROOT/archive['file']).read_bytes()).hexdigest()
    check(digest==archive['sha256'],'archive changed')
    for file,expected in archive['members'].items():
        check(hashlib.sha256((OUTPUT/'disc'/file).read_bytes()).hexdigest()==expected,
              file+': changed after extraction')
    disc={k:run(k) for k in ('film','fields','orbits','wings','brief','worlds','menu','dense','storm','win')}
    symbols=coff_symbols(OUTPUT/'disc/game.coff')
    program=_files((OUTPUT/'disc/game.iso').read_bytes())['0.BIN']
    for path in disc.values():
        verify_program(path,symbols,program)
    films=read(OUTPUT/'film-proof.json')
    check(Path(films['run'])==disc['film'],'stale film evidence')
    dense=read(disc['dense']/'formation-raster.json')
    check(dense['game_state']['live']==[40,40] and dense['on_screen_bodies']==80,
          'Missing 80-unit engagement')
    lighting=read(OUTPUT/'optics-aligned.json')
    check(Path(lighting['run'])==disc['storm'] and len(lighting['captures'])==3,
          'Missing flyover analysis')
    movies=list(FLEETS)
    for group in ('orbits','worlds','storm','dense'):
        summary=read(OUTPUT/(group+'-clips.json'))
        check(Path(summary['run'])==disc[group],'stale clips '+group)
        movies.extend(k['name'] for k in summary['clips'])
    check(len(set(movies))==34,'Incomplete movie list')
    teams=[]
    for r,name in enumerate(FLEETS):
        chart=struct.unpack_from('>I',atlas,r*4)[0]
        steps=films['fleets'][name]['shots']
        times={k:round((steps[k]['frame']-steps['chart']['frame'])/films['fps'],3)
               for k in ('chart','orbit','launch','pass','bridge','phase','touch','dispatch')}
        team=dict(name=factions[r],fleet=name,title=campaigns[r],captain=crews[r],ship=ships[r],
                  rooms={k:still(disc['film'],name+'-'+k) for k in ('fleet','pass','bridge','ending')},
                  chapter=times,ports=[],missions=[])
        for n in range(8):
            key=f'{r}-{n}'
            i=8*r+n
            call,line,hint,_=scripts[4*i:4*i+4]
            fix=struct.unpack_from('>HBB',atlas,chart+4*n)
            team['ports'].append(dict(key=key,name=call,quote=line,tip=hint,goal=objectives[n],
                reward=rewards[n],light=LIGHTS[fields[i*RECORD+7]],area=fields[i*RECORD+5],xy=fix,
                route=still(disc['orbits'],'route-'+key),orbit=still(disc['orbits'],'orbit-'+key),
                brief=still(disc['fields'],'d'+key),field=still(disc['fields'],'p'+key)))
        for n in range(3):
            label=f'r{r}-c{n}'
            i=3*r+n
            call,line,task,kind,action,_=orders[i*6:i*6+6]
            pictures={k:still(disc['wings'],label+'-'+k) for k in ('desk','world','field','gate','debrief')}
            team['missions'].append(dict(name=call,kind=kind,quote=line,goal=task,tip=action,
                area=fields[(24+i)*RECORD+5],light=LIGHTS[fields[(24+i)*RECORD+7]],**pictures))
        teams.append(team)
    worlds=[]
    for i,key in enumerate(THEATERS):
        shots={k:still(disc['storm'],key+'-'+k) for k in ('home','mid','enemy')}
        worlds.append(dict(name=terrain[i],key=key,note=notes[i],
                      globe=still(disc['worlds'],f'world-{i}'),**shots))
    for group,count in [('orbits',24),('fields',24),('wings',9),('brief',21),('worlds',4),('menu',20),('win',4)]:
        proof=read(OUTPUT/(group+'-proof.json'))
        check(Path(proof['run'])==disc[group] and len(proof['results'])==count,
              group+': incomplete or stale scene proof')
    data=dict(logo=wordmark(),fleets=teams,worlds=worlds,pairs=picture_pairs(disc),hash=digest,
              crowd=still(disc['dense'],'03-burst'),title=still(disc['menu'],'title'),
              manual=still(disc['brief'],'manual'),media=movies)
    return data


def screenshots(dest):
    '''Publish small native demo images without disc, firmware or pilot data.'''
    dest.mkdir(parents=True,exist_ok=True)
    wanted=(('menu','title','title'),('film','court-bridge','bridge'),
            ('film','union-pass','wayline'),('menu','choir','choir'),
            ('dense','02-dense-engagement','formation'),('wings','r1-c1-desk','route'),
            ('storm','mesa-mid','mesa'),('storm','vault-mid','vault'),('storm','fen-mid','fen'))
    for group,name,key in wanted:
        shot=native(cv2.imread(str(run(group)/(name+'.png'))))
        check(cv2.imwrite(str(dest/(key+'.png')),shot),'cannot write still '+key)
    preview(dest/'approach.webp')


def preview(out):
    # Every fourth actual frame at 15 Hz. Keep native RGB pixels, including
    # the original HUD, with no filtering or generated in-between frames.
    info=read(OUTPUT/'orbits-clips.json')
    video=Path(info['run'])/'native.mkv'
    keep=set()
    for i in (0,2,13,22):
        segment=info['clips'][i]
        keep.update(range(segment['begin'],segment['end'],4))
    samples=[]
    args=[str(ffmpeg()),'-nostdin','-loglevel','error','-y','-f','rawvideo',
          '-pix_fmt','bgr24','-s','320x224','-framerate','15000/1001','-i','-',
          '-c:v','libwebp_anim','-lossless','1','-pix_fmt','bgra','-loop','0',str(out)]
    cap=cv2.VideoCapture(str(video))
    check(cap.isOpened(),str(video))
    with subprocess.Popen(args,stdin=subprocess.PIPE) as proc:
        for n in range(max(keep)+1):
            if n in keep:
                ok,pic=cap.read()
                check(ok,'unexpected end of movie')
                samples.append(hashlib.sha256(pic).digest())
                proc.stdin.write(pic.tobytes())
            else:
                cap.grab()
        proc.stdin.close()
        check(proc.wait()==0,'WebP encoder failed')
    cap.release()
    # The encoder may coalesce identical neighbors. Verify the exact RGB
    # samples (and all original holds) after decoding the published file.
    decoded=[]
    with Image.open(out) as video:
        for i in range(video.n_frames):
            video.seek(i)
            frame=video.convert('RGB').tobytes('raw','BGR')
            ticks=round(video.info['duration']*15/1001)
            decoded.extend([hashlib.sha256(frame).digest()]*ticks)
    check(decoded==samples,'Animated preview differs from the game recording')
    print(out,len(keep),'sampled frames',out.stat().st_size,'bytes')


def publish(dest):
    data=assemble()
    template=Path(__file__).with_suffix('.html').read_text(encoding='utf-8')
    top,tail=template.split('<!-- FOOTAGE -->')
    body=json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('</','<\\/')
    temp=dest.with_suffix('.tmp')
    with temp.open('w',encoding='utf-8',newline='\n') as stream:
        stream.write(top.replace('__CONTENT__',body))
        for name in data['media']:
            raw=(OUTPUT/(name+'.mp4')).read_bytes()
            check(b'ftyp' in raw[:40],name+': invalid MP4')
            stream.write(f'<script type="application/octet-stream" id="video-{name}">{encoded(raw)}</script>\n')
        stream.write(tail)
    temp.replace(dest)
    print(dest,dest.stat().st_size,'bytes,',len(data['media']),'clips and',len(data['pairs']),'comparisons')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,default=ROOT/'build/Solstice-Flight-Guide.html')
    parser.add_argument('--screens',type=Path,help='also write native README captures to this folder')
    args=parser.parse_args()
    publish(args.out)
    if args.screens:
        screenshots(args.screens)
