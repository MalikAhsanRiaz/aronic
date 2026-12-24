"""Aronic optional 3D mode (Ursina) — Malik ke diye hue HUD code par mabni.

Ye sirf ek optional 3D front-end hai: asal app web UI (index.html) hi hai.
Card click karne par browser mein Aronic ka wahi view khulta hai,
aur status /api/status se asal
data leta hai — server band ho to saaf "offline" likhta hai, fake number nahi.

Chalana:
    pip install ursina
    python aronic_3d.py            (pehle START-ARONIC.bat se server chalao)
Ursina na ho to ye file saaf message de kar band ho jati hai, crash nahi.
"""
import json
import math
import os
import sys
import threading
import urllib.request
import webbrowser


def _runtime_candidates():
    """Port dhoondne ki tartib: --port, env, runtime.json, probe."""
    ports = []
    argv = sys.argv[1:]
    for i, arg in enumerate(argv):
        if arg == "--port" and i + 1 < len(argv):
            ports.append(argv[i + 1])
        elif arg.startswith("--port="):
            ports.append(arg.split("=", 1)[1])
    if os.environ.get("ARONIC_PORT"):
        ports.append(os.environ["ARONIC_PORT"])
    runtime = os.environ.get("ARONIC_RUNTIME_FILE")
    if not runtime:
        appdata = os.environ.get("APPDATA")
        base = os.path.join(appdata, "ARONIC AI") if appdata else \
            os.path.join(os.path.expanduser("~"), ".aronic-ai")
        runtime = os.path.join(base, "runtime.json")
    try:
        with open(runtime, encoding="utf-8") as fh:
            ports.append(json.load(fh).get("port"))
    except Exception:
        pass
    ports.extend(range(8765, 8775))
    seen, out = set(), []
    for port in ports:
        try:
            port = int(port)
        except (TypeError, ValueError):
            continue
        if 1 <= port <= 65535 and port not in seen:
            seen.add(port)
            out.append(port)
    return out


def discover_base_url(probe=None):
    """Chalta hua Aronic server dhoondo; na mile to default port."""
    for port in _runtime_candidates():
        url = "http://127.0.0.1:%d" % port
        try:
            if probe is not None:
                ok = probe(url)
            else:
                with urllib.request.urlopen(
                        url + "/api/status", timeout=0.6) as resp:
                    ok = b'"build"' in resp.read(8192)
        except Exception:
            ok = False
        if ok:
            return url
    return "http://127.0.0.1:8765"


BASE_URL = discover_base_url()
MODULES = [  # (title, view id, icon, px, py)
    ("Chat", "chat", "O", 459, 237),
    ("Voice", "voice", "|", 544, 380),
    ("Vision", "vision", "<>", 502, 558),
    ("Operator", "operator", "++", 565, 739),
    ("Research", "research", "Q", 1373, 225),
    ("Memory", "memory", "{}", 1381, 379),
    ("Guardian", "guardian", "V", 1391, 537),
    ("System", "system", "*", 1357, 739),
]


def view_url(view):
    return "%s/#%s" % (BASE_URL, view)


def fetch_status(timeout=2.0):
    """Asal /api/status; server band ho to None (fake data kabhi nahi)."""
    try:
        with urllib.request.urlopen(BASE_URL + "/api/status",
                                    timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))
    except Exception:
        return None


def status_lines(payload):
    if not payload:
        return ["Server: offline", "Pehle START-ARONIC chalao"]
    ollama = payload.get("ollama") or {}
    model = ollama.get("model") or ollama.get("selected") or "model nahi mila"
    return [
        "Build: %s" % payload.get("build", "?"),
        "Model: %s" % model,
        "Whisper: %s" % ("tayyar" if payload.get("whisper_available")
                          else "nahi hai"),
    ]


def fetch_tasks_text():
    """Asal tasks count /api/final/tasks se; na mile to saaf likho."""
    try:
        with urllib.request.urlopen(BASE_URL + "/api/final/tasks",
                                    timeout=2.0) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        items = data if isinstance(data, list) else (
            data.get("tasks") or data.get("items") or [])
        if not items:
            return "Koi task nahi"
        lines = []
        for item in items[:5]:
            title = (item.get("title") or item.get("name") or "task") \
                if isinstance(item, dict) else str(item)
            lines.append("- " + str(title)[:24])
        return "\n".join(lines)
    except Exception:
        return "Tasks nahi mile"


def main():
    try:
        from ursina import (AmbientLight, DirectionalLight, Entity, Text,
                            Ursina, Vec3, camera, color, lerp, mouse, time,
                            window)
    except ImportError:
        print("Ursina installed nahi hai. 3D mode ke liye chalao:")
        print("    pip install ursina")
        print("Baghair is ke Aronic web UI waisa hi chalega (START-ARONIC.bat).")
        return 1

    app = Ursina(title="Aronic - 3D Core", borderless=False)
    window.color = color.rgb(5, 1, 2)
    camera.position = (0, 1.2, -17)
    camera.fov = 45
    camera.rotation_x = 4
    sun = DirectionalLight(shadows=True)
    sun.look_at(Vec3(1, -1, 1))
    AmbientLight(color=color.rgba(90, 15, 18, 255))

    def P(px, py, z=0):
        return Vec3((px - 960) / 80.0, (540 - py) / 80.0, z)

    def S(w_px, h_px, d=0.08):
        return (w_px / 80.0, h_px / 80.0, d)

    # Background monitors (sajawat; koi data claim nahi)
    def make_monitor(px, py, w, h, mode="line"):
        root = Entity(position=P(px, py, 9.0))
        Entity(parent=root, model="cube", scale=S(w + 10, h + 10, 0.06),
               color=color.rgba(255, 40, 40, 140), unlit=True)
        Entity(parent=root, model="cube", scale=S(w, h, 0.1),
               color=color.rgb(10, 2, 3))
        if mode == "line":
            pts = [(-w / 160 + i * (w / 80) / 8, math.sin(i * 1.2) * 0.22,
                    -0.08) for i in range(9)]
            for i in range(len(pts) - 1):
                a, b = Vec3(*pts[i]), Vec3(*pts[i + 1])
                diff = b - a
                Entity(parent=root, model="cube", position=(a + b) / 2,
                       scale=(diff.length(), 0.05, 0.04),
                       rotation_z=math.degrees(math.atan2(diff.y, diff.x)),
                       color=color.rgb(255, 45, 45), unlit=True)
        else:
            for i in range(14):
                bh = 0.18 + abs(math.sin(i * 1.7)) * (h / 110)
                Entity(parent=root, model="cube",
                       position=(-w / 160 + i * (w / 80) / 14,
                                 -h / 160 + bh / 2, -0.08),
                       scale=((w / 80) / 14 * 0.55, bh, 0.04),
                       color=color.rgb(255, 35, 35), unlit=True)

    for args in [(115, 165, 220, 150), (95, 388, 180, 120),
                 (300, 388, 190, 115, "bar"), (1365, 145, 115, 105),
                 (1568, 165, 240, 150, "bar"), (1815, 165, 200, 150),
                 (1540, 355, 170, 110), (1815, 360, 200, 110, "bar")]:
        make_monitor(*args)
    for i in range(-6, 7):
        Entity(model="cube", position=(i * 2.2, -5.8, 4.5),
               scale=(0.03, 0.02, 8.5), color=color.rgba(120, 20, 25, 130))

    # Main HUD board
    hud = Entity(position=P(756, 381, 4.6))
    Entity(parent=hud, model="cube", scale=S(800, 610, 0.08),
           color=color.rgba(22, 5, 8, 220))
    for sx, sy, px, py in [(820, 8, 0, 305), (820, 8, 0, -305),
                           (8, 610, -400, 0), (8, 610, 400, 0)]:
        Entity(parent=hud, model="cube", position=(px / 80, py / 80, -0.06),
               scale=S(sx, sy, 0.06), color=color.rgb(255, 45, 45),
               unlit=True)
    Text(parent=hud, text="ARONIC", position=(-4.3, 3.55, -0.12), scale=2.2,
         color=color.rgb(255, 65, 65), origin=(0, 0))

    def subpanel(px, py, w, h, title):
        p = Entity(parent=hud,
                   position=((px - 756) / 80, (381 - py) / 80, -0.08))
        Entity(parent=p, model="cube", scale=S(w, h, 0.02),
               color=color.rgba(255, 45, 45, 160), unlit=True)
        Entity(parent=p, model="cube", scale=S(w - 6, h - 6, 0.04),
               color=color.rgba(18, 4, 6, 230))
        Text(parent=p, text=title, position=(-w / 170, h / 190, -0.06),
             scale=1.0, color=color.rgb(255, 220, 220))
        return p

    status_panel = subpanel(1043, 204, 166, 92, "Agent Status:")
    status_text = Text(parent=status_panel, text="check kar raha hon...",
                       position=(-0.95, -0.15, -0.06), scale=0.8,
                       color=color.rgb(255, 120, 120))
    info_panel = subpanel(652, 242, 195, 168, "Communication Overview")
    tasks_panel = subpanel(857, 265, 182, 215, "Tasks")
    tasks_text = Text(parent=tasks_panel, text="check kar raha hon...",
                      position=(-0.85, 0.6, -0.06), scale=0.75,
                      color=color.rgb(255, 210, 210))
    ctx_panel = subpanel(1043, 310, 166, 94, "User Context")
    Text(parent=ctx_panel, text="Malik Ahsan\nLocal PC", position=(-0.7, -0.1, -0.06),
         scale=0.8, color=color.rgb(255, 210, 210))
    info_text = Text(parent=info_panel, text="", position=(-1.1, 0.4, -0.06),
                     scale=0.75, color=color.rgb(255, 210, 210))
    banner = Entity(parent=hud, position=(0.35, -1.35, -0.15))
    Entity(parent=banner, model="cube", scale=S(326, 52, 0.02),
           color=color.rgba(255, 45, 45, 150), unlit=True)
    Entity(parent=banner, model="cube", scale=S(316, 44, 0.05),
           color=color.rgb(22, 5, 8))
    Text(parent=banner, text="AI CORE: PERSONAL AGENT",
         position=(0, 0, -0.05), scale=1.05,
         color=color.rgb(255, 230, 230), origin=(0, 0))

    def refresh_status():
        payload = fetch_status()
        lines = status_lines(payload)
        status_text.text = "ACTIVE" if payload else "OFFLINE"
        info_text.text = "\n".join(lines)
        tasks_text.text = fetch_tasks_text() if payload else "Server offline"
        threading.Timer(15.0, refresh_status).start()

    threading.Thread(target=refresh_status, daemon=True).start()

    # Platform + pedestal rings
    plat = Entity(position=P(960, 910, 1.6))
    Entity(parent=plat, model="cube", position=(0, -0.35, 0),
           scale=(18.2, 0.45, 5.6), color=color.rgb(24, 14, 17))
    Entity(parent=plat, model="cube", position=(0, -0.62, -2.78),
           scale=(18.2, 0.12, 0.12), color=color.rgb(255, 35, 35),
           unlit=True)
    Entity(parent=plat, model="cube", position=(0, -0.05, 0),
           scale=(16.5, 0.12, 4.6), color=color.rgb(14, 7, 9))
    ped = Entity(position=P(960, 755, 1.2))
    for rad, yoff, col in [(2.55, -0.10, color.rgb(255, 35, 35)),
                           (2.35, -0.04, color.rgb(35, 8, 12)),
                           (1.90, 0.05, color.rgb(255, 45, 45)),
                           (1.65, 0.12, color.rgb(18, 4, 6)),
                           (1.25, 0.20, color.rgb(255, 70, 70))]:
        Entity(parent=ped, model="cylinder", position=(0, yoff, 0),
               scale=(rad, 0.10, rad * 0.52), color=col, unlit=True)
    Entity(parent=ped, model="sphere", position=(0, 0.32, 0),
           scale=(1.8, 0.35, 0.9), color=color.rgba(255, 60, 60, 160),
           unlit=True)

    # Robot core
    robot = Entity(position=P(960, 550, 2.0))
    Entity(parent=robot, model="sphere", scale=3.6, position=(0, 0, 0.4),
           color=color.rgba(255, 25, 25, 55), unlit=True)
    for side in (-1, 1):
        Entity(parent=robot, model="cylinder",
               position=(side * 1.12, -0.02, 0), rotation_z=90,
               scale=(0.42, 0.26, 0.42), color=color.rgb(200, 205, 215))
        Entity(parent=robot, model="cylinder",
               position=(side * 1.24, -0.02, 0), rotation_z=90,
               scale=(0.26, 0.10, 0.26),
               color=color.rgb(255, 35, 35) if side == 1
               else color.rgb(90, 15, 20), unlit=True)
    Entity(parent=robot, model="sphere", scale=(2.45, 2.15, 1.95),
           color=color.rgb(230, 232, 240))
    Entity(parent=robot, model="sphere", position=(0, 0.02, -0.54),
           scale=(1.94, 1.13, 1.06), color=color.rgba(255, 40, 40, 140),
           unlit=True)
    Entity(parent=robot, model="sphere", position=(0, 0.02, -0.58),
           scale=(1.85, 1.05, 1.1), color=color.rgb(16, 2, 4))
    for eye_cx in (-0.42, 0.42):
        for i in range(7):
            t = (i / 6.0) * 2 - 1
            Entity(parent=robot, model="sphere",
                   position=(eye_cx + t * 0.22,
                             0.17 - (t * t) * 0.16, -1.08),
                   scale=0.10, color=color.rgb(255, 35, 35), unlit=True)
    for i in range(7):
        t = (i / 6.0) * 2 - 1
        Entity(parent=robot, model="sphere",
               position=(t * 0.20, -0.20 + (t * t) * 0.08, -1.06),
               scale=0.075, color=color.rgb(255, 55, 55), unlit=True)
    heart = Vec3(0, -0.66, -0.82)
    Entity(parent=robot, model="sphere", position=heart, scale=0.56,
           color=color.rgb(35, 6, 10))
    Entity(parent=robot, model="sphere", position=heart + Vec3(0, 0, -0.05),
           scale=0.42, color=color.rgb(255, 35, 35), unlit=True)
    Entity(parent=robot, model="sphere", position=heart + Vec3(0, 0, -0.09),
           scale=0.24, color=color.rgb(255, 160, 160), unlit=True)

    # Fiber tubes + moving pulses (progress list mein, tuple bug fix)
    curves = [
        [P(600, 410, 2.8), P(690, 420, 2.6), P(760, 520, 2.2), P(840, 540, 2.0)],
        [P(605, 530, 2.8), P(700, 535, 2.6), P(770, 555, 2.2), P(840, 560, 2.0)],
        [P(610, 650, 2.8), P(690, 630, 2.6), P(760, 585, 2.2), P(840, 575, 2.0)],
        [P(1310, 410, 2.8), P(1220, 420, 2.6), P(1150, 520, 2.2), P(1080, 540, 2.0)],
        [P(1310, 530, 2.8), P(1215, 535, 2.6), P(1145, 555, 2.2), P(1080, 560, 2.0)],
        [P(1295, 650, 2.8), P(1215, 630, 2.6), P(1150, 585, 2.2), P(1080, 575, 2.0)],
    ]

    def bezier(curve, t):
        p0, p1, p2, p3 = curve
        return ((1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1
                + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * p3)

    flow = []
    for curve in curves:
        for i in range(18):
            pos = bezier(curve, i / 17.0)
            Entity(model="sphere", position=pos, scale=0.14,
                   color=color.rgb(180, 20, 20), unlit=True)
            Entity(model="sphere", position=pos + Vec3(0, 0, -0.03),
                   scale=0.08, color=color.rgb(255, 70, 70), unlit=True)
        dot = Entity(model="sphere", scale=0.17,
                     color=color.rgb(255, 190, 190), unlit=True)
        flow.append([dot, curve, 0.0])

    # Module cards — click par asal Aronic view browser mein khulta hai
    cards = []
    active_label_holder = {}

    class ModuleCard(Entity):
        def __init__(self, title, view, icon, px, py):
            super().__init__(position=P(px, py, 1.4))
            self.title, self.view = title, view
            self.base_y = self.y
            self.hovered = self.active = False
            Entity(parent=self, model="cube", scale=S(137, 162, 0.04),
                   color=color.rgba(255, 35, 35, 120), unlit=True)
            Entity(parent=self, model="cube", scale=S(129, 154, 0.08),
                   color=color.rgb(255, 55, 55), unlit=True)
            Entity(parent=self, model="cube", position=(0, 0, -0.03),
                   scale=S(117, 142, 0.08), color=color.rgba(26, 6, 9, 245))
            Text(parent=self, text=icon, position=(0, 0.25, -0.14),
                 scale=4.2, color=color.rgb(255, 65, 65), origin=(0, 0))
            Text(parent=self, text=title, position=(0, -0.55, -0.14),
                 scale=1.45, color=color.white, origin=(0, 0))
            self.hitbox = Entity(parent=self, model="cube",
                                 scale=S(125, 150, 0.25), color=color.clear,
                                 collider="box")
            self.hitbox.on_click = lambda: select(self)

        def update(self):
            bob = math.sin(time.time() * 2.2 + self.x) * 0.045
            target = 1.09 if (self.hovered or self.active) else 1.0
            self.scale = lerp(self.scale, Vec3(target, target, 1),
                              time.dt * 8)
            self.y = self.base_y + bob

    def select(card):
        for c in cards:
            c.active = False
        card.active = True
        if "label" in active_label_holder:
            active_label_holder["label"].text = (
                "ACTIVE MODULE: %s" % card.title.upper())
        webbrowser.open(view_url(card.view))

    cards.extend(ModuleCard(t, v, i, px, py) for t, v, i, px, py in MODULES)

    bar = Entity(position=P(960, 1030, -1.0))
    Entity(parent=bar, model="cube", scale=S(628, 50, 0.02),
           color=color.rgba(255, 40, 40, 120), unlit=True)
    Entity(parent=bar, model="cube", scale=S(620, 44, 0.05),
           color=color.rgba(25, 5, 8, 220))
    active_label_holder["label"] = Text(
        parent=bar, text="SYSTEM READY - CLICK ANY MODULE",
        position=(-3.5, 0, -0.06), scale=0.95,
        color=color.rgb(255, 90, 90))
    Text(parent=bar, text="ARONIC 3D (OPTIONAL)", position=(1.8, 0, -0.06),
         scale=0.85, color=color.rgb(255, 210, 210))

    def update():
        t = time.time()
        robot.y = P(960, 550, 2.0).y + math.sin(t * 2.0) * 0.09
        robot.rotation_z = math.sin(t * 1.3) * 1.5
        for c in cards:
            c.hovered = (mouse.hovered_entity is not None
                         and mouse.hovered_entity.parent == c)
        for entry in flow:
            entry[2] = (entry[2] + time.dt * 0.45) % 1.0
            entry[0].position = bezier(entry[1], entry[2])
        camera.x = lerp(camera.x, mouse.x * 1.4, time.dt * 4)
        camera.y = lerp(camera.y, 1.2 + mouse.y * 0.7, time.dt * 4)
        camera.look_at(Vec3(0, 0.2, 2.0))

    def input(key):
        if key == "left mouse down" and mouse.hovered_entity:
            parent = mouse.hovered_entity.parent
            if isinstance(parent, ModuleCard):
                select(parent)

    # Ursina module-level update/input dhoondta hai
    import __main__
    __main__.update = update
    __main__.input = input
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
