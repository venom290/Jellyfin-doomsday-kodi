import json
import os
import stat

import pytest

from doomsday.api import session as sess

USER = "4a6f686e2d446f652d55736572000001"


def write_data(root, data):
    d = os.path.join(str(root), sess.JF4K_ID)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "data.json"), "w", encoding="utf-8") as f:
        f.write(data if isinstance(data, str) else json.dumps(data))
    return root


def server(**kw):
    base = {"AccessToken": "tok", "UserId": USER, "Id": "srv", "Name": "Home",
            "DateLastAccessed": "2026-12-06T20:00:00Z"}
    base.update(kw)
    return {k: v for k, v in base.items() if v is not None}


@pytest.mark.parametrize("fields, expected", [
    ({"address": "http://10.0.0.2:8096/"}, "http://10.0.0.2:8096"),
    ({"ManualAddress": "http://manual:8096"}, "http://manual:8096"),
    ({"LocalAddress": "http://local:8096"}, "http://local:8096"),
    ({"address": "http://a:8096", "ManualAddress": "http://m:8096", "LocalAddress": "http://l:8096"}, "http://a:8096"),
    ({"ManualAddress": "http://m:8096", "LocalAddress": "http://l:8096"}, "http://m:8096"),
    ({"address": "", "LocalAddress": "http://l:8096"}, "http://l:8096"),
])
def test_address_variants(fields, expected):
    out = sess.parse_jf4k({"Servers": [server(**fields)]})
    assert len(out) == 1 and out[0].server == expected


def test_most_recent_server_first():
    data = {"Servers": [
        server(address="http://old:8096", DateLastAccessed="2025-01-01T00:00:00Z", Id="old"),
        server(address="http://new:8096", DateLastAccessed="2026-12-06T20:00:00Z", Id="new"),
        server(address="http://undated:8096", DateLastAccessed=None, Id="undated"),
    ]}
    assert [s.server_id for s in sess.parse_jf4k(data)] == ["new", "old", "undated"]


def test_incomplete_servers_are_skipped():
    data = {"Servers": [
        server(address="http://a", AccessToken=None),
        server(address="http://b", AccessToken=""),
        server(address="http://c", UserId=None),
        server(),  # no address at all
        server(address="http://ok"),
    ]}
    out = sess.parse_jf4k(data)
    assert [s.server for s in out] == ["http://ok"]


def test_borrowed_session_fields():
    data = {"Servers": [server(address="http://h:8096", Users=[{"Id": "other", "Name": "x"},
                                                                {"Id": USER, "Name": "Riley"}])]}
    s = sess.parse_jf4k(data)[0]
    assert s.borrowed and s.source == "jf4k"
    assert (s.user_id, s.user_name, s.server_name, s.server_id, s.token) == (USER, "Riley", "Home", "srv", "tok")
    assert "token" not in s.public() and s.public()["server"] == "http://h:8096"


def test_no_servers():
    assert sess.parse_jf4k({}) == [] and sess.parse_jf4k({"Servers": None}) == []


def test_load_jf4k_files(tmp_path):
    assert sess.load_jf4k(str(tmp_path)) == []  # no file
    write_data(tmp_path, "{not json")
    assert sess.load_jf4k(str(tmp_path)) == []
    write_data(tmp_path, "[1, 2]")
    assert sess.load_jf4k(str(tmp_path)) == []
    write_data(tmp_path, {"Servers": [server(address="http://h:8096")]})
    before = os.stat(os.path.join(str(tmp_path), sess.JF4K_ID, "data.json"))
    assert [s.server for s in sess.load_jf4k(str(tmp_path))] == ["http://h:8096"]
    after = os.stat(os.path.join(str(tmp_path), sess.JF4K_ID, "data.json"))
    assert (before.st_mtime_ns, before.st_size) == (after.st_mtime_ns, after.st_size)  # read-only


def test_own_session_round_trip_with_private_file(tmp_path):
    profile = str(tmp_path / "profile")
    s = sess.Session(server="http://h:8096", user_id=USER, token="secret-token", source="own",
                     user_name="Riley", server_name="Home", server_id="srv")
    sess.save_own(profile, s)
    path = os.path.join(profile, "session.json")
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert not os.path.exists(path + ".tmp")
    loaded = sess.load_own(profile)
    assert loaded == s and not loaded.borrowed
    sess.clear_own(profile)
    assert sess.load_own(profile) is None
    sess.clear_own(profile)  # clearing twice is fine


@pytest.mark.parametrize("content", ["", "{", "[]", '{"server": "x"}', '{"server": "x", "user_id": 1}'])
def test_load_own_tolerates_bad_files(tmp_path, content):
    (tmp_path / "session.json").write_text(content, encoding="utf-8")
    assert sess.load_own(str(tmp_path)) is None


def test_own_session_always_reads_as_own(tmp_path):
    (tmp_path / "session.json").write_text(json.dumps(
        {"server": "http://h", "user_id": "u", "token": "t", "source": "jf4k"}), encoding="utf-8")
    assert sess.load_own(str(tmp_path)).source == "own"


def test_device_id_is_stable(tmp_path):
    a = sess.device_id(str(tmp_path / "p"))
    assert len(a) == 32 and a == sess.device_id(str(tmp_path / "p"))
    assert sess.device_id(str(tmp_path / "other")) != a
