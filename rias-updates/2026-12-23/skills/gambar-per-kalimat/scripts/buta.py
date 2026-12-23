#!/usr/bin/env python3
"""Buat paket acak 10/50/90 dan kontrol negatif dari video CFR bertitik nol."""
import argparse, json, subprocess, secrets, shutil, sys
from pathlib import Path
from fractions import Fraction
from cek import read,unique,need,write,script,sha

def create(a):
    d=script(a.script)
    cues=unique(read(a.cues,'sentence_id event start_s end_s fps spoken'),'event')
    data=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0',
        '-show_entries','stream=avg_frame_rate,r_frame_rate,start_time,width,height','-of','json',a.video]))['streams'][0]
    fps=Fraction(data['avg_frame_rate'])
    need(fps>0 and fps==Fraction(data['r_frame_rate']) and float(data['start_time'])==0,'butuh CFR dari nol')
    dest=Path(a.dest)
    pub=dest/'penilai'
    dest.mkdir()
    pub.mkdir()
    picks=[(i,i) for i in d]
    if a.controls:
        pairs=read(a.controls,'text_id frame_id')
        for r in pairs:
            i,k=r['text_id'],r['frame_id']
            need(i in d and k in d and i!=k and (i,k) not in picks,'kontrol')
            picks.append((i,k))
    secrets.SystemRandom().shuffle(picks)
    key=[]
    rows=[]
    cache={}
    spread=0
    for i,k in picks:
        tag=secrets.token_hex(8)
        c=cues[k]
        need(c['spoken']==d[k]['text'] and Fraction(c['fps'])==fps,'cue '+k)
        x,y=Fraction(c['start_s']),Fraction(c['end_s'])
        need(0<=x<y,'rentang')
        for n in (10,50,90):
            idx=int((x+(y-x)*n/100)*fps)
            path=pub/f'{tag}-{n}.png'
            if idx in cache:
                shutil.copyfile(cache[idx],path)
                continue
            sec=f'{float(Fraction(idx,1)/fps):.9f}'
            rgb=subprocess.check_output(['ffmpeg','-v','error','-ss',sec,'-i',a.video,'-map','0:v:0',
                  '-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-'])
            need(len(rgb)==data['width']*data['height']*3,'frame hilang '+k)
            if not rgb[::3]==rgb[1::3]==rgb[2::3]:
                spread=max(spread,max(max(p)-min(p) for p in zip(rgb[::3],rgb[1::3],rgb[2::3])))
            subprocess.run(['ffmpeg','-v','error','-f','rawvideo','-pix_fmt','rgb24','-s',
                f"{data['width']}x{data['height']}",'-i','-','-frames:v','1','-map_metadata','-1',str(path)],
                input=rgb,check=True)
            cache[idx]=path
        key.append(dict(token=tag,text_id=i,frame_id=k,control=int(i!=k)))
        rows.append(dict(token=tag,text=d[i]['text'],verdict='',note=''))
    write(dest/'kunci.csv',key)
    write(pub/'nilai.csv',rows)
    info=dict(video_sha256=sha(a.video),samples=len(cache),max_channel_spread=spread,**data)
    (dest/'qc.json').write_text(json.dumps(info,indent=2))
    print(json.dumps(info))
    need(spread==0,'warna terdeteksi')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for f in ('script','cues','video','dest'): p.add_argument(f)
    p.add_argument('--controls')
    try: create(p.parse_args())
    except (ValueError,KeyError,OSError,IndexError,subprocess.CalledProcessError,ZeroDivisionError) as e:
        print('BLOCKED',str(e),file=sys.stderr)
        sys.exit(2)
