"""Server config + local-network security helpers (aronic.py se extraction).

Behavior bilkul wahi hai; aronic.py inhen re-export karta hai taake
purane imports/tests na tooten.
"""
import ipaddress
import secrets
import socket
import urllib.parse

DEFAULT_PORT = 8765


def lan_ip():
    """Is PC ka WiFi/LAN wala IP (mobile URL ke liye)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"


class ServerConfig:
    def __init__(self, lan=False, pin=None, port=DEFAULT_PORT,
                 tls_cert=None, tls_key=None):
        self.lan = bool(lan)
        self.port = port
        self.tls_cert = tls_cert
        self.tls_key = tls_key
        self.tls = bool(tls_cert and tls_key)
        self.pin = pin or (("%06d" % secrets.randbelow(1000000))
                           if self.lan else None)

    def mobile_url(self):
        scheme = "https" if self.tls else "http"
        return "%s://%s:%d/" % (scheme, lan_ip(), self.port)


def check_pin(config, client_ip, supplied):
    """LAN par doosray device ke liye PIN lazmi; apna PC hamesha allowed."""
    if not config.lan:
        return True
    if client_ip in ("127.0.0.1", "::1"):
        return True
    return bool(config.pin) and secrets.compare_digest(
        str(supplied or ""), config.pin)


def qr_svg(url):
    """QR code SVG bytes, ya None agar qrcode package nahi hai."""
    try:
        import io
        import qrcode
        import qrcode.image.svg
        img = qrcode.make(url, image_factory=qrcode.image.svg.SvgImage)
        buf = io.BytesIO()
        img.save(buf)
        return buf.getvalue()
    except Exception:
        return None


def _host_allowed(host_header, lan):
    """DNS-rebinding / CSRF rokna: koi website Malik ke browser se
    127.0.0.1:8765 par action/settings-backup na mangwa sake.
    Sirf localhost, aur LAN mode mein private IP / .local / apna
    PC naam (bina dot) / Tailscale naam chalega."""
    host = (host_header or "").strip().lower()
    if not host:
        return False
    if host.startswith("["):
        host = host[1:].split("]")[0]
    else:
        host = host.rsplit(":", 1)[0] if ":" in host else host
    host = host.rstrip(".")
    if host in ("localhost", "::1") or host.startswith("127."):
        return True
    if not lan:
        return False
    if "." not in host or host.endswith(".local") or \
            host.endswith(".ts.net"):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return bool(ip.is_private or ip.is_link_local or
                    ip.is_loopback)
    except ValueError:
        return False


def _origin_allowed(origin, host_header, client_ip):
    """Origin check — CSRF band, lekin apni app kabhi na rukay.

    Desktop WebView kabhi Origin: null bhejta hai aur page
    localhost par ho to fetch 127.0.0.1 se bhi aa sakta hai —
    pehle ye dono 403 ho jate thay aur koi action chalta hi
    nahi tha. Asal website (https://...) ka Origin ab bhi band
    hai, chahe client loopback hi kyun na ho.
    """
    origin = (origin or "").strip().lower()
    if not origin:
        return True
    host = (host_header or "").strip().lower()
    if origin in ("null", "file://"):
        return client_ip in ("127.0.0.1", "::1")
    netloc = urllib.parse.urlparse(origin).netloc.lower()
    if netloc == host:
        return True
    def loopback(value):
        name = value.rsplit(":", 1)[0] if ":" in value else value
        return name in ("localhost", "127.0.0.1", "[::1]", "::1")
    def port(value):
        return value.rsplit(":", 1)[1] if ":" in value else ""
    return loopback(netloc) and loopback(host) and \
        port(netloc) == port(host)



