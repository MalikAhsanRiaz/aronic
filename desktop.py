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

import aronic

HERE = os.path.dirname(os.path.abspath(__file__))
WINDOW_TITLE = "ARONIC AI"
WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 800

try:
    import webview
except ImportError:  # pywebview na ho to saaf message, crash nahi
    webview = None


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
    try:
        server = aronic.make_server(aronic.DEFAULT_PORT,
                                    directory=directory, lan=lan)
    except OSError:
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
        webview.start()
    finally:
        server.shutdown()
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
