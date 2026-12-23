"""Laporan portabel. HTML berisi semua data tampilan di dalam berkas yang sama."""
import csv, json, html, os
from pathlib import Path
from collections import defaultdict
from mesin import ASPECTS, NOTICE, VERSION

def e(v): return html.escape(str(v),quote=True)
def num(v): return ('%.2f'%v).replace('.',',')
def ribu(v): return f'{v:,}'.replace(',','.')
def nice(s): return s.replace('-',' ').replace('_',' ').title()
def safe_cell(v):
    if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')):return "'"+v
    return v

def entities(data):
    yield 'paket','',data['paket']
    for nov in data['novel']:
        yield 'novel',nov['judul'],nov
        for ch in nov['bab']:yield 'bab',nov['judul'],ch

def data_csv(d,folder):
    with (folder/'skor.csv').open('w',encoding='utf-8-sig',newline='') as f, (folder/'bukti.csv').open('w',encoding='utf-8-sig',newline='') as g:
        a,b=csv.writer(f),csv.writer(g)
        a.writerow(['lingkup','novel','judul','berkas','baris_awal','kata','skor_total']+ASPECTS)
        b.writerow(['id','lingkup','novel','judul','aspek','jenis','arah','uraian','jumlah','novel_bukti','bab_bukti','berkas','baris','kolom','kutipan'])
        no=0
        for unit,nov,node in entities(d):
            a.writerow(list(map(safe_cell,[unit,nov,node['judul'],node.get('berkas',''),node.get('baris_awal',''),node['kata'],node['skor_total']]+[node['skor_aspek'][k] for k in ASPECTS])))
            for t in node['temuan']:
                no+=1
                for r in t['bukti']:
                    b.writerow(list(map(safe_cell,[no,unit,nov,node['judul'],ASPECTS[t['aspek']-1],t['jenis'],t['arah'],t['uraian'],t['jumlah'],r['novel'],r['bab'],r['berkas'],r['baris'],r['kolom'],r['kutipan']])))

CSS="""
:root{--ink:#192f3c;--muted:#526573;--teal:#006857;--line:#c7d2d4;--paper:#fffefa;--bg:#f3f3ee;--rust:#99412c;--soft:#e1f1eb}
*{box-sizing:border-box}html{scroll-padding-top:84px}body{margin:0;background:var(--bg);font:15px/1.48 system-ui,-apple-system,'Segoe UI',sans-serif;color:var(--ink)}
main,nav>div{max-width:1160px;margin:auto;padding:0 34px}main{padding-bottom:56px}a{color:var(--teal);text-underline-offset:.2em}
nav{background:#142f39;color:white;position:sticky;top:0;z-index:2}nav>div{display:flex;align-items:center;gap:24px;overflow:auto;white-space:nowrap;height:52px}
nav a{color:#fafffa;font-size:13px;text-decoration:none}nav strong,.eyebrow{letter-spacing:.13em;font-size:11px;font-weight:750;text-transform:uppercase}
nav strong{margin-right:auto;color:#abe3cc}h1,h2,h3,.big{font-family:Georgia,serif;letter-spacing:-.02em;line-height:1.14;margin:0}
h1{font-size:clamp(32px,4vw,48px);margin:9px 0 13px}h2{font-size:29px;margin:9px 0 14px}h3{font-size:21px;margin:22px 0 10px}
section{margin:30px 0 0;padding:24px 28px;background:var(--paper);border-radius:12px;border:1px solid #d7dfde}
header{padding:38px 0 16px;display:grid;grid-template-columns:1fr 215px;gap:22px;align-items:center}
header p{margin:5px 0}p{margin:9px 0}.muted,small,.source{color:var(--muted)}.eyebrow{color:var(--teal)}
.warning{padding:13px 17px;background:#fbefd9;border-left:4px solid #b36b24;color:#663c1d;font-size:14px}
.big{font-size:58px;font-weight:bold;color:var(--teal)}.big small{font:20px system-ui}
aside{border-left:2px solid var(--line);padding-left:23px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:10px;margin:18px 0}
.card{border:1px solid var(--line);border-radius:9px;padding:11px 14px;min-width:0;background:white}.card b{font-size:24px;display:block}.card small{display:block}
.scroll{overflow:auto;margin:12px 0}table{border-collapse:collapse;width:100%;text-align:left;font-variant-numeric:tabular-nums;font-size:14px}th,td{padding:9px 11px;border-bottom:1px solid #dce3e4}
th{font-size:12px;font-weight:700;background:#e8eeeb;line-height:1.4}th:not(:first-child),td:not(:first-child){text-align:center}td:not(:first-child){white-space:nowrap}
th:first-child,td:first-child{min-width:184px}td.score{font-weight:650}.end td{border-top:1.5px solid var(--ink);font-weight:bold}
.low{color:#00634e;background:#e4f2ec}.med{color:#714d17;background:#fcf0d5}.high{background:#f8dbd1;color:#8a2f20}
.cols{display:flex;align-items:center;justify-content:space-between;gap:10px}.cols h2{margin-bottom:5px}
.tag{display:inline-block;font:600 12px/1.25 system-ui;background:#e6eeec;color:#284f49;padding:5px 8px;border-radius:5px;margin:3px 5px 3px 0}
.mini{font-size:13px}.source{font:12px/1.55 ui-monospace,Consolas,monospace;overflow-wrap:anywhere}
details{border-top:1px solid var(--line);margin:4px 0;padding:4px 0}summary{cursor:pointer;font-weight:600;padding:8px 2px;color:var(--teal)}
summary:hover,a:hover{text-decoration:underline}button,input,select{font:inherit;padding:9px;border:1px solid #91aaa7;border-radius:6px;background:white;color:var(--ink);min-width:0}button{cursor:pointer}
.controls{display:flex;flex-wrap:wrap;gap:9px;margin:20px 0 6px;align-items:center}.controls input{flex:1 1 220px}.controls select{max-width:100%}
.issue{padding:12px 12px 5px 16px;margin:10px 0;border-left:3px solid #bf855d;background:#fbf7f0}.issue.konteks{border-color:#4a957d;background:#edf6f1}.issue.indikasi{border-color:#7899af;background:#eef4f8}
.issue p{margin:4px 0}.kind{font-weight:750;letter-spacing:.055em;font-size:11px;text-transform:uppercase}
blockquote{margin:8px 0;padding:7px 12px;background:rgba(255,255,255,.83);font:16px/1.46 Georgia,serif;overflow-wrap:anywhere;border-radius:4px}
blockquote footer{margin-bottom:4px}.chapter{border:1px solid #c8d4d4;border-radius:8px;padding:5px 13px;margin:9px 0}.chapter>summary{color:var(--ink)}
.chapter>summary .num{float:right;color:var(--teal);margin-left:8px}.group{padding:4px 8px}details[open].chapter{padding-bottom:16px}
thead{position:sticky;top:0}#hasil{font-size:13px}a,header,td,summary,p,div{overflow-wrap:anywhere}small{font-size:13px}section>footer{margin-top:15px}
[hidden]{display:none!important}
@media(max-width:710px){main,nav>div{padding:0 13px}section{padding:16px 13px}header{padding-top:25px;grid-template-columns:1fr;gap:12px}aside{display:flex;align-items:center;gap:15px;padding-left:9px}.big{font-size:37px}.cols{align-items:flex-start}nav>div{gap:15px}h2{font-size:23px}.cards{grid-template-columns:1fr 1fr}.issue{padding:8px}th,td{padding:8px}.chapter{padding:4px 8px}.group{padding:2px}body{font-size:14px}}
@media print{nav,.controls,button,#hasil{display:none}body,main,section{background:white;margin:0;padding:0;font-size:10pt;border:none}.issue,blockquote,tr{break-inside:avoid}section{break-before:page}#matriks{break-before:auto}.scroll{overflow:visible}table{font-size:8pt}td,th{padding:3px}.chapter{border:0}details:not([open]){display:none}}
"""
SCRIPT="""
const $=s=>document.querySelector(s), all=s=>Array.from(document.querySelectorAll(s));
const rows=all('.issue').map(el=>[el,el.textContent.toLowerCase()]);
const groups=all('details.group'), chapters=all('details.chapter');
function filter(){
 const q=$('#cari').value.toLowerCase().trim(),a=$('#aspek').value, active=!!(q||a);
 let n=0;
 for(const [el,t] of rows){el.hidden=!t.includes(q)||!!(a && el.dataset.a!==a);if(!el.hidden)n++}
 for(const el of [...groups,...chapters]){
  el.hidden=active&&!el.querySelector('.issue:not([hidden])');el.open=active&&!el.hidden}
 $('#hasil').textContent=n+' dari '+rows.length+' catatan ditampilkan';
}
$('#cari').addEventListener('input',filter);$('#aspek').onchange=filter;
$('#reset').onclick=()=>{$('#cari').value='';$('#aspek').value='';filter()};
$('#buka').onclick=()=>[...groups,...chapters].forEach(x=>{if(!x.hidden)x.open=true});
$('#tutup').onclick=()=>[...groups,...chapters].forEach(x=>x.open=false);
function jump(){const ch=document.getElementById(location.hash.slice(1));if(ch&&ch.classList.contains('chapter')){
 if(ch.hidden)$('#reset').click();ch.open=true;ch.scrollIntoView();}}
window.addEventListener('hashchange',jump);jump();
"""
def cell(x):
    cls='low' if x<4 else 'med' if x<6 else 'high'
    return '<td class="score '+cls+'">'+num(x)+'</td>'

def table(head,rows):
    return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+s+'</th>' for s in head)+'</tr></thead><tbody>'+''.join(rows)+'</tbody></table></div>'

def quote(r):
    return ('<blockquote><footer class="source">'+e(r['berkas'])+' · baris '+str(r['baris'])+' · kolom '+str(r['kolom'])+
            '</footer>'+e(r['kutipan'])+'</blockquote>')

def findings(node):
    out=[];group=defaultdict(list)
    for f in node['temuan']:group[f['aspek']].append(f)
    for i in [3,8,7,4,1,2,5,6]:
        if not group[i]:continue
        out.append('<details class="group"><summary>'+str(i)+' · '+e(ASPECTS[i-1])+' ('+str(len(group[i]))+')</summary>')
        for f in sorted(group[i],key=lambda t:({'periksa':0,'indikasi':1,'konteks':2}[t['arah']],t['jenis']!='benturan_nama')):
            out.append('<div class="issue '+f['arah']+'" data-a="'+str(i)+'"><div class="kind">'+f['arah']+' · '+e(f['jenis'].replace('_',' '))+' · '+str(f['jumlah'])+'</div><p>'+e(f['uraian'])+'</p>')
            out.extend(quote(r) for r in f['bukti'])
            out.append('</div>')
        out.append('</details>')
    return ''.join(out) or '<p class="muted">Tidak ada pola di atas ambang untuk lingkup ini.</p>'

def tags(values):
    return ''.join('<span class="tag">'+e(key)+' · '+str(value)+'</span>' for key,value in values.items())
def cards(entries):
    return '<div class="cards">'+''.join('<div class="card"><b>'+e(val)+'</b><small>'+e(label)+'</small></div>' for label,val in entries)+'</div>'
def covers(m):
    if not m['dialog']:return 'Tidak ditemukan dialog bertanda petik atau tanda pisah.'
    return ('Dari %s petikan dialog, %s memiliki atribusi yang dikenali. '%(m['dialog'],m['dialog_teratribusi'])+
            ('Jumlah sampel per pembicara belum cukup untuk membandingkan suara.' if not m.get('pasangan_suara',m.get('perbandingan_suara')) else 'Indeks suara menggunakan kata fungsi dan panjang ucapan.'))

def explanation(node):
    m=node['metrik']
    if 'dukungan' in m:
        rows=['<tr><td>'+str(i+1)+'. '+e(k)+'</td>'+cell(node['skor_aspek'][k])+'<td>'+num(m['risiko'][i])+'</td><td>'+num(m['dukungan'][i])+'</td></tr>' for i,k in enumerate(ASPECTS)]
        return table(['Aspek','Skor','Sinyal 0–1','Dukungan 0–1'],rows)
    rows=['<tr><td>'+e(k)+'</td><td>'+num(m['rata_unit'][i])+'</td><td>'+('%+.2f'%m['penyesuaian'][i]).replace('.',',')+'</td>'+cell(node['skor_aspek'][k])+'</tr>' for i,k in enumerate(ASPECTS)]
    return '<details><summary>Perhitungan skor</summary>'+table(['Aspek','Rerata unit','Koreksi lintas unit','Skor'],rows)+'</details>'

def html_report(d):
    pack=d['paket'];novels=d['novel'];pm=pack['metrik'];a=d['konfigurasi']['ambang']
    pieces=[];put=pieces.append
    put("""<!doctype html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Audit prosa · """+e(d['sumber'])+'</title><style>'+CSS+'</style></head><body>')
    put('<nav><div><strong>ASTRA &nbsp; / &nbsp; RIVALISME</strong><a href="#matriks">Skor</a><a href="#temuan">Bukti</a>')
    for i,nov in enumerate(novels,1):put('<a href="#n%d">Novel %d</a>'%(i,i))
    put('<a href="#metode">Metode</a></div></nav><main id="atas">')
    put('<header><div><span class="eyebrow">Audit lokal &nbsp; / &nbsp; '+e(d['sumber'])+'</span><h1>Suara dan pola naskah</h1><p class="muted">%d novel &nbsp; · &nbsp; %d bab &nbsp; · &nbsp; %s kata isi</p></div>'%(len(novels),pack['jumlah_bab'],ribu(pack['kata'])))
    put('<aside><div class="big">'+num(pack['skor_total'])+'<small> / 10</small></div><div>Skor generik paket</div></aside></header>')
    put('<div class="warning">'+e(NOTICE)+'</div>')
    if d['peringatan']:put('<p class="warning"><b>Periksa cakupan</b> &nbsp;'+e(' • '.join(d['peringatan']))+'</p>')
    put('<section id="matriks"><div class="eyebrow">01 &nbsp; / &nbsp; Ikhtisar</div><h2>Delapan aspek</h2><p>1 berarti sangat khas, 10 sangat generik. Nilai 5 juga dipakai saat bukti tidak cukup. Warna membantu membaca angka, tanpa batas lulus atau gagal.</p>')
    rows=[]
    for i,k in enumerate(ASPECTS,1):
        rows.append('<tr><td>'+str(i)+'. '+e(k)+'</td>'+''.join(cell(r['skor_aspek'][k]) for r in [pack]+novels)+'</tr>')
    rows.append('<tr class="end"><td>Skor keseluruhan</td>'+''.join(cell(r['skor_total']) for r in [pack]+novels)+'</tr>')
    put(table(['Aspek','Paket']+['<a href="#n%d">%s</a>'%(i,e(nice(n['judul']))) for i,n in enumerate(novels,1)],rows))
    put(cards([('bab dengan “besok” di penutup',pm['bab_dengan_penutup'].get('besok',0)),('bab dengan penanda tenggat',pm['bab_dengan_penutup'].get('tenggat atau hitung mundur',0)),('calon simpulan setelah aksi',pm['penjelasan']),('nama beririsan antarjudul',len(pm['benturan_nama']))]))
    put(explanation(pack))
    if d['dilewati']:put('<details><summary>'+str(len(d['dilewati']))+' berkas dilewati</summary>'+''.join('<p class="source">'+e(f)+' · '+e(why)+'</p>' for f,why in d['dilewati'])+'</details>')
    put('</section><section id="temuan"><div class="eyebrow">02 &nbsp; / &nbsp; Penelusuran</div><h2>Bukti dari naskah</h2>')
    put('<p>Filter berlaku untuk semua catatan di bawah, termasuk bab. Skor dan hitungan tetap. Buka judul aspek untuk membaca bukti. Kutipan panjang ditampilkan sebagian.</p>')
    put('<div class="controls"><input id="cari" type="search" aria-label="Cari bukti" placeholder="Cari kata, nama, atau berkas"><select id="aspek" aria-label="Pilih aspek"><option value="">Semua aspek</option>'+''.join('<option value="%s">%s</option>'%(i,e(k)) for i,k in enumerate(ASPECTS,1))+'</select><button id="reset">Reset</button><button id="buka">Buka semua</button><button id="tutup">Tutup semua</button></div>')
    put('<noscript>Filter memerlukan JavaScript. Semua catatan dapat dibaca dengan membuka judul aspek secara manual.</noscript>')
    put('<p id="hasil" aria-live="polite"></p><p class="mini muted">Periksa = kemungkinan masalah. Indikasi = penanda pola. Konteks = bukti penyeimbang. Angka di sebelah jenis catatan adalah jumlah kemunculan atau unit terkait.</p>')
    put('<h3>Lingkup paket</h3><p>'+tags(pm['tema'])+'</p>'+findings(pack)+'</section>')
    for i,nov in enumerate(novels,1):
        m=nov['metrik']
        put('<section id="n%d"><div class="eyebrow">Novel %02d &nbsp; / &nbsp; %d bab &nbsp; / &nbsp; %s kata</div>'%(i,i,nov['jumlah_bab'],ribu(nov['kata'])))
        put('<div class="cols"><h2>'+e(nice(nov['judul']))+'</h2><b>'+num(nov['skor_total'])+'/10</b></div>')
        put('<p class="source">'+e(nov['judul'])+'</p><p>'+e(covers(m))+'</p>')
        put('<p class="mini"><b>Penanda akhir bab</b> &nbsp;'+(tags(m['bab_dengan_penutup']) or 'Tidak ditemukan.')+'</p>')
        put('<p class="mini"><b>Tema pantauan</b> &nbsp;'+tags(m['tema'])+'</p>'+explanation(nov))
        put('<h3>Perbandingan bab</h3><p class="mini muted">Kolom 1–8 mengikuti urutan aspek pada ikhtisar. Klik judul bab untuk membuka bukti. Nomor di kiri adalah urutan baca.</p>')
        rows=[]
        for j,ch in enumerate(nov['bab'],1):
            rows.append('<tr><td><a href="#n%db%d">%02d · %s</a></td>'%(i,j,j,e(ch['judul']))+cell(ch['skor_total'])+''.join(cell(ch['skor_aspek'][k]) for k in ASPECTS)+'</tr>')
        put(table(['Bab','Total']+['<abbr title="'+e(k)+'">'+str(z)+'</abbr>' for z,k in enumerate(ASPECTS,1)],rows))
        put('<h3>Pola dalam novel</h3>'+findings(nov)+'<h3>Catatan per bab</h3>')
        for j,ch in enumerate(nov['bab'],1):
            m=ch['metrik']
            put('<details class="chapter" id="n%db%d"><summary><span class="num">%s</span>%02d · %s</summary>'%(i,j,num(ch['skor_total']),j,e(ch['judul'])))
            put('<div class="source">'+e(ch['berkas'])+' · baris %d–%d · %d kata · %d kalimat</div>'%(ch['baris_awal'],ch['baris_akhir'],ch['kata'],m['kalimat']))
            if ch['kata']<a['kata_penstabil']:put('<p class="warning">Sampel pendek. Skor ditarik mendekati 5.</p>')
            put('<p class="mini">'+e(covers(m))+'</p>'+explanation(ch))
            put('<p class="mini muted">Dukungan rendah menarik skor ke 5. Angka ini bobot ukuran sampel, bukan probabilitas.</p>')
            put('<details><summary>Cuplikan awal dan akhir</summary>'+quote(ch['cuplikan_awal'])+quote(ch['cuplikan_akhir'])+'</details>')
            put(findings(ch)+'</details>')
        put('<footer><a href="#temuan">Kembali ke filter bukti</a></footer></section>')
    put('<section id="metode"><h2>Cara membaca hasil</h2><p>'+e(NOTICE)+'</p>')
    put('<p>Setiap bab dimulai dari 5. Rumus tiap aspek adalah 5 + dukungan × (9 × sinyal − 4). Skor novel merata-ratakan bab, lalu memperhitungkan pola bersama. Paket memakai bobot sama per novel dan koreksi lintas novel. Skor total menggunakan bobot delapan aspek di konfigurasi.</p>')
    put('<p>Penutup memakai %d kata terakhir per bab. Frasa memakai %d token pada satu baris. Tema menghitung penggalan teks dalam kata, sehingga bentuk turunan dan kecocokan semu dapat ikut terhitung. Angka lintas bab mengikuti nomor urut baca. Maksimal %d contoh bukti per catatan, dengan batas %d kelompok per jenis yang diringkas.</p>'%(a['jendela_akhir'],a['panjang_frasa'],a['batas_contoh'],a['batas_kelompok']))
    put('<p>Ucapan tanpa pembicara eksplisit tidak dipakai untuk membandingkan tokoh. Periksa kembali gelar, nama tempat, narator, dialog wajib, panel permainan, dan motif berulang. Kedekatan pilihan dengan risiko tidak memastikan hubungan sebab-akibat. Detail benda dan istilah genre tidak cukup untuk menilai kebaruan premis.</p><p class="mini muted">Astra Lokal '+VERSION+' · UTF-8 · Bukti berupa irisan asli satu baris. Kolom dan nomor baris mulai dari 1. Perincian ada dalam audit.json dan README.md.</p><a href="#atas">Kembali ke atas</a></section></main><script>'+SCRIPT+'</script></body></html>')
    return ''.join(pieces)

def write(d,folder):
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    for name in ('laporan.html','audit.json','skor.csv','bukti.csv'):
        if os.path.lexists(folder/name):raise ValueError('Hasil sudah ada di '+str(folder)+'. Pilih folder keluaran baru.')
    with (folder/'audit.json').open('x',encoding='utf-8') as f:
        json.dump(d,f,indent=2,ensure_ascii=False,allow_nan=False)
    data_csv(d,folder)
    (folder/'laporan.html').write_text(html_report(d),encoding='utf-8')
