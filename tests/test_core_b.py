"""Tests for aronic_core part B: adapters, voice, vision, brain.

Pure stdlib, no network, no real subprocess launches: openers, runners,
gui objects and drivers are all injected fakes.  Brain tests inject fake
planner/permissions/audit so they never depend on sibling modules.
"""
import unittest

from aronic_core.adapters import (BrowserAdapter, DesktopAdapter,
                                  ServicesAdapter, WhatsAppAdapter,
                                  YouTubeAdapter)
from aronic_core.brain import AronicBrain
from aronic_core.models import (ActionResult, Plan, PlanStep, Status,
                                UIElement)
from aronic_core.vision import (OCRAdapter, ScreenshotAdapter,
                                elements_from_ocr, find_element,
                                verify_after_action)
from aronic_core.voice import (NotAvailableError, STTAdapter, TTSAdapter,
                               VoiceSession, WakeWordDetector)


class FakeOpener:
    def __init__(self, outcome=True):
        self.urls = []
        self.outcome = outcome

    def __call__(self, url):
        self.urls.append(url)
        return self.outcome


# ---------------------------------------------------------------------------
class BrowserTests(unittest.TestCase):
    def test_search_urls(self):
        b = BrowserAdapter(opener=FakeOpener())
        self.assertEqual(b.search_url("google", "hello world"),
                         "https://www.google.com/search?q=hello+world")
        self.assertEqual(
            b.search_url("youtube", "lofi beats"),
            "https://www.youtube.com/results?search_query=lofi+beats")
        self.assertEqual(b.search_url("bing", "news"),
                         "https://www.bing.com/search?q=news")
        self.assertEqual(b.youtube_search_url("x y"),
                         b.youtube_play_url("x y"))

    def test_search_url_rejects_unknown_engine_and_empty(self):
        b = BrowserAdapter(opener=FakeOpener())
        with self.assertRaises(ValueError):
            b.search_url("duckduckgo", "x")
        with self.assertRaises(ValueError):
            b.search_url("google", "  ")

    def test_open_url_scheme_validation(self):
        opener = FakeOpener()
        b = BrowserAdapter(opener=opener)
        for bad in ("file:///etc/passwd", "javascript:alert(1)",
                    "ftp://example.com", "not a url", ""):
            result = b.open_url(bad)
            self.assertEqual(result.status, Status.ERROR, bad)
        self.assertEqual(opener.urls, [])  # nothing was opened
        ok = b.open_url("https://example.com/page")
        self.assertEqual(ok.status, Status.OK)
        self.assertEqual(opener.urls, ["https://example.com/page"])

    def test_open_search_opens_built_url(self):
        opener = FakeOpener()
        result = BrowserAdapter(opener=opener).open_search("cats", "bing")
        self.assertTrue(result.ok)
        self.assertEqual(opener.urls,
                         ["https://www.bing.com/search?q=cats"])


class YouTubeTests(unittest.TestCase):
    def test_search_and_play_open_results_honestly(self):
        opener = FakeOpener()
        yt = YouTubeAdapter(opener=opener)
        self.assertTrue(yt.search("motivational videos").ok)
        play = yt.play("motivational videos")
        self.assertTrue(play.ok)
        self.assertFalse(play.data["playing"])  # playback not claimed
        self.assertIn("not confirmed", play.message)
        self.assertTrue(all("results?search_query=" in u
                            for u in opener.urls))

    def test_control_not_available_without_driver(self):
        yt = YouTubeAdapter(opener=FakeOpener())
        result = yt.control("pause")
        self.assertEqual(result.status, Status.NOT_AVAILABLE)
        self.assertEqual(yt.control("explode").status, Status.ERROR)

    def test_control_with_driver(self):
        calls = []
        yt = YouTubeAdapter(opener=FakeOpener(),
                            driver=lambda a: calls.append(a) or True)
        self.assertTrue(yt.control("volume_up").ok)
        self.assertEqual(calls, ["volume_up"])


class WhatsAppTests(unittest.TestCase):
    CONTACTS = ["Ahmed Khan", "Ahmed Raza", "Fatima Noor"]

    def test_resolve_exact_wins(self):
        wa = WhatsAppAdapter(opener=FakeOpener())
        status, matches = wa.resolve_contact("ahmed khan", self.CONTACTS)
        self.assertEqual((status, matches), (Status.OK, ["Ahmed Khan"]))

    def test_resolve_ambiguous_and_missing(self):
        wa = WhatsAppAdapter(opener=FakeOpener())
        status, matches = wa.resolve_contact("Ahmed", self.CONTACTS)
        self.assertEqual(status, Status.NEEDS_CONFIRMATION)
        self.assertEqual(sorted(matches), ["Ahmed Khan", "Ahmed Raza"])
        status, matches = wa.resolve_contact("Zainab", self.CONTACTS)
        self.assertEqual(status, Status.ERROR)
        self.assertEqual(matches, [])
        status, _ = wa.resolve_contact("Ahmed")  # no contact list at all
        self.assertEqual(status, Status.NOT_AVAILABLE)

    def test_ambiguous_contact_never_sends(self):
        sent = []
        wa = WhatsAppAdapter(
            opener=FakeOpener(),
            driver=lambda c, m: sent.append((c, m)) or True,
            contacts=self.CONTACTS)
        result = wa.send_message("Ahmed", "hello", confirmed=True)
        self.assertEqual(result.status, Status.NEEDS_CONFIRMATION)
        self.assertEqual(sorted(result.data["candidates"]),
                         ["Ahmed Khan", "Ahmed Raza"])
        self.assertEqual(sent, [])  # driver never called

    def test_confirmation_gate(self):
        sent = []
        wa = WhatsAppAdapter(
            opener=FakeOpener(),
            driver=lambda c, m: sent.append((c, m)) or True,
            contacts=self.CONTACTS)
        result = wa.send_message("Fatima Noor", "salam")
        self.assertEqual(result.status, Status.NEEDS_CONFIRMATION)
        self.assertFalse(result.data["sent"])
        self.assertEqual(sent, [])

    def test_confirmed_without_driver_needs_login_not_sent(self):
        opener = FakeOpener()
        wa = WhatsAppAdapter(opener=opener, contacts=self.CONTACTS)
        result = wa.send_message("Fatima Noor", "salam", confirmed=True)
        self.assertEqual(result.status, Status.NEEDS_LOGIN)
        self.assertFalse(result.data["sent"])
        self.assertIn("NOT sent", result.message)
        self.assertEqual(opener.urls, ["https://web.whatsapp.com/"])

    def test_driver_path_reports_real_result(self):
        sent = []
        wa = WhatsAppAdapter(
            opener=FakeOpener(),
            driver=lambda c, m: sent.append((c, m)) or True,
            contacts=self.CONTACTS)
        result = wa.send_message("fatima", "salam", confirmed=True)
        self.assertTrue(result.ok)
        self.assertTrue(result.data["sent"])
        self.assertEqual(sent, [("Fatima Noor", "salam")])

        failing = WhatsAppAdapter(opener=FakeOpener(),
                                  driver=lambda c, m: False)
        result = failing.send_message("Fatima Noor", "salam",
                                      confirmed=True)
        self.assertEqual(result.status, Status.ERROR)
        self.assertFalse(result.data["sent"])

    def test_read_unread_needs_login_without_driver(self):
        wa = WhatsAppAdapter(opener=FakeOpener())
        self.assertEqual(wa.read_unread().status, Status.NEEDS_LOGIN)
        self.assertEqual(wa.summarize().status, Status.NEEDS_LOGIN)


class FakeGui:
    def __init__(self):
        self.calls = []

    def click(self, x, y):
        self.calls.append(("click", x, y))

    def typewrite(self, text):
        self.calls.append(("typewrite", text))

    def scroll(self, amount):
        self.calls.append(("scroll", amount))

    def minimize(self):
        self.calls.append(("minimize",))

    def maximize(self):
        self.calls.append(("maximize",))

    def switch_window(self):
        self.calls.append(("switch_window",))

    def screenshot(self, path):
        self.calls.append(("screenshot", path))
        return path


class DesktopTests(unittest.TestCase):
    def test_unknown_app_not_available_and_no_launch(self):
        launched = []
        desktop = DesktopAdapter(platform_name="Linux",
                                 runner=launched.append,
                                 which=lambda name: None)
        result = desktop.open_app("definitely-not-an-app-xyz")
        self.assertEqual(result.status, Status.NOT_AVAILABLE)
        self.assertEqual(launched, [])

    def test_known_app_launches_via_runner_list(self):
        launched = []
        desktop = DesktopAdapter(
            platform_name="Windows",
            runner=lambda argv: launched.append(argv) or True,
            which=lambda name: "C:\\Windows\\notepad.exe"
            if name == "notepad.exe" else None)
        result = desktop.open_app("notepad")
        self.assertTrue(result.ok)
        self.assertEqual(launched, [["C:\\Windows\\notepad.exe"]])

    def test_linux_gui_actions_honest_without_gui(self):
        desktop = DesktopAdapter(platform_name="Linux",
                                 which=lambda name: None)
        for result in (desktop.click(10, 10), desktop.type_text("hi"),
                       desktop.scroll(3), desktop.minimize(),
                       desktop.maximize(), desktop.switch_window()):
            self.assertEqual(result.status, Status.NOT_AVAILABLE)

    def test_fake_gui_delegation(self):
        gui = FakeGui()
        desktop = DesktopAdapter(platform_name="Linux", gui=gui)
        self.assertTrue(desktop.click(5, 6).ok)
        self.assertTrue(desktop.type_text("salam").ok)
        self.assertTrue(desktop.scroll(-2).ok)
        self.assertTrue(desktop.minimize().ok)
        self.assertTrue(desktop.window_control("maximize").ok)
        self.assertTrue(desktop.switch_window().ok)
        self.assertEqual(gui.calls[0], ("click", 5, 6))
        self.assertIn(("typewrite", "salam"), gui.calls)

    def test_status_reports_platform(self):
        result = DesktopAdapter(platform_name="Linux",
                                gui=FakeGui()).status()
        self.assertTrue(result.ok)
        self.assertEqual(result.data["platform"], "linux")
        self.assertTrue(result.data["pyautogui_available"])

    def test_volume_brightness_linux_honesty(self):
        desktop = DesktopAdapter(platform_name="Linux",
                                 which=lambda name: None)
        self.assertEqual(desktop.volume("up").status,
                         Status.NOT_AVAILABLE)
        self.assertEqual(desktop.brightness("set", 50).status,
                         Status.NOT_AVAILABLE)

    def test_volume_brightness_with_tools_via_runner(self):
        commands = []
        desktop = DesktopAdapter(
            platform_name="Linux",
            runner=lambda argv: commands.append(argv) or 0,
            which=lambda name: f"/usr/bin/{name}")
        self.assertTrue(desktop.volume("up").ok)
        self.assertTrue(desktop.volume("set", 40).ok)
        self.assertTrue(desktop.brightness("down").ok)
        self.assertEqual(commands[0][0], "pactl")
        self.assertIn("40%", commands[1])
        self.assertEqual(commands[2][0], "brightnessctl")
        self.assertEqual(desktop.volume("set", 500).status, Status.ERROR)


class ServicesTests(unittest.TestCase):
    def test_registry_and_open(self):
        opener = FakeOpener()
        services = ServicesAdapter(opener=opener)
        for name in ("fiverr", "upwork", "linkedin", "gmail", "drive",
                     "docs", "sheets", "calendar", "office", "whatsapp",
                     "youtube"):
            self.assertIn(name, services.SERVICES)
            self.assertTrue(services.open(name).ok, name)
        self.assertEqual(services.open("myspace").status, Status.ERROR)

    def test_search_urls(self):
        services = ServicesAdapter(opener=FakeOpener())
        self.assertEqual(
            services.search_url("fiverr", "logo design"),
            "https://www.fiverr.com/search/gigs?query=logo+design")
        self.assertEqual(
            services.search_url("upwork", "python dev"),
            "https://www.upwork.com/nx/search/jobs/?q=python+dev")
        self.assertEqual(
            services.search_url("linkedin", "data analyst"),
            "https://www.linkedin.com/search/results/all/"
            "?keywords=data+analyst")
        self.assertEqual(
            services.search_url("gmail", "invoice"),
            "https://mail.google.com/mail/u/0/#search/invoice")
        self.assertEqual(
            services.search_url("drive", "report"),
            "https://drive.google.com/drive/search?q=report")
        # No public search URL wired -> honest NOT_AVAILABLE, opens nothing.
        opener = FakeOpener()
        result = ServicesAdapter(opener=opener).search("docs", "report")
        self.assertEqual(result.status, Status.NOT_AVAILABLE)
        self.assertEqual(opener.urls, [])

    def test_inbox_needs_login(self):
        opener = FakeOpener()
        result = ServicesAdapter(opener=opener).inbox("fiverr")
        self.assertEqual(result.status, Status.NEEDS_LOGIN)
        self.assertEqual(opener.urls, ["https://www.fiverr.com/inbox"])

    def test_drafts_are_real_text(self):
        services = ServicesAdapter(opener=FakeOpener())
        reply = services.draft_reply(
            {"sender": "client@example.com", "subject": "Logo project",
             "message": "Can you start Monday?"})
        self.assertTrue(reply.ok)
        self.assertIn("Logo project", reply.data["draft"])
        self.assertIn("Can you start Monday?", reply.data["draft"])
        proposal = services.draft_proposal("Build a chatbot",
                                           ["Python", "APIs"])
        self.assertIn("Build a chatbot", proposal.data["draft"])
        self.assertIn("Python, APIs", proposal.data["draft"])

    def test_email_confirmation_and_compose_url(self):
        opener = FakeOpener()
        services = ServicesAdapter(opener=opener)
        gated = services.send_email("a@b.com", "Hi there", "Body text")
        self.assertEqual(gated.status, Status.NEEDS_CONFIRMATION)
        self.assertEqual(opener.urls, [])  # nothing opened pre-confirm

        result = services.send_email("a@b.com", "Hi there", "Body text",
                                     confirmed=True)
        self.assertEqual(result.status, Status.NEEDS_LOGIN)
        self.assertFalse(result.data["sent"])  # never claimed sent
        self.assertEqual(len(opener.urls), 1)
        self.assertTrue(opener.urls[0].startswith(
            "https://mail.google.com/mail/?view=cm&fs=1&to=a%40b.com"))
        self.assertIn("su=Hi%20there", opener.urls[0])

        bad = services.send_email("not-an-email", "x", "y", confirmed=True)
        self.assertEqual(bad.status, Status.ERROR)


# ---------------------------------------------------------------------------
class WakeWordTests(unittest.TestCase):
    def setUp(self):
        self.detector = WakeWordDetector()

    def test_detect_english_and_roman_variants(self):
        self.assertTrue(self.detector.detect("Hey Aronic, open Chrome"))
        self.assertTrue(self.detector.detect("aronic volume tez karo"))
        self.assertTrue(self.detector.detect("hey aronik ruk jao"))
        self.assertFalse(self.detector.detect("open chrome please"))
        self.assertFalse(self.detector.detect(""))

    def test_detect_urdu_script(self):
        self.assertTrue(self.detector.detect("اے ایرونک کروم کھولو"))
        self.assertTrue(self.detector.detect("ایرونک آواز تیز کرو"))

    def test_strip_wake(self):
        self.assertEqual(
            self.detector.strip_wake("Hey Aronic, open Chrome"),
            "open Chrome")
        self.assertEqual(self.detector.strip_wake("aronic volume up"),
                         "volume up")
        self.assertEqual(
            self.detector.strip_wake("اے ایرونک کروم کھولو"),
            "کروم کھولو")
        self.assertEqual(self.detector.strip_wake("open Chrome"),
                         "open Chrome")


class VoiceSessionTests(unittest.TestCase):
    def test_happy_path_transitions(self):
        session = VoiceSession()
        self.assertEqual(session.state, "idle")
        self.assertTrue(session.wake())
        self.assertTrue(session.heard("open chrome"))
        self.assertEqual(session.last_transcript, "open chrome")
        self.assertTrue(session.respond_start())
        self.assertEqual(session.state, "speaking")
        self.assertTrue(session.respond_done())
        self.assertEqual(session.state, "idle")

    def test_invalid_transitions_return_false(self):
        session = VoiceSession()
        self.assertFalse(session.heard("hi"))       # not listening
        self.assertFalse(session.respond_start())   # not thinking
        self.assertFalse(session.respond_done())    # not speaking
        self.assertEqual(session.state, "idle")     # unchanged

    def test_interrupt_only_from_speaking(self):
        session = VoiceSession()
        self.assertFalse(session.interrupt())
        session.wake()
        self.assertFalse(session.interrupt())       # listening, not speaking
        session.heard("play music")
        session.respond_start()
        self.assertTrue(session.interrupt())
        self.assertEqual(session.state, "listening")

    def test_emergency_stop_and_reset(self):
        session = VoiceSession()
        session.wake()
        session.heard("do something")
        self.assertTrue(session.stop())
        self.assertEqual(session.state, "stopped")
        self.assertFalse(session.wake())            # latched
        self.assertTrue(session.reset())
        self.assertEqual(session.state, "idle")
        self.assertTrue(session.wake())


class SpeechAdapterTests(unittest.TestCase):
    def test_stt_unavailable_raises_with_hint(self):
        stt = STTAdapter()
        if not stt.availability():  # faster-whisper not installed here
            with self.assertRaises(NotAvailableError) as ctx:
                stt.transcribe("audio.wav")
            self.assertIn("pip install faster-whisper", str(ctx.exception))

    def test_tts_unavailable_raises_with_hint(self):
        tts = TTSAdapter()
        if not tts.availability():  # edge-tts not installed here
            with self.assertRaises(NotAvailableError) as ctx:
                tts.synthesize("hello", "out.mp3")
            self.assertIn("pip install edge-tts", str(ctx.exception))

    def test_injected_backends(self):
        stt = STTAdapter(backend=lambda path: "  open chrome  ")
        self.assertTrue(stt.availability())
        self.assertEqual(stt.transcribe("a.wav"), "open chrome")

        spoken = []
        tts = TTSAdapter(
            backend=lambda text, out: spoken.append((text, out)) or out)
        self.assertTrue(tts.availability())
        self.assertEqual(tts.synthesize("salam", "o.mp3"), "o.mp3")
        self.assertEqual(spoken, [("salam", "o.mp3")])


# ---------------------------------------------------------------------------
class VisionTests(unittest.TestCase):
    ELEMENTS = [
        UIElement(name="Send message", role="button", text="Send"),
        UIElement(name="Search", role="input", text=""),
        UIElement(name="Search results", role="text", text="results"),
        UIElement(name="Delete", role="button", text="Delete",
                  enabled=False),
        UIElement(name="Delete account", role="button", text=""),
    ]

    def test_exact_beats_substring(self):
        found = find_element(self.ELEMENTS, "search")
        self.assertEqual(found.name, "Search")

    def test_role_filter(self):
        found = find_element(self.ELEMENTS, "search", role="text")
        self.assertEqual(found.name, "Search results")
        self.assertIsNone(find_element(self.ELEMENTS, "search",
                                       role="menu"))

    def test_disabled_deprioritised(self):
        found = find_element(self.ELEMENTS, "delete")
        self.assertEqual(found.name, "Delete account")

    def test_token_overlap_and_no_match(self):
        found = find_element(self.ELEMENTS, "message send")
        self.assertEqual(found.name, "Send message")
        self.assertIsNone(find_element(self.ELEMENTS, "nonexistent thing"))
        self.assertIsNone(find_element(self.ELEMENTS, ""))

    def test_elements_from_ocr_dict_of_lists(self):
        words = {"text": ["Send", "", "Inbox"],
                 "left": [10, 0, 50], "top": [20, 0, 60],
                 "width": [40, 0, 30], "height": [12, 0, 12],
                 "conf": [96, -1, 88]}
        elements = elements_from_ocr(words)
        self.assertEqual([e.name for e in elements], ["Send", "Inbox"])
        self.assertEqual(elements[0].bounds, (10, 20, 40, 12))
        self.assertEqual(elements[0].source, "ocr")
        self.assertEqual(elements[0].center, (30, 26))

    def test_elements_from_ocr_list_of_dicts(self):
        elements = elements_from_ocr(
            [{"text": "Play", "left": 1, "top": 2, "width": 3,
              "height": 4, "conf": 90}])
        self.assertEqual(elements[0].name, "Play")
        self.assertEqual(elements[0].bounds, (1, 2, 3, 4))

    def test_screenshot_adapter(self):
        unavailable = ScreenshotAdapter(gui=None, use_pyautogui=False)
        self.assertEqual(unavailable.capture("s.png").status,
                         Status.NOT_AVAILABLE)
        gui = FakeGui()
        result = ScreenshotAdapter(gui=gui).capture("s.png")
        self.assertTrue(result.ok)
        self.assertIn(("screenshot", "s.png"), gui.calls)

    def test_ocr_adapter(self):
        unavailable = OCRAdapter(engine=None, use_pytesseract=False)
        self.assertEqual(unavailable.read_text("s.png").status,
                         Status.NOT_AVAILABLE)
        result = OCRAdapter(engine=lambda p: "Hello screen").read_text("s.png")
        self.assertTrue(result.ok)
        self.assertEqual(result.data["text"], "Hello screen")

    def test_verify_after_action(self):
        self.assertTrue(verify_after_action(
            "Message sent", screen_text="... message SENT ...").ok)
        self.assertTrue(verify_after_action(
            "Inbox", elements=self.ELEMENTS).status == Status.ERROR)
        self.assertTrue(verify_after_action(
            "Send", elements=self.ELEMENTS).ok)
        missing = verify_after_action("Message sent",
                                      screen_text="still typing")
        self.assertEqual(missing.status, Status.ERROR)
        nothing = verify_after_action("Message sent")
        self.assertEqual(nothing.status, Status.ERROR)


# ---------------------------------------------------------------------------
class FakePermissions:
    """Sensitive actions need confirmation; emergency stop latches."""

    def __init__(self):
        self.stopped = False
        self.checked = []

    def check(self, step, confirmed=False):
        self.checked.append((step.action, confirmed))
        if self.stopped:
            return ActionResult(Status.STOPPED, "stopped")
        if step.requires_confirmation and not confirmed:
            return ActionResult(Status.NEEDS_CONFIRMATION,
                                "confirm first")
        return True

    def emergency_stop(self):
        self.stopped = True

    def reset(self):
        self.stopped = False


class FakeAudit:
    def __init__(self):
        self.events = []

    def log(self, event):
        self.events.append(event)


class FakeBrowser:
    def __init__(self):
        self.calls = []

    def open_search(self, query, engine="google"):
        self.calls.append(("open_search", query))
        return ActionResult(Status.OK, "searched", {"query": query})


class FlakyTool:
    def __init__(self, failures=1):
        self.attempts = 0
        self.failures = failures

    def ping(self):
        self.attempts += 1
        if self.attempts <= self.failures:
            return ActionResult(Status.ERROR, "transient failure")
        return ActionResult(Status.OK, "pong")


def make_brain(steps, adapters=None, confirm_fn=None):
    permissions = FakePermissions()
    audit = FakeAudit()
    brain = AronicBrain(
        planner_fn=lambda command: Plan(command=command, steps=steps),
        permissions=permissions, audit=audit,
        adapters=adapters or {}, confirm_fn=confirm_fn)
    return brain, permissions, audit


class BrainTests(unittest.TestCase):
    def test_executes_plan_and_audits(self):
        browser = FakeBrowser()
        steps = [PlanStep(tool="browser", action="open_search",
                          args={"query": "cats"})]
        brain, permissions, audit = make_brain(
            steps, adapters={"browser": browser})
        outcome = brain.handle("search cats")
        self.assertEqual(outcome["status"], "ok")
        self.assertEqual(outcome["plan"]["steps"][0]["action"],
                         "open_search")
        self.assertEqual(browser.calls, [("open_search", "cats")])
        self.assertEqual(len(audit.events), 1)
        self.assertEqual(audit.events[0]["status"], "ok")

    def test_confirmation_blocking_stops_execution(self):
        browser = FakeBrowser()
        steps = [
            PlanStep(tool="whatsapp", action="send_message",
                     args={"contact": "Fatima", "message": "salam"},
                     requires_confirmation=True, idempotent=False),
            PlanStep(tool="browser", action="open_search",
                     args={"query": "cats"}),
        ]
        brain, _, audit = make_brain(steps, adapters={"browser": browser})
        outcome = brain.handle("fatima ko salam bhejo")
        self.assertEqual(outcome["status"], "needs_confirmation")
        self.assertEqual(len(outcome["results"]), 1)  # second step never ran
        self.assertEqual(browser.calls, [])

        confirmed = brain.handle("fatima ko salam bhejo", confirmed=True)
        # WhatsApp default adapter: no driver -> NEEDS_LOGIN, then the
        # browser step still runs (only confirmation/denied/stop halt).
        self.assertEqual(confirmed["results"][0]["status"], "needs_login")
        self.assertEqual(browser.calls, [("open_search", "cats")])

    def test_confirm_fn_approves_sensitive_step(self):
        browser = FakeBrowser()
        steps = [PlanStep(tool="browser", action="open_search",
                          args={"query": "cats"},
                          requires_confirmation=True)]
        brain, _, _ = make_brain(steps, adapters={"browser": browser},
                                 confirm_fn=lambda step: True)
        outcome = brain.handle("search cats")
        self.assertEqual(outcome["status"], "ok")
        self.assertEqual(browser.calls, [("open_search", "cats")])

    def test_emergency_stop_latches_and_runs_nothing(self):
        browser = FakeBrowser()
        steps = [PlanStep(tool="browser", action="open_search",
                          args={"query": "cats"})]
        brain, permissions, _ = make_brain(
            steps, adapters={"browser": browser})
        outcome = brain.handle("Aronic stop")
        self.assertEqual(outcome["status"], "stopped")
        self.assertTrue(permissions.stopped)
        self.assertEqual(browser.calls, [])

        blocked = brain.handle("search cats")
        self.assertEqual(blocked["status"], "stopped")
        self.assertEqual(browser.calls, [])

        brain.reset()
        self.assertFalse(permissions.stopped)
        self.assertEqual(brain.handle("search cats")["status"], "ok")

    def test_idempotent_retry_once(self):
        flaky = FlakyTool(failures=1)
        steps = [PlanStep(tool="flaky", action="ping", idempotent=True)]
        brain, _, _ = make_brain(steps, adapters={"flaky": flaky})
        outcome = brain.handle("ping")
        self.assertEqual(outcome["status"], "ok")
        self.assertEqual(flaky.attempts, 2)
        self.assertEqual(outcome["results"][0]["data"]["attempts"], 2)

    def test_non_idempotent_not_retried(self):
        flaky = FlakyTool(failures=5)
        steps = [PlanStep(tool="flaky", action="ping", idempotent=False)]
        brain, _, _ = make_brain(steps, adapters={"flaky": flaky})
        outcome = brain.handle("ping")
        self.assertEqual(outcome["status"], "error")
        self.assertEqual(flaky.attempts, 1)

    def test_unknown_tool_and_action_not_available(self):
        steps = [PlanStep(tool="nope", action="whatever"),
                 PlanStep(tool="browser", action="teleport")]
        brain, _, _ = make_brain(steps,
                                 adapters={"browser": FakeBrowser()})
        outcome = brain.handle("do things")
        self.assertEqual([r["status"] for r in outcome["results"]],
                         ["not_available_on_this_system"] * 2)

    def test_planner_unavailable_clear_error(self):
        brain = AronicBrain(planner_fn=None, permissions=FakePermissions(),
                            audit=FakeAudit())
        # Force "no sibling planner" regardless of what exists on disk.
        brain._planner_resolved = True
        brain.planner_fn = None
        outcome = brain.handle("open chrome")
        self.assertEqual(outcome["status"], "error")
        self.assertIn("Planner is unavailable",
                      outcome["results"][0]["message"])


if __name__ == "__main__":
    unittest.main()
