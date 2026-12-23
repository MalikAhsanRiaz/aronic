#!/usr/bin/env python3
"""ARONIC AI desktop app — apni native window, browser nahi.

Ye file ARONIC AI ko ek asal desktop app ki tarah kholti hai: peeche
wahi local server chalta hai jo aronic.py chalata hai (index.html +
Asad/Uzma neural voice endpoint), lekin samne Chrome/Edge ki jagah
ARONIC AI ki apni window khulti hai (pywebview, Windows par Edge
WebView2 engine istemal karta hai).

Chalana:
    pip install pywebview edge-tts
    python desktop.py

Windows par ARONIC.exe banana ho to BUILD-APP.bat chalao — wo
PyInstaller se dist/ARONIC.exe bana dega, phir Python ki bhi
zaroorat nahi rahegi.
"""

import os
import sys
import threading
import time
import urllib.request

import aronic

HERE = os.path.dirname(os.path.abspath(__file__))
WINDOW_TITLE = "ARONIC AI"
WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 800

def _set_dpi_awareness():
    """DPI scaling (125%/150%) par visual click sahi jagah lagein.

    Ye window bannay se PEHLE karna lazmi hai — pehle ye sirf
    pyautogui import ke waqt hota tha, tab tak WebView2 process ki
    DPI setting pakki kar chuka hota tha aur call khamoshi se fail
    ho jati thi, phir coordinates screen se nahi milte thay.
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


_set_dpi_awareness()

try:
    import webview
except ImportError:  # pywebview na ho to saaf message, crash nahi
    webview = None


def window_size(work_area=None):
    """Window ka size screen ke andar fit karke do.

    14-inch laptop 1366x768 hota hai, aur 1920x1080 par 150%
    scaling se asal jagah 1280x720 reh jati hai — 1280x800 wali
    window dono par neeche se kat jati thi, buttons taskbar ke
    peeche chale jate thay. Ab kaam wali jagah (taskbar nikaal kar)
    dekh kar size utna hi rakhta hai jitna screen par aye.
    """
    if work_area is None and sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes
            rect = wintypes.RECT()
            # SPI_GETWORKAREA = 48, taskbar nikaal kar wali jagah
            if ctypes.windll.user32.SystemParametersInfoW(
                    48, 0, ctypes.byref(rect), 0):
                work_area = (rect.right - rect.left,
                             rect.bottom - rect.top)
        except Exception:
            work_area = None
    if not work_area:
        return WINDOW_WIDTH, WINDOW_HEIGHT
    width = min(WINDOW_WIDTH, max(900, work_area[0] - 24))
    height = min(WINDOW_HEIGHT, max(560, work_area[1] - 24))
    return width, height


def check_visual():
    """Exe ke andar visual hissa (pyautogui waghera) hai ya nahi.

    BUILD-APP.bat build ke baad ye chala kar pakka karta hai ke
    PyInstaller ne pyautogui aur uske saathi package bundle kiye
    hain — pehle ye sirf build walay Python mein check hota tha,
    exe ke andar hissa ghayab ho to pata hi nahi chalta tha aur
    WhatsApp/YouTube wala kaam khamoshi se fail hota tha.
    """
    try:
        import pyautogui
        import pygetwindow  # noqa: F401
        import pyperclip  # noqa: F401
        from PIL import Image  # noqa: F401
        print("Visual hissa tayyar hai:", pyautogui.size())
        return 0
    except Exception as exc:
        print("Visual hissa nahi mila:", exc)
        return 1


def storage_path():
    """Settings kahan save hon — Gemini keys, memory, awaz, reminders
    sab page ke localStorage mein hain, is liye ye folder app band
    honay ke baad bhi rehna chahiye. Windows par %APPDATA%\\ARONIC AI,
    baqi jagah ~/.aronic-ai. CLEAN-OLD.bat isay haath nahi lagata."""
    appdata = os.environ.get("APPDATA")
    if appdata:
        base = os.path.join(appdata, "ARONIC AI")
    else:
        base = os.path.join(os.path.expanduser("~"), ".aronic-ai")
    path = os.path.join(base, "webview")
    os.makedirs(path, exist_ok=True)
    return path


def resource_dir():
    """index.html kahan hai — normal run mein yahi folder, PyInstaller
    --onefile exe mein temporary _MEIPASS folder."""
    return getattr(sys, "_MEIPASS", HERE)


def _aronic_already_on_port(port):
    """Us port par pehle se ARONIC AI chal raha hai? Ho to 5 second
    intezar kiye baghair doosra port lo (purani app band nahi
    hogi, ye sirf waqt bachata hai)."""
    try:
        with urllib.request.urlopen(
                "http://127.0.0.1:%d/api/status" % port,
                timeout=1) as res:
            return b'"actions"' in res.read(4096)
    except Exception:
        return False


def start_server(lan=False):
    """Local server ek background thread mein chalao.

    Wapis (server, url) milta hai. Port 8765 busy ho to agla khaali
    port khud dhoond leta hai, bilkul browser wale launcher ki tarah.
    lan=True ho to mobile remote bhi on ho jata hai (PIN ke saath,
    URL/PIN app ke Mobile Remote khane mein dikhta hai).
    """
    directory = resource_dir()
    server = None
    # Settings localStorage mein hain aur wo port ke saath bandhi hoti
    # hain — port badal jaye to keys/settings ghayab lagti hain. Is
    # liye pehle wahi port dobara try karo (purani app band ho rahi ho
    # sakti hai), aakhir mein hi doosra port lo.
    attempts = 1 if _aronic_already_on_port(aronic.DEFAULT_PORT) else 6
    for attempt in range(attempts):
        try:
            server = aronic.make_server(aronic.DEFAULT_PORT,
                                        directory=directory, lan=lan)
            break
        except OSError:
            if attempt < attempts - 1:
                time.sleep(1)
    if server is None:
        port = aronic.find_free_port(aronic.DEFAULT_PORT + 1)
        server = aronic.make_server(port, directory=directory, lan=lan)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    aronic.preload_ollama_async()  # local model garam, pehla jawab fori
    aronic.warm_caches_async()  # app/profile scan pehle se tayyar
    return server, ("http://127.0.0.1:%d/?v=%s"
                    % (server.server_address[1], aronic.BUILD_ID))


def check_ui():
    """Bundle ke andar nayi UI hai ya nahi — build marker check."""
    try:
        with open(os.path.join(resource_dir(), "index.html"),
                  encoding="utf-8") as fh:
            html = fh.read()
    except Exception as exc:
        print("UI nahi mili:", exc); return 1
    if aronic.BUILD_ID in html and "build-marker" in html:
        print("UI build tayyar hai:", aronic.BUILD_ID); return 0
    print("Purani UI bundle mein hai, build marker nahi mila."); return 1


def main():
    if "--check-ui" in sys.argv:
        return check_ui()
    if "--check-visual" in sys.argv:
        return check_visual()
    if webview is None:
        print("ARONIC AI desktop app ke liye pywebview chahiye.")
        print("Pehle ye chalao:  pip install pywebview")
        print("Ya browser wala tareeqa istemal karo:  python aronic.py")
        return 1

    if not os.path.isfile(os.path.join(resource_dir(), "index.html")):
        print("index.html nahi mila — desktop.py ko ARONIC AI folder mein rakho.")
        return 1

    server, url = start_server(lan="--lan" in sys.argv)
    try:
        width, height = window_size()
        webview.create_window(
            WINDOW_TITLE,
            url,
            width=width,
            height=height,
            min_size=(min(900, width), min(600, height)),
        )
        # private_mode=False zaroori hai: pywebview ka default private
        # mode har band honay par localStorage saaf kar deta hai, yani
        # Gemini keys, memory aur settings har dafa dobara dalni parti.
        webview.start(private_mode=False, storage_path=storage_path())
    finally:
        server.shutdown()
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
