"""ui/updates.py: Options > Check for a new build (stops as soon as it knows, and on Cancel), and the check at launch."""

import gzip
import threading
import time

import pytest
import xbmc
import xbmcgui
from dialog_script import DialogScript

from doomsday.kodi import util
from doomsday.ui import updates

REPO_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<addon id="repository.doomsday" name="Doomsday repository" version="1.0.0" provider-name="Doomsday for Kodi">
  <extension point="xbmc.addon.repository" name="Doomsday repository">
    <dir>
      <info compressed="{gz}">https://example.invalid/doomsday/addons.xml</info>
      <checksum>https://example.invalid/doomsday/addons.xml.md5</checksum>
      <datadir zip="true">https://example.invalid/doomsday/</datadir>
    </dir>
  </extension>
</addon>
"""

INDEX = """<?xml version="1.0" encoding="UTF-8"?>
<addons>
<addon id="repository.doomsday" version="1.0.0"/>
<addon id="script.doomsday" version="{v}" name="Doomsday"/>
</addons>
"""


def test_versions_compare_as_numbers():
    assert updates.newer("0.1.10000", "0.1.9999")
    assert not updates.newer("0.1.9124", "0.1.9124") and not updates.newer("0.1.9", "0.1.10")
    assert not updates.newer("0.2.0", "0.2") and not updates.newer("0.2", "0.2.0")
    assert updates.newer("0.2.1", "0.2")
    assert updates.version_key("0.1.9124~beta1") == (0, 1, 9124)


def test_repository_index_and_listed_version():
    assert updates.repo_index(REPO_XML.format(gz="false")) == ("https://example.invalid/doomsday/addons.xml", False)
    assert updates.repo_index(REPO_XML.format(gz="true"))[1]
    assert updates.repo_index("<addon/>") == ("", False)
    assert updates.listed_version(INDEX.format(v="0.1.9200")) == "0.1.9200"
    assert updates.listed_version(INDEX.format(v="0.1.9200"), "script.other") is None


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """repository.doomsday installed in tmp_path; `serve` sets what its addons.xml says."""
    served = {}

    class Addon:
        def __init__(self, addon_id=None):
            if addon_id != updates.REPO_ID:
                raise RuntimeError("Unknown addon id")

        def getAddonInfo(self, key):
            return str(tmp_path) if key == "path" else ""

    class File:
        def __init__(self, url):
            self.url = url

        def readBytes(self):
            served["asked"] = self.url
            return bytearray(served.get(self.url, b""))

        def close(self):
            pass

    def serve(version, gz=False):
        (tmp_path / "addon.xml").write_text(REPO_XML.format(gz="true" if gz else "false"), encoding="utf-8")
        body = INDEX.format(v=version).encode("utf-8")
        url = "https://example.invalid/doomsday/addons.xml"
        served.clear()
        served[url + ".gz" if gz else url] = gzip.compress(body) if gz else body
        return served

    xbmc.cond_visibility["System.HasAddon({})".format(updates.REPO_ID)] = True
    monkeypatch.setattr(updates.xbmcaddon, "Addon", Addon)
    monkeypatch.setattr(updates.xbmcvfs, "File", File)
    return serve


def test_server_version_reads_the_repository(repo):
    repo("0.1.9300")
    assert updates.server_version() == "0.1.9300"
    seen = repo("0.1.9301", gz=True)
    assert updates.server_version() == "0.1.9301" and seen["asked"].endswith("addons.xml.gz")


def test_server_version_without_the_repository(monkeypatch):
    asked = []

    def missing(addon_id=None):
        asked.append(addon_id)
        raise RuntimeError("Unknown addon id")
    monkeypatch.setattr(updates.xbmcaddon, "Addon", missing)
    assert updates.server_version() is None
    assert asked == []  # Kodi logs an error for an unknown id, so it isn't asked
    xbmc.cond_visibility["System.HasAddon({})".format(updates.REPO_ID)] = True  # installed but disabled
    assert updates.server_version() is None and asked == [updates.REPO_ID]


class Progress:
    """DialogProgress that records updates and cancels after `cancel_after` checks."""
    made = []

    def __init__(self, cancel_after=None):
        self.cancel_after = cancel_after
        self.checks = 0
        self.messages = []
        self.closed = False
        Progress.made.append(self)

    def create(self, heading, message=""):
        self.messages.append(message)

    def update(self, percent, message=""):
        if message and message != self.messages[-1]:
            self.messages.append(message)

    def iscanceled(self):
        self.checks += 1
        return self.cancel_after is not None and self.checks > self.cancel_after

    def close(self):
        self.closed = True


@pytest.fixture
def check(monkeypatch):
    """Run check_now with the server's version, Kodi's installed versions over time, and Kodi's setting."""
    def run(server, installed=(), auto=True, cancel_after=None, wait=1.0):
        Progress.made = []
        monkeypatch.setattr(updates, "server_version", lambda: server)
        versions = list(installed)
        monkeypatch.setattr(updates, "installed_version",
                            lambda: versions.pop(0) if len(versions) > 1 else (versions[0] if versions else None))
        monkeypatch.setattr(updates, "auto_updates_on", lambda: auto)
        monkeypatch.setattr(updates, "_mark", lambda: None)
        monkeypatch.setattr(updates, "WAIT_S", wait)
        monkeypatch.setattr(updates, "INSTALL_WAIT_S", wait)
        monkeypatch.setattr(updates, "POLL_S", 0.05)
        monkeypatch.setattr(updates.xbmcgui, "DialogProgress", lambda: Progress(cancel_after))
        shown = []
        script = DialogScript(monkeypatch)
        if cancel_after is None:
            script.expect("ok", lambda heading, message: shown.append(message) or True)
        t0 = time.time()
        updates.check_now()
        script.done()
        assert Progress.made[0].closed and "UpdateAddonRepos" in xbmc.builtins
        return (shown[0] if shown else None), time.time() - t0, Progress.made[0]
    return run


def test_nothing_newer_answers_at_once(check):
    text, took, _ = check(util.VERSION, wait=20)
    assert text == "You have the latest build ({}).".format(util.VERSION)
    assert took < 5


def test_a_new_build_is_waited_for_until_installed(check):
    new = "99.0.0"
    text, _, dlg = check(new, installed=[util.VERSION, util.VERSION, new], wait=20)
    assert text.startswith("Updated to 99.0.0.")
    assert "Installing build 99.0.0…" in dlg.messages


def test_a_new_build_kodi_will_not_install(check):
    text, took, _ = check("99.0.0", auto=False, wait=20)
    assert text.startswith("Build 99.0.0 is available.[CR]Kodi won’t install it by itself")
    assert took < 5


def test_a_new_build_not_installed_in_time(check):
    text, _, _ = check("99.0.0", installed=[util.VERSION], wait=0.5)
    assert text.startswith("Build 99.0.0 is available.[CR]Kodi hasn’t installed it yet.")


def test_repository_unreadable_waits_for_kodi(check):
    text, took, _ = check(None, installed=[util.VERSION], wait=0.6)
    assert text == "No new build arrived. You have {}.".format(util.VERSION) and took >= 0.5


def test_cancel_stops_waiting_without_a_message(check):
    text, took, _ = check(None, installed=[util.VERSION], cancel_after=2, wait=20)
    assert text is None and took < 5


# -- the check when Doomsday opens ---------------------------------------------------------------

@pytest.fixture
def at_launch(monkeypatch):
    marks = []
    monkeypatch.setattr(updates, "background_enabled", lambda: True)
    monkeypatch.setattr(updates, "_last", lambda: 0.0)
    monkeypatch.setattr(updates, "_mark", lambda: marks.append(1))
    monkeypatch.setattr(updates, "START_DELAY_S", 0.02)
    monkeypatch.setattr(updates, "INSTALL_WAIT_S", 5.0)
    monkeypatch.setattr(updates, "POLL_S", 0.02)

    def join():
        for t in threading.enumerate():
            if t.name == "doomsday-update-check":
                t.join(3)
                assert not t.is_alive()
    return marks, join


def test_launch_leaves_kodi_alone_without_a_newer_build(at_launch, monkeypatch):
    marks, join = at_launch
    for latest in (util.VERSION, "0.0.1", None):
        monkeypatch.setattr(updates, "server_version", lambda: latest)
        updates.check_in_background()
        join()
    assert marks == [1, 1, 1] and xbmc.builtins == [] and xbmcgui.notifications == []


def test_launch_installs_a_newer_build(at_launch, monkeypatch):
    _, join = at_launch
    monkeypatch.setattr(updates, "server_version", lambda: "99.0.0")
    monkeypatch.setattr(updates, "installed_version", lambda: "99.0.0")
    updates.check_in_background()
    join()
    assert xbmc.builtins == ["UpdateAddonRepos"] and "99.0.0" in xbmcgui.notifications[0][1]


def test_closing_doomsday_ends_the_launch_check(at_launch, monkeypatch):
    marks, join = at_launch
    monkeypatch.setattr(updates, "server_version", lambda: "99.0.0")
    monkeypatch.setattr(updates, "installed_version", lambda: util.VERSION)   # never lands
    stop = updates.check_in_background()
    time.sleep(0.1)
    stop()
    join()
    monkeypatch.setattr(updates, "START_DELAY_S", 5.0)
    del marks[:], xbmc.builtins[:]
    updates.check_in_background()()
    join()
    assert marks == [] and xbmc.builtins == []
