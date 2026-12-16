from doomsday.core import models as m


def test_node_parses_pascal_case():
    n = m.NodeState.from_json({
        "Key": "loki-s1", "Title": "Loki", "Year": 2021, "Type": "tv", "Tmdb": 84958, "Status": "inProgress",
        "Group": "Phase Four", "Seasons": [1], "ItemId": "abc", "Episodes": {"Watched": 2, "Owned": 6},
        "Art": {"Backdrop": True, "Logo": False},
        "Introduces": [{"Name": "Sylvie", "Actor": "Sophia Di Martino", "ActorSlug": "sophia-di-martino",
                        "PersonId": "p1", "Image": "sylvie.jpg"}],
    })
    assert (n.key, n.title, n.year, n.type, n.tmdb, n.status) == ("loki-s1", "Loki", 2021, "tv", 84958, m.IN_PROGRESS)
    assert n.group == "Phase Four" and n.seasons == [1] and n.item_id == "abc"
    assert n.episodes == m.Episodes(watched=2, owned=6)
    assert n.has_backdrop and not n.has_logo
    assert n.introduces[0].name == "Sylvie" and n.introduces[0].actor_slug == "sophia-di-martino"
    assert n.introduces[0].person_id == "p1" and n.introduces[0].image == "sylvie.jpg"
    assert n.owned


def test_node_missing_fields_get_defaults():
    n = m.NodeState.from_json({})
    assert (n.key, n.title, n.year, n.type, n.tmdb) == ("", "", 0, "movie", 0)
    assert n.status == m.MISSING
    assert n.group is None and n.seasons is None and n.item_id is None and n.episodes is None
    assert n.introduces == [] and not n.has_backdrop and not n.has_logo
    assert not n.owned


def test_unknown_status_reads_as_missing():
    assert m.NodeState.from_json({"Status": "archived", "ItemId": "x"}).status == m.MISSING
    assert m.NodeState.from_json({"Status": "Watched"}).status == m.MISSING  # case matters, as upstream


def test_owned_needs_item_and_status():
    assert not m.NodeState.from_json({"Status": "owned"}).owned
    assert not m.NodeState.from_json({"Status": "missing", "ItemId": "x"}).owned
    assert m.NodeState.from_json({"Status": "watched", "ItemId": "x"}).owned


def test_empty_seasons_list_is_none():
    assert m.NodeState.from_json({"Seasons": []}).seasons is None


def test_character_defaults():
    c = m.Character.from_json({"Name": "Doom"})
    assert (c.name, c.actor, c.actor_slug, c.person_id, c.image) == ("Doom", "", "", None, None)


def test_pack_summary():
    p = m.PackSummary.from_json({
        "Id": "mcu", "Name": "Marvel",
        "Routes": [{"Id": "release", "Name": "Release order", "Count": 62, "Description": "d"}],
        "Finale": {"Title": "Avengers: Doomsday", "Type": "movie", "ReleaseDate": "2026-12-18", "Tmdb": 1003596},
    })
    assert p.id == "mcu" and p.routes[0] == m.RouteSummary("release", "Release order", 62, "d")
    assert p.finale.title == "Avengers: Doomsday" and p.finale.release_date == "2026-12-18"
    assert p.finale.backdrop is None
    bare = m.PackSummary.from_json({"Id": "x"})
    assert bare.routes == [] and bare.finale is None and bare.name == ""


def test_path_state_and_node_lookup():
    st = m.PathState.from_json({
        "PackId": "mcu", "Route": {"Id": "release", "Name": "Release", "Count": 2},
        "Nodes": [{"Key": "a", "Status": "watched"}, {"Key": "b", "Status": "owned"}],
        "Progress": {"Total": 2, "Owned": 2, "Watched": 1}, "NextUpKey": "b",
        "FinaleIntroduces": [{"Name": "Doctor Doom", "Actor": "Robert Downey Jr.", "ActorSlug": "rdj"}],
    })
    assert st.pack_id == "mcu" and st.route.id == "release" and len(st.nodes) == 2
    assert st.progress == m.Progress(total=2, owned=2, watched=1)
    assert st.node("b").status == m.OWNED and st.node("zzz") is None and st.node(None) is None
    assert st.finale is None and st.finale_introduces[0].name == "Doctor Doom"


def test_path_state_empty():
    st = m.PathState.from_json({})
    assert st.nodes == [] and st.progress == m.Progress(0, 0, 0) and st.next_up_key is None
    assert st.route.id == ""


def test_playlist_result():
    r = m.PlaylistSyncResult.from_json({"Name": "MCU", "ItemCount": "41", "Outcome": "created", "PlaylistId": "p"})
    assert (r.name, r.item_count, r.outcome, r.playlist_id) == ("MCU", 41, "created", "p")
    assert m.PlaylistSyncResult.from_json({}).outcome == "nothingOwned"


def test_server_2x_fields():
    n = m.NodeState.from_json({"Key": "k", "Title": "T", "Year": 2020, "Type": "movie", "Tmdb": 1,
                               "Status": "watched", "MarkedWatched": True})
    assert n.marked_watched and n.status == m.WATCHED and not n.owned and not n.in_library
    p = m.PackSummary.from_json({"Id": "mcu", "Name": "Marvel Cinematic Universe", "ShortName": "MCU",
                                 "Routes": [{"Id": "mine", "Name": "My order", "Count": 3, "Custom": True,
                                             "Base": "release"}],
                                 "Finale": {"Title": "F", "Type": "tv", "ReleaseDate": "2027-01-01",
                                            "Streaming": True}})
    assert p.short_name == "MCU" and p.routes[0].custom and p.routes[0].base == "release"
    assert p.finale.streaming and p.finale.release_word == "Streaming"
    old = m.PackSummary.from_json({"Id": "mcu", "Name": "Marvel", "Routes": [{"Id": "release", "Name": "R"}],
                                   "Finale": {"Title": "F", "ReleaseDate": "2026-12-18"}})
    assert old.short_name == "Marvel" and not old.routes[0].custom and old.finale.release_word == "In theaters"


def test_features_from_me():
    assert m.Features.from_json({"UserId": "u", "Name": "n"}) == m.Features()   # a 1.x server
    f = m.Features.from_json({"UserId": "u", "Name": "n", "CanManageCollections": False, "CanRequest": True})
    assert f.can_request and not f.can_manage_collections and f.can_mark_seen
    assert m.SeerrStatus.from_json({}).state == "Unknown"
