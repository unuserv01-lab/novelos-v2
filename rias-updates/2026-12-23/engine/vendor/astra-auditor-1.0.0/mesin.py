"""Analisis aturan transparan tanpa model eksternal atau jaringan."""
from collections import Counter, defaultdict
from itertools import combinations
from statistics import mean, pstdev
from pathlib import Path
import math, json, re
from naskah import WORD, read_source

VERSION='1.0.0'
NOTICE=('Auditor heuristik lokal. Skor menandai pola permukaan untuk diperiksa editor. '
        'Alat ini tidak dapat membuktikan kepengarangan AI atau manusia, menilai orisinalitas terhadap karya lain, '
        'atau menggantikan penilaian editorial. Pengulangan yang disengaja dapat bernilai artistik.')
DEFAULT=Path(__file__).with_name('konfigurasi.json')
ASPECTS=['Diksi dan identitas bahasa','Ritme dan variasi kalimat','Dialog dan perbedaan suara',
         'Struktur dan formula bab','Motivasi dan perkembangan karakter','Premis dan worldbuilding',
         'Penjelasan berlebihan','Variasi penutup dan cliffhanger']
LIMITS={'jendela_akhir':(5,500),'panjang_frasa':(2,10),'ulang_frasa':(2,50),'ulang_bab':(2,100),
        'tema_min':(2,500),'tema_per_1000':(0,200),'dialog_min':(2,100),'kemiripan_suara':(0,1),
        'nama_min':(1,100),'panjang_blok_aturan':(20,500),'jarak_penjelasan':(0,5),
        'kata_penstabil':(1,3000),'batas_contoh':(2,12),'batas_kelompok':(1,50)}
LISTS={'tema','nama_tambahan','abaikan_nama','abaikan_kata','klise_tambahan','istilah_genre_tambahan','detail_dunia_tambahan'}

def config(path=None):
    obj=json.loads(Path(path or DEFAULT).read_text(encoding='utf-8-sig'))
    if not isinstance(obj,dict) or set(obj)!=(LISTS|{'bobot','ambang'}): raise ValueError('Kunci konfigurasi tidak sesuai contoh konfigurasi.json.')
    def number(x): return type(x) in (float,int) and abs(x)<1000000 and math.isfinite(x)
    w=obj['bobot'];a=obj['ambang']
    if not isinstance(w,dict) or set(w)!=set(ASPECTS) or not all(number(v) and v>=0 for v in w.values()) or not sum(w.values()):
        raise ValueError('Bobot harus mencakup delapan aspek, nonnegatif, setidaknya satu positif.')
    if not isinstance(a,dict) or set(a)!=set(LIMITS): raise ValueError('Periksa nama ambang.')
    for k,(lo,hi) in LIMITS.items():
        if not number(a[k]) or not lo<=a[k]<=hi or (k not in ('kemiripan_suara','tema_per_1000') and type(a[k])!=int):
            raise ValueError('Ambang tidak valid: %s (%s–%s)'%(k,lo,hi))
    for k in LISTS:
        if not isinstance(obj[k],list) or len(obj[k])>400 or not all(isinstance(x,str) and 0<len(x.strip())<=100 for x in obj[k]):
            raise ValueError(k+' harus daftar teks tidak kosong, maksimal 400 entri.')
        obj[k]=list(dict.fromkeys(x.strip().lower() for x in obj[k]))
    return obj

def rx(s): return re.compile(s,re.I)
STOP=set("""dan yang aku dia kamu kau ini itu mereka kami kita ia saya pada dari dalam dengan ke di untuk oleh
seperti tetapi tapi atau juga lagi sudah tidak lalu ada akan lebih masih bisa bahwa setelah sampai kalau
ketika sebelum pun hanya saja tak karena saat kemudian suatu jadi orang seorang sesuatu semua banyak
para bagi sana sini atas bawah depan belakang sebuah lain baru mendengar melihat
sambil meski tanpa ingin mana sejak terus waktu cukup harus jadi seperti lalu telah paling kembali
mengambil berdiri kata berkata kan bila begitu namun apakah kepada maka
mengapa bagaimana apa siapa berapa jika satu dua tiga empat lima enam tujuh delapan sembilan
pertama kedua ketiga kali tadi hari setiap sama agar daripada selama lewat selalu supaya ku
baik bukan ganti seketika sendiri langsung hampir sekali jauh terima besok malam pagi sore
sekitar bahkan seluruh ikut menjawab tanya jawab sebagai ditanya akhirnya bentuk
menjadi saling sangat mungkin tahu datang antara kecil sebuah lama besar tetap tepat
perlahan mengangguk menatap terhadap jangan sehingga terakhir akhir sekarang sedang memang tampak membuat terlalu
mengangkat pasti kiri kanan salah sesudah bagi dirinya badan kataku sesaat tiba belum sedikit
mulai diam tangan wajah mata tanganmu matanya tangannya detik kembali ada nama kepala
menuju lama semua beberapa ternyata tentu satu terjadi tempat sekali memang juga supaya demikian""".split())
NONAME=STOP | set("""ayahnya ibumu ayahku ibunya ayahmu ayahnya sepuluh ruangan pemain porter muatan serigala tanganku bayangan aneh muda nak bapak pengakuan pelabuhan diingat cermin gerhana menyala mungkin lambaian ah ya mulutku mulutnya oke hei benar selamat maaf adik ibu kak ayah mak nenek bibi paman kakak
abang bu pak om nyonya tuan nona letnan tetua dokter inspektur bidan instruktur guru utusan kapten kepala penjaga
tabib pewaris pedagang murid senior suster ketua dewan sekte kontrak sistem level status exp hp npc
mp juru gelar baris jalan pasar pengawal dermaga bank pasal aturan kelas raja ratu putri kerajaan pangeran
hari senin selasa rabu kamis jumat sabtu minggu musim dulu giliran rumah begini begitu sejenak
syarat pilihan tolong dasar lihat dengar turun naik tangan pasangan anda bab pintu kota lapangan ruang gerbang langit guild server event quest hadiah perkumpulan
tanah sungai serikat perkawinan ulang pemburu mekanik pasukan bang mbok pak penyerang kemarin nanti sebab perang bukti benar semoga
lepas angka lampu lembar melalui siap terlalu pembawa tingkat retak api hutan balai jaminan
papan portal sekarang tinta sebut huruf pesanan dewa ahli kampung kuil
hujan tiba beritahu punya aman tahun upah awal guru kertas kehormatan barangkali latihan jam tentang pembayaran
suara perisai jembatan barak angka beban pemuda wanita lelaki perempuan
seseorang walau kemarin jangan datang menuju ayo dingin kelompok jiwa arah pegawai boleh catat semalam awas
aula tangan gerakan catatan inti tanda penguasa cepat bilang tunggu berita hitung tersisa bakal penjaga""".split())
GENRE=set('level exp hp quest sistem npc guild respawn monster skill dungeon mana sihir raja iblis pahlawan legenda ramalan kekuatan pedang takdir dunia portal reinkarnasi sekte klan kerajaan permaisuri putri pewaris bangsawan pangeran ceo miliarder vampir naga penyihir akademi kaisar kontrak kutukan pengkhianatan'.split())
DETAIL=set('tali peti ikatan segel serat simpul koin tanah goni rami kapur label garam upah karung papan kuitansi paku gerobak luka kemeja dermaga perahu dayung pelabuhan kas sepatu sol tepung biji roti gandum mentega tongkat palu besi perisai tombol timer run script jamur apel bengkel lonceng jaring lentera kunci pisau belati beras kuas tinta cermin kaca retak kertas cap pena gulungan segel lumbung surat kepang jubah karat benang sapu wajan kompor piring wortel minyak kain meter bata rel kancing seragam payung karcis tiket aspal motor nasi meja bangku gitar sandal kopi cangkir jendela obat sumur tanah kabut kapak ember perak karet'.split())
CLICHES=['jantungnya berdegup kencang','entah mengapa','tanpa ia sadari','tanpa disadari','tanpa sadar','tatapan tajam','mengepalkan tangan','menahan napas','tatapan dingin','menarik napas panjang','tersenyum tipis','udara terasa berat','waktu seolah berhenti','dunia seakan berhenti','sunyi seketika','dengan mata berkaca-kaca','secercah harapan','menghela napas panjang','takdir berkata lain','untuk pertama kalinya','seolah-olah','menelan ludah','sudut bibir','siapa sangka']
PATTERNS={
 'Dulu … sekarang':rx(r'\bdulu\b.{0,350}?\bsekarang\b'),
 'Bukan … melainkan / tapi':rx(r'\bbukan\b.{1,170}?\b(?:melainkan|tapi|tetapi)\b'),
 'Tidak hanya … juga':rx(r'\b(?:tidak|tak|bukan) (?:hanya|sekadar)\b.{1,140}?\bjuga\b'),
 'Kalau … kalau …':rx(r'\bkalau\b.{3,170}?\bkalau\b'),
 'Satu … dua … tiga':rx(r'\bsatu\b.{1,56}?\bdua\b.{1,56}?\btiga\b'),
 'Semakin … semakin':rx(r'\b(?:makin|semakin)\b.{1,100}?\b(?:makin|semakin)\b'),
 'Itu bonus':rx(r'\bitu bonus\b'),
 'Pertama kalinya …':rx(r'\b(?:untuk )?pertama kalinya\b'),
 'Berhenti … lalu …':rx(r'\bberhenti\b.{0,80}?\blalu\b'),
 'Dia / ia tahu …':rx(r'\b(?:aku|dia|ia) (?:sudah )?tahu (?:bahwa|persis|apa|itu)\b')}
ENDINGS={
 'besok':rx(r'\bbesok\b'),
 'tenggat atau hitung mundur':rx(r'\b(?:tenggat|batas waktu|hitung mundur|sisa waktu|paling lambat|waktumu habis|sebelum matahari (?:terbit|terbenam))\b|\b\d{1,3}:\d\d:\d\d\b|\b(?:\d+|se|satu|dua|tiga|empat|lima|enam|tujuh|delapan|sembilan|sepuluh|belas|puluh|ratus)\s*(?:hari|jam|menit|detik|minggu|bulan)\s+(?:lagi|ke depan|sebelum|tersisa|untuk|dari sekarang)|\b(?:tenggat|timer|batas|dalam|sisa|waktu|selama|tinggal|mulai)\D{0,20}\d{1,4}\s*(?:jam|hari|minggu|menit)\b|\b(?:\d+|puluh)\s+(?:hari|jam)\b'),
 'ancaman atau bahaya':rx(r'\b(?:ancaman|mengancam|peringatan|bersiaplah|awas|perburuan|serang(?:an)?|menyerang(?:mu|ku|nya)?|membunuh(?:mu|ku|nya)?|kubunuh|menghancurkan(?:mu|ku|nya)?|balas dendam|dilelang|akan (?:mati|jatuh|menyesal)|mati kau|mengintai|merencanakan serangan|memburu(?:mu|ku|nya)?)\b'),
 'agenda mendatang':rx(r'\b(?:esok|keesokan harinya|lusa|nanti malam|mulai besok|pagi berikutnya|hari berikutnya|sampai jumpa|bersiap|selanjutnya|segera dimulai|latihan dulu)\b'),
 'panel atau notifikasi':rx(r'\[[^\]\n]{2,110}\]|\b(?:pengumuman|notifikasi|pemberitahuan sistem|antarmuka\w* berkedip)\b'),
 'peralihan tempat':rx(r'\b(?:sementara itu|di tempat lain|di seberang kota|di barak kapten|tanpa (?:ia|mereka) (?:sadari|ketahui))\b')}
OPENING=rx(r'^(?:pagi|sore|malam|siang|subuh|hari|pada hari|keesokan|esok|tengah malam|setelah|sesudah|menjelang|sebelum|(?:\d+|satu|dua|tiga|empat|lima|enam|tujuh|delapan|sembilan|sepuluh) (?:hari|jam|bulan|tahun))\b')
RULE=rx(r'\b(?:syarat\w*|klausul|pasal|peraturan|ketentuan|jaminan|sanksi|audit|lisensi|kewajiban|wajib|tarif|piutang|kontrak|dilarang|berlaku|penalti|dinyatakan|ditetapkan)\b')
CHALLENGE=rx(r'\b(?:ujian|latihan|menguji|gagal|menantang|menyerang|menangkis|serangan|menghadang|menolak|memikul|bertarung|melawan|bertaruh|memblokir|menuntut|taruhan|duel)\b')
GAIN=rx(r'\b(?:naik (?:ke )?level|level (?:anda |baru )?(?:naik|bertambah)|naik tingkat|exp(?:ku|-ku)? (?:bertambah|melompat|naik|mengalir)|pengakuan diterima|berhasil|lulus|memenangkan|menang|hadiah diterima|quest selesai|mendapat hadiah|syarat \w+ terpenuhi)\b')
CHOICE=rx(r'\b(?:memilih|menolak|menyanggupi|menerima tawaran|menyetujui|mengurungkan|memutuskan|keputusan\w*|berjanji|bersikeras|menyembunyikan|mempertaruhkan|menandatangani|nekat|rela|tak mau|tidak mau|membatalkan|pilih\w*|mengorbankan|mengalihkan|mengabaikan|mencoret|menarik kembali|menurunkan pedang|mengkhianati|membohongi|mengalah|kuambil|aku pikul|aku terima|aku ikut|ikut menanggung)\b')
COST=rx(r'\b(?:membenci|takut\w*|terluka|luka\w*|lecet|berdarah|kesakitan|gemetar|berdenyut|dipotong|dibekukan|menghilang|gagal|kehilangan|konsekuensi\w*|gugur|terpaksa|dipecat|ketahuan|dicoret|risiko\w*|menyesal\w*|malu|ragu|kecewa|mengancam|menangis|terhuyung|terlambat|dipenjara|ditolak|ditinggalkan|hancur|terbakar|marah|berbalik pergi|sakit|meleset|dirampas|jatuh|dipermalukan|meninggal)\b')
MOTTO=rx(r'\b(?:aku|kami|ia|dia|kita|dirinya|saya) (?:harus|ingin|akan selalu|tidak akan pernah|pasti akan|bertekad|bersumpah)\b')
MARK=rx(r'\b(?:artinya|dengan kata lain|itu artinya|itu berarti|ini berarti|ini membuktikan|itu membuktikan|itu tandanya|itu sebabnya|itulah|begitulah|pelajaran(?:nya)?|inti dari|(?:aku|ia|dia) (?:akhirnya |baru )?(?:menyadari|paham|mengerti|memahami)(?:nya)?|(?:akhirnya|baru) (?:ia|dia|aku) (?:paham|mengerti|sadar)|ternyata|sebenarnya|itu menunjukkan|membuatnya sadar|yang (?:ia|dia|aku) pelajari|dua hal itu|sederhana\. jujur|itulah makna|itu bedanya|itu harga yang|(?:gamer|anak|lelaki|gadis|orang) (?:lama )?di dalam diriku|itu(?:lah)? (?:alasan|tujuan)\w*|komunitasmu adalah|gerakan itu jelas|alasan (?:itu|yang tidak)|ini bukti|itu bukti|itu harga|yang diajarkan|betapa pentingnya|kesimpulannya|pesan moral|moralnya|itu membuktikan|hal ini berarti|ia kini sadar|dari situ|pada akhirnya)\b')
ACTION=rx(r'\b(?:tanyaku|kataku|jawabku|bisikku|berseru|meng\w+|men\w{3,}|mem\w{3,}|terjatuh|berlari|berhenti|berlutut|meraih|berdiri|berjalan|jatuh|berhasil|berubah|menang|mengangguk|jatuh|naik|menyerah|tertawa|terdiam|tersenyum|terangkat|runtuh|berbunyi|berbalik|pergi|diam)\b|[”"]')
QUOTE=re.compile(r'"([^"\n]+)"|“([^”\n]+)”|«([^»\n]+)»|^\s*[—–-]\s+(.+)$')
TAG=r'(?:kata|tanya|ucap|ujar|jawab|sahut|bisik|teriak|balas|seru|tukas|gerutu|gumam|sela|tegur|bentak|potong|lanjut|desis|pekik|jelas|perintah|panggil|bantah|sambung|tutur)'
HON=r'(?:Pak|Bu|Mak|Mas|Mbak|Nyonya|Tuan|Letnan|Dokter|Tetua|Kapten|Bidan|Inspektur|Instruktur|Kak|Bang|Paman|Nenek|Kakek|Raja|Putri)'
CAP=r'[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]+\w*'
AFTER=re.compile(r'^[\s,.:;!?—*-]*(?i:'+TAG+r')(?:(ku)\b|\s+(?:'+HON+r'\s+)?('+CAP+r')\b)')
BEFORE=re.compile(r'(?:^|[.!?]\s+)(?:'+HON+r'\s+)?('+CAP+r')\s*(?:(?:berkata|bertanya|berseru|berujar|berbisik|menjawab|menyela|berteriak|membalas|bergumam)\s*(?:pelan|keras|lirih)?\s*[:,.]|:)\s*$')
SPEECH=rx(r'\b(?:aku|saya|kamu|anda|kau|gue|lo|engkau|kami|kita|mereka|ini|itu|sudah|belum|bisa|harus|juga|hanya|lagi|tidak|tak|boleh|ya|nah|eh|kan|dong|sih|deh|kok|nggak|gak|enggak|jangan|tolong|mau|tahu|apa|siapa|pak|bu|mak|nak|tuan|kalau|tapi)\b')
SENT_END=re.compile(r'(?:[!?…]+|(?<!\d)\.+|(?<=\d)\.(?!\d))["”»’)]*(?=\s|$)')

def clip(x): return max(0,min(1,x))
def loc(line,offset=0,size=1): return (line,offset,size)
def at(line,m): return loc(line,m.start(),m.end()-m.start())
def sample(refs,limit):
    # Utamakan novel, lalu bab dan baris berbeda.
    refs=list(refs); examples=[];seen=set()
    for fn in (lambda r:r[0].novel, lambda r:(r[0].berkas,r[0].bab), lambda r:(r[0].berkas,r[0].no),lambda r:r):
        groups=set()
        for r in refs:
            key=fn(r)
            if key in groups: continue
            groups.add(key)
            if r not in seen:
                seen.add(r);examples.append(r)
                if len(examples)>=limit:return examples
    return examples

def proof(r):
    return r[0].proof(r[1],r[2])

def finding(out,aspect,kind,title,refs,n=None,label='periksa',size=4):
    refs=list(refs)
    if not refs: return
    out.append(dict(aspek=aspect,jenis=kind,arah=label,uraian=title,jumlah=len(refs) if n is None else n,
                    bukti=[proof(r) for r in sample(refs,size)]))

def split_line(line):
    pos=0
    for match in SENT_END.finditer(line.raw):
        end=match.end()
        frag=line.raw[pos:end]
        if re.search(r'\b(?:Dr|Mr|Mrs|Prof|Ir|Sdr|No|Jl|dsb|dll)\.$',frag): continue
        if WORD.search(frag):yield (frag.strip(),loc(line,pos+len(frag)-len(frag.lstrip())))
        pos=end
    if WORD.search(line.raw[pos:]):
        yield (line.raw[pos:].strip(),loc(line,pos+len(line.raw[pos:])-len(line.raw[pos:].lstrip())))

def speaker_rows(line):
    for m in QUOTE.finditer(line.raw):
        utterance=next(s for s in m.groups() if s is not None).strip()
        who=None
        tag=AFTER.match(line.raw[m.end():m.end()+70])
        before=BEFORE.search(line.raw[max(m.start()-98,0):m.start()])
        if tag:who='Narator (aku)' if tag[1] else tag[2]
        elif before:who=before[1]
        if who and who.lower() in NONAME:who=None
        if WORD.search(utterance): yield (who,utterance,loc(line,m.start(),min(len(m[0])+30,185)))

def voices(rows,min_count):
    by=defaultdict(list)
    for who,tx,r in rows:
        if who: by[who].append((tx,r))
    profiles={};pairs=[]
    for who,ls in by.items():
        if len(ls)<min_count: continue
        c=Counter(t.lower() for text,_ in ls for t in SPEECH.findall(text))
        if sum(c.values())<4:continue
        profiles[who]=(c,mean(len(WORD.findall(s)) for s,r in ls))
    for u,v in combinations(sorted(profiles,key=lambda x:-len(by[x]))[:20],2):
        ca,ma=profiles[u];cb,mb=profiles[v]
        overlap=sum(num*cb[t] for t,num in ca.items())
        cos=overlap/(sum(x*x for x in ca.values())*sum(x*x for x in cb.values()))**.5
        similar=0.8*cos+0.2*min(ma,mb)/max(ma,mb)
        common=[w for w,n in (ca & cb).most_common(4)]
        refs=[]
        for w in (u,v):
            refs.append(max(by[w],key=lambda pair:sum(t in WORD.findall(pair[0].lower()) for t in common))[1])
        pairs.append((similar,u,v,common,refs))
    return sorted(pairs,reverse=True),dict(Counter(w for w,t,r in rows if w))

def total(scores,cfg):
    w=cfg['bobot']
    return round(sum(scores[k]*w[k] for k in ASPECTS)/sum(w.values()),2)

def score_node(node,values,cfg):
    node['skor_aspek']={k:round(max(1,min(10,v)),2) for k,v in zip(ASPECTS,values)}
    node['skor_total']=total(node['skor_aspek'],cfg)

def in_window(lines,k):
    left=k
    for line in reversed(lines):
        words=list(re.finditer(r'\S+',line.raw))
        offset=words[-left].start() if len(words)>=left else 0
        yield line,offset
        left-=len(words)
        if left<=0:break

def repeated_phrases(counts,threshold,limit):
    kept=[];edges=set()
    for phrase,n in counts.most_common():
        if n<threshold:break
        words=phrase.split()
        if len(words)>2 and (tuple(words[:-1]) in edges or tuple(words[1:]) in edges):continue
        kept.append(phrase)
        edges.update((tuple(words[:-1]),tuple(words[1:])))
        if len(kept)==limit:break
    return kept

NONAME.update(DETAIL | GENRE)
NONAME.update(('artinya itulah begitulah sesungguhnya sebenarnya selanjutnya keesokan '
               'alasan sedangkan sebabnya awalnya akibatnya kesimpulannya pertama '
               'esok lusa bukan dahulu selama tetapi tahukah seandainya jangan karena '
               'mengapa dari sambil beberapa ketika demikian').split())

def compiled(cfg):
    words=CLICHES+cfg['klise_tambahan']
    return dict(cliche=rx(r'(?<!\w)(?:'+'|'.join(map(re.escape,words))+r')(?!\w)'),
                genre=GENRE|set(cfg['istilah_genre_tambahan']),detail=DETAIL|set(cfg['detail_dunia_tambahan']),
                ignored=STOP|set(cfg['abaikan_kata']), nameout=NONAME|set(cfg['abaikan_nama']),
                namein=set(cfg['nama_tambahan'])-set(cfg['abaikan_nama']))

def themes_statement(s,m):
    left=s[max(0,m.start()-20):m.start()].strip().lower()
    if left.endswith(('tak','tidak','tanpa','belum','tidak ada')):return False
    if m[0].lower()=='ternyata' and not re.search(r'\b(?:itu|ini|punya|bisa|harus|memang|adalah|selalu|berarti)\b',s.lower()):return False
    return True

def chapter(ch,cfg,lib):
    a=cfg['ambang'];cap=a['batas_kelompok']; examples=a['batas_contoh']
    wsize=a['panjang_frasa'];lines=ch.lines
    out=[]
    def add(*args,**kw):finding(out,*args,size=examples,**kw)
    words=[];ngrams=defaultdict(list);idx=defaultdict(list)
    markers=defaultdict(list);patterns=defaultdict(list);sent=[];talk=[]
    names=defaultdict(list);middle=Counter();lex=defaultdict(list)
    ending={};opening={};shape={};cue=defaultdict(list)
    for line in lines:
        raw=line.raw
        talk.extend(speaker_rows(line))
        tokens=[];places=[]
        for i,m in enumerate(WORD.finditer(raw)):
            v=m[0];w=v.lower();r=at(line,m)
            tokens.append(w);places.append(m.start())
            if not w[0].isalpha():continue
            words.append(w);idx[w].append(r)
            if w in lib['genre']:lex['genre'].append(r)
            if w in lib['detail']:lex['detail'].append(r)
            if (w in lib['namein'] or (v.istitle() and len(v)>=3 and w not in lib['nameout'])):
                names[w].append(r)
                if (not i and re.match(r'\s+(?:me\w+|ber\w+|pergi|diam|pulang|tiba|jatuh|datang|tertawa|pernah)\b',raw[m.end():m.end()+28])) or (i and not re.search(r'[.?!:“"]\s*$',raw[max(0,m.start()-5):m.start()])): middle[w]+=1
        for i in range(len(tokens)-wsize+1):
            piece=tokens[i:i+wsize]
            if any(w not in lib['ignored'] and len(w)>2 and w.isalpha() for w in piece):
                key=' '.join(piece)
                ngrams[key].append(loc(line,places[i],places[i+wsize-1]-places[i]+len(piece[-1])))
        for m in lib['cliche'].finditer(raw):markers[m[0].lower()].append(at(line,m))
        for k,reg in PATTERNS.items():
            for m in reg.finditer(raw):patterns[k].append(at(line,m))
        for k,reg in [('aturan',RULE),('ujian',CHALLENGE),('hasil',GAIN),('pilihan',CHOICE),('biaya',COST),('tekad',MOTTO)]:
            m=reg.search(raw)
            if m:cue[k].append(at(line,m))
        if raw.lstrip().startswith('[') and ']' in raw:cue['panel'].append(loc(line))
        if len(raw.split())>=a['panjang_blok_aturan'] and len(RULE.findall(raw))>=3:
            cue['paparan'].append(at(line,RULE.search(raw)))
        for frag,r in split_line(line):
            toks=WORD.findall(frag.lower())
            if toks:sent.append((frag,r,toks))
    n=len(words);nsp=sum(len(l.raw.split()) for l in lines)
    scale=1000/max(100,n)
    for line,offset in in_window(lines,a['jendela_akhir']):
        for k,reg in ENDINGS.items():
            m=reg.search(line.raw,offset)
            if m and k not in ending:ending[k]=at(line,m)
    for label,r in ending.items():
        add(8,'penutup','Penanda “%s” dalam %d kata akhir.'%(label,min(nsp,a['jendela_akhir'])),[r],label='indikasi')
    first=lines[0];raw=first.raw.strip()
    if OPENING.search(raw):opening['waktu']=loc(first)
    if raw.startswith(('"','“','«','—')):opening['dialog']=loc(first)
    if raw.startswith('['):opening['panel']=loc(first)
    if cue['ujian'] and cue['hasil']:
        u=cue['ujian'][0]
        result=next((r for r in cue['hasil'] if (r[0].no,r[1])>(u[0].no,u[1])),None)
        if result:
            shape['ujian → hasil']=[u,result]
            if cue['aturan'] and cue['aturan'][0][0].no<u[0].no:
                shape['aturan → ujian → hasil']=[cue['aturan'][0],u,result]
            if ending:
                tail=next((r for r in ending.values() if r[0].no>result[0].no),None)
                if tail:shape['ujian → hasil → penanda akhir']=[u,result,tail]
    for label,refs in shape.items():
        add(4,'urutan','Urutan kata pemicu “'+label+'”. Pastikan adegannya memang berhubungan.',refs,n=1)
    if len(cue['panel'])>=2:
        add(4,'panel',str(len(cue['panel']))+' baris menyerupai panel. Periksa apakah narasi mengulang informasinya.',cue['panel'])
    for k,refs in opening.items():add(4,'pembuka','Pembuka dengan '+k+'.',[refs],label='indikasi')
    counts=Counter({k:len(v) for k,v in ngrams.items()})
    for word in repeated_phrases(counts,a['ulang_frasa'],cap):
        add(1,'frasa','“%s” muncul %d kali dalam bab.'%(word,counts[word]),ngrams[word])
    for k,refs in sorted(markers.items(),key=lambda x:-len(x[1]))[:cap]:
        add(1,'klise','Ungkapan kamus “'+k+'”. Periksa apakah cukup spesifik untuk sudut pandang ini.',refs)
    for pat,refs in patterns.items():
        if len(refs)>=2:add(2,'pola','Pola “%s” muncul %d kali.'%(pat,len(refs)),refs)
    # Keragaman kosakata pada potongan 100 kata, tidak menghukum novel yang panjang.
    windows=[words[i:i+100] for i in range(0,n,100) if len(words[i:i+100])>=60]
    ttr=mean(len(set(x))/len(x) for x in windows) if windows else len(set(words))/max(1,n)
    lens=[len(t) for s,r,t in sent]
    cv=pstdev(lens)/mean(lens) if lens else 0
    run=[];streak=[]
    for i,(s,r,tokens) in enumerate(sent):
        if i and tokens[0]==sent[i-1][2][0]:
            if not run:run.append(sent[i-1][1])
            run.append(r)
        else:run=[]
        if len(run)==3:streak.append(run[:3])
    for seq in streak[:cap]:
        add(2,'ritme','Tiga kalimat beruntun berawal dengan kata yang sama.',seq,n=1)
    if len(lens)>=6 and cv<.45:
        add(2,'ritme','Panjang kalimat relatif seragam (koefisien variasi %.2f).'%cv,[r for s,r,t in sent[:4]])
    if len(lens)>=8:
        buckets=Counter('pendek' if h<=6 else 'sedang' if h<=15 else 'panjang' for h in lens)
        dominant=max(buckets.values())/len(lens)
    else:dominant=0.0
    pairs,counts_voice=voices(talk,a['dialog_min'])
    for sim,u,v,common,refs in pairs[:cap]:
        if sim>=a['kemiripan_suara']:
            add(3,'suara','%s dan %s, indeks kemiripan %.2f. Penanda bersama %s.'%(u,v,sim,', '.join(common)),refs,n=1)
    replies=defaultdict(list)
    for who,tx,r in talk:
        phrase=' '.join(WORD.findall(tx.lower()))
        if len(phrase.split())>=3:replies[phrase].append(r)
    repeated=[ls for ls in replies.values() if len(ls)>1]
    for ls in repeated[:cap]:add(3,'dialog_ulang','Ucapan sama muncul %d kali. Bisa merupakan dialog wajib atau motif.'%len(ls),ls)
    # Pilihan dan biaya = kedekatan tekstual saja, bukan inferensi kausal.
    cost_pairs=[];cost_index=defaultdict(list)
    for r in cue['biaya']:cost_index[r[0].no].append(r)
    for x in cue['pilihan']:
        near=next((y for no in range(x[0].no,x[0].no+7) for y in cost_index.get(no,()) if no>x[0].no or y[1]>x[1]),None)
        if near:cost_pairs.append((x,near))
    for x,y in cost_pairs[:min(cap,2)]:
        add(5,'pilihan_biaya','Pilihan diikuti kata risiko atau reaksi dalam enam baris. Uji apakah ada akibat yang bertahan.',[x,y],1,'konteks')
    if cue['tekad']:
        add(5,'tekad','Ada %d pernyataan keinginan atau kewajiban. Cek tindakan dan harga yang dibayar.'%len(cue['tekad']),cue['tekad'],label='indikasi')
    for key,msg in [('genre','istilah genre umum'),('detail','detail benda atau praktik konkret')]:
        ls=lex[key]
        if ls:
            cnt=Counter(r[0].raw[r[1]:r[1]+r[2]].lower() for r in ls)
            ex=[idx[t][0] for t,_ in cnt.most_common(examples)]
            add(6,key,'%d kemunculan %s, termasuk %s.'%(len(ls),msg,', '.join(word for word,num in cnt.most_common(examples))),ex,len(ls),'konteks')
    gloss=[]
    for i,(s,r,tok) in enumerate(sent):
        m=MARK.search(s)
        if not m:continue
        # Deskripsi aksi atau ucapan harus mendahului frasa simpulan.
        prev=None
        if m.start()>4 and ACTION.search(s[:m.start()]): prev=r
        if not prev:
            for j in range(i-1,max(-1,i-1-a['jarak_penjelasan']),-1):
                if ACTION.search(sent[j][0]):prev=sent[j][1];break
        if prev:
            focus=loc(r[0],r[1]+m.start(),len(m[0]))
            gloss.append((prev,focus,m[0]))
    for prev,focus,marker in gloss[:cap]:
        add(7,'penjelasan','Sesudah aksi atau ucapan muncul “%s”. Coba baca tanpa simpulan ini.'%marker,[prev,focus],1)
    # Gema: info spesifik diulang setelah dialog, notifikasi, atau aksi.
    echoes=[]
    content=[{w for w in tokens if len(w)>3 and w not in lib['ignored'] and w[0].isalpha()}
             for _,_,tokens in sent]
    for i,(txt,r,tokens) in enumerate(sent):
        if len(content[i])<3 or txt.startswith('['):continue
        for j in range(i-1,max(-1,i-1-a['jarak_penjelasan']),-1):
            old,pr,_=sent[j]
            if not (ACTION.search(old) or old.startswith('[')):continue
            shared=content[j]&content[i]
            if len(shared)>=3 and len(shared)/min(len(content[i]),len(content[j]))>=.6:
                echoes.append((pr,r,sorted(shared)));break
    for before,after,both in echoes[:cap]:
        add(7,'gema','Informasi dekat dengan kata bersama “'+', '.join(both[:5])+'”. Apakah pengulangan mengubah arti?',[before,after],1)
    for r in cue['paparan'][:cap]:
        add(7,'blok_aturan','Blok aturan %d kata. Coba tunda syarat yang belum memengaruhi keputusan.'%len(r[0].raw.split()),[r],1)
    # Setiap sinyal diskalakan ke 0..1. Dukungan membatasi ekstrem pada sampel kecil.
    dupe=sum(c-1 for c in counts.values() if c>=a['ulang_frasa'])
    nt=sum(len(rs) for rs in markers.values())
    duplicate_say=sum(len(rs)-1 for rs in repeated)
    acts=len(cue['pilihan'])
    risks=[
        .43*clip((.91-ttr)/.27)+.33*clip(dupe*scale/24)+.24*clip(nt*scale/8),
        .46*clip((.92-cv)/.63)+.29*clip((dominant-.38)/.55)+.25*clip((len(streak)+sum(max(0,len(v)-1) for v in patterns.values()))*scale/5),
        .72*(mean(p[0] for p in pairs[:4]) if pairs else 4/9)+.28*clip(duplicate_say*6/max(1,len(talk))),
        .27*clip(len(cue['panel'])*scale/15)+.35*clip(len(cue['aturan'])*scale/18)+.38*clip(len(shape)/3),
        .68*(1-(len(cost_pairs)+1.5)/(acts+3))+.32*clip(len(cue['tekad'])*scale/6),
        .55*clip(len(lex['genre'])*scale/48)+.45*(1-clip(len(set(idx)&lib['detail'])*scale/20)),
        .52*clip(len(gloss)*scale/4)+.24*clip(len(echoes)*scale/3)+.24*clip(len(cue['paparan'])*scale/2),
        .12+.18*('besok' in ending)+.26*('tenggat atau hitung mundur' in ending)+.17*('ancaman atau bahaya' in ending)+.15*('agenda mendatang' in ending)+.14*('panel atau notifikasi' in ending)+.11*('peralihan tempat' in ending)]
    q=n/(n+a['kata_penstabil'])
    support=[q,q*min(1,len(sent)/20),q*(1 if pairs else .45 if len(talk)>=4 else 0),
             q,.64*q*min(1,(acts+len(cue['tekad']))/3),.6*q*min(1,(len(lex['genre'])+len(lex['detail']))/8),q*.7,q*.65]
    scores=[5+f*(9*clip(risk)-4) for f,risk in zip(support,risks)]
    metrics=dict(kalimat=len(lens),rata_kata_kalimat=round(mean(lens),2) if lens else 0,
        cv_panjang=round(cv,3),rasio_kosakata=round(ttr,3),ungkapan_kamus=nt,ulang_ngram=dupe,
        dialog=len(talk),dialog_teratribusi=sum(counts_voice.values()),ucapan_per_tokoh=counts_voice,
        perbandingan_suara=len(pairs),baris_aturan=len(cue['aturan']),baris_panel=len(cue['panel']),
        urutan=list(shape),pilihan=acts,niat=len(cue['tekad']),pilihan_dekat_biaya=len(cost_pairs),
        istilah_genre=len(lex['genre']),detail_unik=len(set(idx)&lib['detail']),penjelasan=len(gloss),gema=len(echoes),
        blok_aturan=len(cue['paparan']),pembuka=list(opening),penutup=list(ending),
        risiko=[round(clip(x),5) for x in risks],dukungan=[round(x,5) for x in support])
    node=dict(judul=ch.title,berkas=ch.file,baris_awal=ch.start,baris_akhir=ch.end,kata=nsp,
              metrik=metrics,temuan=out,cuplikan_awal=proof(loc(lines[0])),
              cuplikan_akhir=proof(loc(lines[-1],len(lines[-1].raw)-1)))
    score_node(node,scores,cfg)
    return dict(node=node,novel=ch.novel,talk=talk,names=names,middle=middle,idx=idx,
                ngrams=ngrams,patterns=patterns,ending={k:[r] for k,r in ending.items()},
                opening={k:[r] for k,r in opening.items()},shape=shape,cue=cue)

def themed(docs,cfg,lib,out):
    a=cfg['ambang'];counts=Counter();known=lib['ignored'];names=set()
    for d in docs:
        counts.update({k:len(v) for k,v in d['idx'].items()})
        names.update(k for k,l in d['names'].items() if len(l)>=len(d['idx'][k])*.65)
    n=max(1,sum(d['node']['kata'] for d in docs))
    th=cfg['tema']; values={}
    def put(root,forms,watch):
        qty=sum(counts[f] for f in forms)
        if watch: values[root]=qty
        if qty<a['tema_min'] or qty*1000/n<a['tema_per_1000']:return False
        rs=[r for d in docs for f in forms for r in d['idx'].get(f,[])]
        rs.sort(key=lambda r:(r[0].berkas,r[0].no,r[1]))
        finding(out,1,'tema' if watch else 'kata_dominan',
                '“%s”%s — %d kali, %.1f per 1.000 kata. Periksa fungsi motif ini.'%(root,' beserta variasi' if watch else '',qty,qty*1000/n),
                rs,qty,'indikasi',a['batas_contoh'])
        return True
    for root in th:put(root,[f for f in counts if root in f],True)
    top=[]
    for w,c in counts.most_common():
        if c<a['tema_min'] or len(top)>=a['batas_kelompok']:break
        if w in names or w in known or len(w)<4 or any(t in w for t in th):continue
        if put(w,[w],False):top.append((w,c))
    return values,dict(top)

def collect(docs,key,package):
    grouped=defaultdict(lambda:defaultdict(list))
    for i,d in enumerate(docs):
        scope=d['novel'] if package else i
        for k,refs in d[key].items():grouped[k][scope].extend(refs)
    return grouped

def flatten(groups):
    return [r for ls in groups.values() for r in ls]

def aggregate(label,docs,parts,cfg,lib,package=False):
    """Penyesuaian kecil di tingkat kumpulan. Tidak menggandakan skor jika satu unit."""
    a=cfg['ambang'];limit=a['batas_contoh'];cap=a['batas_kelompok']
    n=len(parts);threshold=2 if package else a['ulang_bab']
    out=[];extra=[0.0]*8
    unit='novel' if package else 'bab'
    node=dict(judul=label,jumlah_bab=len(docs),kata=sum(d['node']['kata'] for d in docs),temuan=out)
    metrics=node['metrik']={}
    def add(*args,**kw):finding(out,*args,size=limit,**kw)
    metrics['tema'],metrics['kata_dominan']=themed(docs,cfg,lib,out)
    scores=[mean(node0['skor_aspek'][k] for node0 in parts) for k in ASPECTS]
    metrics['rata_unit']=[round(x,4) for x in scores]
    if not package:
        allnames=defaultdict(list);center=Counter()
        for d in docs:
            center.update(d['middle'])
            for k,refs in d['names'].items():allnames[k].extend(refs)
        pairs,counts=voices([t for d in docs for t in d['talk']],a['dialog_min'])
        metrics['ucapan_per_tokoh']=counts
        metrics['dialog_teratribusi']=sum(counts.values())
        metrics['dialog']=sum(d['node']['metrik']['dialog'] for d in docs)
        metrics['pasangan_suara']=[]
        for sim,u,v,common,refs in pairs[:cap]:
            metrics['pasangan_suara'].append({'tokoh':[u,v],'indeks':round(sim,4),'penanda':common,'bukti':[proof(r) for r in refs]})
            if sim>=a['kemiripan_suara']:
                add(3,'suara','%s dan %s memakai penanda serupa (%s), indeks %.2f.'%(u,v,', '.join(common),sim),refs,1)
        if pairs and n>1:
            extra[2]=.4*((1+9*mean(p[0] for p in pairs[:4]))-scores[2])
        # Nama didukung atribusi dialog, posisi di tengah kalimat atau daftar manual.
        manual=lib['namein'];tagged={w.lower() for w in counts}
        occurrences=Counter()
        for d in docs:occurrences.update({w:len(l) for w,l in d['idx'].items()})
        names={k:v for k,v in allnames.items() if k in manual or
               (len(v)>=a['nama_min'] and (k in tagged or (len(v)/occurrences[k]>.7 and (center[k]>=2 or len(v)>=a['nama_min']+2))))}
        metrics['kandidat_nama']={k:len(v) for k,v in sorted(names.items(),key=lambda x:-len(x[1]))}
        for d in docs:
            d['valid_names']={k:rs for k,rs in d['names'].items() if k in names}
        # Tampilkan jejak keputusan berulang. Hubungan antarperistiwa tetap keputusan editor.
        thread=defaultdict(dict)
        for i,d in enumerate(docs):
            for name,refs in d['valid_names'].items():
                near={r[0].no for r in (d['cue']['pilihan']+d['cue']['biaya'])}
                found=next((r for r in refs if r[0].no in near),None)
                if found:thread[name][i]=found
        for name,gp in sorted(thread.items(),key=lambda x:-len(x[1]))[:min(cap,4)]:
            if len(gp)>=threshold:
                add(5,'jejak_tokoh','%s satu baris dengan pilihan atau risiko di %d bab. Periksa kesinambungan akibatnya.'%(name.title(),len(gp)),gp.values(),len(gp),'konteks')
    else:
        # Satu kemunculan yang jelas di novel lain tetap bisa bertabrakan dengan tokoh mapan.
        established={key for d in docs for key in d['valid_names']}
        for d in docs:
            for k in sorted(established.intersection(d['names'])):
                if d['middle'][k] or len(d['names'][k])==len(d['idx'][k]):d['valid_names'][k]=d['names'][k]
        col=collect(docs,'valid_names',True)
        shared=sorted(((k,group) for k,group in col.items() if len(group)>1),key=lambda item:(-len(item[1]),-len(flatten(item[1])),item[0]))
        metrics['benturan_nama']={k:{nov:len(v) for nov,v in g.items()} for k,g in shared}
        for k,g in shared:
            add(3,'benturan_nama','Kandidat nama “%s” muncul di %d novel. Periksa nama orang, tempat atau gelar.'%(k.title(),len(g)),flatten(g),len(g))
        extra[2]=min(.65,.16*len(shared))
    # Berapa unit berbeda mengulang suatu pola? Semua unit dihitung, bukti disampel.
    metrics['lintas']={}
    if n>=threshold:
        seen=Counter()
        for d in docs:seen.update(d['ngrams'].keys())
        candidates={k for k,v in seen.items() if v>=threshold}
        ph=defaultdict(lambda:defaultdict(list))
        for i,d in enumerate(docs):
            for k,v in d['ngrams'].items():
                if k in candidates:ph[k][d['novel'] if package else i].extend(v)
        hits=Counter({k:len(v) for k,v in ph.items() if len(v)>=threshold})
        keep=repeated_phrases(hits,threshold,cap)
        metrics['jumlah_frasa_lintas']=len(hits)
        for k in keep:
            refs=flatten(ph[k])
            add(1,'frasa_lintas','“%s” — %d kemunculan dalam %d %s.'%(k,len(refs),hits[k],unit),refs,len(refs))
        # Lebih banyak unit dan frasa berbeda meningkatkan bobot bukti.
        extra[0]=.65*clip(len(hits)/(n*6))*min(1,n/3)
        for key,aspect,prefix in [('patterns',2,'Pola'),('opening',4,'Pembuka'),('shape',4,'Urutan'),('ending',8,'Penutup')]:
            g=collect(docs,key,package)
            freq={k:len(gs) for k,gs in g.items() if len(gs)>=threshold}
            metrics['lintas'][key]=freq
            for k,num in sorted(freq.items(),key=lambda x:-x[1])[:cap]:
                rs=flatten(g[k]);places=', '.join((str(x) if package else str(x+1)) for x in g[k])
                add(aspect,key+'_lintas','%s “%s” di %d dari %d %s (%s).'%(prefix,k,num,n,unit,places[:280]),rs,num)
            if freq:
                # Pada paket, satu kemunculan per novel belum berarti pola sistematis.
                cov=max(sum(1 for d in docs if k in d[key])/len(docs) for k in freq)
                level=min(1,n/4) if not package else .45
                extra[aspect-1]+=dict(patterns=.95,opening=.7,shape=1.1,ending=2.15)[key]*cov*level
        if not package:
            # Dua kata pembuka yang sama, termasuk nama tokoh.
            starters=defaultdict(list)
            for d in docs:
                r=d['node']['cuplikan_awal']
                seq=' '.join(WORD.findall(r['kutipan'].lower())[:2])
                if seq and ' ' in seq:starters[seq].append(next(iter(d['idx'].values()))[0] if d['idx'] else None)
            for fragment,v in sorted(starters.items(),key=lambda x:-len(x[1]))[:cap]:
                if len(v)>=threshold and all(v):
                    add(4,'awal_serupa','Pembuka “%s” di %d bab.'%(fragment,len(v)),v,len(v))
    metrics['penyesuaian']=[round(v,4) for v in extra]
    metrics['penjelasan']=sum(d['node']['metrik']['penjelasan'] for d in docs)
    metrics['gema']=sum(d['node']['metrik']['gema'] for d in docs)
    metrics['blok_aturan']=sum(d['node']['metrik']['blok_aturan'] for d in docs)
    metrics['bab_dengan_penutup']=dict(Counter(k for d in docs for k in d['ending']))
    score_node(node,[x+delta for x,delta in zip(scores,extra)],cfg)
    return node

def audit(source,cfg=None,one=False,all_text=False,split=True):
    cfg=cfg or config()
    chapters,warn,skip=read_source(source,one,all_text,split)
    lib=compiled(cfg)
    grouped=defaultdict(list)
    docs=[]
    for ch in chapters:
        d=chapter(ch,cfg,lib)
        m=d['node']['metrik']
        m['tema'],m['kata_dominan']=themed([d],cfg,lib,d['node']['temuan'])
        docs.append(d)
        grouped[ch.novel].append(d)
    novels=[]
    for name,items in grouped.items():
        parts=[d['node'] for d in items]
        novel=aggregate(name,items,parts,cfg,lib)
        novel['bab']=parts
        novels.append(novel)
    package=aggregate(Path(source).name,docs,novels,cfg,lib,True)
    package['jumlah_novel']=len(novels)
    return dict(versi=VERSION,sumber=Path(source).name,peringatan=warn,dilewati=skip,batasan=NOTICE,
                aspek=ASPECTS,konfigurasi=cfg,opsi=dict(satu_novel=one,semua=all_text,pisah_bab=split),
                paket=package,novel=novels)
