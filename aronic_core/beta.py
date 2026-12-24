"""ARONIC AI beta: Vision, Computer Operator, local Agent Marketplace.

Real, local-first implementations.  Vision never captures screen/camera
without explicit consent and cloud vision needs separate consent.
Operator actions are previewed and approval-token gated.  Marketplace is
a *local* catalog (no hosted backend is claimed); third-party plugins are
untrusted, manifest-validated, approval-gated and run isolated via the
existing plugin runner (process isolation, not an OS sandbox).
"""
from __future__ import annotations

import base64
import binascii
import json
import os
import re
import shutil
import tempfile
import time
import threading
import urllib.request
from pathlib import Path

from .ultimate import ApprovalManager, install_plugin, invoke_plugin_isolated, remove_plugin
from .stable import risk_level
from .vision import OCRAdapter, ScreenshotAdapter

VISION_MODELS = ("llava", "moondream", "qwen2.5vl", "qwen2-vl",
                 "llama3.2-vision", "minicpm-v", "bakllava", "gemma3")
KNOWN_PERMISSIONS = {"files.read", "files.write", "browser.open",
                     "network", "email.read", "email.send",
                     "calendar.read", "chat.read", "chat.send",
                     "system.info", "screen.read", "camera",
                     "gmail.read", "discord.read", "slack.read", "system.read"}
MAX_IMAGE_BYTES = 8 * 1024 * 1024


def _version_tuple(v):
    parts = []
    for p in str(v or "0").split("."):
        m = re.match(r"\d+", p)
        parts.append(int(m.group()) if m else 0)
    return tuple(parts) or (0,)


def validate_manifest(data, folder_name=""):
    """Strict marketplace manifest validation. Returns cleaned manifest."""
    if not isinstance(data, dict):
        raise ValueError("manifest object chahiye")
    name = str(data.get("name") or "").lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{1,40}", name):
        raise ValueError("plugin name theek nahi")
    if folder_name and name != str(folder_name).lower():
        raise ValueError("plugin name folder se match nahi")
    if data.get("api_version") != 1 or isinstance(data.get("api_version"), bool):
        raise ValueError("api_version compatible nahi (1 chahiye)")
    version = str(data.get("version") or "")
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("version x.y.z ho")
    actions = data.get("actions") if isinstance(data.get("actions"), list) and all(isinstance(a,str) for a in data["actions"]) else []
    actions = [a for a in actions if a.strip()]
    if not actions or any(not re.fullmatch(r"[a-z][a-z0-9_]*", a)
                           for a in actions):
        raise ValueError("actions theek nahi")
    perms = [str(p) for p in data.get("permissions", [])]
    unknown = [p for p in perms if p not in KNOWN_PERMISSIONS]
    if unknown:
        raise ValueError("unknown permissions: %s" % ", ".join(unknown))
    entry = str(data.get("entry", "plugin.py"))
    if Path(entry).name != entry or not entry.endswith(".py"):
        raise ValueError("entry file theek nahi")
    if not isinstance(data.get("config_schema", {}), dict):
        raise ValueError("config_schema object ho")
    return {**data, "name": name, "id": str(data.get("id") or name),
            "version": version, "actions": actions, "permissions": perms,
            "developer": str(data.get("developer") or "unknown")[:80],
            "description": str(data.get("description") or "")[:500],
            "entry": entry}


# ------------------------------------------------------------------ Vision
class VisionService:
    def __init__(self, *, ocr_engine=None, gui=None, http=None,
                 ollama_url="http://127.0.0.1:11434",
                 cloud_vision=None, provider_mode="local"):
        self.ocr = OCRAdapter(engine=ocr_engine)
        self.screenshot = ScreenshotAdapter(gui=gui)
        self.http = http
        self.ollama_url = ollama_url.rstrip("/")
        self.cloud_vision = cloud_vision
        self.provider_mode = provider_mode
        self.camera_active = False
        self.camera_consent = False
        self.last = None
        self.model_error = ""

    # -- consent / camera state (browser owns the real device) --
    def camera_start(self, consent):
        if not consent:
            raise PermissionError("camera ke liye wazeh ijazat chahiye")
        self.camera_consent = True
        self.camera_active = True
        return self.status()

    def camera_stop(self):
        self.camera_active = False
        self.camera_consent = False
        return self.status()

    def status(self):
        return {"camera_active": self.camera_active,
                "camera_consent": self.camera_consent,
                "ocr_available": self.ocr.availability(),
                "screenshot_available": self.screenshot.availability(),
                "provider_mode": self.provider_mode,
                "vision_models": list(VISION_MODELS),
                "note": "Screen/camera kabhi chupke se capture nahi hota."}

    @staticmethod
    def _decode(image):
        if isinstance(image, (bytes, bytearray)):
            raw = bytes(image)
        else:
            text = str(image or "")
            if text.startswith("data:"):
                head, _, text = text.partition(",")
                if ";base64" not in head:
                    raise ValueError("image data URL base64 ho")
            try:
                raw = base64.b64decode(text, validate=True)
            except (binascii.Error, ValueError):
                raise ValueError("image base64 theek nahi")
        if not raw or len(raw) > MAX_IMAGE_BYTES:
            raise ValueError("image khaali ya bohat bari hai (max 8 MB)")
        kinds = [(b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpeg"),
                 (b"GIF8", "gif")]
        kind = next((k for sig, k in kinds if raw.startswith(sig)), None)
        if kind is None and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
            kind = "webp"
        if kind is None:
            raise ValueError("sirf PNG/JPEG/GIF/WebP image chalegi")
        return raw, kind

    @staticmethod
    def _region(region):
        if not region:
            return None
        try:
            x, y, w, h = (float(region[k]) for k in ("x", "y", "w", "h"))
        except Exception:
            raise ValueError("region x/y/w/h numbers hon")
        if not (0 <= x < 1 and 0 <= y < 1 and 0 < w <= 1 and 0 < h <= 1
                and x + w <= 1.001 and y + h <= 1.001):
            raise ValueError("region screen ke andar ho (0..1)")
        return {"x": x, "y": y, "w": w, "h": h}

    def _crop(self, raw, kind, region):
        if not region:
            return raw, ""
        try:
            from PIL import Image
            import io
            img = Image.open(io.BytesIO(raw))
            box = (int(region["x"] * img.width),
                   int(region["y"] * img.height),
                   int((region["x"] + region["w"]) * img.width),
                   int((region["y"] + region["h"]) * img.height))
            out = io.BytesIO()
            img.crop(box).save(out, format="PNG")
            return out.getvalue(), ""
        except Exception:
            return raw, ("Region crop ke liye Pillow nahi mila; "
                         "poori image parhi gayi.")

    def _ollama_vision(self, raw, question):
        """Local vision model if installed; None when unavailable."""
        try:
            if self.http:
                status, data = self.http(
                    "GET", self.ollama_url + "/api/tags", timeout=5)
            else:
                req = urllib.request.Request(self.ollama_url + "/api/tags")
                with urllib.request.urlopen(req, timeout=5) as r:
                    status, data = r.status, json.loads(r.read() or b"{}")
            if status != 200:
                self.model_error="Ollama HTTP %s"%status; return None
            models = [str(m.get("name", "")) for m in data.get("models", [])]
            model = next((m for m in models if any(
                v in m.lower() for v in VISION_MODELS)), None)
            if not model:
                return None
            payload = {"model": model, "stream": False,
                       "prompt": question or
                       "Is screen/image ko samjhao: app, buttons, "
                       "menus aur errors batao.",
                       "images": [base64.b64encode(raw).decode()]}
            if self.http:
                status, data = self.http(
                    "POST", self.ollama_url + "/api/generate",
                    timeout=60, json=payload)
            else:
                req = urllib.request.Request(
                    self.ollama_url + "/api/generate",
                    data=json.dumps(payload).encode(),
                    headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=60) as r:
                    status, data = r.status, json.loads(r.read() or b"{}")
            if status == 200 and data.get("response"):
                return {"model": model, "text": str(data["response"])}
        except Exception as exc:
            self.model_error="%s: %s"%(type(exc).__name__,exc); return None
        return None

    @staticmethod
    def _explain_ocr(text):
        lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
        errors = [ln for ln in lines if re.search(
            r"\b(error|failed|warning|denied|not found|exception)\b",
            ln, re.I)]
        buttons = [ln for ln in lines if re.fullmatch(
            r"(ok|cancel|save|send|login|sign in|submit|close|open|"
            r"search|settings|home|back|next|yes|no)", ln, re.I)]
        summary = ("Screen par %d lines parhi gayin." % len(lines)
                   if lines else "Koi text nahi parha gaya.")
        if errors:
            summary += " Error/warning: " + "; ".join(errors[:3])
        if buttons:
            summary += " Buttons lagte hain: " + ", ".join(buttons[:8])
        return summary, errors, buttons

    def analyze(self, image, question="", region=None, *,
                cloud_consent=False, source="upload"):
        raw, kind = self._decode(image)
        region = self._region(region)
        raw, note = self._crop(raw, kind, region)
        ocr_text, ocr_status = "", "unavailable"
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(
                    suffix="." + kind, delete=False) as fh:
                fh.write(raw)
                tmp = fh.name
            result = self.ocr.read_text(tmp)
            ocr_status = result.status.value
            ocr_text = (result.data or {}).get("text", "")
        finally:
            if tmp:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
        summary, errors, buttons = self._explain_ocr(ocr_text)
        model_answer, used = None, "ocr"
        local = self._ollama_vision(raw, question)
        if local:
            model_answer, used = local["text"], "local:" + local["model"]
        elif self.cloud_vision is not None:
            if not cloud_consent:
                note = (note + " Local vision model nahi mila; cloud "
                        "vision ke liye alag ijazat chahiye.").strip()
            elif self.provider_mode != "cloud":
                note = (note + " Cloud mode khud chuno, phir cloud "
                        "vision chalega.").strip()
            else:
                model_answer = str(self.cloud_vision(raw, question))
                used = "cloud"
        else:
            note = (note + " Local vision model (llava/moondream) "
                    "installed nahi; OCR se samjhaya hai. "
                    "ollama pull llava se behtar hoga.").strip()
        out = {"ok": True, "source": source, "kind": kind,
               "region": region, "ocr_status": ocr_status,
               "ocr_text": ocr_text, "summary": summary,
               "errors": errors, "buttons": buttons,
               "answer": model_answer or summary, "engine": used,
               "note": note, "camera_active": self.camera_active}
        self.last = {k: out[k] for k in
                     ("source", "engine", "summary", "ocr_status")}
        return out

    def capture_screen(self, consent, question="", region=None, *,
                       cloud_consent=False):
        if not consent:
            raise PermissionError(
                "screen capture ke liye wazeh ijazat chahiye")
        tmp = tempfile.mktemp(suffix=".png")
        try:
            result = self.screenshot.capture(tmp)
            if result.status.value != "ok":
                return {"ok": False, "status": result.status.value,
                        "error": result.message}
            with open(tmp, "rb") as fh:
                raw = fh.read()
            return self.analyze(raw, question, region,
                                cloud_consent=cloud_consent,
                                source="screen")
        finally:
            try:
                os.unlink(tmp)
            except OSError:
                pass


# ---------------------------------------------------------- Computer Operator
OPERATOR_ACTIONS = {
    # action: (level, description)
    "open_app": ("normal", "App kholna"),
    "close_app": ("sensitive", "App band karna"),
    "google_search": ("normal", "Browser search"),
    "youtube_search": ("normal", "Video search"),
    "site_search": ("normal", "Site search"),
    "browser_home": ("normal", "Browser home"),
    "open_mail": ("normal", "Mail kholna"),
    "whatsapp_open": ("normal", "WhatsApp kholna"),
    "whatsapp_message": ("sensitive", "WhatsApp message bhejna"),
    "whatsapp_call": ("sensitive", "WhatsApp call"),
    "volume": ("normal", "Volume"),
    "file_search": ("safe", "File dhoondna"),
    "folder_list": ("safe", "Folder dekhna"),
    "file_create": ("sensitive", "File banana"),
    "file_rename": ("sensitive", "File rename"),
    "file_move": ("sensitive", "File move"),
    "file_delete": ("high", "File recycle (permanent delete nahi)"),
    "form_fill": ("sensitive", "Form bharna (submit nahi)"),
    "vision_read": ("safe", "Screen parhna (ijazat se)"),
}
BLOCKED = {"admin_command", "shell", "purchase", "payment",
           "password_read", "credential_read", "auth_bypass"}


class ComputerOperator:
    def __init__(self, *, state_dir, roots, executor=None,
                 approvals=None, audit=None, file_search=None):
        self.dir = Path(state_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.roots = [Path(r).resolve() for r in roots]
        self.executor = executor
        self.approvals = approvals or ApprovalManager()
        self.audit = audit
        self.file_search = file_search
        self._state_path = self.dir / "operator.json"
        state = {}
        try:
            state = json.loads(self._state_path.read_text("utf-8"))
        except Exception:
            state = {}
        self.enabled = bool(state.get("enabled", True))
        self.stopped = False
        self.current_app = ""
        self.current_task = None
        self.log = list(state.get("log", []))[-100:]

    def _save(self):
        self._state_path.write_text(json.dumps(
            {"enabled": self.enabled, "log": self.log[-100:]},
            ensure_ascii=False, indent=2), encoding="utf-8")

    def _record(self, event, **fields):
        entry = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                 "event": event, **fields}
        self.log.append(entry)
        self.log = self.log[-100:]
        self._save()
        if self.audit:
            try:
                self.audit.record("operator_" + event, **fields)
            except Exception:
                pass
        return entry

    def status(self):
        return {"enabled": self.enabled, "stopped": self.stopped,
                "current_app": self.current_app,
                "current_task": self.current_task,
                "actions": {k: {"level": v[0], "description": v[1]}
                            for k, v in OPERATOR_ACTIONS.items()},
                "log": self.log[-20:]}

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)
        if not self.enabled:
            self.current_task = None
            self.current_app = ""
        self._record("enabled" if self.enabled else "disabled")
        return self.status()

    def stop(self):
        self.stopped = True
        cancelled = self.current_task
        self.current_task = None
        self.current_app = ""
        self._record("stop", cancelled=cancelled)
        return {"ok": True, "stopped": True, "cancelled": cancelled,
                "message": "Operator ruk gaya. Reset ke baghair naya "
                           "kaam nahi chalega."}

    def reset_stop(self):
        self.stopped = False
        self._record("stop_reset")
        return self.status()

    def _authorized(self, path):
        p = Path(str(path or "")).expanduser()
        if not p.is_absolute():
            p = self.roots[0] / p
        p = p.resolve()
        if not any(p == r or r in p.parents for r in self.roots):
            raise PermissionError(
                "path authorized folders (Downloads/Documents/Desktop) "
                "se bahir hai")
        return p

    def preview(self, action, args=None):
        action = str(action or "")
        args = dict(args or {})
        if action in BLOCKED:
            raise PermissionError("ye action kabhi allowed nahi: " + action)
        if action not in OPERATOR_ACTIONS:
            raise ValueError("operator action theek nahi: " + action)
        if not self.enabled:
            raise PermissionError("Computer Operator band hai")
        if self.stopped:
            raise PermissionError("STOP laga hai; pehle reset karo")
        level, desc = OPERATOR_ACTIONS[action]
        app = str(args.get("app") or args.get("site") or
                  ("WhatsApp" if action.startswith("whatsapp") else
                   "Browser" if "search" in action or
                   action in ("browser_home", "open_mail") else "Files"))
        plan = {"action": action, "args": args, "level": level,
                "description": desc, "app": app,
                "sensitive": level in ("sensitive", "high"), "risk": risk_level(level)}
        approval = None
        if plan["sensitive"]:
            approval = self.approvals.request(
                "operator_" + action, args, reason=desc)
            plan["approval"] = approval
        self._record("preview", action=action, level=level, app=app)
        return {"ok": True, "plan": plan,
                "note": "Approve karo to hi sensitive action chalega."}

    def execute(self, action, args=None, *, approval_token=None,
                approved=False, timeout=30):
        action = str(action or "")
        args = dict(args or {})
        if not self.enabled:
            raise PermissionError("Computer Operator band hai")
        if self.stopped:
            raise PermissionError("STOP laga hai; pehle reset karo")
        if action in BLOCKED or action not in OPERATOR_ACTIONS:
            raise PermissionError("action allowed nahi: " + action)
        level, desc = OPERATOR_ACTIONS[action]
        if level in ("sensitive", "high"):
            if approval_token:
                if not self.approvals.consume(
                        approval_token, "operator_" + action, args):
                    raise PermissionError(
                        "approval token valid nahi / expire / args "
                        "badal gaye")
            elif not approved:
                raise PermissionError(
                    "sensitive action ke liye pehle preview approve karo")
        self.current_task = {"action": action, "args": args,
                             "started": time.time()}
        self.current_app = str(args.get("app") or args.get("site") or "")
        # Safe/normal actions ek dafa retry ho sakte hain; sensitive
        # (message/delete/call) kabhi khud dobara nahi chalte.
        max_attempts = 2 if level in ("safe", "normal") else 1
        attempt = 0
        try:
            while True:
                attempt += 1
                box={}
                def _target():
                    try: box["result"]=self._run(action,args)
                    except Exception as e: box["error"]=e
                th=threading.Thread(target=_target,daemon=True); th.start(); th.join(max(0.01,float(timeout)))
                if th.is_alive():
                    self.stop(); raise TimeoutError("operator action timeout; STOP laga diya")
                if "error" in box:
                    if attempt < max_attempts and not self.stopped:
                        self._record("retry", action=action, attempt=attempt)
                        continue
                    raise box["error"]
                result=box.get("result")
                break
            verified = self._verify(action, args, result)
            if verified is False:
                raise RuntimeError(
                    "action chal gaya lekin verification fail; "
                    "kaamyabi ka dawa nahi kiya gaya")
            self._record("executed", action=action, ok=True,
                         verified=verified, attempts=attempt)
            return {"ok": True, "action": action, "result": result,
                    "app": self.current_app, "verified": verified,
                    "attempts": attempt}
        except Exception as exc:
            self._record("failed", action=action,
                         error="%s: %s" % (type(exc).__name__, exc))
            raise
        finally:
            self.current_task = None

    def _verify(self, action, args, result):
        """True/False jab check mumkin ho, warna None (unknown).

        Executor khud ok=False bole to wo failure hai, success nahi.
        """
        if isinstance(result, dict) and result.get("ok") is False:
            return False
        try:
            if action == "file_create":
                return self._authorized(args.get("path")).is_file()
            if action in ("file_rename", "file_move"):
                dst = self._authorized(
                    args.get("new_path") or
                    self._authorized(args.get("path")).with_name(
                        str(args.get("name"))))
                return dst.exists()
            if action == "file_delete":
                return not self._authorized(args.get("path")).exists()
            if action == "folder_list":
                return isinstance(result, dict) and "items" in result
            if action == "file_search":
                return isinstance(result, dict) and "files" in result
        except Exception:
            return False
        return None

    def _run(self, action, args):
        if action == "file_search":
            if self.file_search:
                return {"files": self.file_search(args.get("query", ""))}
            q = str(args.get("query") or "").lower()
            found = []
            for root in self.roots:
                if root.is_dir():
                    for p in root.rglob("*"):
                        if q in p.name.lower() and p.is_file():
                            found.append(str(p))
                        if len(found) >= 20:
                            break
            return {"files": found}
        if action == "folder_list":
            folder = self._authorized(args.get("path") or self.roots[0])
            return {"path": str(folder), "items": [
                {"name": p.name, "dir": p.is_dir()}
                for p in sorted(folder.iterdir())[:100]]}
        if action == "file_create":
            path = self._authorized(args.get("path"))
            if path.exists():
                raise ValueError("file pehle se hai; overwrite nahi hoga")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(str(args.get("text") or ""), encoding="utf-8")
            return {"created": str(path)}
        if action in ("file_rename", "file_move"):
            src = self._authorized(args.get("path"))
            dst = self._authorized(args.get("new_path") or
                                   src.with_name(str(args.get("name"))))
            if not src.exists():
                raise ValueError("file nahi mili")
            if dst.exists():
                raise ValueError("destination pehle se hai")
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
            return {"from": str(src), "to": str(dst)}
        if action == "file_delete":
            src = self._authorized(args.get("path"))
            if not src.is_file():
                raise ValueError("file nahi mili")
            trash = self.dir / "operator-trash"
            trash.mkdir(exist_ok=True)
            dst = trash / (time.strftime("%Y%m%d%H%M%S-") + src.name)
            shutil.move(str(src), str(dst))
            return {"recycled": str(dst),
                    "note": "Permanent delete nahi hua; trash se wapis "
                            "la sakte ho."}
        if action == "form_fill":
            # Form bharna executor (visual) se; submit kabhi khud nahi.
            if not self.executor:
                raise RuntimeError("form fill ke liye visual executor "
                                   "available nahi")
            return self.executor("form_fill", {**args, "submit": False})
        if action == "vision_read":
            raise ValueError("vision_read Vision panel se ijazat ke "
                             "saath chalao")
        if not self.executor:
            raise RuntimeError("desktop executor available nahi")
        return self.executor(action, args)


# ------------------------------------------------------------- Marketplace
class LocalMarketplace:
    """Local catalog marketplace. No hosted backend is claimed."""

    def __init__(self, manager, catalog_dir, approvals=None):
        self.manager = manager
        self.catalog = Path(catalog_dir)
        self.approvals = approvals or ApprovalManager()

    def _catalog_entries(self):
        entries, errors = {}, {}
        if self.catalog.is_dir():
            for folder in sorted(self.catalog.iterdir()):
                mf = folder / "plugin.json"
                if not folder.is_dir() or not mf.is_file():
                    continue
                try:
                    data = validate_manifest(
                        json.loads(mf.read_text("utf-8")), folder.name)
                    if not (folder / data["entry"]).is_file():
                        raise ValueError("entry file nahi mili")
                    data["_folder"] = str(folder)
                    entries[data["name"]] = data
                except Exception as exc:
                    errors[folder.name] = "%s: %s" % (
                        type(exc).__name__, exc)
        return entries, errors

    def list(self):
        self.manager.discover()
        catalog, errors = self._catalog_entries()
        names = sorted(set(catalog) | set(self.manager.manifests))
        items = []
        for name in names:
            cat = catalog.get(name, {})
            installed = name in self.manager.manifests
            health = self.manager.health(name) if installed else {}
            items.append({
                "id": cat.get("id") or name, "name": name,
                "developer": cat.get("developer") or
                self.manager.manifests.get(name, {}).get(
                    "developer", "unknown"),
                "version": cat.get("version") or health.get("version", ""),
                "installed_version": health.get("version", ""),
                "installed": installed,
                "enabled": health.get("enabled", False),
                "status": health.get("status", "available"),
                "description": cat.get("description") or
                health.get("description", ""),
                "permissions": cat.get("permissions") or
                health.get("permissions", []),
                "actions": cat.get("actions") or health.get("actions", []),
                "config_schema": cat.get("config_schema") or
                health.get("config_schema", {}),
                "compatible": True,
                "update_available": bool(
                    installed and cat and _version_tuple(cat["version"]) >
                    _version_tuple(health.get("version", "0"))),
                "source": "local_catalog" if cat else "installed_only",
            })
        return {"ok": True, "items": items, "errors": errors,
                "hosted": False,
                "note": "Ye local marketplace hai; hosted/public "
                        "marketplace abhi nahi hai."}

    def details(self, name):
        for item in self.list()["items"]:
            if item["name"] == str(name).lower():
                return {"ok": True, "plugin": item}
        raise KeyError("Unknown plugin: %s" % name)

    def preview_install(self, name):
        catalog, _ = self._catalog_entries()
        entry = catalog.get(str(name).lower())
        if not entry:
            raise KeyError("catalog mein plugin nahi: %s" % name)
        approval = self.approvals.request(
            "plugin_install", {"name": entry["name"],
                               "version": entry["version"],
                               "permissions": entry["permissions"]},
            reason="Plugin install: " + entry["name"])
        return {"ok": True, "plugin": {k: entry[k] for k in
                ("name", "version", "developer", "description",
                 "permissions", "actions", "config_schema")},
                "approval": approval,
                "warning": "Third-party plugin untrusted hai; permissions "
                           "parh kar approve karo."}

    def install(self, name, *, approval_token=None, approved=False):
        catalog, _ = self._catalog_entries()
        entry = catalog.get(str(name).lower())
        if not entry:
            raise KeyError("catalog mein plugin nahi: %s" % name)
        args = {"name": entry["name"], "version": entry["version"],
                "permissions": entry["permissions"]}
        if approval_token:
            if not self.approvals.consume(
                    approval_token, "plugin_install", args):
                raise PermissionError("install approval valid nahi")
        elif not approved:
            raise PermissionError(
                "plugin install ke liye pehle preview approve karo")
        self.manager.discover()
        if entry["name"] in self.manager.manifests:
            return self._update(entry)
        return {"ok": True,
                "plugin": install_plugin(self.manager, entry["_folder"])}

    def _update(self, entry):
        dest = Path(self.manager.manifests[entry["name"]]["_folder"])
        backup = dest.with_name(dest.name + ".backup")
        if backup.exists():
            shutil.rmtree(backup)
        shutil.copytree(dest, backup)
        try:
            shutil.rmtree(dest)
            result = install_plugin(self.manager, entry["_folder"])
            shutil.rmtree(backup, ignore_errors=True)
            return {"ok": True, "updated": True, "plugin": result}
        except Exception:
            if dest.exists():
                shutil.rmtree(dest)
            shutil.move(str(backup), str(dest))
            self.manager.discover()
            raise

    def uninstall(self, name, *, confirm=False):
        if not confirm:
            raise PermissionError("uninstall ke liye confirm chahiye")
        return {"ok": True, **remove_plugin(self.manager, name)}

    def set_enabled(self, name, enabled):
        return {"ok": True,
                "plugin": self.manager.set_enabled(name, enabled)}

    def configure(self, name, config):
        self.manager.set_config(name, config or {})
        return {"ok": True, "plugin": self.manager.health(name)}

    def invoke(self, name, action, args=None, *, approved=False,
               timeout=10, approval_token=None):
        self.manager.discover()
        manifest = self.manager.manifests.get(str(name).lower())
        if not manifest:
            raise KeyError("Unknown plugin: %s" % name)
        # Gate central hai (PluginManager.authorize); marketplace sirf
        # approval/token aage deta hai, apna alag bypass nahi rakhta.
        return {"ok": True, "result": invoke_plugin_isolated(
            self.manager, name, action, args or {}, timeout=timeout,
            approved=approved, approval_token=approval_token,
            approvals=self.approvals,
            config=self.manager._state.get(
                str(name).lower(), {}).get("config"))}
