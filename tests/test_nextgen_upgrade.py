"""Ultimate Master Upgrade (build 2026-12-24-agent29).

Central plugin gate, DNS-rebinding pinning, 3D dynamic port,
trust tier settings, performance metrics, premium UI rules.
"""
import io
import json
import os
import socket
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


class NetguardTests(unittest.TestCase):
    def test_private_resolution_rejected(self):
        from aronic_core.netguard import resolve_public_ips
        def resolver(host, port, proto=0):
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "",
                     ("10.0.0.5", port))]
        with self.assertRaises(ValueError):
            resolve_public_ips("evil.example", 443, resolver=resolver)

    def test_mixed_public_private_rejected(self):
        from aronic_core.netguard import resolve_public_ips
        def resolver(host, port, proto=0):
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "",
                     ("93.184.216.34", port)),
                    (socket.AF_INET, socket.SOCK_STREAM, 6, "",
                     ("127.0.0.1", port))]
        with self.assertRaises(ValueError):
            resolve_public_ips("evil.example", 443, resolver=resolver)

    def test_pinned_to_validated_ip(self):
        from aronic_core.netguard import pinned_request
        seen = {}
        class FakeSock(io.BytesIO):
            def makefile(self, mode, buffering=None, **kw):
                return io.BytesIO(
                    b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}")
            def sendall(self, data):
                seen["request"] = data
            def close(self):
                pass
        def resolver(host, port, proto=0):
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "",
                     ("93.184.216.34", port))]
        def connector(ip, port, timeout):
            seen["ip"] = ip
            return FakeSock()
        status, _h, body = pinned_request(
            "GET", "http://example.com/x", resolver=resolver,
            connector=connector)
        self.assertEqual(status, 200)
        self.assertEqual(body, b"{}")
        self.assertEqual(seen["ip"], "93.184.216.34")
        self.assertIn(b"Host: example.com", seen["request"])


class PluginGateTests(unittest.TestCase):
    def _manager(self, tmp):
        from aronic_core.plugin_loader import PluginManager
        folder = Path(tmp) / "demo_plugin"
        folder.mkdir()
        (folder / "plugin.json").write_text(json.dumps({
            "name": "demo_plugin", "version": "1.0.0", "api_version": 1,
            "entry": "plugin.py", "actions": ["greet"],
            "permissions": ["files.read"]}), encoding="utf-8")
        (folder / "plugin.py").write_text(
            "class P:\n def greet(self, who='x'):\n"
            "  return {'hi': who}\n"
            "def create_plugin(c=None): return P()\n", encoding="utf-8")
        mgr = PluginManager(tmp)
        mgr.discover()
        return mgr

    def test_direct_invoke_bypass_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            mgr = self._manager(tmp)
            with self.assertRaises(PermissionError):
                mgr.invoke("demo_plugin", "greet", who="Malik")
            from aronic_core.ultimate import invoke_plugin_isolated
            with self.assertRaises(PermissionError):
                invoke_plugin_isolated(
                    mgr, "demo_plugin", "greet", {"who": "Malik"})

    def test_approved_and_token_single_use(self):
        with tempfile.TemporaryDirectory() as tmp:
            mgr = self._manager(tmp)
            out = mgr.invoke("demo_plugin", "greet", approved=True,
                             who="Malik")
            self.assertEqual(out, {"hi": "Malik"})
            from aronic_core.ultimate import ApprovalManager
            approvals = ApprovalManager()
            bound = {"plugin": "demo_plugin", "action": "greet",
                     "args": {"who": "A"}, "permissions": ["files.read"]}
            req = approvals.request("plugin_invoke", bound)
            approvals.approve(req["token"])
            out = mgr.invoke("demo_plugin", "greet", who="A",
                             approval_token=req["token"],
                             approvals=approvals)
            self.assertEqual(out, {"hi": "A"})
            # Replay: wahi token dobara nahi chalega.
            with self.assertRaises(PermissionError):
                mgr.invoke("demo_plugin", "greet", who="A",
                           approval_token=req["token"],
                           approvals=approvals)
            # Args badle to token bandha hua nahi chalega.
            req2 = approvals.request("plugin_invoke", bound)
            approvals.approve(req2["token"])
            with self.assertRaises(PermissionError):
                mgr.invoke("demo_plugin", "greet", who="B",
                           approval_token=req2["token"],
                           approvals=approvals)


class PortAndRuntimeTests(unittest.TestCase):
    def test_3d_discovery_uses_probe(self):
        import aronic_3d
        url = aronic_3d.discover_base_url(
            probe=lambda u: u.endswith(":8767"))
        self.assertEqual(url, "http://127.0.0.1:8767")
        url = aronic_3d.discover_base_url(probe=lambda u: False)
        self.assertEqual(url, "http://127.0.0.1:8765")

    def test_runtime_file_written(self):
        import aronic
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "runtime.json")
            old = os.environ.get("ARONIC_RUNTIME_FILE")
            os.environ["ARONIC_RUNTIME_FILE"] = path
            try:
                server = aronic.make_server(0)
                try:
                    data = json.loads(Path(path).read_text("utf-8"))
                    self.assertEqual(
                        data["port"], server.server_address[1])
                    self.assertEqual(data["build"], aronic.BUILD_ID)
                finally:
                    server.server_close()
            finally:
                if old is None:
                    os.environ.pop("ARONIC_RUNTIME_FILE", None)
                else:
                    os.environ["ARONIC_RUNTIME_FILE"] = old


class SettingsPerformanceUiTests(unittest.TestCase):
    def test_trust_tier_settable_fail_closed(self):
        from aronic_core.permissions import PermissionManager
        perms = PermissionManager()
        self.assertEqual(perms.set_trust_tier("power-user"),
                         "power-user")
        self.assertEqual(perms.set_trust_tier("bogus"), "read-only")

    def test_performance_fields_honest(self):
        from aronic_core.nextgen import system_metrics
        m = system_metrics(str(ROOT))
        self.assertIn("threads", m)
        self.assertIn("process_memory_mb", m)
        self.assertIsNone(m["gpu"])  # naapa nahi jata, fake nahi

    def test_premium_ui_rules(self):
        html = read("index.html")
        for needle in ("2026-12-24-agent29", "agent29 premium",
                       "minmax(0,1fr) 330px", "width:min(100%,620px)",
                       'data-core-state="executing"',
                       'data-core-state="interrupted"',
                       "CORE_STATES", "overflow:visible"):
            self.assertIn(needle, html)
        self.assertIn("Aronic", html)


if __name__ == "__main__":
    unittest.main()
