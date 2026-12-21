#!/usr/bin/env python3
"""ARONIC AI launcher.

Serves index.html on your own computer and opens it in the browser.
The AI brain is Ollama running locally; without Ollama, ARONIC still
opens in demo mode with voice, memory and Guardian tools working.

Human-like voice: POST /api/speak {"text": "...", "voice": "..."}
uses edge-tts neural Urdu voices (Asad male / Uzma female) and
returns MP3 audio. That needs internet and the edge-tts package;
without either, the endpoint answers 501 and the page falls back
to the browser's built-in voice.
"""

import argparse
import asyncio
import functools
import http.server
import json
import os
import socket
import sys
import threading
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_PORT = 8765

# Neural voices ARONIC offers. Anything else is refused, so the
# endpoint can never be used as a general text-to-speech proxy.
NEURAL_VOICES = {
    "ur-PK-AsadNeural": "Asad (male)",
    "ur-PK-UzmaNeural": "Uzma (female)",
}
DEFAULT_VOICE = "ur-PK-AsadNeural"
MAX_SPEAK_CHARS = 1200


def synthesize(text, voice=DEFAULT_VOICE):
    """Return MP3 bytes for ``text`` in a neural voice.

    Raises ImportError when edge-tts is not installed, ValueError
    for an unknown voice or empty text.
    """
    if voice not in NEURAL_VOICES:
        raise ValueError("unknown voice: %s" % voice)
    text = (text or "").strip()[:MAX_SPEAK_CHARS]
    if not text:
        raise ValueError("empty text")
    import edge_tts  # optional dependency; ImportError -> 501

    async def _collect():
        chunks = []
        communicate = edge_tts.Communicate(text, voice)
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                chunks.append(chunk["data"])
        return b"".join(chunks)

    return asyncio.run(_collect())


class AronicHandler(http.server.SimpleHTTPRequestHandler):
    """Static files plus the neural-voice endpoint."""

    def _send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path.split("?")[0] != "/api/speak":
            self._send_json(404, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > 65536:
            self._send_json(400, {"error": "bad request body"})
            return
        try:
            data = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self._send_json(400, {"error": "body must be JSON"})
            return
        text = str(data.get("text") or "")
        voice = str(data.get("voice") or DEFAULT_VOICE)
        try:
            audio = synthesize(text, voice)
        except ImportError:
            self._send_json(501, {
                "error": "edge-tts not installed",
                "hint": "pip install edge-tts",
            })
            return
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
            return
        except Exception as exc:  # network down, service error, ...
            self._send_json(502, {"error": "neural voice failed: %s" % exc})
            return
        if not audio:
            self._send_json(502, {"error": "neural voice returned no audio"})
            return
        self.send_response(200)
        self.send_header("Content-Type", "audio/mpeg")
        self.send_header("Content-Length", str(len(audio)))
        self.end_headers()
        self.wfile.write(audio)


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
    handler = functools.partial(AronicHandler, directory=directory)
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
