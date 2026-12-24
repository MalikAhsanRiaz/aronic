"""WhatsApp/Facebook/Insta/TikTok/YouTube kholna (agent19)."""
import pathlib, unittest
import aronic
from aronic_core.intent import parse_intent
from aronic_core.permissions import PermissionManager, action_tier

ROOT = pathlib.Path(__file__).resolve().parent.parent
HTML = (ROOT / "index.html").read_text(encoding="utf-8")

class SocialIntentTests(unittest.TestCase):
    def test_each_app_variants(self):
        cases = {
            "whatsapp kholo": ("whatsapp_open", None),
            "open whatsapp": ("whatsapp_open", None),
            "facebook kholo": ("browser_open", "facebook"),
            "facebook open karo": ("browser_open", "facebook"),
            "open facebook": ("browser_open", "facebook"),
            "fb kholo": ("browser_open", "facebook"),
            "instagram kholo": ("browser_open", "instagram"),
            "insta open karo": ("browser_open", "instagram"),
            "tiktok kholo": ("browser_open", "tiktok"),
            "open tiktok": ("browser_open", "tiktok"),
            "youtube kholo": ("browser_open", "youtube"),
            "yt kholo": ("browser_open", "youtube"),
        }
        for text, (name, app) in cases.items():
            with self.subTest(text=text):
                i = parse_intent(text)
                self.assertEqual(i.name, name)
                if app: self.assertEqual(i.slots["app"], app)
    def test_open_karo_not_app_name(self):
        self.assertEqual(parse_intent("notepad open karo").slots["app"], "notepad")
    def test_page_parser_covers_social(self):
        for s in ('"open_site"', "whatsapp|facebook|instagram|tiktok|youtube",
                  "site: cmd.site"):
            self.assertIn(s, HTML)

class SocialActionTests(unittest.TestCase):
    def test_open_site_installed_first(self):
        r = aronic.perform_action("open_site", {"site": "facebook"},
            launcher=lambda n: {"name": "Facebook"}, apps=[])
        self.assertTrue(r["ok"]); self.assertIn("Facebook kholne ka hukm bhej diya", r["message"])  # verified None par jhooti kamyabi nahi
    def test_open_site_web_fallback_each(self):
        for site in ("facebook", "instagram", "tiktok", "youtube"):
            opened = []
            r = aronic.perform_action("open_site", {"site": site},
                apps=[], opener=opened.append, profiles=[],
                runner=lambda c: opened.append(c[-1]))
            self.assertTrue(r["ok"], site)
            self.assertIn(site, r["url"])
    def test_whatsapp_web_fallback(self):
        opened = []
        def boom(name): raise ValueError("nahi mili")
        r = aronic.perform_action("whatsapp_open", {}, launcher=boom,
            apps=[], opener=opened.append, profiles=[],
            runner=lambda c: opened.append(c[-1]))
        self.assertTrue(r["ok"]); self.assertIn("web.whatsapp", r["url"])
    def test_unknown_site_refused_roman(self):
        with self.assertRaises(ValueError):
            aronic.perform_action("open_site", {"site": "evil"}, apps=[])
    def test_permission_workspace(self):
        self.assertEqual(action_tier("open_site"), "workspace")
        self.assertTrue(PermissionManager().check("open_site").ok)

if __name__ == "__main__":
    unittest.main()
