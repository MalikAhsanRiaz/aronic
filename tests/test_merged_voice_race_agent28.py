import json,shutil,subprocess,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent;sys.path.insert(0,str(ROOT));import aronic
HTML=(ROOT/'index.html').read_text(encoding='utf-8')
@unittest.skipUnless(shutil.which('node'),'node nahi')
class RaceTests(unittest.TestCase):
 def runjs(self,expr):
  script=r"""
const fs=require('fs');const html=fs.readFileSync('index.html','utf8');
function grab(n){const i=html.indexOf('function '+n);let d=0;const j=html.indexOf('{',i);for(let k=j;k<html.length;k++){if(html[k]=='{')d++;if(html[k]=='}'&&--d==0)return html.slice(i,k+1);}}
eval(grab('isStopCommand'));eval(grab('urduToRoman'));eval(grab('fuzzyNormalizeCommand'));eval(grab('parsePcCommand'));eval(grab('transcriptScore'));eval(grab('bestTranscript'));
console.log(JSON.stringify(eval(process.argv[1])));"""
  o=subprocess.run(['node','-e',script,expr],cwd=ROOT,capture_output=True,text=True,timeout=30);self.assertEqual(o.returncode,0,o.stderr);return json.loads(o.stdout)
 def test_filler_and_misheard(self):
  r=self.runjs("[parsePcCommand('I said open up Chrome please'),parsePcCommand('can you open vs code please'),parsePcCommand('zara whats app khol do'),parsePcCommand('watsapp kholo')]")
  self.assertEqual([x['action'] for x in r],['open_app','open_app','whatsapp_open','whatsapp_open'])
 def test_best_candidate_wins(self):
  self.assertEqual(self.runjs("bestTranscript([{text:'kuch garbled',confidence:.9},{text:'واٹس ایپ کھولو',confidence:.2}])"),'واٹس ایپ کھولو')
 def test_parallel_race_wired(self):
  for x in ('maxAlternatives = 5','const whisperPromise = whisperOnce','bestTranscript(','quietSince'):self.assertIn(x,HTML)
 def test_backend_filler(self):
  ran=[];r=aronic.voice_command_fallback('I said open up notepad please',runner=lambda c:ran.append(c),opener=lambda u:None,gui=None,sleeper=lambda s:None)
  self.assertTrue(r['handled']);self.assertEqual(r['action'],'open_app')
if __name__=='__main__':unittest.main()
