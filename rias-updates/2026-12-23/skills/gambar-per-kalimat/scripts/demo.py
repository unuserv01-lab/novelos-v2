"""Fixture sintetis lokal. Menguji struktur data, tanpa hak atau persetujuan produksi."""
import json, sys, tempfile, subprocess, wave, struct, math, hashlib
from pathlib import Path
from cek import sha,write

def build(root):
    root.mkdir()
    script=root/'script.csv'
    rows=[dict(sentence_id='S001',text='Ari membuka pintu.',names='Ari'),
          dict(sentence_id='S002',text='Air memenuhi gelas.',names='-')]
    write(script,rows)
    (root/'labels.txt').write_text('0.000000\t1.000000\tS001\n0.120000\t0.120000\tS001#1\n1\t2\tS002\n')
    with wave.open(str(root/'demo.wav'),'wb') as f:
        f.setparams((1,2,8000,0,'NONE','NONE'))
        f.writeframes(b''.join(struct.pack('<h',int(7000*math.sin(0.32*i)) if i>=960 else 0) for i in range(16000)))
    (root/'tes.txt').write_text('SIMULASI LOKAL. Nada sintetis. Segala pemeriksaan dan persetujuan di sini fiktif.')
    (root/'demo.srt').write_text('1\n00:00:00,000 --> 00:00:01,000\nAri membuka pintu.\n\n2\n00:00:01,000 --> 00:00:02,000\nAir memenuhi gelas.\n')
    write(root/'blind.csv',[dict(sentence_id=r['sentence_id'],blind='MATCH',note='') for r in rows])
    hs=sha(root/'tes.txt')
    job=dict(cycle=1,master='tes.txt',master_sha256=hs,blind_sha256=sha(root/'blind.csv'),srt_sha256=sha(root/'demo.srt'),fps='25',script_sha256=sha(script),wav='demo.wav',wav_sha256=sha(root/'demo.wav'),
             evidence={k:'tes.txt' for k in 'audio_listened no_formula credits no_watermark names_checked v4_locked blind_independent controls_ok preview_acc all_chapters exceptions_signed full_acc full_watched srt_separate ident no_slogan mono_checked 720p final_blind'.split()},
             hashes={'tes.txt':hs},spread=0,srt='demo.srt',shots=[])
    for n,(desc,drawing) in enumerate([('Pintu terbuka','<rect x="400" y="60" width="480" height="600" fill="#333"/><path d="M400 60L720 140V580L400 660Z" fill="#aaa"/>'),
                                    ('Gelas terisi','<path d="M420 100H860L810 640H470Z" fill="#aaa"/><path d="M450 350H830L806 625H474Z" fill="#333"/>')]):
        file=f'contoh{n}.svg'
        (root/file).write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">'+drawing+'</svg>')
        art=dict(file=file,sha256=sha(root/file),evidence='tes.txt',evidence_sha256=hs,rights='VERIFIED',
                 license='ORIGINAL',title=desc,creator='Tim simulasi',credit='Internal demo',changes='utuh',
                 basis='Geometri sendiri',checked_by='Penguji simulasi',checked_on='2026-12-22',source='original/'+file)
        job['shots'].append(dict(sentence_id=rows[n]['sentence_id'],score=2,must_show=desc,visible=desc,edit='statis',
           rationale='Tanda bentuk dapat dikenali',reviewer='Penguji simulasi',alignment_evidence='Nada uji pada 120 ms',
           timing='VERIFIED',identity_checked=True,name_frames=[3] if n==0 else [],weak=True,
           candidates=[dict(id=str(k),reason=t,source='original/'+str(k)) for k,t in enumerate(
               ('Objek utuh terbaca','Detail menghilangkan konteks','Teks saja kehilangan objek'))],
           assets=[art],blind='MATCH'))
    (root/'job.json').write_text(json.dumps(job,indent=2))
    return job

def test(root):
    job=build(root)
    def run(*args, fail=False):
        r=subprocess.run([sys.executable,str(Path(__file__).with_name('cek.py').resolve()),*args],
                         cwd=root,capture_output=True,text=True)
        if r.returncode!=(2 if fail else 0): raise RuntimeError(r.stdout+r.stderr)
        print('OK',r.stdout.strip(),r.stderr.strip())
    run('timing','script.csv','demo.wav','labels.txt','25','cues.csv')
    for stage in ('preview','full','delivery'): run('gate','script.csv','.',stage)
    for field,val in [('score',1),('name_frames',[4]),('blind','MISMATCH'),('blind','AMBIGUOUS'),
                      ('timing','UNVERIFIED'),('candidates',[]),('license','CC-BY-SA-4.0'),('sha256','0'*64)]:
        clone=json.loads(json.dumps(job))
        target=clone['shots'][0]
        if field in ('license','sha256'): target=target['assets'][0]
        target[field]=val
        (root/'job.json').write_text(json.dumps(clone))
        run('gate','script.csv','.','delivery',fail=True)
    (root/'job.json').write_text(json.dumps(job,indent=2))

if __name__=='__main__':
    if len(sys.argv)>1: test(Path(sys.argv[1]))
    else:
        with tempfile.TemporaryDirectory() as tmp: test(Path(tmp)/'uji')
