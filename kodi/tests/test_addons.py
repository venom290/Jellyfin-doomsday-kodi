"""The add-on manifests: Doomsday is a plain program; the lists are Doomsday Lists."""

import os
import sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
KODI = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(KODI, "tools"))

import build_repo  # noqa: E402


def manifest(addon_dir):
    return ET.parse(os.path.join(KODI, addon_dir, "addon.xml")).getroot()


def test_doomsday_has_no_plugin_part():
    """A pluginsource makes Kodi open its Videos window whenever Doomsday is
    opened from Video add-ons or by RunAddon (a skin's add-on tile or shortcut)."""
    root = manifest("script.doomsday")
    points = [e.get("point") for e in root.iter("extension")]
    assert "xbmc.python.pluginsource" not in points
    assert "xbmc.python.script" in points and "xbmc.service" in points
    imports = {i.get("addon") for i in root.iter("import")}
    assert "plugin.video.doomsday" in imports  # installed and updated with Doomsday


def test_doomsday_lists_is_a_video_plugin():
    root = manifest("plugin.video.doomsday")
    assert root.get("id") == "plugin.video.doomsday" and root.get("name") == "Doomsday Lists"
    ext = next(e for e in root.iter("extension") if e.get("point") == "xbmc.python.pluginsource")
    assert ext.get("library") == "plugin.py" and ext.findtext("provides") == "video"
    assert os.path.exists(os.path.join(KODI, "plugin.video.doomsday", "plugin.py"))
    # No dependency back on Doomsday: plugin.py finds it at run time (no cycle).
    assert "script.doomsday" not in {i.get("addon") for i in root.iter("import")}


def test_builds_require_the_matching_lists_build():
    xml = build_repo.read(os.path.join(KODI, "script.doomsday", "addon.xml"))
    out = build_repo.stamp_import(build_repo.stamp_version(xml, "0.1.42"), "plugin.video.doomsday", "0.1.42")
    root = ET.fromstring(out.encode("utf-8"))
    assert root.get("version") == "0.1.42"
    assert {i.get("addon"): i.get("version") for i in root.iter("import")}["plugin.video.doomsday"] == "0.1.42"
