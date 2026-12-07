import hashlib
import os
import sqlite3
import stat

import pytest

from doomsday.playback import jf4k

DASHED = "9F1C2A3B-4D5E-6F70-8192-A3B4C5D6E7F8"
DASHLESS = "9f1c2a3b4d5e6f708192a3b4c5d6e7f8"


@pytest.fixture
def db(tmp_path):
    """A jellyfin.db shaped like Jellyfin for Kodi's (dashless ids)."""
    path = str(tmp_path / "jellyfin.db")
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE jellyfin(jellyfin_id TEXT UNIQUE, media_folder TEXT, jellyfin_type TEXT, "
              "media_type TEXT, kodi_id INTEGER, kodi_fileid INTEGER, kodi_pathid INTEGER, parent_id INTEGER, "
              "checksum INTEGER, jellyfin_parent_id TEXT)")
    c.executemany("INSERT INTO jellyfin(jellyfin_id, jellyfin_type, media_type, kodi_id) VALUES (?, ?, ?, ?)", [
        (DASHLESS, "Movie", "movie", 107),
        ("e0000000000000000000000000000001", "Episode", "episode", 2001),
        ("legacy-Dashed-Id", "Movie", "movie", 9),
        ("f0000000000000000000000000000002", "Series", "tvshow", None),
    ])
    c.commit()
    c.close()
    return path


def digest(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def test_normalize_id():
    assert jf4k.normalize_id(DASHED) == DASHLESS
    assert jf4k.normalize_id(None) == "" and jf4k.normalize_id("") == ""


@pytest.mark.parametrize("item_id", [DASHED, DASHLESS, DASHED.lower(), DASHLESS.upper()])
def test_lookup_movie_with_any_id_form(db, item_id):
    assert jf4k.lookup(db, item_id) == ("movie", 107)


def test_lookup_episode_and_misses(db):
    assert jf4k.lookup(db, "E0000000-0000-0000-0000-000000000001") == ("episode", 2001)
    assert jf4k.lookup(db, "legacy-Dashed-Id") == ("movie", 9)       # stored as given: exact match
    assert jf4k.lookup(db, "f0000000000000000000000000000002") is None  # no Kodi id
    assert jf4k.lookup(db, "0" * 32) is None
    assert jf4k.lookup(db, "") is None


def test_lookup_without_db(tmp_path):
    missing = str(tmp_path / "nope" / "jellyfin.db")
    assert jf4k.lookup(missing, DASHLESS) is None
    assert jf4k.count_synced(missing) is None
    assert not os.path.exists(missing) and not os.path.exists(os.path.dirname(missing))


def test_lookup_on_unexpected_schema(tmp_path):
    path = str(tmp_path / "jellyfin.db")
    sqlite3.connect(path).close()  # empty database, no table
    assert jf4k.lookup(path, DASHLESS) is None
    assert jf4k.count_synced(path) is None


def test_lookup_is_read_only(db, tmp_path):
    before = digest(db)
    os.chmod(db, stat.S_IRUSR)  # a read-write open would still work as root; the bytes must not change
    try:
        for _ in range(3):
            assert jf4k.lookup(db, DASHED) == ("movie", 107)
        assert jf4k.count_synced(db) == 4
    finally:
        os.chmod(db, stat.S_IRUSR | stat.S_IWUSR)
    assert digest(db) == before
    assert sorted(os.listdir(str(tmp_path))) == ["jellyfin.db"]  # no journal or WAL left behind


def test_lookup_cannot_write(db, monkeypatch):
    """The connection lookup() opens refuses writes."""
    opened = []
    real = sqlite3.connect

    def spy(*a, **kw):
        conn = real(*a, **kw)
        opened.append((a, kw, conn))
        return conn

    monkeypatch.setattr(jf4k.sqlite3, "connect", spy)
    jf4k.lookup(db, DASHED)
    (args, kw, _), = opened
    assert kw.get("uri") is True and args[0].startswith("file:") and args[0].endswith("?mode=ro")
    ro = real(args[0], uri=True)
    with pytest.raises(sqlite3.OperationalError):
        ro.execute("DELETE FROM jellyfin")
    ro.close()


def test_player_item_and_plugin_url():
    assert jf4k.player_item("movie", 5) == {"movieid": 5}
    assert jf4k.player_item("episode", 6) == {"episodeid": 6}
    assert jf4k.player_item("tvshow", 7) is None
    assert jf4k.plugin_url(DASHED) == "plugin://plugin.video.jellyfin/?mode=play&id=" + DASHLESS
