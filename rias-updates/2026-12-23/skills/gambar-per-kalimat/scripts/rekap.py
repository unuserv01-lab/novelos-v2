"""Gabungkan hasil buta satu putaran tanpa menyertakan kontrol dalam penyebut."""
import argparse,sys
from cek import read,unique,need,write,script

def result(a):
    d=script(a.script)
    key=unique(read(a.key,'token text_id frame_id control'),'token')
    scores=unique(read(a.scores,'token text verdict note'),'token')
    need(key.keys()==scores.keys(),'token tidak lengkap/asing')
    out={}
    controls=0
    for token,r in key.items():
        i=r['text_id']
        row=scores[token]
        v=row['verdict']
        need(row['text']==d[i]['text'] and r['frame_id'] in d,'teks/ID diubah')
        need(v in ('MATCH','MISMATCH','AMBIGUOUS'),token+' belum dinilai')
        need(r['control']==str(int(i!=r['frame_id'])),'kunci kontrol salah')
        if r['control']=='1':
            need(v=='MISMATCH',token+' kontrol negatif lolos. Ulang dengan penilai lain.')
            controls+=1
        else:
            need(i not in out,'ID ganda')
            need(v=='MATCH' or row['note'],'catatan wajib '+i)
            out[i]=dict(sentence_id=i,blind=v,note=row['note'])
    need(controls>0 and out.keys()==d.keys(),'kontrol atau cakupan kurang')
    write(a.out,[out[i] for i in d])
    count={v:sum(x['blind']==v for x in out.values()) for v in ('MATCH','MISMATCH','AMBIGUOUS')}
    print(count,'kontrol terpisah',controls)
    need(count['MISMATCH']==0 and 2*count['MATCH']>len(d),'revisi diperlukan')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for f in ('script','key','scores','out'): p.add_argument(f)
    try: result(p.parse_args())
    except (ValueError,KeyError,OSError) as e:
        print('BLOCKED',str(e),file=sys.stderr)
        sys.exit(2)
