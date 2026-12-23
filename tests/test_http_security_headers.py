"""Regression tests for ARONIC HTTP response hardening."""
import threading
import urllib.request

import aronic


def test_api_responses_include_security_headers_and_no_store():
    server = aronic.make_server(0, lan=False)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = "http://127.0.0.1:%d/api/status" % server.server_address[1]
        with urllib.request.urlopen(url, timeout=5) as response:
            headers = response.headers
            assert response.status == 200
            assert headers["X-Content-Type-Options"] == "nosniff"
            assert headers["X-Frame-Options"] == "DENY"
            assert headers["Referrer-Policy"] == "no-referrer"
            assert headers["Cross-Origin-Resource-Policy"] == "same-origin"
            assert headers["Cache-Control"] == "no-store"
            assert "Python" not in headers.get("Server", "")
    finally:
        server.shutdown()
        server.server_close()


def test_static_dashboard_gets_browser_security_headers():
    server = aronic.make_server(0, lan=False)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = "http://127.0.0.1:%d/" % server.server_address[1]
        with urllib.request.urlopen(url, timeout=5) as response:
            headers = response.headers
            assert response.status == 200
            assert headers["X-Content-Type-Options"] == "nosniff"
            assert headers["X-Frame-Options"] == "DENY"
            assert headers["Referrer-Policy"] == "no-referrer"
            assert headers["Cross-Origin-Resource-Policy"] == "same-origin"
            assert headers.get("Cache-Control") != "no-store"
    finally:
        server.shutdown()
        server.server_close()
