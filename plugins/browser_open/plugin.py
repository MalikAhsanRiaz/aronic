import ipaddress, re, webbrowser
from urllib.parse import urlparse

def _private_host(host):
    """Local/LAN/metadata host ki har shakal: 2130706433, 0x7f000001,
    0177.0.0.1, ::ffff:127.0.0.1, foo.localhost sab band."""
    h = str(host or "").strip().lower().rstrip(".")
    if not h or h == "localhost" or h.endswith(
            (".localhost", ".local", ".internal", ".home.arpa")):
        return True
    try:
        ip = ipaddress.ip_address(h)
    except ValueError:
        # Sirf number/hex host ko resolver IP samajh sakta hai.
        return bool(re.fullmatch(r"(0x[0-9a-f]+|\d+)(\.(0x[0-9a-f]+|\d+))*", h))
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return not ip.is_global

class P:
 def __init__(self,c=None): pass
 def open_url(self,url=""):
  url=str(url)
  # Space/quote/control wala URL browser command mein ghus sakta tha.
  if re.search(r"[\s\"'<>\\\x00-\x1f\x7f]", url):
   return {"ok":False,"error":"URL saaf nahi hai"}
  u=urlparse(url)
  if u.scheme not in ("https","http") or not u.hostname:
   return {"ok":False,"error":"http/https URL chahiye"}
  if _private_host(u.hostname):
   return {"ok":False,"error":"local/LAN URL allowed nahi"}
  return {"ok":bool(webbrowser.open(url)),"url":url}
 def health(self): return {"ok":True,"plugin":"browser_open"}
def create_plugin(c=None): return P(c)
