"""Play route: what goes into Kodi's video playlist, in order (playback/queue.py)."""

from doomsday.core.models import NodeState
from doomsday.playback import queue as rq


def node(key, status="owned", type="movie", seasons=None, item_id=None, title=None):  # noqa: A002
    return NodeState(key=key, title=title or key.title(), year=2020, type=type, tmdb=1, status=status,
                     seasons=seasons, item_id=item_id if item_id is not None else (None if status == "missing"
                                                                                  else "id-" + key))


def ep(series, season, n, played=False, pos_s=0, with_id=True):
    e = {"ParentIndexNumber": season, "IndexNumber": n, "Name": "Ep {}".format(n),
         "UserData": {"Played": played, "PlaybackPositionTicks": int(pos_s * rq.TICKS_PER_S)}}
    if with_id:
        e["Id"] = "{}-s{}e{}".format(series, season, n)
    return e


# A small route: a watched movie, the up-next movie, a missing one, a series in
# progress (season 2 only), a watched movie, a fresh series, an unplayable movie.
NODES = [
    node("a", "watched"),
    node("b", "inProgress"),
    node("c", "missing"),
    node("loki", "inProgress", "tv", seasons=[2]),
    node("d", "watched"),
    node("wv", "owned", "tv", seasons=[1]),
    node("e", "owned"),
]
EPISODES = {
    "id-loki": [ep("loki", 1, 1, True), ep("loki", 2, 2, False, pos_s=60), ep("loki", 2, 1, True),
                ep("loki", 2, 3), ep("loki", 0, 1)],
    "id-wv": [ep("wv", 1, 2), ep("wv", 1, 1, True), ep("wv", 0, 1)],
}


def episodes_of(n):
    episodes_of.calls.append(n.key)
    return EPISODES.get(n.item_id, [])


def resolve_all(entry):
    return {"file": "plugin://x/?id=" + entry.item_id}


def ids(q):
    return [e.item_id for e in q.entries]


def setup_function(_):
    episodes_of.calls = []


def test_from_up_next_skips_watched_titles_and_episodes():
    q = rq.build(NODES, "b", True, episodes_of, resolve_all)
    # b; loki season 2 without its watched episode (in order); wv without its watched one; e.
    assert ids(q) == ["id-b", "loki-s2e2", "loki-s2e3", "wv-s1e2", "id-e"]
    assert [e.label for e in q.entries][:3] == ["B", "Loki S2E2 · Ep 2", "Loki S2E3 · Ep 3"]
    assert q.entries[1].episode["Id"] == "loki-s2e2" and q.entries[0].episode is None
    assert q.items[0] == {"file": "plugin://x/?id=id-b"}
    assert not q.skipped and not q.more
    assert [n.key for n in q.titles()] == ["b", "loki", "wv", "e"]


def test_from_here_keeps_watched_titles():
    q = rq.build(NODES, "a", False, episodes_of, resolve_all)
    # a (watched) is played again; loki is not the first node, so all its season-2 episodes play.
    assert ids(q) == ["id-a", "id-b", "loki-s2e1", "loki-s2e2", "loki-s2e3", "id-d", "wv-s1e1", "wv-s1e2", "id-e"]


def test_from_here_on_a_series_starts_at_its_next_episode():
    q = rq.build(NODES, "loki", False, episodes_of, resolve_all)
    assert ids(q)[:2] == ["loki-s2e2", "loki-s2e3"]          # s2e1 is watched: skipped as the first node
    assert ids(q)[2:] == ["id-d", "wv-s1e1", "wv-s1e2", "id-e"]


def test_a_watched_first_series_plays_from_its_start():
    nodes = [node("wv", "watched", "tv", seasons=[1]), node("e")]
    eps = {"id-wv": [ep("wv", 1, 1, True), ep("wv", 1, 2, True)]}
    q = rq.build(nodes, "wv", False, lambda n: eps[n.item_id], resolve_all)
    assert ids(q) == ["wv-s1e1", "wv-s1e2", "id-e"]


def test_series_without_seasons_leaves_out_specials():
    nodes = [node("wv", "owned", "tv", seasons=None)]
    q = rq.build(nodes, "wv", True, episodes_of, resolve_all)
    assert ids(q) == ["wv-s1e2"]


def test_episodes_without_an_id_are_left_out():
    nodes = [node("x", "owned", "tv", seasons=[1])]
    eps = [ep("x", 1, 1, with_id=False), ep("x", 1, 2)]
    q = rq.build(nodes, "x", True, lambda n: eps, resolve_all)
    assert ids(q) == ["x-s1e2"]


def test_unplayable_entries_are_skipped_not_queued():
    def resolve(entry):
        return None if entry.item_id in ("id-b", "wv-s1e2") else {"movieid": 1}

    q = rq.build(NODES, "b", True, episodes_of, resolve)
    assert ids(q) == ["loki-s2e2", "loki-s2e3", "id-e"]
    assert [e.item_id for e in q.skipped] == ["id-b", "wv-s1e2"]
    assert len(q.items) == len(q.entries)


def test_unknown_start_or_nothing_owned():
    assert rq.build(NODES, "nope", True, episodes_of, resolve_all).entries == []
    q = rq.build(NODES, "c", True, episodes_of, resolve_all)   # missing start: the owned titles after it
    assert ids(q)[0] == "loki-s2e2"
    assert rq.build([node("m", "missing")], "m", True, episodes_of, resolve_all).entries == []
    assert rq.route_nodes(NODES, "d", True) == [NODES[5], NODES[6]]


def test_cap_stops_listing_and_flags_more():
    q = rq.build(NODES, "a", False, episodes_of, resolve_all, limit=4)
    assert ids(q) == ["id-a", "id-b", "loki-s2e1", "loki-s2e2"]
    assert q.more
    assert episodes_of.calls == ["loki"]   # no episode lists fetched once the queue is full
    q = rq.build(NODES, "a", False, episodes_of, resolve_all, limit=2)
    assert ids(q) == ["id-a", "id-b"] and q.more
    q = rq.build(NODES, "e", False, episodes_of, resolve_all, limit=1)
    assert ids(q) == ["id-e"] and not q.more


def test_movies_need_no_episode_list():
    rq.build([node("a"), node("b")], "a", True, episodes_of, resolve_all)
    assert episodes_of.calls == []


def test_summary():
    q = rq.build(NODES, "b", True, episodes_of, resolve_all)
    assert rq.summary(q.entries, 0, False) == "Playing 4 titles from B"
    assert rq.summary(q.entries[:1], 0, False) == "Playing 1 title from B"
    assert rq.summary(q.entries, 3, True) == ("Playing 4 titles from B (the first 5 videos)"
                                             " · 3 skipped, not in the Kodi library yet")
    assert rq.summary([], 3, False) == ""
    # PLAY ROUTE starts at up next and leaves out what is watched, and says so.
    assert rq.summary(q.entries, 0, False, skip_watched=True) == \
        "Playing 4 titles from up next, skipping what you’ve watched"


def test_episode_helpers():
    e = ep("x", 2, 5, pos_s=90)
    assert rq.season_of(e) == 2 and not rq.played(e) and rq.position_s(e) == 90
    assert rq.position_s(None) == 0 and rq.position_s({"UserData": {"PlaybackPositionTicks": "bad"}}) == 0
    assert rq.next_index([ep("x", 1, 1, True), ep("x", 1, 2)]) == 1
    assert rq.next_index([ep("x", 1, 1, True)]) == 0
    assert rq.playable(node("a")) and not rq.playable(node("c", "missing"))
    assert not rq.playable(node("z", item_id=""))
