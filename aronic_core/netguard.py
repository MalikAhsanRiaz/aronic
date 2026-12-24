"""DNS-rebinding-safe outbound HTTP(S) for Aronic.

Host pehle resolve hota hai, har IP public/global check hota hai, phir
connection usi validated IP par pin hota hai — doosri DNS lookup nahi
hoti, is liye TTL-0 rebinding se private address par nahi ja sakta.
TLS mein SNI aur certificate hostname asal host se verify hota hai.
Redirect yahan follow nahi hota; caller har naye URL ko dobara isi
guard se guzarta hai.
"""
from __future__ import annotations

import http.client
import ipaddress
import socket
import ssl
import urllib.parse


def resolve_public_ips(host, port, resolver=None):
    """Har resolved IP global ho warna ValueError (fail closed)."""
    resolve = resolver or socket.getaddrinfo
    try:
        infos = resolve(host, port, proto=socket.IPPROTO_TCP)
    except (OSError, UnicodeError) as exc:
        raise ValueError("host resolve nahi hua: %s" % exc)
    ips = []
    for info in infos:
        raw = info[4][0]
        ip = ipaddress.ip_address(raw)
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        if not ip.is_global:
            raise ValueError(
                "private/local address par request band hai (SSRF guard)")
        if str(ip) not in ips:
            ips.append(str(ip))
    if not ips:
        raise ValueError("host resolve nahi hua")
    return ips


def pinned_request(method, url, *, headers=None, body=None, timeout=15,
                   max_bytes=2_000_000, resolver=None, connector=None):
    """Validated IP par pinned request. Returns (status, headers, body).

    connector(ip, port, timeout) test seam hai; default asal socket hai.
    """
    parsed = urllib.parse.urlparse(str(url or ""))
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("sirf http/https URL chalega")
    if parsed.username or parsed.password:
        raise ValueError("URL mein credentials allowed nahi")
    host = parsed.hostname
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    ips = resolve_public_ips(host, port, resolver=resolver)
    path = parsed.path or "/"
    if parsed.query:
        path += "?" + parsed.query
    hdrs = dict(headers or {})
    hdrs.setdefault("Host", host if parsed.port is None
                    else "%s:%d" % (host, port))
    hdrs.setdefault("Connection", "close")
    last_exc = None
    for ip in ips:
        try:
            if connector is not None:
                sock = connector(ip, port, timeout)
            else:
                sock = socket.create_connection((ip, port), timeout=timeout)
            if parsed.scheme == "https":
                ctx = ssl.create_default_context()
                sock = ctx.wrap_socket(sock, server_hostname=host)
            conn = http.client.HTTPConnection(host, port, timeout=timeout)
            conn.sock = sock
            try:
                conn.request(method, path, body=body, headers=hdrs)
                resp = conn.getresponse()
                raw = resp.read(max_bytes + 1)
                if len(raw) > max_bytes:
                    raise ValueError("jawab bohat bara hai")
                return resp.status, resp.headers, raw
            finally:
                conn.close()
        except (OSError, http.client.HTTPException) as exc:
            last_exc = exc
            continue
    raise OSError("connection nahi bana: %s" % last_exc)
