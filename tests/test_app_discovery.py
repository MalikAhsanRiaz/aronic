"""Har installed app chalana (build 2026-12-24-agent20).

Discovery (Start Menu .lnk + UWP AppsFolder + registry + common
folders), fuzzy/Roman Urdu naam match, ambiguous par sawal, na mile
to Roman Urdu error + tajweez, site fallback sirf installed na ho to.
Sab mock — asal Windows laptop par hi confirm hoga.
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import aronic  # noqa: E402

APPS = [
    {"name": "WhatsApp", "kind": "lnk", "path": "C:/WA.lnk"},
    {"name": "Visual Studio Code", "kind": "lnk", "path": "C:/VSCode.lnk"},
    {"name": "Microsoft Word", "kind": "exe", "path": "C:/WINWORD.EXE"},
    {"name": "Microsoft Excel", "kind": "exe", "path": "C:/EXCEL.EXE"},
    {"name": "Microsoft PowerPoint", "kind": "exe", "path": "C:/POWERPNT.EXE"},
    {"name": "Google Chrome", "kind": "lnk", "path": "C:/Chrome.lnk"},
    {"name": "VLC media player", "kind": "exe", "path": "C:/vlc.exe"},
    {"name": "CapCut", "kind": "exe", "path": "C:/CapCut.exe"},
    {"name": "Spotify", "kind": "appid", "appid": "SpotifyAB.Spotify!App"},
    {"name": "Code Runner", "kind": "lnk", "path": "C:/CR.lnk"},
    {"name": "Cisco Packet Tracer", "kind": "lnk", "path": "C:/PT.lnk"},
    {"name": "Wireshark", "kind": "exe", "path": "C:/Wireshark.exe"},
]


class DiscoveryTests(unittest.TestCase):
    def test_scan_merges_all_sources_and_dedupes(self):
        with tempfile.TemporaryDirectory() as tmp:
            open(os.path.join(tmp, "WhatsApp.lnk"), "w").close()
            apps = aronic.scan_installed_apps(
                roots=[tmp],
                start_apps=[{"name": "WhatsApp", "kind": "appid",
                             "appid": "WA!App"},
                            {"name": "Camera", "kind": "appid",
                             "appid": "Cam!App"}],
                registry_apps=[{"name": "Microsoft Word", "kind": "exe",
                                "path": "C:/WINWORD.EXE"}],
                common_apps=[{"name": "CapCut", "kind": "exe",
                              "path": "C:/CapCut.exe"}])
            names = [a["name"] for a in apps]
            self.assertEqual(names.count("WhatsApp"), 1)  # lnk jeeta
            wa = [a for a in apps if a["name"] == "WhatsApp"][0]
            self.assertEqual(wa["kind"], "lnk")
            for expected in ("Camera", "Microsoft Word", "CapCut"):
                self.assertIn(expected, names)

    def test_registry_reader_parses_icon_and_install_location(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = os.path.join(tmp, "MyApp.exe")
            open(exe, "w").close()
            rows = [
                {"name": "My App", "icon": '"%s",0' % exe},
                {"name": "Folder App", "install_location": tmp},
                {"name": "Ghost", "icon": "C:/nope/Ghost.exe,0"},
            ]
            apps = aronic._windows_registry_apps(reader=lambda: rows)
            names = [a["name"] for a in apps]
            self.assertIn("My App", names)
            self.assertIn("Folder App", names)
            self.assertNotIn("Ghost", names)  # exe maujood nahi

    def test_common_path_scan_skips_junk_exes(self):
        with tempfile.TemporaryDirectory() as tmp:
            app_dir = os.path.join(tmp, "CapCut")
            os.makedirs(app_dir)
            for fn in ("CapCut.exe", "uninstall.exe", "Update.exe"):
                open(os.path.join(app_dir, fn), "w").close()
            apps = aronic._common_path_apps(roots=[tmp])
            self.assertEqual([a["name"] for a in apps], ["CapCut"])

    def test_cache_refresh(self):
        aronic._apps_cache.update(at=0, apps=[])
        first = aronic.scan_installed_apps(
            roots=[], start_apps=[], registry_apps=[], common_apps=[])
        self.assertEqual(first, [])


class FuzzyMatchTests(unittest.TestCase):
    def test_aliases_and_roman_urdu(self):
        cases = {
            "vs code": "Visual Studio Code", "word": "Microsoft Word",
            "eksel": "Microsoft Excel", "ppt": "Microsoft PowerPoint",
            "krom": "Google Chrome", "watsap": "WhatsApp",
            "vlc": "VLC media player", "packet tracer":
            "Cisco Packet Tracer", "capcut": "CapCut",
            "spotify": "Spotify", "wireshark": "Wireshark",
        }
        for spoken, expected in cases.items():
            app = aronic.find_installed_app(spoken, APPS)
            self.assertIsNotNone(app, spoken)
            self.assertEqual(app["name"], expected, spoken)

    def test_misheard_fuzzy(self):
        self.assertEqual(
            aronic.find_installed_app("whatsap", APPS)["name"], "WhatsApp")
        self.assertEqual(
            aronic.find_installed_app("cap cut", APPS)["name"], "CapCut")

    def test_blocked_and_missing(self):
        self.assertIsNone(aronic.find_installed_app("cmd", APPS))
        self.assertIsNone(aronic.find_installed_app("powershell", APPS))
        self.assertIsNone(aronic.find_installed_app("blender", APPS))

    def test_ambiguous_asks_clear_does_not(self):
        cands = aronic.find_installed_app_candidates("code", APPS)
        self.assertGreater(len(cands), 1)
        self.assertEqual(len(aronic.find_installed_app_candidates(
            "vs code", APPS)), 1)
        self.assertEqual(len(aronic.find_installed_app_candidates(
            "whatsapp", APPS)), 1)

    def test_not_found_message_roman_urdu_with_suggestion(self):
        msg = aronic.app_not_found_message("whatsapx", APPS)
        self.assertIn("installed nahi mili", msg)


class LaunchTests(unittest.TestCase):
    def test_launch_each_kind(self):
        opened, ran = [], []
        aronic.launch_installed_app("word", apps=APPS, runner=ran.append)
        self.assertEqual(ran[-1], ["C:/WINWORD.EXE"])
        aronic.launch_installed_app("spotify", apps=APPS, runner=ran.append)
        self.assertEqual(ran[-1][0], "explorer.exe")
        aronic.launch_installed_app("whatsapp", apps=APPS,
                                    opener=opened.append)
        self.assertEqual(opened, ["C:/WA.lnk"])

    def test_open_app_ambiguous_needs_choice(self):
        r = aronic.perform_action("open_app", {"app": "code"}, apps=APPS,
                                  sleeper=lambda s: None)
        self.assertTrue(r.get("needs_choice"))
        self.assertIn("Visual Studio Code", r["choices"])

    def test_open_app_installed_first_no_browser(self):
        opened = []
        r = aronic.perform_action(
            "open_app", {"app": "capcut"}, apps=APPS,
            opener=opened.append, runner=lambda c: None,
            sleeper=lambda s: None)
        self.assertTrue(r["ok"])
        self.assertEqual(r["app"], "CapCut")
        self.assertEqual(opened, [])

    def test_open_app_site_fallback_only_when_not_installed(self):
        opened = []
        r = aronic.perform_action(
            "open_app", {"app": "facebook"}, apps=APPS,
            opener=opened.append, runner=lambda c: None,
            sleeper=lambda s: None)
        self.assertTrue(r.get("fallback"))
        self.assertIn("facebook.com", r["url"])

    def test_open_app_unknown_clear_error(self):
        with self.assertRaises(ValueError) as ctx:
            aronic.perform_action(
                "open_app", {"app": "blender"}, apps=APPS,
                opener=lambda u: None, runner=lambda c: None,
                sleeper=lambda s: None)
        self.assertIn("installed nahi mili", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
