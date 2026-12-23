"""Example ARONIC AI marketplace plugin (no permissions)."""


class Plugin:
    def __init__(self, config=None):
        self.config = config or {}

    def greet(self, name=""):
        who = name or self.config.get("name") or "Malik"
        return {"message": "Assalam o alaikum %s, main ARONIC AI plugin hoon." % who}

    def health(self):
        return {"status": "ok", "plugin": "hello_aronic"}


def create_plugin(config=None):
    return Plugin(config)
