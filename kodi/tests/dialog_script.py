"""Scripted answers for xbmcgui.Dialog, for tests that walk through dialogs.

    script = DialogScript(monkeypatch)
    script.expect("input", "192.168.1.10:8096").expect("select", 0)
    ...run code...
    script.done()

Each dialog call must match the next expected method, in order; the answer may
be a value or a function of the call's arguments. notification() and
textviewer() are recorded but never expected.
"""

import xbmcgui

METHODS = ("ok", "yesno", "yesnocustom", "select", "multiselect", "input", "numeric", "contextmenu",
           "browse", "notification", "textviewer")
PASSIVE = ("notification", "textviewer")


class DialogScript:
    def __init__(self, monkeypatch):
        self.steps = []
        self.calls = []  # (method, args, kwargs) for every dialog shown
        for name in METHODS:
            monkeypatch.setattr(xbmcgui.Dialog, name, self._method(name))

    def expect(self, method, answer=None):
        self.steps.append((method, answer))
        return self

    def _method(self, name):
        script = self

        def call(_dialog, *args, **kwargs):
            script.calls.append((name, args, kwargs))
            if name in PASSIVE:
                return None
            assert script.steps, "unexpected dialog: {}{}".format(name, args)
            method, answer = script.steps.pop(0)
            assert method == name, "expected a {} dialog, got {}{}".format(method, name, args)
            return answer(*args, **kwargs) if callable(answer) else answer

        return call

    def shown(self, name):
        return [(a, k) for m, a, k in self.calls if m == name]

    def text(self):
        """Everything the dialogs showed, for checks like 'no token on screen'."""
        out = []
        for _, args, kwargs in self.calls:
            for v in list(args) + list(kwargs.values()):
                if isinstance(v, (list, tuple)):
                    out.extend(str(getattr(x, "getLabel", lambda: x)()) for x in v)
                else:
                    out.append(str(v))
        return "\n".join(out)

    def done(self):
        assert not self.steps, "dialogs not shown: {}".format(self.steps)
