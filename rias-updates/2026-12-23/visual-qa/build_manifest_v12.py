import json, re
from pathlib import Path
home=Path.home(); prod=home/'workspace/production'
beats=json.loads((prod/'definisi-manusia-video/v12/work/beats.json').read_text())
meta=json.loads((prod/'definisi-manusia-video/v12/work/meta.json').read_text())

def parse_manifest(path):
    rows={}
    for line in path.read_text().splitlines():
        if not line.startswith('| D') and not line.startswith('| R'): continue
        cells=[c.strip() for c in line.strip().strip('|').split('|')]
        if len(cells)<7: continue
        url=re.search(r'\((https?://[^)]+)\)', ' '.join(cells))
        rows[cells[0]]=dict(cells=cells,url=url.group(1) if url else '')
    return rows
D=parse_manifest(prod/'definisi-manusia-video/MANIFEST-GAMBAR.md')
R=parse_manifest(prod/'gambar-tema/2026-12-20-definisi-manusia/MANIFEST-GAMBAR.md')
assets=[]; missing=[]
for image in sorted(set(b['image'] for b in beats)):
    beat=next(b for b in beats if b['image']==image)
    row=(D if image.startswith('D') else R).get(image)
    if not row: missing.append(image)
    lic=beat['license']
    norm='PD' if 'Public domain' in lic else 'CC0' if lic.startswith('CC0') else 'CC BY' if lic.startswith('CC BY') else lic
    credit=beat['credit']; creator=''
    m=re.match(r'Sumber: .*? — (.*?) — ',credit)
    if m: creator=m.group(1)
    file=(f'definisi-manusia-video/images/{image}.jpg' if image.startswith('D')
          else f'gambar-tema/2026-12-20-definisi-manusia/images-asli/{image}.jpg')
    assets.append(dict(id=image,file=file,license=norm,source=row['url'] if row else '',
        license_url=row['url'] if row else '',creator=creator,credit=credit,
        verified_by='Rias manifest kredit (verifikasi per file tercatat)',
        verified_at='2026-12-19' if image.startswith('D') else '2026-12-20'))
# Quote inventory from locked script; overlay from actual quotes.ass (Ibn Arabi/Hobbes absent there)
ass=(prod/'definisi-manusia-video/v12/work/quotes.ass').read_text()
def overlay(fragment):
    for line in ass.splitlines():
        if fragment in line and ',Quote,' in line:
            text=line.split(',,',1)[-1]
            return re.sub(r'\{[^}]+\}','',text).replace('\\N',' ')
    return ''
def qtime(fragment):
    for line in ass.splitlines():
        if fragment in line and ',Quote,' in line:
            p=line.split(','); 
            def sec(s):
                h,m,t=s.split(':'); return int(h)*3600+int(m)*60+float(t)
            return sec(p[1]),sec(p[2])
    return None
quote_defs=[
 ('Manusia adalah hewan berkaki dua tanpa bulu.','Plato (dilaporkan Diogenes Laertius)','Lives of Eminent Philosophers','Buku 6 §40, atribusi tidak pasti'),
 ('Inilah manusia menurut Plato.','Diogenes (dilaporkan Diogenes Laertius)','Lives of Eminent Philosophers','Buku 6 §40, atribusi tidak pasti'),
 ('Manusia menurut kodratnya adalah hewan politik.','Aristoteles','Politics','Buku 1 Bab 2, Bekker 1253a'),
 ('Segala yang terkandung di dunia tunduk kepada manusia. Manusia Sempurna adalah cermin tempat Tuhan menampakkan diri kepada diri-Nya.','Ibnu Arabi','Fusus al-Hikam','Bab tentang Adam, kutipan terjemahan'),
 ('Manusia bagi manusia adalah semacam tuhan. Manusia bagi manusia juga adalah serigala yang nyata.','Thomas Hobbes','De Cive','Surat dedikasi 1642, ungkapan serigala dari Plautus Asinaria'),
 ('Aku berpikir, maka aku ada.','René Descartes','Discourse on the Method','Bagian 4, 1637'),
 ('Manusia hanyalah alang-alang, makhluk paling lemah di alam, tetapi ia adalah alang-alang yang berpikir.','Blaise Pascal','Pensées','Fragmen 347 Brunschvicg'),
 ('Manusia adalah sesuatu yang harus dilampaui.','Friedrich Nietzsche','Thus Spoke Zarathustra','Prolog §3'),
 ('Manusia dikutuk untuk bebas.','Jean-Paul Sartre','Existentialism Is a Humanism','Kuliah 1945, terbit 1946'),
 ('Manusia adalah satu-satunya makhluk yang menolak menjadi dirinya apa adanya.','Albert Camus','The Rebel','1951, pengantar'),
]
quotes=[]
for text,speaker,source,locator in quote_defs:
    ov=overlay(text[:30]); t=qtime(text[:30])
    if t is None:
        beat=next(b for b in beats if text[:30] in b['text']); t=(beat['start'],beat['end'])
    quotes.append(dict(start=t[0],end=t[1],text=text,speaker=speaker,source=source,locator=locator,
        overlay_text=ov,verified_by='Rias daftar sumber kutipan paket v12'))
manifest=dict(duration=meta['total'],script=' '.join(b['text'] for b in beats),
    srt='definisi-manusia-video/v12/render/definisi-manusia-v12.srt',
    sentences=[dict(start=b['start'],end=b['end'],text=b['text']) for b in beats],
    shots=[dict(start=b['start'],end=b['end'],asset=b['image']) for b in beats],
    assets=assets,quotes=quotes)
out=prod/'visual-qa-manifest-definisi-manusia-v12.json'
out.write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
print(out, 'assets',len(assets),'missing_manifest',missing,'quotes',len(quotes),'overlay_missing',[q['speaker'] for q in quotes if not q['overlay_text']])
