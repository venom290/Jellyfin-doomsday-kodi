from doomsday.api.doomsday import DoomsdayApi, next_episode
from doomsday.api.http import JellyfinClient
from doomsday.core.models import NodeState


def ep(season, number, played=False, eid=None):
    return {"Id": eid or "s{}e{}".format(season, number), "ParentIndexNumber": season, "IndexNumber": number,
            "UserData": {"Played": played}}


def test_first_unwatched_in_order():
    eps = [ep(1, 3), ep(1, 1, True), ep(1, 2)]
    assert next_episode(eps, [1])["Id"] == "s1e2"


def test_seasons_filter():
    eps = [ep(1, 1), ep(2, 1), ep(2, 2), ep(3, 1)]
    assert next_episode(eps, [2])["Id"] == "s2e1"
    eps[1]["UserData"]["Played"] = True
    assert next_episode(eps, [2])["Id"] == "s2e2"
    assert next_episode(eps, [2, 3])["Id"] == "s2e2"
    assert next_episode(eps, [4]) is None


def test_specials_skipped_unless_named():
    eps = [ep(0, 1), ep(1, 1), {"Id": "nosn", "IndexNumber": 1}]
    assert next_episode(eps, None)["Id"] == "s1e1"
    assert next_episode(eps, [])["Id"] == "s1e1"
    assert next_episode(eps, [0])["Id"] == "s0e1"


def test_all_watched_starts_over():
    eps = [ep(1, 2, True), ep(1, 1, True)]
    assert next_episode(eps, [1])["Id"] == "s1e1"


def test_missing_user_data_counts_as_unwatched():
    eps = [ep(1, 1, True), {"Id": "bare", "ParentIndexNumber": 1, "IndexNumber": 2}]
    assert next_episode(eps, [1])["Id"] == "bare"
    assert next_episode([], [1]) is None


def test_api_against_fake_server(fake_server):
    api = DoomsdayApi(JellyfinClient(fake_server.url, fake_server.token, borrowed=True))
    assert api.me()["UserId"]
    packs = api.packs()
    assert packs[0].id == "mcu" and {r.id for r in packs[0].routes} >= {"release", "chronological", "essentials"}
    st = api.route("mcu", "release")
    assert st.route.id == "release" and len(st.nodes) == st.progress.total
    nu = st.node(st.next_up_key)
    assert nu is not None and nu.status in ("inProgress", "owned")
    tv = next(n for n in st.nodes if n.type == "tv" and n.item_id)
    eps = api.episodes(tv.item_id, "u")
    assert eps and next_episode(eps, tv.seasons)["ParentIndexNumber"] in (tv.seasons or [1])
    assert api.system_info()["Version"].startswith("12.")


def test_art_urls():
    api = DoomsdayApi(JellyfinClient("h:1", "tok", borrowed=True))
    owned = NodeState(key="a", title="A", year=1, type="movie", tmdb=10, status="owned", item_id="abc")
    missing = NodeState(key="b", title="B", year=1, type="tv", tmdb=20, status="missing")
    assert api.poster(owned, 300) == "http://h:1/Items/abc/Images/Primary?fillWidth=300&quality=85"
    assert api.poster(missing) == "http://h:1/Doomsday/api/art/poster/tv/20"
    assert api.curated("doom face.jpg") == "http://h:1/Doomsday/api/art/tmdb/doom%20face.jpg"


def test_server_2x_endpoints_against_fake_server(fake_server):
    api = DoomsdayApi(JellyfinClient(fake_server.url, fake_server.token, borrowed=True))
    f = api.features()
    assert f.can_manage_collections and f.can_mark_seen and not f.can_request

    def status(key):
        return api.route("mcu", "release").node(key)

    missing = next(n for n in api.route("mcu", "release").nodes if n.status == "missing")
    api.mark_seen("mcu", missing.key)
    after = status(missing.key)
    assert after.status == "watched" and after.marked_watched and not after.in_library
    api.mark_seen("mcu", missing.key, watched=False)
    assert status(missing.key).status == "missing"
    verbs = [(r[0], r[1]) for r in fake_server.requests("/Doomsday/api/me/packs/")]
    assert verbs == [("PUT", "/Doomsday/api/me/packs/mcu/titles/{}/watched".format(missing.key)),
                     ("DELETE", "/Doomsday/api/me/packs/mcu/titles/{}/watched".format(missing.key))]

    assert api.request_status("mcu", missing.key).state == "Off"
    fake_server.handler.lib.seerr = True
    assert api.features().can_request
    assert api.request_status("mcu", missing.key).state == "None"
    assert api.request("mcu", missing.key).state == "Pending"
    assert api.request_status("mcu", missing.key).state == "Pending"

    col = api.sync_collection("mcu", "release")
    assert col.outcome == "created" and col.item_count == api.route("mcu", "release").progress.owned


def test_scene_is_the_library_backdrop_else_the_plugins_copy():
    api = DoomsdayApi(JellyfinClient("http://jf", "t", borrowed=True))
    owned = NodeState(key="a", title="A", year=1, type="movie", tmdb=7, status="owned", item_id="abc",
                      has_backdrop=True)
    assert "/Items/abc/Images/Backdrop" in api.scene(owned, 1280)
    bare = NodeState(key="b", title="B", year=1, type="tv", tmdb=9, status="owned", item_id="def")
    assert api.scene(bare).endswith("/Doomsday/api/art/backdrop/tv/9")
    missing = NodeState(key="c", title="C", year=1, type="movie", tmdb=5, status="missing")
    assert api.scene(missing).endswith("/Doomsday/api/art/backdrop/movie/5")


def test_no_tmdb_backdrop_from_a_1x_server():
    api = DoomsdayApi(JellyfinClient("http://jf", "t", borrowed=True))
    api.tmdb_backdrops = False
    missing = NodeState(key="c", title="C", year=1, type="movie", tmdb=5, status="missing")
    assert api.scene(missing) == ""
    owned = NodeState(key="a", title="A", year=1, type="movie", tmdb=7, status="owned", item_id="abc",
                      has_backdrop=True)
    assert "/Items/abc/Images/Backdrop" in api.scene(owned)
