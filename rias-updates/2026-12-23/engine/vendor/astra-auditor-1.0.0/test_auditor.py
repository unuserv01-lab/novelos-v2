"""Uji bawaan. Jalankan dari direktori astra.py dengan python -m unittest discover -s tests -v."""
import json
import csv
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from mesin import audit, ASPECTS, config
from sajian import write,entities

class TestAstra(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root=Path(td.name)

    def put(self,name,txt):
        path=self.root/name
        path.parent.mkdir(exist_ok=True,parents=True)
        path.write_text(txt,encoding='utf-8')
        return path

    def test_single_bom_split_locations(self):
        txt='\ufeff# Bab 1 — Pagi\n\nAku mencatatnya.\n\nBab II\n\nCatatan itu tercatat. Besok ia pulang.'
        d=audit(self.put('A.md',txt))
        self.assertEqual(d['paket']['metrik']['tema']['catat'],3)
        self.assertEqual(d['paket']['jumlah_bab'],2)
        end=d['novel'][0]['bab'][-1]['temuan']
        r=next(f['bukti'][0] for f in end if f['jenis']=='penutup')
        self.assertEqual((r['berkas'],r['baris']),('A.md',7))
        self.assertTrue(r['kutipan'] in txt)
        self.assertEqual(audit(self.root/'A.md',split=False)['paket']['jumlah_bab'],1)

    def test_folder_zip_and_order(self):
        for sub in ('Satu','Dua'):
            for i in (10,2,1):
                self.put('Naskah/'+sub+'/bab-%s.txt'%i,'Dulu aku sendiri. Sekarang aku pulang dengan Riko.\nRiko memilih diam. Ia takut kehilangan rumah.\nBesok serangan dimulai. Tiga hari lagi.')
            self.put('Naskah/'+sub+'/LEDGER.md','catatan '*230)
        folder=self.root/'Naskah'
        with zipfile.ZipFile(self.root/'kumpulan.zip','w') as z:
            for f in folder.rglob('*.txt'):z.write(f,f.relative_to(folder))
            for f in folder.rglob('*.md'):z.write(f,f.relative_to(folder))
        d=audit(folder);b=audit(self.root/'kumpulan.zip')
        self.assertEqual(d['novel'],b['novel'])
        self.assertEqual(len(d['dilewati']),2)
        self.assertEqual(d['paket']['metrik']['tema']['catat'],0)
        self.assertEqual([c['judul'] for c in d['novel'][0]['bab']],['bab-1','bab-2','bab-10'])
        self.assertIn('riko',d['paket']['metrik']['benturan_nama'])
        self.assertEqual(d['paket']['metrik']['bab_dengan_penutup']['besok'],6)
        self.assertEqual(d['paket']['metrik']['bab_dengan_penutup']['tenggat atau hitung mundur'],6)
        self.assertEqual(d['paket']['metrik']['lintas']['patterns']['Dulu … sekarang'],2)
        self.assertIn('frasa_lintas',[f['jenis'] for f in d['paket']['temuan']])
        self.assertEqual(len(audit(folder,one=True)['novel']),1)

    def test_evidence_late_line_and_window(self):
        text='Besok '+('kayu di sungai itu '*40)+'Mereka pergi. Artinya mereka takut padaku.'
        d=audit(self.put('b.txt',text))
        self.assertNotIn('besok',d['paket']['metrik']['bab_dengan_penutup'])
        fs=d['novel'][0]['bab'][0]['temuan']
        self.assertTrue(any(x['jenis']=='penjelasan' for x in fs))
        self.assertTrue(any(x['jenis']=='frasa' for x in fs))
        for t in fs:
            for r in t['bukti']:
                i=r['kolom']-1
                self.assertTrue(text[i:].startswith(r['kutipan']))

    def test_voice_and_config(self):
        x='“Aku tidak mau pulang ke rumah itu,” kata Ratna.\n"Aku tidak mau pulang ke rumah itu," ujar Budi.\n'
        src=self.put('bab-4.md',x*5)
        cfg=config();cfg['bobot']={k:int(i==2) for i,k in enumerate(ASPECTS)}
        d=audit(src,config(self.put('tes.json',json.dumps(cfg))))
        self.assertTrue(any(f['jenis']=='suara' for f in d['novel'][0]['temuan']))
        self.assertEqual(d['paket']['skor_total'],d['paket']['skor_aspek'][ASPECTS[2]])
        cfg['ambang']['jendela_akhir']=0
        with self.assertRaises(ValueError):config(self.put('rusak.json',json.dumps(cfg)))

    def test_offline_and_outputs(self):
        import unittest.mock as mock
        f=self.put('Tes & bagus.md','# Bab I\n\n<script>alert(987)</script> Besok ia pulang.\n')
        folder=self.root/'hasil'
        with mock.patch('socket.socket',side_effect=AssertionError('jaringan')),mock.patch('socket.getaddrinfo',side_effect=AssertionError('DNS')):
            d=audit(f);write(d,folder)
        self.assertEqual({x.name for x in folder.iterdir()},{'laporan.html','audit.json','skor.csv','bukti.csv'})
        h=(folder/'laporan.html').read_text('utf-8')
        self.assertNotIn('<script>alert(987)',h)
        self.assertIn('&lt;script&gt;',h)
        for unit,nov,node in entities(d):
            self.assertEqual(list(node['skor_aspek']),ASPECTS)
            self.assertTrue(all(1<=v<=10 for v in node['skor_aspek'].values()))
            for t in node['temuan']:self.assertTrue(t['bukti'])
        self.assertEqual(json.loads((folder/'audit.json').read_text('utf-8'))['paket']['skor_total'],d['paket']['skor_total'])
        with (folder/'skor.csv').open(encoding='utf-8-sig') as f:self.assertEqual(len(list(csv.reader(f))),4)
        with self.assertRaises(ValueError):write(d,folder)

    def test_short_and_empty(self):
        d=audit(self.put('short.txt','Busa.'))
        self.assertEqual(d['paket']['skor_aspek'][ASPECTS[2]],5)
        with self.assertRaises(ValueError):audit(self.put('kosong.md','# Judul saja\n'))
        with self.assertRaises(ValueError):audit(self.put('b.pdf','bukan naskah'))

    def test_zip_ignored_unsafe(self):
        name=self.root/'input.zip'
        with zipfile.ZipFile(name,'w') as z:
            z.writestr('../luar.txt','tidak boleh dibaca')
            z.writestr('bab1.txt','Ujian aman.')
            z.writestr('bab2.txt',b'\x00\xff')
        d=audit(name)
        self.assertEqual(len(d['peringatan']),2)
        self.assertFalse((self.root.parent/'luar.txt').exists())
        self.assertEqual(d['paket']['jumlah_bab'],1)

if __name__=='__main__':unittest.main()
