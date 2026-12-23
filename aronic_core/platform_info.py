"""Cross-platform detection. Support is claimed only where tested."""
import platform, sys
def platform_info(system=None):
    s=(system or platform.system() or "").lower()
    kind={"windows":"windows","linux":"linux","darwin":"macos"}.get(s,"other")
    return {"platform":kind,"system":system or platform.system(),
      "release":platform.release(),"python":sys.version.split()[0],
      "desktop_automation":"windows-ui-automation" if kind=="windows" else "limited",
      "tested_here":kind=="linux",
      "note":("Windows/macOS behavior must be confirmed on that OS."
              if kind!="linux" else "Core/server tested on Linux.")}
def state_dir_name(kind=None):
    return "ARONIC AI" if (kind or platform_info()["platform"])=="windows" else ".aronic-ai"
