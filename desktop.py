#!/usr/bin/env python3
"""ARONIC AI desktop app — apni native window, browser nahi.

Ye file ARONIC ko ek asal desktop app ki tarah kholti hai: peeche
wahi local server chalta hai jo aronic.py chalata hai (index.html +
Asad/Uzma neural voice endpoint), lekin samne Chrome/Edge ki jagah
ARONIC ki apni window khulti hai (pywebview, Windows par Edge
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

import aronic

HERE = os.path.dirname(os.path.abspath(__file__))
WINDOW_TITLE = "ARONIC AI"
WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 800

try:
    import webview
except ImportError:  # pywebview na ho to saaf message, crash nahi
    webview = None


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
    for attempt in range(6):
        try:
            server = aronic.make_server(aronic.DEFAULT_PORT,
                                        directory=directory, lan=lan)
            break
        except OSError:
            if attempt < 5:
                time.sleep(1)
    if server is None:
        port = aronic.find_free_port(aronic.DEFAULT_PORT + 1)
        server = aronic.make_server(port, directory=directory, lan=lan)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    aronic.preload_ollama_async()  # local model garam, pehla jawab fori
    return server, "http://127.0.0.1:%d/" % server.server_address[1]


def main():
    if webview is None:
        print("ARONIC desktop app ke liye pywebview chahiye.")
        print("Pehle ye chalao:  pip install pywebview")
        print("Ya browser wala tareeqa istemal karo:  python aronic.py")
        return 1

    if not os.path.isfile(os.path.join(resource_dir(), "index.html")):
        print("index.html nahi mila — desktop.py ko ARONIC folder mein rakho.")
        return 1

    server, url = start_server(lan="--lan" in sys.argv)
    try:
        webview.create_window(
            WINDOW_TITLE,
            url,
            width=WINDOW_WIDTH,
            height=WINDOW_HEIGHT,
            min_size=(900, 600),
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
