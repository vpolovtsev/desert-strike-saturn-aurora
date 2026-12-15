"""Audit Solstice controller tours against the exact disc and linked SH-2 symbols.

Use an isolated, all-clear pilot for solstice-orbits.json. States are read
only. The PNG key and state key can land on different video fields. The audit
compares memory at the state, and separately checks ink on the actual PNG.
"""
from pathlib import Path
import argparse
import gzip
import json
import struct

import cv2
import numpy as np
from PIL import Image
from flight_probe import ram_words, region
from formation_proof import verify_installed
from planetfall_gate import coff_symbols
from planetfall_optics import section, channels, field_plane
from solstice_layout import RECORD, HEADER, POSE, _files
from terrain_proof import native, rgb555

ROOT=Path(__file__).resolve().parents[1]
OUTPUT=ROOT/'build/qa/solstice'


def check(condition, message):
    if not condition:
        raise ValueError(message)


def big(data):
    return np.frombuffer(data,'<u2').byteswap().tobytes()


def verify_program(run,symbols,program):
    # A matching path alone is insufficient after the disc is rebuilt.
    # Compare the immutable SH-2 text, including pool literals, before
    # using addresses from the COFF or images from the capture folder.
    first=next(iter(sorted(run.glob('*.mc0'))),None)
    check(first is not None,f'{run}: no state for program identification')
    start=symbols['Start']
    size=symbols['etext']-start
    check(0<size<=len(program),f'{run}: invalid linked program extent')
    check(region(ram_words(first),start,size)==program[:size],
          f'{run}: recorded program differs from disc, repeat the tour with its matching CUE')


class Capture:
    """Only named memory blocks and symbols from the captured build."""
    def __init__(self, path, symbols):
        self.label=path.stem
        raw=gzip.decompress(path.read_bytes())
        def ram(letter):
            marker=b'\x08WorkRAM'+letter+struct.pack('<I',1<<20)
            p=raw.index(marker)+len(marker)
            return memoryview(raw)[p:p+(1<<20)]
        self.ram=ram(b'H')
        self.low=ram(b'L')
        self.symbols=symbols
        self.v1=section(raw,b'VDP1')
        self.v2=section(raw,b'VDP2')
        self.shot=native(cv2.imread(str(path.with_suffix('.png'))))

    def integer(self,symbol):
        return int.from_bytes(region(self.ram,self.symbols[symbol],4),'big',signed=True)

    def reg(self,address):
        return struct.unpack_from('<H',self.v2['RawRegs'],address)[0]

    def commands(self):
        for c in struct.iter_unpack('<16H', self.v1['VRAM'][:0x10000]):
            if c[0]&0x8000:
                return
            yield c
        raise ValueError(self.label + ': no command terminator')

    def require(self, **values):
        for key, expected in values.items():
            value=self.integer(key)
            check(value==expected, f'{self.label}: {key} expected {expected}, got {value}')

    def captions(self):
        # typography.c, Field is 36 bytes under the SH-2 ABI. A nonzero
        # ellipsis indicates the entire message did not fit at native size.
        raw=region(self.ram,self.symbols['boxes'],64*36)
        total=0
        for i in range(64):
            rec=raw[i*36:(i+1)*36]
            if not rec[34]:
                continue
            total+=1
            x,y,w,h=struct.unpack_from('>4h',rec,8)
            check(rec[30]==0,f'{self.label}: text clipped at x={x}, y={y}, width={w}')
        check(0<total<64,self.label+': empty or exhausted caption table')
        return total

    def resident(self, data):
        check(big(self.low[0x80000:0x80000+RECORD])==data,
              f'{self.label}: incomplete low work RAM scene record')


def orbits(run, symbols, files):
    bank=files['OBJECTS.BIN']
    shots=Image.new('RGB',(4*320,6*224))
    rows=[]
    for i in range(24):
        fleet,port=divmod(i,8)
        label=f'{fleet}-{port}'
        chart=Capture(run/('route-'+label+'.mc0'),symbols)
        chart.captions()
        chart.require(screen=2,race=fleet,node=port,dock=8,currentArt=15+fleet)
        check(chart.reg(0x88)==chart.reg(0x8c)==1 and
              chart.reg(0x8a)==chart.reg(0x8e)==0 and chart.reg(0x80)==chart.reg(0x84)==0,
              label+': chart scroll or zoom not reset after B')
        c=Capture(run/('orbit-'+label+'.mc0'),symbols)
        c.captions()
        c.require(screen=14,race=fleet,node=port,dock=8,armed=1,loaded=36+i,pending=-1)
        rec=bank[i*RECORD:(i+1)*RECORD]
        c.resident(rec)
        check(big(c.v2['CRAM'][512:1024])==rec[32:544],label+': wrong destination palette')
        vram=c.v1['VRAM']
        check(big(vram[0x51000:0x52ba0])==rec[544:7616],label+': wrong nebula')
        poses=c.integer('poses')
        check(poses>0 and poses&(poses+1)==0,label+': skipped pose')
        n=poses.bit_count()
        check(big(vram[0x11000:0x11000+n*POSE])==rec[HEADER:HEADER+n*POSE],label+': corrupt pose')
        cards=[q for q in c.commands() if q[0]==0x501]
        check(len(cards)==2 and cards[0][4]*8==0x51020 and
              cards[1][2:4]==(0xa0,0x100) and cards[1][5]==0x1080,label+': missing scaled layer')
        pose=(cards[1][4]*8-0x11000)//POSE
        # The controller's snapshot is a wall-clock input. Require the
        # second half of the turn (poses 8..15), with a square covering
        # at least half the screen width, before the final movie hold.
        check(8<=pose<n<=16 and cards[1][8]==cards[1][9] and cards[1][8]>=159,
              label+': orbit did not reach the late close-up')
        # Use unique object inks excluding transparent zero and all sky inks.
        palette=np.frombuffer(rec[34:544],'>u2') & 32767
        sky=np.frombuffer(rec[544:576],'>u2') & 32767
        area=rgb555(c.shot)[28:178,68:252]
        pixels=int(np.isin(area,np.setdiff1d(palette,sky)).sum())
        check(pixels>1200,label+': no identifiable object on the final output')
        shots.paste(Image.fromarray(c.shot[:,:,::-1]),(320*(i%4),224*(i//4)))
        rows.append(dict(fleet=fleet,port=port,stream_ticks=c.integer('streamAge'),
                         tick=c.integer('travel'),pose=pose,poses_loaded=n,visible_pixels=pixels))
        if port==7:
            back=Capture(run/f'back-{fleet}.mc0',symbols)
            back.require(screen=2,race=fleet,node=7,dock=8)
            check(back.reg(0x88)==back.reg(0x8c)==1 and back.reg(0x80)==back.reg(0x84)==0,
                  label+': final zoom not reset')
    shots.save(OUTPUT/'orbits.png')
    return rows


def field_check(c, site, files):
    rec=files['FIELDS.BIN'][site*RECORD:(site+1)*RECORD]
    name=c.label
    biome=rec[5]
    expedition=24<=site<33
    c.require(screen=13 if expedition else 8,fieldSite=site,visibleSite=site,loaded=site,
              currentArt=1+biome,pending=-1)
    if site<24:
        c.require(race=site//8,node=site%8)
    c.resident(rec)
    v=c.v2
    check(big(v['VRAM'][:262144])==rec[HEADER:],name+': installed field differs from disc')
    check(c.reg(0x28)&0x3f00==0x1a00 and c.reg(0x9a)&0x3f00==0x200,
          name+': bitmap format or line scroll disabled')
    parity=c.reg(0x84)&1
    lines=2*((c.reg(0xa4)&7)<<16 | c.reg(0xa6))
    check(lines==0x7c000+1024*parity,name+': wrong camera line table')
    for i in range(2):
        offset=0x7c000+i*1024
        table=np.frombuffer(big(v['VRAM'][offset:offset+896]),'>u4')
        check(np.array_equal(table,((np.arange(224)+i)>>1)<<16),
              name+': corrupt line table')
    active=c.reg(0x2c)>>8&7
    phases=[]
    for i in range(2):
        ink=big(v['CRAM'][i*512:(i+1)*512])
        check(ink[:384]==rec[32:416],name+': pigment table')
        ids=[t for t in range(32) if ink[384:]==rec[1600+t*128:1728+t*128]]
        check(ids,name+': incomplete animated lights')
        phases.append(ids[0])
    check(active<2 and (phases[0]-phases[1])%32 in (1,31),
          name+': light tracks are stalled or misbanked')
    sky=(ROOT/'assets/solstice-air.bin').read_bytes()[biome*9216:(biome+1)*9216]
    check(big(c.v1['VRAM'][0x680a0:0x688a0])==sky[:2048] and
          big(c.v1['VRAM'][0x77c40:0x79840])==sky[2048:],name+': wrong weather patterns')
    for k in range(6):
        address=(0x68a00 if k<3 else 0x7ee00)+(k%3)*1376
        check(big(c.v1['VRAM'][address:address+32])==rec[7488+32*k:7520+32*k],
              name+': shore lighting differs from ground')
    commands=list(c.commands())
    veils=[q for q in commands if q[0]==2 and q[2]==0x88 and q[4]*8 in (0x680a0,0x77c40)]
    check(veils and len(commands)<1900,name+': missing weather or command overflow')
    # A state and its scanout can straddle a VBlank even in a paired
    # capture. Decode stable regions with the actual line table and grade.
    base=channels(field_plane(v))*8
    adjust=np.array([((c.reg(a)+256)&511)-256 for a in (0x114,0x116,0x118)])
    check(c.reg(0x110)&0x43==2 and not c.reg(0x112)&2,name+': field tint leaked onto HUD')
    base=np.clip(base+adjust,0,255)//8
    actual=channels(rgb555(c.shot))
    mask=np.all(abs(actual-base)<=1,axis=2)[35:150]
    hits=int(mask.sum())
    # A field with no legible untreated terrain is itself a regression.
    check(hits>7000, f'{name}: only {hits} ground pixels match the displayed frame')
    installed=verify_installed(c.v1['VRAM'],site)
    pair=struct.unpack('>2i',region(c.ram,c.symbols['game'],8))
    check(set(pair)<=set(installed['pair']),name+': wrong matchup')
    return dict(label=name,site=site,biome=biome,sky=rec[7],captions=c.captions(),installed=installed,
                table=parity,tracks=phases,active=active,commands=len(commands),
                veils=len(veils),visible_ground=hits,stream_ticks=c.integer('streamAge'))


def positions(run,symbols,files,sites,prefix):
    rows=[]
    cols=4 if len(sites)==24 else 3
    sheet=Image.new('RGB',(cols*320,((len(sites)+cols-1)//cols)*224),'#080919')
    for j,site in enumerate(sites):
        if site<24:
            name=f'p{site//8}-{site%8}'
        elif site<33:
            name=f'r{(site-24)//3}-c{site%3}-field'
        else:
            name=f'home-{site-33}'
        c=Capture(run/(name+'.mc0'),symbols)
        rows.append(field_check(c,site,files))
        sheet.paste(Image.fromarray(c.shot[:,:,::-1]),(320*(j%cols),224*(j//cols)))
    sheet.save(OUTPUT/(prefix+'.png'))
    return rows


def fields(run,symbols,files):
    rows=positions(run,symbols,files,range(24),'fields')
    dispatches=Image.new('RGB',(4*320,6*224))
    for i,entry in enumerate(rows):
        fleet,node=divmod(i,8)
        c=Capture(run/f'd{fleet}-{node}.mc0',symbols)
        c.require(screen=6,race=fleet,node=node,dock=node,reveal=0,loaded=i,manual=0)
        entry['briefing']=c.captions()
        dispatches.paste(Image.fromarray(c.shot[:,:,::-1]),(320*(i%4),224*(i//4)))
    dispatches.save(OUTPUT/'briefings.png')
    return rows


def desk_check(c,idx):
    race,chapter=divmod(idx,3)
    c.require(screen=13,race=race,mode=0,chapter=chapter,chartKey=idx)
    bank=region(c.ram,c.symbols['sortieMaps'],12512)
    palette=np.frombuffer(bank,'>u2',count=48).reshape(3,16)[(race+chapter)%3]
    book=np.frombuffer(bank,'u1',count=2048,offset=96)
    patterns=np.stack((book>>4,book&15),axis=-1).reshape(256,4,4)
    image=np.frombuffer(bank,'u1',count=1152,offset=2144+idx*1152)
    ref=palette[patterns[image].reshape(16,72,4,4).transpose(0,2,1,3).reshape(64,288)]
    y,x=np.mgrid[:64,:288]
    ref[(x%36==0)|(y%16==0)]+=2+(2<<5)+(2<<10)
    blocked=np.zeros_like(ref,bool)
    u,v=x*15//4,y*80//64
    for a,b,low,high,split in struct.iter_unpack('>hhBBBx',region(c.ram,c.symbols['tacGates']+idx*16,16)):
        inside=(v>=low)&(v<=high)
        blocked|=(u>=a)&(u<=b)&(inside if split else ~inside)
    danger=0x8000+28+(9<<5)+(4<<10)
    dark=0x8000+5+(2<<5)+(6<<10)
    ref[blocked]=np.where(((x+y)&3)[blocked],dark,danger)
    ink=np.frombuffer(big(c.v2['VRAM'][0x40000:0x80000]),'>u2').reshape(256,512)
    plate=ink[36:100,16:304]
    # Moving arrows and numbers cover part of the map. The hard gates
    # remain unobstructed, including on out-and-back flight paths.
    stable=plate==ref
    check(stable.sum()>14600,c.label+': missing relief')
    check(stable[blocked].mean()>.97,c.label+': obstacle pattern misplaced')
    check(np.count_nonzero(ink[9:18,136:148]==danger)==27,c.label+': missing obstruction key')
    # The desk uses a 30:2 glass blend over a moving ship. A 5-bit
    # channel can move by two steps between the RAM image and scanout.
    pic=channels(rgb555(c.shot)[36:100,16:304])
    seen=np.all(abs(pic-channels(ref))<=2,axis=2)&stable
    check(seen.sum()>.99*stable.sum(),c.label+': relief lost on screen')
    return dict(ink=int(stable.sum()),gates=int(blocked.sum()),visible=int(seen.sum()),
                captions=c.captions())


def wings(run,symbols,files):
    rows=positions(run,symbols,files,range(24,33),'wings')
    charts=Image.new('RGB',(3*320,3*224))
    for i,entry in enumerate(rows):
        prefix=f'r{i//3}-c{i%3}'
        desk=Capture(run/(prefix+'-desk.mc0'),symbols)
        entry['desk']=desk_check(desk,i)
        charts.paste(Image.fromarray(desk.shot[:,:,::-1]),(320*(i%3),224*(i//3)))
        c=Capture(run/(prefix+'-world.mc0'),symbols)
        entry['world']=world_check(c,entry['biome'],24+i,files)
        log=(run/(prefix+'.jsonl')).read_text(encoding='utf-8-sig').splitlines()
        end=json.loads(log[-1])
        check(end['result']==1 and (end['race'],end['chapter'])==divmod(i,3),prefix+': missing extraction')
        entry['result']=end['result']
        entry['elapsed_ticks']=end['tick']
        post=Capture(run/(prefix+'-debrief.mc0'),symbols)
        post.require(screen=13,mode=3,chapter=i%3)
        entry['debrief']=post.captions()
        if i%3==2:
            ace=Capture(run/f'r{i//3}-ace.mc0',symbols)
            ace.require(screen=9,race=i//3)
            entry['ace']=ace.captions()
    charts.save(OUTPUT/'desks.png')
    return rows


def world_check(c, theater, site, files):
    c.require(worldBiome=theater,screen=13 if site<33 else 15)
    bank=files['TERRAIN.BIN'][-3*11040:]
    record=bank[theater*11040:(theater+1)*11040]
    vb=c.v1['VRAM']
    check(big(vb[0x11000:0x13a00])==record[:10752],c.label+': wrong tiles in VDP1')
    sky=(ROOT/'assets/solstice-space.bin').read_bytes()[7072*theater:7072*(theater+1)]
    check(big(vb[0x51000:0x52ba0])==sky,c.label+': wrong local sky')
    check(c.integer('pending')==site or c.integer('loaded')==site,c.label+': wrong local field request')
    tiles=set()
    for q in c.commands():
        if q[0]!=2 or q[2]!=0xcc:
            continue
        tile=(q[4]*8-0x11600)//32
        check(tile not in tiles and 0<=tile<288,c.label+': bad texture code')
        check(q[5]==0x108 and (q[3]*8-0x11000)//256==record[10752+tile],
              c.label+': wrong material')
        check(q[14]*8-8*tile in (0x13a00,0x14300),c.label+': Gouraud overflow')
        tiles.add(tile)
    check(100<=len(tiles)<=160,c.label+': missing globe')
    return dict(label=c.label,site=site,theater=theater,tiles=len(tiles),
                tick=c.integer('worldTime'),captions=c.captions())


def worlds(run,symbols,files):
    rows=[]
    for i in range(4):
        site=33+i if i<3 else 24
        name=f'world-{i}' if i<3 else 'prism-world'
        field=f'home-{i}' if i<3 else 'prism-live'
        c=Capture(run/(name+'.mc0'),symbols)
        rows.append(world_check(c,i%3,site,files))
        landing=Capture(run/(field+'.mc0'),symbols)
        landing.require(screen=8 if i<3 else 13,fieldSite=site,loaded=site,currentArt=1+i%3)
        rows[-1]['stream_ticks']=landing.integer('streamAge')
        rows[-1]['landing']=field_check(landing,site,files)
        landing.resident(files['FIELDS.BIN'][site*RECORD:(site+1)*RECORD])
    return rows


def brief(run,symbols,files):
    rows=[]
    for name,screen in (('title',0),('fleet',1),('prism',13),('denied',13),
            ('cancel',13),('free-back',1),('chart',2),('return-early',2),
            ('orbit',14),('return-late',2),('brief',6),('manual',6),
            ('quiet',6),('speech',6),('docked',2),('orbit-same',14),
            ('return-prefetch',2),('repeat-lock',14),('final-approach',14),
            ('again',6),('field',8)):
        c=Capture(run/(name+'.mc0'),symbols)
        c.require(screen=screen,race=0,node=0)
        row=dict(name=name,screen=screen,captions=c.captions(),tick=c.integer('travel'))
        if screen==13:
            row['desk']=desk_check(c,int(name=='denied'))
        if screen in (1,2,13):
            c.require(active=0,pending=-1)
            check(c.reg(0x110)&0x43==0 and c.reg(0x88)==c.reg(0x8c)==1 and
                  c.reg(0x80)==c.reg(0x84)==c.reg(0x8a)==c.reg(0x8e)==0,
                  name+': return retained lens or tint')
        if name in ('return-early','return-prefetch'):
            c.require(loaded=-1)
        if name in ('orbit-same','repeat-lock','final-approach'):
            c.require(dock=0,active=1,poses=65535,armed=1)
            # Retired frames are now allowed to contain incoming actors.
            # The selected frame and the next frames must remain intact.
            first=max(0,(c.integer('travel')-82)//6 - 1)
            data=files['OBJECTS.BIN'][HEADER+POSE*first:RECORD]
            check(big(c.v1['VRAM'][0x11000+first*POSE:0x51000])==data,name+': live orbit overwritten')
            check(big(c.v1['VRAM'][0x51000:0x52ba0])==files['OBJECTS.BIN'][544:7616],
                  name+': damaged sky')
            row.update(first_protected=first,read=c.integer('streamAge'))
        if name=='orbit-same':
            c.require(returnPage=1,loaded=-1,pending=0)
        if name=='final-approach':
            c.require(returnPage=2,loaded=0,pending=-1)
            c.resident(files['FIELDS.BIN'][:RECORD])
        if screen==6:
            c.require(dock=0,manual=int(name=='manual'),loaded=0)
            book=region(c.ram,c.symbols['logbook'],10)
            check(bool(book[6]&1)==(name=='quiet'),name+': wrong guidance mode')
        if name=='field':
            row['landing']=field_check(c,0,files)
        rows.append(row)
    return rows


def menu(run,symbols,files):
    rows=[]
    for name,screen,race,index in (
            ('title',0,0,0),('restore',0,0,0),('free',0,0,1),('storm',0,0,2),('prism',0,0,3),
            ('prism-vessels',1,0,3),('desk',13,0,3),('prism-back',1,0,3),('title-back',0,0,3),
            ('campaign',0,0,0),('union',1,0,0),('court',1,1,0),('choir',1,2,0),
            ('rival',1,2,2),('rival2',1,2,2),('theater',1,2,1),('campaign2',1,2,0),
            ('chart',2,2,0),('locked',2,2,1),('fleet-back',1,2,0)):
        c=Capture(run/(name+'.mc0'),symbols)
        c.require(screen=screen,race=race)
        if screen==2:
            c.require(node=index)
        if screen==1:
            if index==3: c.require(prismChoice=1)
            else: c.require(skirmish=index,prismChoice=0)
        if screen==0:
            c.require(startMode=index)
            data=(ROOT/'assets/solstice-type.bin').read_bytes()
            check(big(c.v1['VRAM'][0x11000:0x15800])==data[512:],name+': logo image')
            pic=np.frombuffer(data,'u1',offset=512).reshape(96,192)
            ref=np.frombuffer(data,'>u2',count=256)[pic]&32767
            view=rgb555(c.shot)[12:108,10:202]
            visible=np.count_nonzero((view==ref)&(pic>0))
            check(visible>np.count_nonzero(pic)*.55,name+': unrecognizable wordmark')
        rows.append(dict(label=name,captions=c.captions()))
    return rows


def storm_summary(path,symbols):
    """Read the SH-2 Match header and its two v4 seal counters."""
    ram=ram_words(path)
    game=region(ram,symbols['game'],3232)
    wave,fighting,mission,locale,_,_,result,tick=struct.unpack_from('>7iI',game,32)
    # Stormfront uses one-based counters so a 0-0 game can share a journal
    # with ordinary skirmish. Offsets follow the same ABI as formation_proof.
    score=[n-1 for n in struct.unpack_from('>2i',game,3224)]
    def value(key):
        return int.from_bytes(region(ram,symbols[key],4),'big',signed=True)
    check(mission==-1 and value('skirmish')==2 and all(0<=n<=3 for n in score),
          path.stem+': not a relay battle')
    cores=struct.unpack_from('>2i',game,24)
    check(value('fieldSite')==33+locale==value('visibleSite'),path.stem+': stale field')
    return dict(label=path.stem,wave=wave,fighting=fighting,override=result,cores=cores,tick=tick,
                score=score,screen=value('screen'),theater=locale)


def win(run,symbols,files):
    rows=[storm_summary(run/(label+'.mc0'),symbols)
          for label in ('deployment','contact','second-muster','won')]
    for row,expected in zip(rows,[(8,1,0,0),(8,1,1,1),(8,3,0,2),(12,3,0,3)]):
        check((row['screen'],row['wave'],row['fighting'],row['score'][0])==expected,
              row['label']+': unexpected progress '+str(row))
        check(row['score'][1]==0 and row['theater']==2,row['label']+': wrong opponent score or site')
    # outcome() awards the third lock directly. Match.result is the
    # scripted campaign override and must stay clear in a relay victory.
    check(all(min(r['cores'])>0 and not r['override'] for r in rows),
          'expected a relay victory with both cores intact')
    return rows


def restored(run,symbols,files,combat):
    shots=('restore','second','third','fourth')
    rows=[]
    for label in shots:
        state=run/(label+'.mc0')
        row=storm_summary(state,symbols)
        c=Capture(state,symbols)
        c.require(screen=8,race=0,skirmish=2,loaded=33,currentArt=1)
        c.resident(files['FIELDS.BIN'][33*RECORD:34*RECORD])
        check(row['theater']==0 and row['override']==0,
              label+': wrong checkpoint or battle')
        row['captions']=c.captions()
        rows.append(row)
    if combat:
        check(rows[0]['wave']==1 and rows[0]['fighting'] and rows[-1]['tick']>rows[0]['tick']>0,
              'mid-wave checkpoint did not continue')
        check(all(a['tick']<=b['tick'] and a['wave']<=b['wave'] for a,b in zip(rows,rows[1:])),
              'restored battle went backwards')
        # The resumed wave settles before the fourth picture on this route.
        check(rows[-1]['wave']==2 and not rows[-1]['fighting'] and rows[-1]['score']==[0,1],
              'restored lock or income phase lost at the next muster')
    else:
        check(all(r['wave']==1 and not r['fighting'] and r['tick']==0 and r['score']==[0,0]
                  for r in rows),
              'corrupt checkpoint failed to fall back to deployment')
    return rows


def mid(run,symbols,files):
    return restored(run,symbols,files,True)


def corrupt(run,symbols,files):
    return restored(run,symbols,files,False)


CHECKS={'brief':brief,'fields':fields,'wings':wings,'orbits':orbits,'worlds':worlds,'menu':menu,
        'win':win,'mid':mid,'corrupt':corrupt}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=CHECKS)
    parser.add_argument('report',type=Path)
    args=parser.parse_args()
    meta=json.loads(args.report.read_text(encoding='utf-8-sig'))
    cue=Path(meta['cue'])
    run=Path(meta['run'])
    symbols=coff_symbols(cue.with_suffix('.coff'))
    files=_files(cue.with_suffix('.iso').read_bytes())
    verify_program(run,symbols,files['0.BIN'])
    OUTPUT.mkdir(exist_ok=True,parents=True)
    rows=CHECKS[args.mode](run,symbols,files)
    proof=dict(run=str(run),cue=str(cue),results=rows)
    (OUTPUT/(args.mode+'-proof.json')).write_text(json.dumps(proof,indent=2)+'\n')
    print(f'{args.mode} verified for {len(rows)} scenes')


if __name__=='__main__':
    main()
