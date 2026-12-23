#!/usr/bin/env python3
"""Pemeriksaan lokal. Semua bukti editorial dan lisensi tetap dibaca manusia."""
import argparse, csv, datetime, hashlib, json, math, re, sys, wave
from pathlib import Path
from fractions import Fraction
from urllib.parse import urlsplit

def need(ok, msg):
    if not ok:
        raise ValueError(msg)

def sha(path):
    with open(path, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def read(path, fields):
    with open(path, encoding='utf-8-sig', newline='') as f:
        data = csv.DictReader(f)
        need(data.fieldnames and len(data.fieldnames)==len(set(data.fieldnames)) and
             set(fields.split())<=set(data.fieldnames), f'{path} perlu {fields}')
        rows=list(data)
    need(rows and all(None not in r and None not in r.values() for r in rows), f'{path} kosong/rusak')
    return [{k:v.strip() for k,v in r.items()} for r in rows]

def write(path, rows):
    with open(path,'x',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def unique(rows,key):
    out={r[key]:r for r in rows}
    need(len(out)==len(rows) and '' not in out, key+' kosong/ganda')
    return out

def clean(t):
    need(not re.search(r'\bbukan\b[^.!?]*?\bmelainkan\b', t, re.I), 'Pola teks terlarang')
    return t

def script(p):
    d=unique(read(p,'sentence_id text names'),'sentence_id')
    for i,r in d.items():
        need(re.fullmatch(r'S[0-9]{3,}(?:[a-z])?',i) and clean(r['text']) and r['names'],i+' naskah')
        if r['names']!='-':
            for name in r['names'].split('|'):
                need(name.strip() and name.casefold() in r['text'].casefold(),i+' nama tidak ada di teks')
    clean(' '.join(r['text'] for r in d.values()))
    return d

def reconcile(a):
    d=script(a.script)
    src=unique(read(a.plan,'sentence_id priority route text_sha256'),'sentence_id')
    out=[]
    for i in list(src)+[i for i in d if i not in src]:
        r=src.get(i,{})
        digest=hashlib.sha256(' '.join(d[i]['text'].split()).encode()).hexdigest() if i in d else ''
        state=('ABSENT' if i not in d else 'NEW' if not r else 'HOLD' if r['route']=='HOLD'
               else 'SAME' if digest==r['text_sha256'] else 'CHANGED')
        out.append(dict(sentence_id=i,priority=r.get('priority','P0'),crosswalk=state,
                        route=r.get('route','REVIEW'),text_v4=d[i]['text'] if i in d else '',
                        status='UNVERIFIED'))
    write(a.output,out)
    print(len(out),'ID untuk pemeriksaan manual. Tidak ada persetujuan otomatis.')

def timing(a):
    d=script(a.script)
    with wave.open(str(a.wav),'rb') as f:
        rate=f.getframerate()
        end=f.getnframes()/rate
    digest=sha(a.wav)
    fps=Fraction(a.fps)
    need(fps>0,'fps')
    labs={}
    for line in Path(a.labels).read_text(encoding='utf-8-sig').splitlines():
        if not line.strip(): continue
        x,y,key=line.split('\t')
        x,y=Fraction(x.replace(',','.')),Fraction(y.replace(',','.'))
        need(key not in labs and 0<=x<=y<=end+0.000001,'label '+key)
        need((x*1000000).denominator==(y*1000000).denominator==1,'label maksimum enam desimal')
        labs[key]=(x,y)
    last=0
    out=[]
    for i,r in d.items():
        x,y=labs.pop(i)
        need(last<=x<y,i+' urutan/overlap')
        last=y
        names=[] if r['names']=='-' else r['names'].split('|')
        row={'sentence_id':i,'start_s':f'{float(x):.6f}','end_s':f'{float(y):.6f}',
             'wav_sha256':digest,'fps':str(fps)}
        out.append(dict(row,event=i,spoken=r['text'],onset_s=str(float(x)),frame=math.ceil(x*fps)))
        prev=x
        for j,name in enumerate(names,1):
            key=f'{i}#{j}'
            t,u=labs.pop(key)
            need(x<=t<y and (j==1 or t>prev) and t==u,key+' titik onset')
            prev=t
            out.append(dict(row,event=key,spoken=name,onset_s=str(float(t)),frame=math.ceil(t*fps)))
    need(not labs,'label tak terpakai '+str(list(labs)))
    write(a.output,out)
    print(len(out),'cue terhitung. Dengarkan dan bandingkan frame sebelum mengesahkan.')

def local(base,p,h):
    path=(base/p).resolve()
    need(p and path.is_relative_to(base) and path.is_file() and path.stat().st_size>0 and
         sha(path)==h, 'file/bukti atau SHA-256 gagal '+p)

def url(s):
    u=urlsplit(s)
    return u.scheme=='https' and u.hostname and u.path not in ('','/')

def gate(a):
    d=script(a.script)
    base=Path(a.job).resolve()
    job=json.loads((base/'job.json').read_text(encoding='utf8'))
    if a.stage!='preview':
        blind=unique(read(base/'blind.csv','sentence_id blind note'),'sentence_id')
        need(set(blind)==set(d) and sha(base/'blind.csv')==job['blind_sha256'],'versi hasil buta')
    need(job['script_sha256']==sha(a.script),'versi script')
    need(job['cycle'] in (1,2) and type(job['cycle'])==int,'siklus')
    local(base,job['wav'],job['wav_sha256'])
    with wave.open(str(base/job['wav']),'rb') as f:
        dur=Fraction(f.getnframes(),f.getframerate())
    cues=unique(read(base/'cues.csv','sentence_id start_s end_s wav_sha256 fps event spoken onset_s frame'),'event')
    shots=unique(job['shots'],'sentence_id')
    need(set(shots)==set(d),'ID naskah dan shots berbeda')
    fps=Fraction(job['fps'])
    need(fps>0,'fps')
    if a.stage=='delivery':
        local(base,job['master'],job['master_sha256'])
    stop=[]
    seen=set()
    match=0
    last=0
    for i,s in d.items():
        try:
            r=shots[i]
            def check(cond,msg):
                if not cond: stop.append(i+' '+msg)
            if re.search(r'\b(?:Sartre|Zuboff|Epictetus|Epiktetos|Arrianus|Marcus Aurelius|Spinoza|Mill|Berlin|Frankl|Camus|Sisifus)\b',s['text']):
                check(s['names']!='-','tinjau nama yang hilang')
            check(type(r['score'])==int and r['score'] in (2,3),'skor')
            for field in ('must_show','visible','edit','rationale','reviewer','alignment_evidence'):
                check(bool(clean(r[field]).strip()),field)
            check(r['timing']=='VERIFIED' and r['identity_checked'] is True,'audio/identitas')
            names=[] if s['names']=='-' else s['names'].split('|')
            check(len(r['name_frames'])==len(names),'jumlah nama')
            prev=-1
            for j,name in enumerate([s['text']]+names):
                key=i if j==0 else f'{i}#{j}'
                c=cues.pop(key)
                x,y,t=map(Fraction,(c['start_s'],c['end_s'],c['onset_s']))
                if j==0:
                    check(last<=x<y<=dur+Fraction(1,1000000) and x==t,'rentang')
                    last=y
                    bounds=(x,y)
                check((x,y)==bounds and x<=t<y and c['spoken']==name and c['sentence_id']==i
                      and c['wav_sha256']==job['wav_sha256'] and Fraction(c['fps'])==fps
                      and int(c['frame'])==math.ceil(t*fps),'cue '+key)
                if j:
                    check(t>prev and r['name_frames'][j-1]==int(c['frame']),'onset '+key)
                    prev=t
            assets=r['assets']
            check(bool(assets),'tanpa aset')
            if r['weak'] is True:
                candidates=r['candidates']
                check(len({z['id'] for z in candidates})>=3 and all(z['id'] and z['reason'] and
                      (url(z['source']) or z['source'].startswith('original/')) for z in candidates),
                      'tiga kandidat')
            check(type(r['weak'])==bool,'weak')
            for m in assets:
                local(base,m['file'],m['sha256'])
                local(base,m['evidence'],m['evidence_sha256'])
                check(m['rights']=='VERIFIED' and m['license'] in ('CC0-1.0','PD','CC-BY-4.0','CC-BY-3.0','ORIGINAL'),'lisensi')
                for k in ('title','creator','credit','changes','basis','checked_by'):
                    check(bool(clean(m[k]).strip()),'kredit '+k)
                datetime.date.fromisoformat(m['checked_on'])
                if m['license']!='ORIGINAL':
                    check(url(m['source']) and url(m['license_url']),'URL sumber/hak')
                else:
                    check(m['source'].startswith('original/'),'catatan karya sendiri')
                if m['license'].startswith('CC-BY-'):
                    check(m['license_url']=='https://creativecommons.org/licenses/by/'+m['license'][6:]+'/'
                          and all(m[k] in m['credit'] for k in ('creator','title','source','license_url','changes')),
                          'atribusi BY')
                if m['license']=='CC0-1.0':
                    check(m['license_url']=='https://creativecommons.org/publicdomain/zero/1.0/','tautan CC0')
                if m['sha256'] in seen: check(bool(r.get('reuse_delta','').strip()),'pengulangan')
                seen.add(m['sha256'])
            if a.stage!='preview':
                check(r['blind']==blind[i]['blind'] and r.get('note','')==blind[i]['note'],'rekap berbeda')
                check(r['blind'] in ('MATCH','AMBIGUOUS'),'blind')
                if r['blind']=='AMBIGUOUS': check(bool(r['note'].strip()),'catatan ambiguitas')
                match+=r['blind']=='MATCH'
        except (KeyError,ValueError,TypeError,IndexError,AttributeError,ZeroDivisionError,OSError) as e:
            stop.append(i+' '+str(e))
    if cues: stop.append('cue asing')
    required=['audio_listened','no_formula','credits','no_watermark','names_checked','v4_locked']
    if a.stage!='preview':
        required+=['blind_independent','controls_ok','preview_acc','all_chapters','exceptions_signed']
        if 2*match<=len(d): stop.append('MATCH harus >50%')
    if a.stage=='delivery':
        required+=['full_acc','full_watched','srt_separate','ident','no_slogan','mono_checked','720p','final_blind']
        if type(job.get('spread')) not in (int,float) or job.get('spread')!=0: stop.append('spread')
        local(base,job['srt'],job['srt_sha256'])
        srt=(base/job['srt']).read_text(encoding='utf-8-sig')
        def ms(m):
            hh,mm,ss,frac=map(int,m)
            need(0<=mm<60 and 0<=ss<60,'angka SRT')
            return ((hh*60+mm)*60+ss)*1000+frac
        text=[]
        last=0
        stamp=r'(\d+):(\d{2}):(\d{2})[,.](\d{3})'
        for b in re.split(r'\n\s*\n',srt.strip()):
            lines=b.splitlines()
            need(len(lines)>=3 and lines[0].isdigit(),'struktur SRT')
            m=re.fullmatch(stamp+r'\s+-->\s+'+stamp,lines[1].strip())
            need(m,'timestamp SRT')
            start,end=ms(m.groups()[:4]),ms(m.groups()[4:])
            need(last<=start<end<=dur*1000+1,'durasi/overlap SRT')
            last=end
            text.extend(lines[2:])
        clean(' '.join(text))
        def words(t): return re.findall(r'\w+',t.casefold())
        need(words(' '.join(text))==
             words(' '.join(r['text'] for r in d.values())),'isi SRT dan naskah berbeda')
    for key in required:
        if not str(job['evidence'].get(key,'')).strip() or not isinstance(job['evidence'].get(key),str):
            stop.append('bukti '+key)
        else:
            p=job['evidence'][key]
            local(base,p,job['hashes'][p])
    if stop:
        print('\n'.join(stop))
        raise ValueError(f'{len(stop)} temuan')
    print('PASS_STRUKTUR',a.stage,len(d),'ID. Periksa isi bukti secara independen. Tanpa izin publikasi.')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(required=True)
    for label,func,fields in [('reconcile',reconcile,'script plan output'),('timing',timing,'script wav labels fps output'),('gate',gate,'script job stage')]:
        p=sub.add_parser(label)
        for f in fields.split():
            if f=='stage': p.add_argument(f,choices=['preview','full','delivery'])
            else: p.add_argument(f)
        p.set_defaults(run=func)
    a=parser.parse_args()
    a.run(a)

if __name__=='__main__':
    try: main()
    except (OSError,ValueError,KeyError,IndexError,TypeError,AttributeError,ZeroDivisionError,wave.Error,EOFError,csv.Error) as e:
        print('BLOCKED',str(e),file=sys.stderr)
        sys.exit(2)
