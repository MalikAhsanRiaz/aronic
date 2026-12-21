#!/usr/bin/env python3
"""ARONIC AI launcher.

Serves index.html on your own computer and opens it in the browser.
The AI brain is Ollama running locally; without Ollama, ARONIC still
opens in demo mode with voice, memory and Guardian tools working.
"""

import argparse
import functools
import http.server
import os
import socket
import sys
import threading
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_PORT = 8765


def find_free_port(start=DEFAULT_PORT):
    """Return the first free TCP port at or after ``start``."""
    for port in range(start, start + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise RuntimeError("No free port found near %d" % start)


def make_server(port, directory=HERE):
    handler = functools.partial(
        http.server.SimpleHTTPRequestHandler, directory=directory
    )
    return http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run ARONIC AI locally")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT,
                        help="port to serve on (default: %(default)s)")
    parser.add_argument("--no-browser", action="store_true",
                        help="do not open the browser automatically")
    args = parser.parse_args(argv)

    index = os.path.join(HERE, "index.html")
    if not os.path.isfile(index):
        print("index.html not found next to aronic.py — keep both files together.")
        return 1

    port = args.port
    try:
        server = make_server(port)
    except OSError:
        port = find_free_port(args.port + 1)
        server = make_server(port)

    url = "http://127.0.0.1:%d/" % port
    print("ARONIC AI is running at", url)
    print("For the real brain, keep Ollama running (ollama serve) with a model pulled.")
    print("Press Ctrl+C to stop.")

    if not args.no_browser:
        threading.Timer(0.6, webbrowser.open, args=(url,)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nARONIC band ho gaya. Allah Hafiz.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
