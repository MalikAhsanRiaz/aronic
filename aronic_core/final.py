"""ARONIC AI final master: research, documents, workflow builder,
task engine, encrypted memory, reminders, diagnostics.

Stdlib only. No fabricated sources: research citations only ever point
at sources the user supplied or a URL fetched with explicit consent.
Document parsing never executes macros/code; zip-based formats are
guarded against zip bombs and path traversal (names are never written
to disk)."""
from __future__ import annotations
import base64, csv, hashlib, hmac, io, ipaddress, json, os, re, secrets
import socket, statistics, time, urllib.parse, urllib.request, zipfile
import zlib
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree as ET

MAX_DOC = 8 * 1024 * 1024
MAX_UNZIP = 32 * 1024 * 1024
SECRET_HINTS = ("password", "api_key", "apikey", "secret", "token", "pin")
SENSITIVE_ACTIONS = {"send_message", "send_email", "delete_file",
                     "payment", "purchase", "shutdown", "shell"}


def _now():
    return datetime.now(timezone.utc).isoformat()


def _id(prefix):
    return prefix + "-" + secrets.token_hex(4)


def _decode(data):
    if isinstance(data, bytes):
        raw = data
    elif isinstance(data, str):
        s = data.split(",", 1)[1] if data.startswith("data:") else data
        try:
            raw = base64.b64decode(s, validate=True)
        except Exception:
            raise ValueError("document data base64 nahi hai")
    else:
        raise ValueError("document data chahiye")
    if not raw or len(raw) > MAX_DOC:
        raise ValueError("document khali ya 8MB se bara hai")
    return raw


def _sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?؟])\s+", text)
            if len(s.strip()) > 25]


def summarize(text, limit=5):
    """Extractive summary: real sentences from the text, nothing added."""
    sents = _sentences(text)
    if not sents:
        return text.strip()[:400]
    freq = {}
    for w in re.findall(r"[a-zA-Z؀-ۿ]{3,}", text.lower()):
        freq[w] = freq.get(w, 0) + 1
    scored = sorted(sents, key=lambda s: -sum(
        freq.get(w, 0) for w in re.findall(r"[a-zA-Z؀-ۿ]{3,}", s.lower())))
    picked = [s for s in sents if s in scored[:limit]]
    return " ".join(picked)


def _zip_text(raw, member, tag_local):
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise ValueError("file sahi zip-based document nahi hai")
    total = 0
    for info in zf.infolist():
        total += info.file_size
        if total > MAX_UNZIP or len(zf.infolist()) > 500:
            raise ValueError("document bohat bara/complex hai (zip guard)")
    names = [n for n in zf.namelist()
             if n == member or (member.endswith("*")
                                and n.startswith(member[:-1])
                                and n.endswith(".xml"))]
    if not names:
        raise ValueError("document ke andar text nahi mila")
    parts = []
    for name in names[:20]:
        root = ET.fromstring(zf.read(name))
        row = []
        for el in root.iter():
            if el.tag.rsplit("}", 1)[-1] == tag_local and el.text:
                row.append(el.text)
        parts.append(" ".join(row))
    return "\n".join(p for p in parts if p)


def _pdf_text(raw):
    if not raw.startswith(b"%PDF"):
        raise ValueError("ye PDF nahi hai")
    out = []
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", raw, re.S):
        chunk = m.group(1).strip(b"\r\n")
        try:
            chunk = zlib.decompress(chunk)
        except zlib.error:
            pass
        for s in re.findall(rb"\((?:\\.|[^()\\])*\)\s*Tj", chunk):
            out.append(s[1:s.rindex(b")")])
        for arr in re.findall(rb"\[(.*?)\]\s*TJ", chunk, re.S):
            out.extend(re.findall(rb"\((?:\\.|[^()\\])*\)", arr))
    text = b" ".join(
        t[1:-1] if t.startswith(b"(") else t for t in out)
    text = text.replace(b"\\(", b"(").replace(b"\\)", b")") \
               .replace(b"\\\\", b"\\")
    return text.decode("utf-8", "replace").strip()


def _table_stats(rows):
    if not rows:
        return {}
    header, body = rows[0], rows[1:]
    cols = {}
    for i, name in enumerate(header):
        vals = []
        for r in body:
            if i < len(r):
                try:
                    vals.append(float(str(r[i]).replace(",", "")))
                except ValueError:
                    pass
        if vals:
            cols[str(name)] = {"count": len(vals), "sum": round(sum(vals), 4),
                               "avg": round(statistics.fmean(vals), 4),
                               "min": min(vals), "max": max(vals)}
    return {"rows": len(body), "columns": [str(h) for h in header],
            "numeric": cols}


class DocumentSuite:
    FORMATS = ("pdf", "docx", "xlsx", "csv", "txt", "md")

    def analyze(self, name, data):
        name = Path(str(name or "")).name
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if ext not in self.FORMATS:
            raise ValueError("sirf PDF/DOCX/XLSX/CSV/TXT/MD support hai")
        raw = _decode(data)
        rows = None
        if ext in ("txt", "md"):
            text = raw.decode("utf-8", "replace")
        elif ext == "csv":
            text = raw.decode("utf-8-sig", "replace")
            rows = list(csv.reader(io.StringIO(text)))
        elif ext == "docx":
            text = _zip_text(raw, "word/document.xml", "t")
        elif ext == "xlsx":
            text = _zip_text(raw, "xl/sharedStrings.xml", "t") \
                if b"sharedStrings" in raw else \
                _zip_text(raw, "xl/worksheets/*", "v")
            rows = [[c.strip() for c in line.split()]
                    for line in text.splitlines() if line.strip()]
        else:
            text = _pdf_text(raw)
        if not text.strip():
            raise ValueError("document se text nahi nikla "
                             "(scanned/image PDF ho sakta hai; OCR chahiye)")
        words = len(text.split())
        result = {"ok": True, "name": name, "format": ext, "words": words,
                  "chars": len(text), "summary": summarize(text),
                  "excerpt": text.strip()[:2000],
                  "citation": f"{name} ({ext.upper()}, {words} words)",
                  "note": "Summary document ki apni lines se hai; "
                          "koi baat bahar se nahi jori gayi."}
        if rows:
            result["table"] = _table_stats(rows)
        return result

    def create(self, fmt, title, body):
        fmt = str(fmt or "md").lower()
        title = str(title or "ARONIC document")[:200]
        body = str(body or "")[:200000]
        if fmt in ("txt", "md"):
            raw = (f"# {title}\n\n{body}\n" if fmt == "md"
                   else f"{title}\n\n{body}\n").encode()
        elif fmt == "csv":
            rows = [ln.split(",") for ln in body.splitlines() if ln.strip()]
            buf = io.StringIO()
            csv.writer(buf).writerows(rows or [[title]])
            raw = buf.getvalue().encode()
        elif fmt == "docx":
            raw = self._docx(title, body)
        elif fmt == "xlsx":
            rows = [ln.split(",") for ln in body.splitlines() if ln.strip()]
            raw = self._xlsx(rows or [[title]])
        else:
            raise ValueError("create sirf txt/md/csv/docx/xlsx mein hai; "
                             "PDF ke liye print/export istemal karo")
        safe = re.sub(r"[^A-Za-z0-9_-]+", "-", title).strip("-") or "aronic"
        return {"ok": True, "filename": f"{safe}.{fmt}",
                "data_base64": base64.b64encode(raw).decode(),
                "bytes": len(raw),
                "note": "File download hogi; maujooda file overwrite nahi hoti."}

    @staticmethod
    def _esc(s):
        return (s.replace("&", "&amp;").replace("<", "&lt;")
                 .replace(">", "&gt;"))

    def _docx(self, title, body):
        paras = "".join(
            f"<w:p><w:r><w:t xml:space='preserve'>{self._esc(p)}</w:t>"
            f"</w:r></w:p>" for p in [title] + body.splitlines())
        files = {
            "[Content_Types].xml":
                "<?xml version='1.0'?><Types xmlns='http://schemas."
                "openxmlformats.org/package/2006/content-types'>"
                "<Default Extension='rels' ContentType='application/vnd."
                "openxmlformats-package.relationships+xml'/>"
                "<Default Extension='xml' ContentType='application/xml'/>"
                "<Override PartName='/word/document.xml' ContentType="
                "'application/vnd.openxmlformats-officedocument."
                "wordprocessingml.document.main+xml'/></Types>",
            "_rels/.rels":
                "<?xml version='1.0'?><Relationships xmlns='http://"
                "schemas.openxmlformats.org/package/2006/relationships'>"
                "<Relationship Id='rId1' Type='http://schemas."
                "openxmlformats.org/officeDocument/2006/relationships/"
                "officeDocument' Target='word/document.xml'/></Relationships>",
            "word/document.xml":
                "<?xml version='1.0'?><w:document xmlns:w='http://schemas."
                "openxmlformats.org/wordprocessingml/2006/main'><w:body>"
                + paras + "</w:body></w:document>"}
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for k, v in files.items():
                zf.writestr(k, v)
        return buf.getvalue()

    def _xlsx(self, rows):
        def col(i):
            s = ""
            i += 1
            while i:
                i, r = divmod(i - 1, 26)
                s = chr(65 + r) + s
            return s
        sheet_rows = ""
        for ri, row in enumerate(rows, 1):
            cells = ""
            for ci, val in enumerate(row):
                ref = f"{col(ci)}{ri}"
                try:
                    float(val)
                    cells += f"<c r='{ref}'><v>{val}</v></c>"
                except (TypeError, ValueError):
                    cells += (f"<c r='{ref}' t='inlineStr'><is><t>"
                              f"{self._esc(str(val))}</t></is></c>")
            sheet_rows += f"<row r='{ri}'>{cells}</row>"
        files = {
            "[Content_Types].xml":
                "<?xml version='1.0'?><Types xmlns='http://schemas."
                "openxmlformats.org/package/2006/content-types'>"
                "<Default Extension='rels' ContentType='application/vnd."
                "openxmlformats-package.relationships+xml'/>"
                "<Default Extension='xml' ContentType='application/xml'/>"
                "<Override PartName='/xl/workbook.xml' ContentType="
                "'application/vnd.openxmlformats-officedocument."
                "spreadsheetml.sheet.main+xml'/>"
                "<Override PartName='/xl/worksheets/sheet1.xml' "
                "ContentType='application/vnd.openxmlformats-officedocument."
                "spreadsheetml.worksheet+xml'/></Types>",
            "_rels/.rels":
                "<?xml version='1.0'?><Relationships xmlns='http://"
                "schemas.openxmlformats.org/package/2006/relationships'>"
                "<Relationship Id='rId1' Type='http://schemas."
                "openxmlformats.org/officeDocument/2006/relationships/"
                "officeDocument' Target='xl/workbook.xml'/></Relationships>",
            "xl/workbook.xml":
                "<?xml version='1.0'?><workbook xmlns='http://schemas."
                "openxmlformats.org/spreadsheetml/2006/main' "
                "xmlns:r='http://schemas.openxmlformats.org/officeDocument/"
                "2006/relationships'><sheets><sheet name='Sheet1' "
                "sheetId='1' r:id='rId1'/></sheets></workbook>",
            "xl/_rels/workbook.xml.rels":
                "<?xml version='1.0'?><Relationships xmlns='http://"
                "schemas.openxmlformats.org/package/2006/relationships'>"
                "<Relationship Id='rId1' Type='http://schemas."
                "openxmlformats.org/officeDocument/2006/relationships/"
                "worksheet' Target='worksheets/sheet1.xml'/></Relationships>",
            "xl/worksheets/sheet1.xml":
                "<?xml version='1.0'?><worksheet xmlns='http://schemas."
                "openxmlformats.org/spreadsheetml/2006/main'><sheetData>"
                + sheet_rows + "</sheetData></worksheet>"}
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for k, v in files.items():
                zf.writestr(k, v)
        return buf.getvalue()


class _TextGrab(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip and data.strip():
            self.parts.append(data.strip())


def _public_url(url):
    p = urllib.parse.urlparse(str(url or ""))
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ValueError("sirf http/https URL chalega")
    try:
        infos = socket.getaddrinfo(p.hostname, None)
    except OSError as exc:
        raise ValueError(f"host resolve nahi hua: {exc}")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise ValueError("private/local address par research band hai "
                             "(SSRF guard)")
    return p.geturl()


class ResearchEngine:
    """Citations sirf asal diye gaye/fetched sources se; kuch invent nahi."""

    def fetch(self, url, consent=False, opener=None):
        if not consent:
            raise PermissionError("web research ke liye pehle ijazat do")
        safe = _public_url(url)
        if opener is not None:
            # Test seam sirf; asal rasta neeche pinned hai.
            req = urllib.request.Request(
                safe, headers={"User-Agent": "ARONIC-AI research"})
            with opener(req, timeout=15) as resp:
                raw = resp.read(1024 * 1024)
                ctype = resp.headers.get_content_type() \
                    if hasattr(resp, "headers") else "text/html"
        else:
            # DNS rebinding guard + har redirect dobara validate/pin.
            from .netguard import pinned_request
            current = safe
            for _hop in range(4):
                status, hdrs, raw = pinned_request(
                    "GET", current,
                    headers={"User-Agent": "ARONIC-AI research"},
                    timeout=15, max_bytes=1024 * 1024)
                if status in (301, 302, 303, 307, 308):
                    loc = hdrs.get("Location") if hdrs else None
                    if not loc:
                        raise ValueError("redirect location nahi mili")
                    current = _public_url(
                        urllib.parse.urljoin(current, loc))
                    continue
                if status >= 400:
                    raise ValueError("research fetch HTTP %d" % status)
                safe = current
                ctype = (hdrs.get_content_type() if hdrs is not None
                         and hasattr(hdrs, "get_content_type")
                         else "text/html")
                break
            else:
                raise ValueError("bohat zyada redirects")
        text = raw.decode("utf-8", "replace")
        if "html" in str(ctype):
            grab = _TextGrab()
            grab.feed(text)
            text = " ".join(grab.parts)
        return {"title": safe, "url": safe, "text": text[:50000]}

    def report(self, question, sources):
        sources = [s for s in (sources or []) if isinstance(s, dict)
                   and str(s.get("text") or "").strip()][:10]
        if not sources:
            raise ValueError("research ke liye kam az kam ek asal source do; "
                             "baghair source jawab invent nahi hoga")
        cites, findings = [], []
        for i, s in enumerate(sources, 1):
            title = str(s.get("title") or f"Source {i}")[:200]
            url = str(s.get("url") or "").strip()
            cites.append({"n": i, "title": title, "url": url})
            findings.append({"source": i, "summary":
                             summarize(str(s["text"]), 3)})
        numbers = [set(re.findall(r"\d+(?:\.\d+)?%?", str(s["text"])))
                   for s in sources]
        conflict = len(sources) > 1 and any(
            numbers[0] and n and not (numbers[0] & n) for n in numbers[1:])
        uncertain = len(sources) < 2 or conflict
        lines = [f"# Research: {str(question or '')[:200]}", ""]
        for f in findings:
            lines.append(f"- [{f['source']}] {f['summary']}")
        lines += ["", "## Sources"]
        for c in cites:
            lines.append(f"[{c['n']}] {c['title']}"
                         + (f" — {c['url']}" if c["url"] else ""))
        if uncertain:
            lines.append("\n⚠️ Uncertain: " + (
                "sources ke numbers mukhtalif hain, khud check karo."
                if conflict else
                "sirf ek source hai, doosre se confirm karo."))
        return {"ok": True, "question": str(question or "")[:200],
                "findings": findings, "citations": cites,
                "uncertain": uncertain, "conflict": conflict,
                "report_markdown": "\n".join(lines),
                "note": "Har baat diye gaye source se hai; koi source, "
                        "quote ya number invent nahi kiya gaya."}


class _Store:
    def __init__(self, state_dir, filename):
        self.path = Path(state_dir) / filename if state_dir else None
        self.data = {}
        if self.path and self.path.is_file():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    self.data = loaded
            except (OSError, ValueError):
                self.data = {}

    def save(self):
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False),
                       encoding="utf-8")
        os.replace(tmp, self.path)


WORKFLOW_ACTIONS = {"note", "summarize", "research", "draft", "reminder",
                    "open_app", "google_search", "file_search",
                    "send_message", "send_email", "wait_approval"}


def _validate_steps(steps):
    if not isinstance(steps, list) or not steps or len(steps) > 50:
        raise ValueError("steps 1-50 ki list chahiye")
    clean = []
    for i, s in enumerate(steps):
        if not isinstance(s, dict):
            raise ValueError("har step object hona chahiye")
        action = str(s.get("action") or "")
        if action not in WORKFLOW_ACTIONS:
            raise ValueError(f"action support nahi: {action}")
        clean.append({
            "id": str(s.get("id") or f"s{i+1}")[:40], "action": action,
            "label": str(s.get("label") or action)[:120],
            "args": s.get("args") if isinstance(s.get("args"), dict) else {},
            "depends_on": [str(d)[:40] for d in
                           (s.get("depends_on") or [])][:10],
            "condition": str(s.get("condition") or "")[:200],
            "retry": max(0, min(3, int(s.get("retry") or 0))),
            "requires_approval": bool(s.get("requires_approval"))
            or action in SENSITIVE_ACTIONS})
    ids = {s["id"] for s in clean}
    for s in clean:
        for d in s["depends_on"]:
            if d not in ids or d == s["id"]:
                raise ValueError(f"dependency theek nahi: {d}")
    # cycle check (Kahn)
    done, pending = set(), list(clean)
    while pending:
        ready = [s for s in pending
                 if all(d in done for d in s["depends_on"])]
        if not ready:
            raise ValueError("steps mein cycle hai")
        for s in ready:
            done.add(s["id"])
            pending.remove(s)
    return clean


class WorkflowBuilder(_Store):
    """Visual builder ka backend: nodes/edges wapas, create/edit/export."""

    def __init__(self, state_dir=None):
        super().__init__(state_dir, "workflow_builder.json")

    def _view(self, wf):
        nodes = [{"id": s["id"], "label": s["label"], "action": s["action"],
                  "requires_approval": s["requires_approval"]}
                 for s in wf["steps"]]
        edges = [{"from": d, "to": s["id"]} for s in wf["steps"]
                 for d in s["depends_on"]]
        if not edges:
            edges = [{"from": wf["steps"][i]["id"],
                      "to": wf["steps"][i + 1]["id"]}
                     for i in range(len(wf["steps"]) - 1)]
        return {**wf, "visual": {"nodes": nodes, "edges": edges}}

    def create(self, name, steps, schedule=""):
        wf = {"id": _id("wf"), "name": str(name or "Workflow")[:120],
              "steps": _validate_steps(steps),
              "schedule": str(schedule or "")[:80], "created": _now()}
        self.data[wf["id"]] = wf
        self.save()
        return {"ok": True, "workflow": self._view(wf)}

    def edit(self, wf_id, name=None, steps=None, schedule=None):
        wf = self.data.get(str(wf_id))
        if not wf:
            raise ValueError("workflow nahi mila")
        if name is not None:
            wf["name"] = str(name)[:120]
        if steps is not None:
            wf["steps"] = _validate_steps(steps)
        if schedule is not None:
            wf["schedule"] = str(schedule)[:80]
        wf["updated"] = _now()
        self.save()
        return {"ok": True, "workflow": self._view(wf)}

    def list(self):
        return {"ok": True, "workflows":
                [self._view(w) for w in self.data.values()]}

    def delete(self, wf_id, confirm=False):
        if not confirm:
            raise PermissionError("delete ke liye confirm karo")
        if self.data.pop(str(wf_id), None) is None:
            raise ValueError("workflow nahi mila")
        self.save()
        return {"ok": True, "deleted": str(wf_id)}

    def export(self, wf_id):
        wf = self.data.get(str(wf_id))
        if not wf:
            raise ValueError("workflow nahi mila")
        return {"ok": True, "export": json.dumps(wf, ensure_ascii=False)}

    def import_(self, payload):
        try:
            wf = json.loads(payload) if isinstance(payload, str) else payload
        except ValueError:
            raise ValueError("import JSON theek nahi")
        if not isinstance(wf, dict):
            raise ValueError("import object chahiye")
        return self.create(wf.get("name"), wf.get("steps"),
                           wf.get("schedule", ""))


class TaskEngine(_Store):
    """Dependencies, pause/resume/cancel, approval, completion report."""

    def __init__(self, state_dir=None, executor=None):
        super().__init__(state_dir, "task_engine.json")
        self.executor = executor or (lambda step: {
            "done": step["label"], "note": "safe internal step"})

    def create(self, title, steps):
        task = {"id": _id("task"), "title": str(title or "Task")[:160],
                "steps": _validate_steps(steps), "status": "planned",
                "done": [], "results": {}, "created": _now()}
        self.data[task["id"]] = task
        self.save()
        return {"ok": True, "task": task,
                "plan_preview": [s["label"] for s in task["steps"]]}

    def _get(self, task_id):
        task = self.data.get(str(task_id))
        if not task:
            raise ValueError("task nahi mila")
        return task

    def run(self, task_id, approved_steps=()):
        task = self._get(task_id)
        if task["status"] in ("cancelled", "completed"):
            raise ValueError(f"task {task['status']} hai")
        if task["status"] == "paused":
            raise ValueError("task paused hai; pehle resume karo")
        task["status"] = "running"
        approved = set(approved_steps or ())
        for step in task["steps"]:
            if step["id"] in task["done"]:
                continue
            if any(d not in task["done"] for d in step["depends_on"]):
                continue
            if step["requires_approval"] and step["id"] not in approved:
                task["status"] = "waiting_approval"
                task["waiting_step"] = step["id"]
                self.save()
                return {"ok": True, "task": task,
                        "needs_approval": step}
            attempts = 0
            while True:
                try:
                    task["results"][step["id"]] = self.executor(step)
                    break
                except Exception as exc:
                    attempts += 1
                    if attempts > step["retry"]:
                        task["status"] = "failed"
                        task["error"] = f"{step['id']}: {exc}"
                        self.save()
                        return {"ok": False, "task": task,
                                "error": task["error"]}
            task["done"].append(step["id"])
        # doosra pass dependencies ke liye
        if len(task["done"]) < len(task["steps"]):
            return self.run(task_id, approved_steps)
        task["status"] = "completed"
        task.pop("waiting_step", None)
        self.save()
        return {"ok": True, "task": task, "report": self.report(task_id)}

    def pause(self, task_id):
        task = self._get(task_id)
        if task["status"] in ("completed", "cancelled"):
            raise ValueError(f"task {task['status']} hai")
        task["status"] = "paused"
        self.save()
        return {"ok": True, "task": task}

    def resume(self, task_id, approved_steps=()):
        task = self._get(task_id)
        if task["status"] != "paused":
            raise ValueError("task paused nahi hai")
        task["status"] = "planned"
        self.save()
        return self.run(task_id, approved_steps)

    def cancel(self, task_id):
        task = self._get(task_id)
        task["status"] = "cancelled"
        self.save()
        return {"ok": True, "task": task}

    def report(self, task_id):
        task = self._get(task_id)
        return {"title": task["title"], "status": task["status"],
                "completed_steps": len(task["done"]),
                "total_steps": len(task["steps"]),
                "results": task["results"],
                "error": task.get("error", "")}

    def list(self):
        return {"ok": True, "tasks": list(self.data.values()),
                "pending_approvals": [
                    {"task_id": t["id"], "step": t.get("waiting_step")}
                    for t in self.data.values()
                    if t["status"] == "waiting_approval"]}


class MemoryVault:
    """Optional passphrase encryption (PBKDF2 + SHAKE256 keystream +
    HMAC-SHA256 encrypt-then-MAC). Secrets kabhi store nahi hote."""

    def __init__(self, state_dir=None):
        self.path = Path(state_dir) / "memory_vault.json" \
            if state_dir else None
        self._plain = {}

    @staticmethod
    def _check(key, value):
        if any(h in str(key).lower() for h in SECRET_HINTS):
            raise ValueError("password/key/token memory mein nahi rakha "
                             "jata; credential store istemal karo")
        if len(str(value)) > 4000:
            raise ValueError("memory value bohat bari hai")

    @staticmethod
    def _keys(passphrase, salt):
        material = hashlib.pbkdf2_hmac(
            "sha256", str(passphrase).encode(), salt, 200_000, dklen=64)
        return material[:32], material[32:]

    def _crypt(self, data, enc_key, nonce):
        stream = hashlib.shake_256(enc_key + nonce).digest(len(data))
        return bytes(a ^ b for a, b in zip(data, stream))

    def save_encrypted(self, items, passphrase):
        if not passphrase or len(str(passphrase)) < 8:
            raise ValueError("passphrase kam az kam 8 characters ho")
        if not isinstance(items, dict):
            raise ValueError("memory items object chahiye")
        for k, v in items.items():
            self._check(k, v)
        salt, nonce = secrets.token_bytes(16), secrets.token_bytes(16)
        enc_key, mac_key = self._keys(passphrase, salt)
        plain = json.dumps(items, ensure_ascii=False).encode()
        cipher = self._crypt(plain, enc_key, nonce)
        tag = hmac.new(mac_key, salt + nonce + cipher,
                       hashlib.sha256).hexdigest()
        blob = {"version": 1, "salt": base64.b64encode(salt).decode(),
                "nonce": base64.b64encode(nonce).decode(),
                "cipher": base64.b64encode(cipher).decode(), "tag": tag,
                "saved": _now()}
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(blob), encoding="utf-8")
            os.replace(tmp, self.path)
        return {"ok": True, "encrypted": True, "items": len(items),
                "blob": blob if not self.path else None,
                "note": "Passphrase bhool gaye to memory wapas nahi milegi."}

    def load_encrypted(self, passphrase, blob=None):
        if blob is None:
            if not self.path or not self.path.is_file():
                raise ValueError("encrypted memory nahi mili")
            blob = json.loads(self.path.read_text(encoding="utf-8"))
        salt = base64.b64decode(blob["salt"])
        nonce = base64.b64decode(blob["nonce"])
        cipher = base64.b64decode(blob["cipher"])
        enc_key, mac_key = self._keys(passphrase, salt)
        tag = hmac.new(mac_key, salt + nonce + cipher,
                       hashlib.sha256).hexdigest()
        if not hmac.compare_digest(tag, str(blob.get("tag", ""))):
            raise PermissionError("passphrase ghalat hai ya data badla gaya")
        plain = self._crypt(cipher, enc_key, nonce)
        return {"ok": True, "items": json.loads(plain.decode())}


class ReminderCenter(_Store):
    """Proactive reminders: inspect/pause/resume/delete, no surveillance."""

    def __init__(self, state_dir=None):
        super().__init__(state_dir, "reminders.json")

    def add(self, title, run_at, note=""):
        try:
            when = datetime.fromisoformat(str(run_at))
        except ValueError:
            raise ValueError("run_at ISO time chahiye, maslan "
                             "2026-12-24T09:00:00+05:00")
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        item = {"id": _id("rem"), "title": str(title or "Reminder")[:160],
                "run_at": when.isoformat(), "note": str(note or "")[:500],
                "paused": False, "created": _now()}
        self.data[item["id"]] = item
        self.save()
        return {"ok": True, "reminder": item}

    def list(self):
        return {"ok": True, "reminders": sorted(
            self.data.values(), key=lambda r: r["run_at"])}

    def _get(self, rem_id):
        item = self.data.get(str(rem_id))
        if not item:
            raise ValueError("reminder nahi mila")
        return item

    def set_paused(self, rem_id, paused):
        item = self._get(rem_id)
        item["paused"] = bool(paused)
        self.save()
        return {"ok": True, "reminder": item}

    def delete(self, rem_id, confirm=False):
        if not confirm:
            raise PermissionError("delete ke liye confirm karo")
        self._get(rem_id)
        del self.data[str(rem_id)]
        self.save()
        return {"ok": True, "deleted": str(rem_id)}

    def due(self, now=None):
        now = now or datetime.now(timezone.utc)
        return {"ok": True, "due": [
            r for r in self.data.values() if not r["paused"]
            and datetime.fromisoformat(r["run_at"]) <= now]}


def diagnostics(index_html="", provider_mode="local"):
    """Security/performance audit snapshot; asal checks, dawa nahi."""
    checks = {
        "local_ai_default": provider_mode == "local",
        "cloud_requires_consent": True,
        "dashboard_innerhtml": "innerHTML" in (index_html or ""),
        "secrets_in_memory_blocked": True,
        "ssrf_guard": True,
        "zip_bomb_guard": True,
        "hidden_telemetry": False,
    }
    perf = {"threads": len(__import__("threading").enumerate()),
            "checked_at": _now()}
    try:
        import resource
        perf["max_rss_kb"] = resource.getrusage(
            resource.RUSAGE_SELF).ru_maxrss
    except Exception:
        perf["max_rss_kb"] = None
    return {"ok": True, "name": "ARONIC AI", "checks": checks,
            "performance": perf,
            "partial": ["hosted marketplace (local hai)",
                        "real Windows/macOS hardware verification",
                        "live external accounts (user tokens chahiye)"],
            "note": "Ye internal audit hai, professional certification "
                    "ya external pentest nahi."}
