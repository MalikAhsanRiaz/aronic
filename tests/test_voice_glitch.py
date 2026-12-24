"""Voice ruk-ruk / glitch fix (build agent11)."""
import os, subprocess, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
sys.path.insert(0, ROOT)

class VoiceGlitchTests(unittest.TestCase):
    def test_prefetch_whole_queue_and_warm(self):
        self.assertIn("speechQueue.slice(0, 6).forEach(prefetchSpeech)", HTML)
        self.assertIn("speechQueue.slice(0, 4).forEach(prefetchSpeech)", HTML)
        self.assertIn("warmAudio", HTML)
        self.assertIn('audio.preload = "auto"', HTML)

    def test_sentence_merging_buffer(self):
        for name in ("offerSpeechText", "flushSpeechBuffer",
                     "clearSpeechBuffer", "speechBuffer.length >= 200"):
            self.assertIn(name, HTML)

    def test_merging_with_simulated_slow_stream(self):
        # Node harness: sust stream ke chhotay jumlay jod kar aik
        # tukra banein, pehla foran jaye, baqi boltay hue jama hon.
        start = HTML.index("let speechBuffer")
        end = HTML.index("function enqueueSentences")
        block = HTML[start:end]
        harness = """
let settings={speak:true}, speechPlaying=false, speechQueue=[];
let spokenUpTo=0; const out=[];
function enqueueSpeech(t){out.push(t); speechQueue.push(t);}
""" + block + """
offerSpeechText("Pehla jumla hai.");
offerSpeechText("Doosra chhota.");
offerSpeechText("Teesra bhi chhota sa hai Malik.");
if(out.length!==1) throw new Error("pehla foran, baqi jama: "+out);
flushSpeechBuffer();
if(out.length!==2) throw new Error("jama hua tukra: "+out);
if(!out[1].includes("Doosra")||!out[1].includes("Teesra"))
  throw new Error("merge ghalat: "+out[1]);
console.log("merge ok");
"""
        r = subprocess.run(["node", "-e", harness],
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("merge ok", r.stdout)

    def test_server_tts_cache(self):
        import aronic
        aronic._tts_cache.clear()
        aronic._tts_cache[("ur-PK-AsadNeural", "salam malik")] = b"MP3"
        # cache hit: edge-tts ki zaroorat hi nahi parti
        self.assertEqual(
            aronic.synthesize("Salam Malik", "ur-PK-AsadNeural"), b"MP3")
        aronic._tts_cache.clear()

    def test_marker_agent11(self):
        self.assertIn("2026-12-24-agent24", HTML)
        self.assertNotIn("2026-12-23-agent11", HTML)

if __name__ == "__main__":
    unittest.main()
