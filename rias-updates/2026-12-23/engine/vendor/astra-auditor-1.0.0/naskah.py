"""Pembacaan lokal, pemisahan bab, dan bukti yang menunjuk teks sumber."""
import re
import os
import stat
import zlib
import zipfile
from pathlib import Path, PurePosixPath
from dataclasses import dataclass

MIB = 1024 * 1024
LIMIT = 12 * MIB
MAX_FILE = 6 * MIB
EXT = ('.txt', '.md')
SKIP = re.compile(r'^(?:readme|ledger|audit|prompt|panduan|sinopsis|outline|glosarium|metadata|bible|catatan|lisensi|license|copyright|daftar[ _-]*isi|toc|about|ringkasan|changelog|laporan|instruksi)(?:[\W_0-9]|$)', re.I)
NUM = r'(?:\d{1,7}[a-z]?|[ivxlcdm]{1,9}|satu|dua|tiga|empat|lima|enam|tujuh|delapan|sembilan|sepuluh)'
CHFILE = re.compile(r'^(?:(?:bab|chapter|ch|episode|bagian)[\s._-]*' + NUM + r'|\d{1,6}|prolog|epilog|prologue|epilogue)(?:[\W_]|$)', re.I)
HEADING = re.compile(r'^\s*(?:#{1,6}\s*)?(?:\*{1,2})?(?:(?:bab|chapter|episode|ch\.?)\s*[-_.]?\s*' + NUM + r'|prolog(?:ue)?|epilog(?:ue)?)(?:\s*[-.:—–|)]\s*.*|\s+[^.!?]{1,90})?(?:\*{1,2})?\s*$', re.I)
WORD = re.compile(r"[^\W\d_]+(?:['’\-][^\W\d_]+)*|\d+(?:[.,:]\d+)*", re.U)

def natural(s):
    return tuple((1, int(p)) if p.isdigit() and len(p)<12 and p.isascii() else (0,p.casefold()) for p in re.split(r'(\d+)',s))

@dataclass(frozen=True)
class Line:
    novel: str
    bab: str
    berkas: str
    no: int
    raw: str

    def proof(self, index=0, length=1):
        """Cuplikan adalah irisan persis, tanpa tanda elipsis buatan."""
        index=max(0,min(index,len(self.raw)-1))
        start=max(0,index-76)
        end=min(len(self.raw),max(start+206,index+length+50))
        if start and self.raw[start-1] != ' ':
            pos=self.raw.find(' ',start,index)
            if pos>=0: start=pos+1
        if end<len(self.raw):
            pos=self.raw.rfind(' ',max(index+length,start),end)
            if pos>start: end=pos
        while start<index and self.raw[start].isspace(): start+=1
        return dict(novel=self.novel,bab=self.bab,berkas=self.berkas,baris=self.no,kolom=start+1,kutipan=self.raw[start:end])

@dataclass
class Chapter:
    novel: str
    title: str
    file: str
    lines: list
    start: int
    end: int

def decode(data,filename):
    enc='utf-16' if data.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig'
    txt=data.decode(enc)
    if '\0' in txt: raise ValueError("Teks berisi byte NUL. Simpan sebagai UTF-8.")
    return txt

def ignored(name):
    parts=name.replace('\\','/').split('/')
    return any(v.startswith('.') or v=='__MACOSX' for v in parts)

def inventory(src,warn,skip):
    """Tidak mengekstrak ZIP. Hanya teks yang sesuai dibaca ke memori."""
    items={}
    archive=None
    if not src.exists(): raise ValueError("Sumber tidak ditemukan: "+str(src))
    if src.is_dir():
        def failed(e): warn.append('Gagal membuka direktori '+str(e))
        for root,dirs,files in os.walk(src,onerror=failed,followlinks=False):
            dirs[:]=sorted(d for d in dirs if not ignored(d) and not (Path(root)/d).is_symlink())
            for f in sorted(files):
                path=Path(root)/f
                if ignored(f) or path.suffix.casefold() not in EXT: continue
                name=path.relative_to(src).as_posix()
                if path.is_symlink() or not path.is_file():
                    skip.append([name,'Tautan atau bukan berkas biasa']); continue
                items[name]=path
                if len(items)>4000: raise ValueError("Terlalu banyak berkas. Pecah folder.")
    elif not src.is_file(): raise ValueError('Sumber harus berkas biasa atau direktori.')
    elif src.suffix.lower() == '.zip':
        with zipfile.ZipFile(src) as z:
            if len(z.infolist())>10000: raise ValueError('ZIP melampaui 10.000 entri.')
            for zi in z.infolist():
                name=zi.filename.replace('\\','/')
                if zi.is_dir() or not name.lower().endswith(EXT): continue
                parts=name.split('/')
                if name.startswith('/') or '..' in parts or re.match('[A-Za-z]:',name) or stat.S_ISLNK(zi.external_attr>>16):
                    warn.append('Path ZIP tidak aman dilewati: '+name);continue
                name=PurePosixPath(name).as_posix()
                if ignored(name): continue
                if name in items: raise ValueError('Ada dua path teks identik di ZIP: '+name)
                items[name]=zi
        archive=src
    elif src.suffix.lower() in EXT:
        items[src.name]=src
    else: raise ValueError("Gunakan folder, ZIP, TXT, atau MD.")
    return items,archive

def split_chapters(txt,name,novel,warn,split=True):
    numbered=txt.splitlines()
    if len(numbered)>200000 or any(len(t)>150000 for t in numbered):
        raise ValueError("Lebih dari 200.000 baris atau satu baris melampaui 150.000 karakter.")
    lines=[]
    headers=[]
    fence=None
    for i,raw in enumerate(numbered,1):
        s=raw.strip()
        if s.startswith(('~~~','\x60\x60\x60')):
            if not fence: fence=s[:3]
            elif fence==s[:3]: fence=None
            continue
        if not s or fence: continue
        if len(s)<155 and HEADING.fullmatch(s):
            headers.append((i,s.strip('#* ')))
            continue
        if re.match(r'^#{1,6}\s',s) or re.fullmatch(r'[-_*#~•\s]{3,}',s): continue
        if WORD.search(s): lines.append((i,raw))
    if fence: warn.append(name+' — blok kode belum ditutup. Periksa teks terakhir.')
    if not lines: return []
    stem=PurePosixPath(name).stem
    if split and len(headers)>1:
        if lines[0][0]<headers[0][0]: headers.insert(0,(1,stem+' · Pembuka'))
    else: headers=[(1,headers[0][1] if headers else stem)]
    result=[];pos=0
    for j,(lo,title) in enumerate(headers):
        hi=headers[j+1][0]-1 if j+1<len(headers) else len(numbered)
        body=[]
        while pos<len(lines) and lines[pos][0]<=hi:
            no,raw=lines[pos];pos+=1
            body.append(Line(novel,title,name,no,raw))
        if body: result.append(Chapter(novel,title,name,body,lo,hi))
        else: warn.append(name+' — bagian kosong di baris '+str(lo))
    return result

def read_source(src,one=False,all_text=False,split=True):
    src=Path(src)
    warn=[];skip=[];data=[];chars=0;tokens=0
    items,archive=inventory(src,warn,skip)
    explicit=src.is_file() and not archive
    standard=set()
    for s in items:
        file=PurePosixPath(s)
        if CHFILE.match(file.stem): standard.add(file.parent)
    z=zipfile.ZipFile(archive) if archive else None
    root=src.name if src.is_dir() else src.stem
    try:
        for name,item in sorted(items.items(),key=lambda x:natural(x[0])):
            f=PurePosixPath(name)
            if not explicit and not all_text:
                if SKIP.search(f.stem):
                    skip.append([name,"Dokumen pendukung"]);continue
                if f.parent in standard and not CHFILE.match(f.stem):
                    skip.append([name,"Bukan nama bab di folder dengan nama bab baku"]);continue
            novel=(root or 'Naskah') if one or f.parent==PurePosixPath('.') else f.parent.as_posix()
            try:
                if (item.file_size if z else item.stat().st_size)>MAX_FILE:
                    raise ValueError('Melebihi 6 MiB per berkas.')
                with (z.open(item) if z else item.open('rb')) as stream:
                    raw=stream.read(MAX_FILE+1)
                if len(raw)>MAX_FILE: raise ValueError('Melebihi 6 MiB per berkas.')
                chars+=len(raw)
                text=decode(raw,name)
                chapters=split_chapters(text,name,novel,warn,split)
                if not chapters: raise ValueError("Tidak ada teks isi.")
            except (UnicodeError,ValueError,zipfile.BadZipFile,RuntimeError,OSError,EOFError,zlib.error) as e:
                warn.append(name+' — gagal dibaca: '+str(e));continue
            if chars>LIMIT: raise ValueError('Ukuran teks total melebihi 12 MiB. Bagi masukan.')
            tokens+=sum(len(line.raw.split()) for ch in chapters for line in ch.lines)
            data+=chapters
            if len(data)>1500 or tokens>600000: raise ValueError('Batas 1.500 bab atau 600.000 kata terlewati. Bagi masukan.')
    finally:
        if z: z.close()
    if not data:
        raise ValueError('Tidak ada bab yang terbaca. '+(' | '.join(warn[:4]) or 'Periksa ekstensi atau coba --semua.'))
    return data,warn,skip
