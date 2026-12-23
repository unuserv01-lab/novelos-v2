import unittest,tempfile,json,copy
from pathlib import Path
from PIL import Image,ImageDraw
from qa import audit
class Test(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.p=Path(self.tmp.name);im=Image.new('RGB',(100,100),'white');ImageDraw.Draw(im).rectangle((0,0,50,50),fill='black');im.save(self.p/'a.png');(self.p/'a.srt').write_text('1\n00:00:00,000 --> 00:00:04,000\nHello world.\n');self.m=dict(duration=4,script='Hello world.',srt='a.srt',sentences=[dict(start=0,end=4,text='Hello world.')],shots=[dict(start=0,end=4,asset='a')],assets=[dict(id='a',file='a.png',license='PD',source='fixture',license_url='fixture',creator='fixture',credit='fixture',verified_by='fixture',verified_at='fixture')]);self.n=0
 def runqa(self,reviews=None):
  self.n+=1;return audit(copy.deepcopy(self.m),self.p,self.p/str(self.n),reviews)
 def test_gate(self):
  r=self.runqa();self.assertEqual(r['status'],'PENDING');self.assertEqual(self.runqa({r['cards'][0]['key']:dict(decision='approve',reviewer='human',reason='fixture')})['status'],'PASS')
 def test_gap(self):
  self.m['shots'][0]['end']=2;self.assertEqual(self.runqa()['status'],'FAIL')
 def test_license(self):
  self.m['assets'][0]['license']='CC BY-NC';self.assertEqual(self.runqa()['status'],'FAIL')
 def test_subtitle(self):
  self.m['script']='different';self.assertEqual(self.runqa()['status'],'FAIL')
 def test_quote(self):
  self.m['quotes']=[dict(start=0,end=2,text='quote')];self.assertEqual(self.runqa()['status'],'FAIL')
 def test_repeat(self):
  self.m['shots']=[dict(start=i,end=i+1,asset='a') for i in range(4)];self.assertIn('ASSET_REUSE',[x['code'] for x in self.runqa()['issues']])
 def test_outputs(self):
  self.runqa();self.assertTrue((self.p/'1/index.html').exists());self.assertTrue((self.p/'1/contact-001.jpg').exists())
 def tearDown(self):self.tmp.cleanup()
if __name__=='__main__':unittest.main()
