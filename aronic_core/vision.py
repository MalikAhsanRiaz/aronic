"""Vision: semantic UI-element finding, OCR/screenshot adapters, verify.

Elements come from UIA, OCR or template matching (see
:class:`~aronic_core.models.UIElement`); finding is by meaning (name/text/
role), not fixed coordinates.  Screenshot/OCR backends are optional and
lazy: without pyautogui/pytesseract (or an injected fake) the adapters
report NOT_AVAILABLE instead of pretending to see the screen.
"""
from __future__ import annotations

import importlib.util
from typing import Any, Iterable, Optional

from .models import ActionResult, Status, UIElement


def _field(element: Any, name: str, default: Any = "") -> Any:
    if isinstance(element, dict):
        return element.get(name, default)
    return getattr(element, name, default)


def _score(element: Any, query: str) -> float:
    name = str(_field(element, "name") or "").strip().lower()
    text = str(_field(element, "text") or "").strip().lower()
    q = query.strip().lower()
    if not q:
        return 0.0
    if name == q:
        score = 100.0
    elif text == q:
        score = 95.0
    elif q in name:
        score = 80.0
    elif q in text:
        score = 75.0
    else:
        q_tokens = set(q.split())
        hay_tokens = set(name.split()) | set(text.split())
        overlap = len(q_tokens & hay_tokens)
        if not overlap:
            return 0.0
        score = 60.0 * overlap / max(len(q_tokens), 1)
    if not _field(element, "enabled", True):
        score -= 50.0  # disabled elements are deprioritised, not hidden
    return score


def find_element(elements: Iterable[Any], query: str,
                 role: Optional[str] = None) -> Optional[Any]:
    """Best semantic match for ``query`` among ``elements``, or None.

    Scoring: exact name > exact text > substring in name > substring in
    text > token overlap.  ``role`` (button/input/link/...) filters hard:
    if given and nothing has that role, the answer is None.  Disabled
    elements are deprioritised below enabled partial matches.
    """
    if not (query or "").strip():
        return None
    best, best_score = None, 0.0
    for element in elements or []:
        if role and str(_field(element, "role") or "").lower() \
                != role.strip().lower():
            continue
        score = _score(element, query)
        if score > best_score:
            best, best_score = element, score
    return best


def elements_from_ocr(words: Any) -> list[UIElement]:
    """Build UIElements from pytesseract-style OCR output.

    Accepts either ``image_to_data`` output (dict of parallel lists:
    ``text``/``left``/``top``/``width``/``height``/``conf``) or a list of
    per-word dicts with those keys.  Empty words and structural rows
    (``conf`` < 0) are skipped.
    """
    rows: list[dict[str, Any]] = []
    if isinstance(words, dict):
        texts = words.get("text") or []
        for i in range(len(texts)):
            rows.append({key: (values[i] if isinstance(values, (list, tuple))
                               and i < len(values) else None)
                         for key, values in words.items()})
    elif words:
        rows = [dict(w) for w in words if isinstance(w, dict)]

    elements: list[UIElement] = []
    for row in rows:
        text = str(row.get("text") or "").strip()
        if not text:
            continue
        try:
            conf = float(row.get("conf", 100))
        except (TypeError, ValueError):
            conf = 100.0
        if conf < 0:
            continue
        bounds = None
        try:
            bounds = (int(row["left"]), int(row["top"]),
                      int(row["width"]), int(row["height"]))
        except (KeyError, TypeError, ValueError):
            bounds = None
        elements.append(UIElement(name=text, role="text", text=text,
                                  bounds=bounds, source="ocr",
                                  enabled=True))
    return elements


class ScreenshotAdapter:
    """Capture the screen via an injected gui or real pyautogui."""

    def __init__(self, gui: Any = None, use_pyautogui: bool = True):
        self.gui = gui
        self.use_pyautogui = use_pyautogui

    def availability(self) -> bool:
        return self.gui is not None or (
            self.use_pyautogui
            and importlib.util.find_spec("pyautogui") is not None)

    def capture(self, path: str) -> ActionResult:
        gui = self.gui
        if gui is None and self.use_pyautogui:
            try:
                import pyautogui  # lazy, GUI systems only
                gui = pyautogui
            except Exception:
                gui = None
        if gui is None or not callable(getattr(gui, "screenshot", None)):
            return ActionResult(
                Status.NOT_AVAILABLE,
                "Screenshot needs pyautogui (GUI automation), which is "
                "not available on this system; nothing was captured.",
                {"path": path})
        try:
            outcome = gui.screenshot(path)
        except Exception as exc:
            return ActionResult(Status.ERROR,
                                f"Screenshot failed: {exc}", {"path": path})
        return ActionResult(Status.OK, f"Screenshot saved to {path}",
                            {"path": str(outcome or path)})


class OCRAdapter:
    """Read text from an image via an injected engine or pytesseract.

    ``engine`` may be a callable ``(image_path) -> str`` or an object
    with ``image_to_string`` (pytesseract-shaped).
    """

    def __init__(self, engine: Any = None, use_pytesseract: bool = True):
        self.engine = engine
        self.use_pytesseract = use_pytesseract

    def availability(self) -> bool:
        return self.engine is not None or (
            self.use_pytesseract
            and importlib.util.find_spec("pytesseract") is not None)

    def read_text(self, image_path: str) -> ActionResult:
        if self.engine is not None:
            fn = getattr(self.engine, "image_to_string", self.engine)
            try:
                text = fn(image_path)
            except Exception as exc:
                return ActionResult(Status.ERROR,
                                    f"OCR failed: {exc}",
                                    {"path": image_path})
            return ActionResult(Status.OK, "Text read from image",
                                {"path": image_path,
                                 "text": str(text or "")})
        if not self.use_pytesseract \
                or importlib.util.find_spec("pytesseract") is None:
            return ActionResult(
                Status.NOT_AVAILABLE,
                "OCR needs pytesseract (+ the Tesseract binary), which "
                "is not available on this system; no text was read. "
                "Install with: pip install pytesseract",
                {"path": image_path})
        try:
            import pytesseract  # type: ignore
            from PIL import Image  # type: ignore
            text = pytesseract.image_to_string(Image.open(image_path))
        except Exception as exc:
            return ActionResult(Status.ERROR, f"OCR failed: {exc}",
                                {"path": image_path})
        return ActionResult(Status.OK, "Text read from image",
                            {"path": image_path, "text": text})


def verify_after_action(expected_text: str,
                        screen_text: Optional[str] = None,
                        elements: Optional[Iterable[Any]] = None
                        ) -> ActionResult:
    """Check ``expected_text`` is visible after an action.

    OK when found (case-insensitive) in ``screen_text`` or in any
    element's name/text; ERROR when it is not found, or when there is
    nothing to verify against (verification is never assumed).
    """
    expected = (expected_text or "").strip()
    if not expected:
        return ActionResult(Status.ERROR,
                            "Nothing to verify: expected_text is empty")
    if screen_text is None and not elements:
        return ActionResult(
            Status.ERROR,
            f"Cannot verify {expected!r}: no screen text or elements "
            "were provided, so success is not assumed.",
            {"expected": expected, "found": False})
    needle = expected.lower()
    if screen_text and needle in screen_text.lower():
        return ActionResult(Status.OK,
                            f"Verified: {expected!r} is on screen",
                            {"expected": expected, "found": True})
    for element in elements or []:
        haystack = (f"{_field(element, 'name')} "
                    f"{_field(element, 'text')}").lower()
        if needle in haystack:
            return ActionResult(Status.OK,
                                f"Verified: {expected!r} is on screen",
                                {"expected": expected, "found": True})
    return ActionResult(
        Status.ERROR,
        f"Verification failed: {expected!r} was not found on screen",
        {"expected": expected, "found": False})
