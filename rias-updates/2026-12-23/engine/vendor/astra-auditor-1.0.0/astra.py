#!/usr/bin/env python3
"""Jalankan python astra.py NASKAH [-o FOLDER]."""
import argparse
import sys
import zipfile
import zlib
from pathlib import Path
from datetime import datetime
if __name__ == '__main__' and str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0,str(Path(__file__).resolve().parent))
from mesin import VERSION, config, audit
from sajian import write,num

def main(args=None):
    p=argparse.ArgumentParser(description='Astra Lokal — audit pola prosa Indonesia tanpa jaringan.')
    p.add_argument('sumber',nargs='?',help='Folder, ZIP, MD, atau TXT')
    p.add_argument('-o','--output',type=Path,help='Folder baru untuk hasil')
    p.add_argument('-c','--config',type=Path,help='Konfigurasi JSON pengganti')
    p.add_argument('--satu-novel',action='store_true',help='Gabungkan folder menjadi satu novel')
    p.add_argument('--semua',action='store_true',help='Ikutkan semua TXT/MD termasuk lampiran')
    p.add_argument('--tanpa-pisah',action='store_true',help='Anggap satu berkas sebagai satu bab')
    p.add_argument('--versi',action='version',version='Astra Lokal '+VERSION)
    opts=p.parse_args(args)
    if not opts.sumber:
        if not sys.stdin.isatty():p.error('Masukkan path sumber.')
        opts.sumber=input('Path folder, ZIP, TXT, atau MD: ').strip().strip('"').strip("'")
        if not opts.sumber:p.error('Path kosong.')
    try:
        source=Path(opts.sumber).expanduser()
        folder=opts.output.expanduser() if opts.output else Path('hasil-astra-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
        d=audit(source,config(opts.config),opts.satu_novel,opts.semua,not opts.tanpa_pisah)
        write(d,folder)
        print('Astra Lokal',VERSION,'| Paket',num(d['paket']['skor_total'])+'/10','|',d['paket']['jumlah_bab'],'bab')
        for novel in d['novel']:
            print(' ',novel['judul'],num(novel['skor_total'])+'/10','|',novel['jumlah_bab'],'bab')
        print('Dilewati',len(d['dilewati']),'berkas. Peringatan',len(d['peringatan']))
        for line in d['peringatan']:print(' !',line,file=sys.stderr)
        print('Buka', (folder/'laporan.html').resolve())
        print('Skor heuristik untuk editor. Kepengarangan AI tidak dapat dibuktikan dari skor.')
        return 1 if d['peringatan'] else 0
    except (ValueError,RuntimeError,OSError,zipfile.BadZipFile,zlib.error,EOFError) as err:
        print('Tidak dapat menyelesaikan audit:',err,file=sys.stderr)
        return 2

if __name__=='__main__':
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,'reconfigure'):stream.reconfigure(errors='backslashreplace')
    sys.exit(main())
