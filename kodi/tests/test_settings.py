import os
import re
import xml.etree.ElementTree as ET

import pytest

from doomsday.kodi import util
from doomsday.ui import updates

ADDON_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "script.doomsday"))
SETTINGS = os.path.join(ADDON_DIR, "resources", "settings.xml")
STRINGS = os.path.join(ADDON_DIR, "resources", "language", "resource.language.en_gb", "strings.po")


def strings():
    with open(STRINGS, encoding="utf-8") as f:
        text = f.read()
    return {int(k): v for k, v in re.findall(r'msgctxt "#(\d+)"\s*\nmsgid "((?:[^"\\]|\\.)*)"', text)}


@pytest.fixture(scope="module")
def root():
    return ET.parse(SETTINGS).getroot()


def setting(root, sid):
    found = [s for s in root.iter("setting") if s.get("id") == sid]
    assert len(found) == 1, sid
    return found[0]


def test_new_style_layout(root):
    assert root.tag == "settings" and root.get("version") == "1"
    for s in root.iter("setting"):
        assert s.get("type") in ("boolean", "string", "integer", "action", "number", "path")
    # Every setting sits in section > category > group.
    for section in root.findall("section"):
        for category in section.findall("category"):
            for group in category.findall("group"):
                assert group.get("id")
    placed = {s.get("id") for s in root.findall("./section/category/group/setting")}
    assert placed == {s.get("id") for s in root.iter("setting")}


def test_labels_exist_in_strings_po(root):
    known = strings()
    for el in root.iter():
        for attr in ("label", "help"):
            v = el.get(attr)
            if v:
                assert v.isdigit() and int(v) in known, (el.tag, el.get("id"), attr, v)
        if el.tag == "heading":
            assert int(el.text) in known
    ids = sorted(known)
    assert len(ids) == len(set(ids))


def test_settings_and_defaults(root):
    known = strings()
    last = setting(root, "last_route")
    assert last.get("type") == "string" and (last.findtext("default") or "") == ""
    assert last.findtext("visible") == "false"
    dev = setting(root, "dev_updates")
    assert dev.get("type") == "boolean" and dev.findtext("default") == "true"
    assert known[int(dev.get("label"))] == "Check for new builds when Doomsday starts"
    url = setting(root, "server_url")
    assert url.get("type") == "string" and (url.findtext("default") or "") == ""
    assert url.find("./constraints/allowempty").text == "true"
    assert known[int(url.get("label"))] == "Server address (own sign-in)"
    # Both visible settings live in the "Advanced" group.
    group = next(g for g in root.iter("group") if dev in list(g))
    assert url in list(group) and known[int(group.get("label"))] == "Advanced"


def test_controls_section(root):
    known = strings()
    down = setting(root, "down_to_current")
    assert down.get("type") == "boolean" and down.findtext("default") == "false"
    category = next(c for c in root.iter("category") if down in list(c.iter("setting")))
    assert known[int(category.get("label"))] == "Controls"
    assert not [s for s in root.iter("setting") if s.get("id") == "startup_notify"]


def test_settings_are_read_and_written_fresh(monkeypatch):
    """A kept Addon object would miss what the settings dialog changed, and undo it on the next write."""
    made, writes = [], []

    class Addon(util.xbmcaddon.Addon):
        def __init__(self, *a):
            super().__init__(*a)
            made.append(self)

        def setSetting(self, key, value):
            writes.append(key)
            super().setSetting(key, value)

    monkeypatch.setattr(util.xbmcaddon, "Addon", Addon)
    util.set_setting("last_route", "release")
    util.set_setting("last_route", "release")   # nothing new: not written again
    assert writes == ["last_route"] and util.setting("last_route") == "release"
    assert len(made) == 3
    assert not util.setting_on("down_to_current")
    util.set_setting("down_to_current", "true")
    assert util.setting_on("down_to_current")
    util.set_setting("down_to_current", "false")
    util.set_setting("last_route", "")


def test_background_update_check_respects_the_setting(monkeypatch):
    started = []

    class NoThread:
        def __init__(self, *a, **kw):
            started.append(kw.get("name"))

        def start(self):
            pass

    monkeypatch.setattr(updates.threading, "Thread", NoThread)
    monkeypatch.setattr(updates, "_last", lambda: 0.0)
    util.set_setting("dev_updates", "false")
    try:
        assert not updates.background_enabled()
        updates.check_in_background()
        assert started == []
        util.set_setting("dev_updates", "true")
        assert updates.background_enabled()
        updates.check_in_background()
        assert started == ["doomsday-update-check"]
    finally:
        util.set_setting("dev_updates", "true")
