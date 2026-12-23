"""Root-bounded file manager.

Every path is resolved inside ``root``; anything escaping it (``../``,
absolute paths elsewhere, symlinks pointing out) raises ``ValueError``.

Return-value contract (defined by tests/test_core_a.py):
  create / rename / move / copy -> pathlib.Path of the result
  delete                        -> models.ActionResult (permission-gated)
  search                        -> list[str] of root-relative POSIX paths
  read_text                     -> str
"""
from __future__ import annotations

import shutil
from pathlib import Path

from .models import ActionResult, Status


class FileManager:
    def __init__(self, root):
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        if not self.root.is_dir():
            raise ValueError(f"root is not a directory: {root}")

    def _resolve(self, path) -> Path:
        candidate = Path(path).expanduser()
        if not candidate.is_absolute():
            candidate = self.root / candidate
        resolved = candidate.resolve()
        if resolved != self.root and not resolved.is_relative_to(self.root):
            raise ValueError(
                f"path escapes the file root: {path!r}")
        return resolved

    # -- create / read ----------------------------------------------------
    def create(self, name, content: str = "") -> Path:
        """Create (or overwrite) a text file inside root; returns Path."""
        target = self._resolve(name)
        if target == self.root or target.is_dir():
            raise IsADirectoryError(f"cannot create file at: {name!r}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(str(content), encoding="utf-8")
        return target

    def read_text(self, path) -> str:
        return self._resolve(path).read_text(
            encoding="utf-8", errors="replace")

    def exists(self, path) -> bool:
        return self._resolve(path).exists()

    # -- rename / move / copy ----------------------------------------------
    def rename(self, old, new) -> Path:
        src, dst = self._resolve(old), self._resolve(new)
        dst.parent.mkdir(parents=True, exist_ok=True)
        return src.rename(dst)

    def move(self, src, dst) -> Path:
        source, dest = self._resolve(src), self._resolve(dst)
        if dest.is_dir():
            dest = dest / source.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        return Path(shutil.move(str(source), str(dest)))

    def copy(self, src, dst) -> Path:
        source, dest = self._resolve(src), self._resolve(dst)
        if dest.is_dir():
            dest = dest / source.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            return Path(shutil.copytree(source, dest))
        return Path(shutil.copy2(source, dest))

    # -- delete (permission-gated) ------------------------------------------
    def delete(self, path, permission_manager=None,
               confirmed: bool = False) -> ActionResult:
        """Delete a file (or empty dir) inside root.

        Without confirmation (or a standing grant via
        *permission_manager*) returns NEEDS_CONFIRMATION and deletes
        nothing.  Traversal outside root raises ValueError first.
        """
        target = self._resolve(path)
        if permission_manager is not None:
            decision = permission_manager.check("file_delete",
                                                confirmed=confirmed)
            if not decision.ok:
                return decision
        elif not confirmed:
            return ActionResult(
                Status.NEEDS_CONFIRMATION,
                "Deleting a file needs explicit confirmation",
                step="file_delete")
        if target == self.root:
            return ActionResult(Status.DENIED,
                                "Refusing to delete the file root",
                                step="file_delete")
        if not target.exists():
            return ActionResult(Status.ERROR,
                                f"No such file: {path}", step="file_delete")
        try:
            if target.is_dir():
                target.rmdir()  # empty dirs only; never recursive
            else:
                target.unlink()
        except OSError as exc:
            return ActionResult(Status.ERROR, str(exc), step="file_delete")
        return ActionResult(Status.OK, f"Deleted {path}",
                            data={"path": str(target)}, step="file_delete")

    # -- search ---------------------------------------------------------------
    def search(self, query: str) -> list[str]:
        """Root-relative POSIX paths whose name/path contains *query*."""
        needle = str(query).lower()
        hits = []
        for entry in sorted(self.root.rglob("*")):
            rel = entry.relative_to(self.root).as_posix()
            if needle in rel.lower():
                hits.append(rel)
        return hits
