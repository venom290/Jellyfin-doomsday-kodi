"""Shared helpers for the Kodi module stand-ins (tests only).

Every stub module falls back to `fallback(name)` for names it does not define,
so add-on code that touches a Kodi API the stubs don't know still imports:
UPPER_CASE names become 0, anything else a do-nothing class.
"""

_classes = {}


class Stub:
    """Accepts any arguments; every unknown method is a no-op returning None."""

    def __init__(self, *args, **kwargs):
        pass

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: None


def fallback(module: str, name: str):
    if name.startswith("__"):
        raise AttributeError(name)
    if name.isupper():
        return 0
    key = (module, name)
    if key not in _classes:
        _classes[key] = type(name, (Stub,), {"__module__": module})
    return _classes[key]
