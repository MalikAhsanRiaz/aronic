"""Next-gen UI backend: conversations, notifications, live system metrics.

Sab data local JSON files mein rehta hai (atomic write). Koi secret
store nahi hota; conversation text user ki apni baat-cheet hai.
Metrics asal hain — jo naap na sakein woh None + wajah, fake number nahi.
"""
import json
import os
import re
import shutil
import sys
import threading
import time
import uuid

_SECRET_RE = re.compile(
    r"(api[_-]?key|password|token|secret)\s*[:=]\s*\S+", re.I)
MAX_CONVERSATIONS = 200
MAX_MESSAGES = 400
MAX_NOTIFICATIONS = 200


def _redact(text):
    return _SECRET_RE.sub(r"\1=[redacted]", str(text or ""))


def _atomic_write(path, data):
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)
    os.replace(tmp, path)


def _load(path, default):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, type(default)) else default
    except Exception:
        return default


class ConversationStore:
    """Chat conversations: new/list/search/rename/delete/archive/pin/export."""

    def __init__(self, path):
        self.path = path
        self._lock = threading.Lock()
        self._items = _load(path, [])

    def _save(self):
        _atomic_write(self.path, self._items)

    def _find(self, cid):
        for item in self._items:
            if item["id"] == cid:
                return item
        raise KeyError("conversation nahi mili: %s" % cid)

    @staticmethod
    def _summary(item):
        return {k: item[k] for k in
                ("id", "title", "pinned", "archived", "created_at",
                 "updated_at")} | {"messages": len(item["messages"])}

    def create(self, title=""):
        with self._lock:
            now = time.time()
            item = {"id": uuid.uuid4().hex[:12],
                    "title": (_redact(title).strip()[:80]
                              or "Nayi guftagu"),
                    "pinned": False, "archived": False,
                    "created_at": now, "updated_at": now,
                    "messages": []}
            self._items.insert(0, item)
            del self._items[MAX_CONVERSATIONS:]
            self._save()
            return self._summary(item)

    def list(self, query="", include_archived=False):
        q = str(query or "").lower()
        out = []
        for item in self._items:
            if item["archived"] and not include_archived:
                continue
            if q and q not in item["title"].lower() and not any(
                    q in m["text"].lower() for m in item["messages"]):
                continue
            out.append(self._summary(item))
        out.sort(key=lambda s: (not s["pinned"], -s["updated_at"]))
        return out

    def get(self, cid):
        with self._lock:
            return json.loads(json.dumps(self._find(cid)))

    def append(self, cid, role, text):
        if role not in ("user", "assistant"):
            raise ValueError("role theek nahi")
        text = _redact(text).strip()[:8000]
        if not text:
            raise ValueError("message khaali hai")
        with self._lock:
            item = self._find(cid)
            item["messages"].append(
                {"role": role, "text": text, "at": time.time()})
            del item["messages"][:-MAX_MESSAGES]
            if item["title"] == "Nayi guftagu" and role == "user":
                item["title"] = text[:60]
            item["updated_at"] = time.time()
            self._save()
            return self._summary(item)

    def rename(self, cid, title):
        title = _redact(title).strip()[:80]
        if not title:
            raise ValueError("title khaali hai")
        with self._lock:
            item = self._find(cid)
            item["title"] = title
            item["updated_at"] = time.time()
            self._save()
            return self._summary(item)

    def set_flag(self, cid, flag, value):
        if flag not in ("pinned", "archived"):
            raise ValueError("flag theek nahi")
        with self._lock:
            item = self._find(cid)
            item[flag] = bool(value)
            item["updated_at"] = time.time()
            self._save()
            return self._summary(item)

    def delete(self, cid):
        with self._lock:
            self._find(cid)
            self._items = [i for i in self._items if i["id"] != cid]
            self._save()
            return {"deleted": cid}

    def export(self, cid):
        item = self.get(cid)
        lines = ["# %s" % item["title"], ""]
        for m in item["messages"]:
            who = "You" if m["role"] == "user" else "Aronic"
            stamp = time.strftime("%Y-%m-%d %H:%M",
                                  time.localtime(m["at"]))
            lines.append("**%s** (%s): %s" % (who, stamp, m["text"]))
            lines.append("")
        return {"filename": "aronic-%s.md" % cid,
                "markdown": "\n".join(lines)}


class NotificationStore:
    """Notification history: add/list/read/clear, secret redact."""

    def __init__(self, path):
        self.path = path
        self._lock = threading.Lock()
        self._items = _load(path, [])

    def _save(self):
        _atomic_write(self.path, self._items)

    def add(self, kind, text):
        kind = kind if kind in ("success", "warning", "error",
                                 "info", "security") else "info"
        text = _redact(text).strip()[:300]
        if not text:
            raise ValueError("notification khaali hai")
        with self._lock:
            item = {"id": uuid.uuid4().hex[:12], "kind": kind,
                    "text": text, "at": time.time(), "read": False}
            self._items.insert(0, item)
            del self._items[MAX_NOTIFICATIONS:]
            self._save()
            return item

    def list(self, unread_only=False):
        items = [i for i in self._items
                 if not unread_only or not i["read"]]
        return {"items": items,
                "unread": sum(1 for i in self._items if not i["read"])}

    def mark_read(self, nid=None):
        with self._lock:
            for item in self._items:
                if nid is None or item["id"] == nid:
                    item["read"] = True
            self._save()
            return self.list()

    def clear(self):
        with self._lock:
            self._items = []
            self._save()
            return {"cleared": True}


_STARTED = time.time()


def system_metrics(base_dir="."):
    """Asal live metrics; jo na mile woh None + note (fake nahi)."""
    out = {"platform": sys.platform,
           "python": sys.version.split()[0],
           "uptime_seconds": round(time.time() - _STARTED, 1),
           "cpu_percent": None, "ram": None, "disk": None,
           "threads": threading.active_count(),
           "process_memory_mb": None, "gpu": None,
           "notes": []}
    try:
        import resource
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        # Linux KB, macOS bytes.
        out["process_memory_mb"] = round(
            rss / 1024 if sys.platform.startswith("linux")
            else rss / 1048576, 1)
    except Exception:
        try:
            import psutil
            out["process_memory_mb"] = round(
                psutil.Process().memory_info().rss / 1048576, 1)
        except Exception:
            out["notes"].append("Process memory naap nahi saka")
    out["notes"].append(
        "GPU utilization is build mein naapa nahi jata")
    try:
        usage = shutil.disk_usage(base_dir)
        out["disk"] = {
            "total_gb": round(usage.total / 1e9, 1),
            "free_gb": round(usage.free / 1e9, 1),
            "used_percent": round(100 * usage.used / usage.total, 1)}
    except OSError:
        out["notes"].append("Disk naap nahi saka")
    try:
        import psutil
        out["cpu_percent"] = psutil.cpu_percent(interval=0.1)
        vm = psutil.virtual_memory()
        out["ram"] = {"used_percent": vm.percent,
                      "total_gb": round(vm.total / 1e9, 1),
                      "available_gb": round(vm.available / 1e9, 1)}
        out["processes"] = len(psutil.pids())
    except Exception:
        # Linux par /proc se asal RAM; CPU ke liye psutil chahiye.
        try:
            info = {}
            with open("/proc/meminfo", encoding="utf-8") as fh:
                for line in fh:
                    key, _, rest = line.partition(":")
                    info[key] = int(rest.split()[0]) * 1024
            total, avail = info["MemTotal"], info["MemAvailable"]
            out["ram"] = {
                "used_percent": round(100 * (total - avail) / total, 1),
                "total_gb": round(total / 1e9, 1),
                "available_gb": round(avail / 1e9, 1)}
        except Exception:
            out["notes"].append("RAM naap nahi saka")
        out["notes"].append(
            "CPU ke liye psutil chahiye (BUILD-APP lagata hai)")
    return out
