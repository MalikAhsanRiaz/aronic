import base64, io, tempfile, unittest, zipfile, zlib
from pathlib import Path
from aronic_core.final import (DocumentSuite, ResearchEngine,
    WorkflowBuilder, TaskEngine, MemoryVault, ReminderCenter,
    diagnostics)

DOCS = DocumentSuite()
TEXT = ("ARONIC AI local model istemal karta hai aur privacy rakhta hai. "
        "Cloud sirf user ki ijazat se chalta hai kabhi khud nahi. "
        "Plugins permissions ke baghair nahi chalte aur STOP hamesha hai.")


def b64(raw):
    return base64.b64encode(raw).decode()


class Final(unittest.TestCase):
    def test_txt_md_summary(self):
        out = DOCS.analyze("note.md", b64(TEXT.encode()))
        self.assertTrue(out["ok"]); self.assertIn("local", out["summary"])

    def test_csv_table_stats(self):
        out = DOCS.analyze("sales.csv", b64(b"item,price\na,10\nb,20\n"))
        self.assertEqual(out["table"]["numeric"]["price"]["avg"], 15)

    def test_docx_create_and_read(self):
        made = DOCS.create("docx", "Report", TEXT)
        out = DOCS.analyze("Report.docx", made["data_base64"])
        self.assertIn("ARONIC", out["excerpt"])

    def test_xlsx_create_and_read(self):
        made = DOCS.create("xlsx", "Data", "item,price\na,10")
        out = DOCS.analyze("Data.xlsx", made["data_base64"])
        self.assertTrue(out["ok"])

    def test_pdf_text(self):
        stream = zlib.compress(
            b"BT (ARONIC AI privacy local model hai) Tj ET")
        pdf = (b"%PDF-1.4\n1 0 obj<</Length " + str(len(stream)).encode() +
               b"/Filter/FlateDecode>>stream\n" + stream +
               b"\nendstream endobj\n%%EOF")
        out = DOCS.analyze("doc.pdf", b64(pdf))
        self.assertIn("privacy", out["excerpt"])

    def test_bad_format_and_zip_guard(self):
        with self.assertRaises(ValueError):
            DOCS.analyze("x.exe", b64(b"MZ"))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("word/document.xml", "x" * (33 * 1024 * 1024))
        with self.assertRaises(ValueError):
            DOCS.analyze("big.docx", b64(buf.getvalue()))

    def test_research_citations_no_fabrication(self):
        eng = ResearchEngine()
        with self.assertRaises(ValueError):
            eng.report("q", [])
        out = eng.report("privacy?", [
            {"title": "Doc A", "url": "https://example.com/a",
             "text": TEXT},
            {"title": "Doc B", "url": "https://example.com/b",
             "text": TEXT}])
        self.assertEqual(len(out["citations"]), 2)
        self.assertIn("https://example.com/a", out["report_markdown"])
        self.assertFalse(out["uncertain"])

    def test_research_consent_and_ssrf(self):
        eng = ResearchEngine()
        with self.assertRaises(PermissionError):
            eng.fetch("https://example.com", consent=False)
        with self.assertRaises(ValueError):
            eng.fetch("http://127.0.0.1/admin", consent=True)

    def test_workflow_builder_visual_edit_export(self):
        with tempfile.TemporaryDirectory() as td:
            wf = WorkflowBuilder(td)
            made = wf.create("Daily", [
                {"id": "a", "action": "note", "label": "Notes"},
                {"id": "b", "action": "summarize", "label": "Summary",
                 "depends_on": ["a"]}])
            wid = made["workflow"]["id"]
            self.assertEqual(made["workflow"]["visual"]["edges"],
                             [{"from": "a", "to": "b"}])
            wf.edit(wid, name="Daily v2")
            exported = wf.export(wid)["export"]
            self.assertTrue(wf.import_(exported)["ok"])
            with self.assertRaises(PermissionError):
                wf.delete(wid)
            with self.assertRaises(ValueError):
                wf.create("Cycle", [
                    {"id": "a", "action": "note", "depends_on": ["b"]},
                    {"id": "b", "action": "note", "depends_on": ["a"]}])

    def test_task_dependencies_pause_resume_report(self):
        with tempfile.TemporaryDirectory() as td:
            eng = TaskEngine(td)
            task = eng.create("Job", [
                {"id": "a", "action": "note", "label": "A"},
                {"id": "b", "action": "draft", "label": "B",
                 "depends_on": ["a"]}])["task"]
            eng.pause(task["id"])
            with self.assertRaises(ValueError):
                eng.run(task["id"])
            out = eng.resume(task["id"])
            self.assertEqual(out["task"]["status"], "completed")
            self.assertEqual(out["report"]["completed_steps"], 2)

    def test_task_approval_and_cancel(self):
        with tempfile.TemporaryDirectory() as td:
            eng = TaskEngine(td)
            task = eng.create("Msg", [
                {"id": "s", "action": "send_message",
                 "label": "Message bhejo"}])["task"]
            out = eng.run(task["id"])
            self.assertEqual(out["task"]["status"], "waiting_approval")
            self.assertEqual(len(eng.list()["pending_approvals"]), 1)
            eng.cancel(task["id"])
            with self.assertRaises(ValueError):
                eng.run(task["id"], approved_steps=["s"])

    def test_memory_encryption(self):
        with tempfile.TemporaryDirectory() as td:
            vault = MemoryVault(td)
            vault.save_encrypted({"city": "Kot Addu"}, "mera-pass-123")
            raw = (Path(td) / "memory_vault.json").read_text()
            self.assertNotIn("Kot Addu", raw)
            out = vault.load_encrypted("mera-pass-123")
            self.assertEqual(out["items"]["city"], "Kot Addu")
            with self.assertRaises(PermissionError):
                vault.load_encrypted("ghalat-pass-123")
            with self.assertRaises(ValueError):
                vault.save_encrypted({"api_key": "x"}, "mera-pass-123")

    def test_reminders_pause_delete_due(self):
        with tempfile.TemporaryDirectory() as td:
            rem = ReminderCenter(td)
            item = rem.add("Call", "2020-01-01T09:00:00+05:00")["reminder"]
            self.assertEqual(len(rem.due()["due"]), 1)
            rem.set_paused(item["id"], True)
            self.assertEqual(len(rem.due()["due"]), 0)
            rem.set_paused(item["id"], False)
            with self.assertRaises(PermissionError):
                rem.delete(item["id"])
            rem.delete(item["id"], confirm=True)
            self.assertEqual(rem.list()["reminders"], [])

    def test_diagnostics_and_dashboard_safe(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "index.html").read_text(encoding="utf-8")
        d = diagnostics(html)
        self.assertTrue(d["checks"]["local_ai_default"])
        self.assertFalse(d["checks"]["dashboard_innerhtml"])
        self.assertIn("/api/final/research", html)
        self.assertIn("/api/final/documents", html)
        self.assertTrue((root / "docs" / "FINAL.md").is_file())


if __name__ == "__main__":
    unittest.main()
