"""Context-aware, weighted memory for ARONIC.

Stores user-approved facts/preferences as JSON. This is local keyword relevance
ranking, not an LLM or vector database. Secret-like content is rejected.
"""
from __future__ import annotations
import json, os, tempfile, re, hashlib
from datetime import datetime, timezone, timedelta
from pathlib import Path

_SECRET = re.compile(r"(password|passwd|secret|api[_ -]?key|access[_ -]?token|refresh[_ -]?token|credit.?card|cvv|pin)", re.I)

def _utcnow():
    return datetime.now(timezone.utc)

class ContextMemory:
    def __init__(self, path):
        self.path = Path(path)
        self._items = {}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8")) if self.path.is_file() else {}
            if isinstance(raw, dict): self._items = raw
        except (OSError, ValueError): self._items = {}

    @staticmethod
    def _safe(text):
        value = str(text).strip()
        if not value or _SECRET.search(value):
            raise ValueError("Empty or sensitive information cannot be stored in context memory")
        return value

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(self.path.parent), suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self._items, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
        except BaseException:
            try: os.unlink(tmp)
            except OSError: pass
            raise

    def remember(self, text, *, category="general", importance=3, ttl_days=None):
        text = self._safe(text)
        category = self._safe(category)
        importance = max(1, min(5, int(importance)))
        now = _utcnow()
        item_id = hashlib.sha256((category.casefold() + "\\0" + text.casefold()).encode("utf-8")).hexdigest()
        expires = (now + timedelta(days=max(1, int(ttl_days)))).isoformat() if ttl_days else None
        old = self._items.get(item_id) or {}
        self._items[item_id] = {"text": text, "category": category,
            "importance": importance,
            "created_at": old.get("created_at", now.isoformat()),
            "updated_at": now.isoformat(), "expires_at": expires,
            "uses": int(old.get("uses", 0))}
        self._save()
        return dict(self._items[item_id])

    def search(self, query="", *, category=None, limit=8):
        terms = set(re.findall(r"\w+", str(query).casefold()))
        now = _utcnow()
        scored = []
        for key, item in list(self._items.items()):
            try:
                if item.get("expires_at") and datetime.fromisoformat(item["expires_at"]) <= now:
                    del self._items[key]
                    continue
            except (ValueError, TypeError): pass
            if category and item.get("category") != category: continue
            words = set(re.findall(r"\w+", (item.get("text","") + " " + item.get("category","")).casefold()))
            overlap = len(terms & words)
            if terms and not overlap: continue
            score = overlap * 2 + int(item.get("importance", 1)) * 0.25 + min(int(item.get("uses",0)), 20) * .01
            scored.append((score, key, item))
        self._save()
        scored.sort(key=lambda x: (-x[0], x[2].get("created_at","")))
        results = []
        for _, key, item in scored[:max(0, int(limit))]:
            item["uses"] = int(item.get("uses",0)) + 1
            results.append(dict(item))
        if results: self._save()
        return results

    def forget(self, text_or_category):
        needle = str(text_or_category).casefold()
        keys = [k for k,v in self._items.items()
                if needle in v.get("text","").casefold() or needle == v.get("category","").casefold()]
        for key in keys: del self._items[key]
        if keys: self._save()
        return len(keys)

    def clear(self):
        count = len(self._items); self._items.clear(); self._save(); return count

    def all(self):
        self.prune_expired()
        return [dict(v) for v in self._items.values()]

    def prune_expired(self):
        now=_utcnow(); dead=[]
        for k,v in self._items.items():
            try:
                if v.get("expires_at") and datetime.fromisoformat(v["expires_at"])<=now: dead.append(k)
            except (ValueError,TypeError): pass
        for k in dead: del self._items[k]
        if dead: self._save()
        return len(dead)

    def update(self, old_text, new_text, *, category=None, importance=None, ttl_days=None):
        old=str(old_text).casefold()
        for k,v in list(self._items.items()):
            if v.get("text","").casefold()==old:
                cat=category or v.get("category","general")
                imp=importance if importance is not None else v.get("importance",3)
                del self._items[k]
                return self.remember(new_text, category=cat, importance=imp, ttl_days=ttl_days)
        raise KeyError("memory not found")

    def stats(self):
        self.prune_expired(); cats={}
        for v in self._items.values(): cats[v.get("category","general")]=cats.get(v.get("category","general"),0)+1
        return {"count":len(self._items),"categories":cats}

    def dedup(self):
        """Merge normalized duplicates (case/space/category variants)."""
        merged = {}
        removed = 0
        for item in self._items.values():
            key = " ".join(str(item.get("text", "")).casefold().split())
            if key in merged:
                keep = merged[key]
                keep["uses"] = int(keep.get("uses", 0)) + int(item.get("uses", 0))
                keep["importance"] = max(int(keep.get("importance", 1)),
                                          int(item.get("importance", 1)))
                removed += 1
            else:
                merged[key] = dict(item)
        if removed:
            self._items = {
                hashlib.sha256((v.get("category", "general").casefold()
                                + "\\0" + v["text"].casefold()
                                ).encode("utf-8")).hexdigest(): v
                for v in merged.values()}
            self._save()
        return {"removed": removed, "count": len(self._items)}

    def categories(self):
        return self.stats()["categories"]

    def summarize(self, limit=8):
        """Extractive, importance-first summary; nothing invented."""
        items = sorted(self.all(),
                       key=lambda v: (-int(v.get("importance", 1)),
                                      -int(v.get("uses", 0))))
        points = [{"category": v.get("category", "general"),
                   "text": v.get("text", "")} for v in items[:max(1, int(limit))]]
        return {"count": len(self._items), "categories": self.categories(),
                "points": points, "method": "extractive"}

    def export_data(self):
        return {"version":4,"items":self.all()}

    def import_data(self, data, *, replace=False):
        items=data.get("items") if isinstance(data,dict) else data
        if not isinstance(items,list): raise ValueError("memory import list chahiye")
        if replace: self._items.clear()
        added=0
        for it in items:
            if not isinstance(it,dict) or not it.get("text"): continue
            self.remember(it["text"], category=it.get("category","general"),
                          importance=it.get("importance",3))
            added+=1
        return added
