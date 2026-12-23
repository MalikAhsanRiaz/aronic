"""Sample ARONIC plugin. Copy this folder to make your own."""
class _Echo:
    def __init__(self, config=None):
        self.prefix = (config or {}).get("prefix", "")
    def echo(self, text=""):
        return {"ok": True, "text": self.prefix + str(text)}
    def health(self):
        return {"ok": True, "plugin": "sample_echo"}

def create_plugin(config=None):
    return _Echo(config)
