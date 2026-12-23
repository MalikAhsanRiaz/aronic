/* Aronic UI Arrangement & Settings (agent14).
   Persist: localStorage, schema v1, corrupt state par safe default.
   Voice controls yahan sirf preference save karte hain + event bhejte
   hain; asal mic/VAD pipeline index.html wali hi hai. */
(function () {
  "use strict";
  var KEY = "aronic-layout-settings";
  var DEFAULTS = {
    version: 1, preset: "workstation", density: "comfortable",
    accent: "red", fontScale: 1, motion: true,
    showLeft: true, showRight: true, showBottom: true,
    showModules: true, dockRight: false,
    micDeviceId: "", vadSensitivity: 0.5, bargeIn: true,
    trustProfile: "workspace"
  };
  var PRESETS = {
    focus: { showLeft: false, showRight: false, showBottom: false, showModules: true, density: "comfortable" },
    voice: { showLeft: false, showRight: true, showBottom: false, showModules: true, density: "spacious" },
    workstation: { showLeft: true, showRight: true, showBottom: true, showModules: true, density: "comfortable" }
  };
  function sanitize(raw) {
    var out = Object.assign({}, DEFAULTS);
    if (!raw || typeof raw !== "object") return out;
    // v0 migration: purani keys bina version ke bhi chal jayen
    Object.keys(DEFAULTS).forEach(function (k) {
      if (raw[k] !== undefined && typeof raw[k] === typeof DEFAULTS[k]) out[k] = raw[k];
    });
    if (!PRESETS[out.preset] && out.preset !== "custom") out.preset = "workstation";
    if (["compact", "comfortable", "spacious"].indexOf(out.density) < 0) out.density = "comfortable";
    if (["red", "crimson", "ember", "rose"].indexOf(out.accent) < 0) out.accent = "red";
    out.fontScale = Math.min(1.3, Math.max(0.85, Number(out.fontScale) || 1));
    out.vadSensitivity = Math.min(1, Math.max(0, Number(out.vadSensitivity)));
    if (isNaN(out.vadSensitivity)) out.vadSensitivity = 0.5;
    if (["read-only", "workspace", "power-user", "admin"].indexOf(out.trustProfile) < 0) out.trustProfile = "workspace";
    out.version = 1;
    return out;
  }
  function load(storage) {
    try {
      var text = (storage || localStorage).getItem(KEY);
      return sanitize(text ? JSON.parse(text) : null);
    } catch (e) { return sanitize(null); }
  }
  function save(state, storage) {
    try { (storage || localStorage).setItem(KEY, JSON.stringify(sanitize(state))); } catch (e) {}
    return sanitize(state);
  }
  function applyPreset(state, name) {
    var next = sanitize(state);
    if (name === "reset") return sanitize(null);
    if (PRESETS[name]) { Object.assign(next, PRESETS[name]); next.preset = name; }
    return next;
  }
  var api = { KEY: KEY, DEFAULTS: DEFAULTS, PRESETS: PRESETS,
              sanitize: sanitize, load: load, save: save, applyPreset: applyPreset };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }
  window.AronicLayout = api;

  var state = load();
  function apply() {
    var b = document.body;
    b.dataset.density = state.density;
    b.dataset.accent = state.accent;
    b.style.setProperty("--aronic-font-scale", state.fontScale);
    b.classList.toggle("motion-off", !state.motion);
    b.classList.toggle("layout-hide-left", !state.showLeft);
    b.classList.toggle("layout-hide-right", !state.showRight);
    b.classList.toggle("layout-hide-bottom", !state.showBottom);
    b.classList.toggle("layout-hide-modules", !state.showModules);
    b.classList.toggle("layout-dock-right", !!state.dockRight);
    b.classList.toggle("layout-focus", state.preset === "focus");
    window.dispatchEvent(new CustomEvent("aronic-layout", { detail: Object.assign({}, state) }));
  }
  function update(patch) { state = save(Object.assign({}, state, patch)); apply(); render(); }

  var btn = document.createElement("button");
  btn.id = "layoutBtn"; btn.type = "button"; btn.textContent = "⚙ Layout";
  btn.setAttribute("aria-label", "UI arrangement settings");
  var drawer = document.createElement("aside");
  drawer.id = "layoutDrawer"; drawer.setAttribute("aria-label", "UI arrangement settings");
  drawer.innerHTML =
    "<h2>UI Arrangement</h2><div>Alt+1 Focus · Alt+2 Voice · Alt+3 Workstation · Alt+0 Reset</div>" +
    '<div class="row" id="layoutPresets">' +
    ["focus", "voice", "workstation", "reset"].map(function (n) {
      return '<button type="button" data-preset="' + n + '">' +
        (n === "voice" ? "Voice/Live" : n[0].toUpperCase() + n.slice(1)) + "</button>";
    }).join("") + "</div>" +
    '<label>Density<select id="layoutDensity"><option>compact</option><option>comfortable</option><option>spacious</option></select></label>' +
    '<label>Accent<select id="layoutAccent"><option>red</option><option>crimson</option><option>ember</option><option>rose</option></select></label>' +
    '<label>Typography scale<input id="layoutFont" type="range" min="0.85" max="1.3" step="0.05"></label>' +
    '<label class="check"><input id="layoutMotion" type="checkbox"> Motion / animation</label>' +
    '<label class="check"><input id="layoutLeft" type="checkbox"> Left panels</label>' +
    '<label class="check"><input id="layoutRight" type="checkbox"> Right panels / sidebar</label>' +
    '<label class="check"><input id="layoutBottom" type="checkbox"> Bottom strip</label>' +
    '<label class="check"><input id="layoutModules" type="checkbox"> Feature modules</label>' +
    '<label class="check"><input id="layoutDock" type="checkbox"> Dock sidebar right</label>' +
    "<h2>Voice</h2>" +
    '<label>Mic device<select id="layoutMic"><option value="">Default mic</option></select></label>' +
    '<label>VAD sensitivity<input id="layoutVad" type="range" min="0" max="1" step="0.05"></label>' +
    '<label class="check"><input id="layoutBarge" type="checkbox"> Barge-in / stop sunna</label>' +
    '<div id="layoutTrust"></div>' +
    "<h2>Export / Import</h2>" +
    '<textarea id="layoutJson" rows="5" aria-label="Layout JSON"></textarea>' +
    '<div class="row"><button type="button" id="layoutExport">Export</button>' +
    '<button type="button" id="layoutImport">Import</button>' +
    '<button type="button" id="layoutClose">Band karo</button></div>';
  document.body.appendChild(btn);
  document.body.appendChild(drawer);
  var $ = function (id) { return drawer.querySelector("#" + id); };
  function render() {
    drawer.querySelectorAll("[data-preset]").forEach(function (el) {
      var on = el.dataset.preset === state.preset;
      el.classList.toggle("active", on); el.setAttribute("aria-pressed", on);
    });
    $("layoutDensity").value = state.density;
    $("layoutAccent").value = state.accent;
    $("layoutFont").value = state.fontScale;
    $("layoutMotion").checked = state.motion;
    $("layoutLeft").checked = state.showLeft;
    $("layoutRight").checked = state.showRight;
    $("layoutBottom").checked = state.showBottom;
    $("layoutModules").checked = state.showModules;
    $("layoutDock").checked = state.dockRight;
    $("layoutVad").value = state.vadSensitivity;
    $("layoutBarge").checked = state.bargeIn;
    $("layoutTrust").textContent = "Trust profile: " + state.trustProfile +
      " · Voice state upar screen par (Idle/Listening/Thinking/Speaking/Error)";
  }
  btn.addEventListener("click", function () { drawer.classList.toggle("open"); });
  $("layoutClose").addEventListener("click", function () { drawer.classList.remove("open"); });
  drawer.querySelectorAll("[data-preset]").forEach(function (el) {
    el.addEventListener("click", function () {
      state = save(applyPreset(state, el.dataset.preset)); apply(); render();
    });
  });
  $("layoutDensity").addEventListener("change", function (e) { update({ density: e.target.value, preset: "custom" }); });
  $("layoutAccent").addEventListener("change", function (e) { update({ accent: e.target.value }); });
  $("layoutFont").addEventListener("input", function (e) { update({ fontScale: Number(e.target.value) }); });
  [["layoutMotion", "motion"], ["layoutLeft", "showLeft"], ["layoutRight", "showRight"],
   ["layoutBottom", "showBottom"], ["layoutModules", "showModules"],
   ["layoutDock", "dockRight"], ["layoutBarge", "bargeIn"]].forEach(function (pair) {
    $(pair[0]).addEventListener("change", function (e) {
      var patch = { preset: "custom" }; patch[pair[1]] = e.target.checked; update(patch);
    });
  });
  $("layoutVad").addEventListener("input", function (e) { update({ vadSensitivity: Number(e.target.value) }); });
  $("layoutMic").addEventListener("change", function (e) { update({ micDeviceId: e.target.value }); });
  $("layoutExport").addEventListener("click", function () {
    $("layoutJson").value = JSON.stringify(state, null, 2);
  });
  $("layoutImport").addEventListener("click", function () {
    try { state = save(sanitize(JSON.parse($("layoutJson").value))); apply(); render(); }
    catch (e) { $("layoutJson").value = "Ghalat JSON — purani settings hi chal rahi hain."; }
  });
  document.addEventListener("keydown", function (e) {
    if (!e.altKey) return;
    var map = { "1": "focus", "2": "voice", "3": "workstation", "0": "reset" };
    if (map[e.key]) { state = save(applyPreset(state, map[e.key])); apply(); render(); }
  });
  if (navigator.mediaDevices && navigator.mediaDevices.enumerateDevices) {
    navigator.mediaDevices.enumerateDevices().then(function (devices) {
      devices.filter(function (d) { return d.kind === "audioinput"; }).forEach(function (d, i) {
        var opt = document.createElement("option");
        opt.value = d.deviceId; opt.textContent = d.label || ("Mic " + (i + 1));
        $("layoutMic").appendChild(opt);
      });
      $("layoutMic").value = state.micDeviceId || "";
    }).catch(function () {});
  }
  apply(); render();
})();
