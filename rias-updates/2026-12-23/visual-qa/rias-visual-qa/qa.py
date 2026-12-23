import argparse,json,hashlib,re,math,html,sys
from pathlib import Path
from collections import Counter
from PIL import Image,ImageOps,ImageDraw,ImageStat

def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def norm(s): return ' '.join(re.findall(r'\w+',s.casefold()))
def span(rows,a,b):
    end=a; covered=0
    for x,y in sorted((max(a,r['start']),min(b,r['end'])) for r in rows):
        if y>max(x,end): covered+=y-max(x,end);end=y
    return covered

def srt(path):
    def sec(s):
        h,m,t=s.replace(',','.').split(':');return int(h)*3600+int(m)*60+float(t)
    rows=[]
    for block in re.split(r'\n\s*\n',path.read_text(encoding='utf-8-sig').strip()):
        lines=block.splitlines(); a,b=lines[1].split(' --> ');rows.append(dict(start=sec(a),end=sec(b),text='\n'.join(lines[2:])))
    return rows

def audit(m,root,out,reviews=None):
    out.mkdir(parents=True,exist_ok=False); issues=[]; cards=[]; assets={}; hashes={}; valid=[]
    def flag(level,code,where): issues.append(dict(level=level,code=code,where=str(where)))
    def local(p):
        q=(root/p).resolve();q.relative_to(root.resolve());return q
    duration=m['duration']; sentences=m['sentences']; shots=m['shots']; cues=srt(local(m['srt'])); quotes=m.get('quotes',[])
    if not math.isfinite(duration) or duration<=0: raise ValueError('invalid duration')
    for group,rows in [('sentence',sentences),('shot',shots),('subtitle',cues),('quote',quotes)]:
        for r in rows:
            if not (0<=r['start']<r['end']<=duration+.05): raise ValueError('invalid '+group+' interval')
    for a in m['assets']:
        i=a['id'];
        if i in assets: raise ValueError('duplicate asset id')
        assets[i]=a
        if a.get('license') not in ['PD','CC0','CC BY']: flag('FAIL','LICENSE_POLICY',i)
        if not all(a.get(k) for k in ['source','license_url','creator','credit','verified_by','verified_at']): flag('FAIL','PROVENANCE_MISSING',i)
        try:
            p=local(a['file']); hashes[i]=digest(p)
            with Image.open(p) as im:
                im.load(); thumb=ImageOps.contain(im.convert('RGB'),(320,180));thumb.save(out/f'asset-{len(assets)}.jpg');a['_thumb']=f'asset-{len(assets)}.jpg'
                if ImageStat.Stat(im.convert('L')).stddev[0]<6: flag('WARN','FLAT_IMAGE',i)
        except Exception: flag('FAIL','IMAGE_UNREADABLE',i)
    for j,r in enumerate(shots):
        i=r['asset']; d=r['end']-r['start']
        if i not in hashes: flag('FAIL','SHOT_NO_IMAGE',j);continue
        valid.append(r)
        if d>m.get('max_shot_sec',8): flag('WARN','LONG_SHOT',j)
        if d<m.get('min_shot_sec',1): flag('WARN','SHORT_SHOT',j)
        if j and hashes.get(shots[j-1]['asset'])==hashes[i]: flag('WARN','CONSECUTIVE_REPEAT',j)
    for h,n in Counter(hashes[r['asset']] for r in valid).items():
        if n>m.get('max_reuse',3): flag('WARN','ASSET_REUSE',h[:12])
    if span(valid,0,duration)<duration-.05: flag('FAIL','VIDEO_GAP','timeline')
    if not sentences: flag('FAIL','NO_SENTENCES','script')
    if norm(' '.join(r['text'] for r in sentences))!=norm(m['script']): flag('FAIL','SCRIPT_MAPPING','script')
    if norm(' '.join(r['text'] for r in cues))!=norm(m['script']): flag('FAIL','SUBTITLE_TEXT','srt')
    for j,c in enumerate(cues):
        if len(c['text'].splitlines())>2 or any(len(l)>40 for l in c['text'].splitlines()) or len(c['text'])/(c['end']-c['start'])>20: flag('WARN','SUBTITLE_READABILITY',j)
        if j and c['start']<cues[j-1]['end']-.05: flag('WARN','SUBTITLE_OVERLAP',j)
    for j,q in enumerate(quotes):
        if not all(q.get(k) for k in ['text','speaker','source','locator','overlay_text','verified_by']) or norm(q.get('text','')) not in norm(q.get('overlay_text','')): flag('FAIL','QUOTE_EVIDENCE',j)
    for j,s in enumerate(sentences):
        a,b=s['start'],s['end']; matches=[r for r in valid if r['start']<b and r['end']>a]; coverage=span(matches,a,b)/(b-a)
        if coverage<.99: flag('FAIL','SENTENCE_IMAGE_GAP',j)
        if span(cues,a,b)/(b-a)<.8: flag('WARN','SENTENCE_SUBTITLE_GAP',j)
        key=hashlib.sha256(json.dumps([s,[(r,hashes[r['asset']]) for r in matches]],sort_keys=True).encode()).hexdigest()
        review=(reviews or {}).get(key,{})
        if review.get('decision')=='reject': flag('FAIL','SEMANTIC_REJECT',j)
        elif review.get('decision')!='approve' or not review.get('reviewer') or not review.get('reason'): flag('PENDING','HUMAN_SEMANTIC',j)
        cards.append(dict(index=j,sentence=s,coverage=coverage,key=key,images=[assets[r['asset']]['_thumb'] for r in matches],review=review))
    status='FAIL' if any(i['level']=='FAIL' for i in issues) else 'PENDING' if any(i['level']=='PENDING' for i in issues) else 'PASS_WITH_WARNINGS' if issues else 'PASS'
    result=dict(status=status,issues=issues,cards=cards);(out/'report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    esc=lambda x:html.escape(str(x),quote=True)
    body=f'<h1>Rias Visual QA</h1><h2>{status}</h2><p>Metadata dan lisensi memerlukan verifikasi manusia. Tidak ada render atau publikasi.</p>'
    body+=''.join(f'<p>{esc(i["level"])} · {esc(i["code"])} · {esc(i["where"])}</p>' for i in issues)
    for c in cards:
        s=c['sentence'];body+=f'<article><h3>Kalimat {c["index"]+1} · {s["start"]:.2f}–{s["end"]:.2f}s · {c["coverage"]:.0%}</h3><p>{esc(s["text"])}</p>'+''.join(f'<img src="{esc(p)}" loading="lazy">' for p in c['images'])+f'<p>Review: {esc(c["review"])}</p><code>{c["key"]}</code></article>'
    (out/'index.html').write_text('<!doctype html><html lang="id"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>body{background:#151515;color:#eee;font:16px system-ui;margin:16px;max-width:850px}article{border-top:1px solid #777;padding:12px 0}img{width:48%;max-width:320px;margin:1%}code{overflow-wrap:anywhere;font-size:11px}</style>'+body+'</html>')
    for start in range(0,len(valid),24):
        batch=valid[start:start+24]; sheet=Image.new('RGB',(960,220*math.ceil(len(batch)/3)), '#202020'); draw=ImageDraw.Draw(sheet)
        for k,r in enumerate(batch):
            x=k%3*320;y=k//3*220;im=Image.open(out/assets[r['asset']]['_thumb']);sheet.paste(im,(x,y));draw.text((x+5,y+182),f'{start+k+1} | {r["start"]:.2f}-{r["end"]:.2f}s',fill='white')
        sheet.save(out/f'contact-{start//24+1:03}.jpg')
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('manifest',type=Path);p.add_argument('output',type=Path);p.add_argument('--reviews',type=Path);a=p.parse_args()
    try:
        r=audit(json.loads(a.manifest.read_text()),a.manifest.parent,a.output,json.loads(a.reviews.read_text()) if a.reviews else None);print(r['status']);sys.exit(0 if r['status'].startswith('PASS') else 2)
    except Exception as e: print('INVALID:',e,file=sys.stderr);sys.exit(3)
