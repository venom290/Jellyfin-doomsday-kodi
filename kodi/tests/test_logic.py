from doomsday.core import logic
from doomsday.core.models import Character, Episodes, NodeState, PathState, Progress, RouteSummary


def node(key, status="owned", group=None, year=2010, type="movie", item=True, seasons=None, eps=None,
         intro=0, backdrop=False):
    return NodeState(key=key, title=key.title(), year=year, type=type, tmdb=1, status=status, group=group,
                     seasons=seasons, item_id=("id-" + key) if item else None, episodes=eps,
                     has_backdrop=backdrop,
                     introduces=[Character("c{}".format(i), "a", "a") for i in range(intro)])


def state(nodes, next_up=None):
    return PathState(pack_id="mcu", route=RouteSummary("release", "Release", len(nodes)), nodes=nodes,
                     progress=Progress(len(nodes), 0, 0), next_up_key=next_up)


def test_chapters_group_contiguous_runs():
    ns = [node("a", group="One"), node("b", group="One"), node("c", group="Two"), node("d", group="One"),
          node("e")]
    ch = logic.chapters(ns)
    assert [(c.index, c.title, c.offset, len(c.nodes)) for c in ch] == [
        (0, "One", 0, 2), (1, "Two", 2, 1), (2, "One", 3, 1), (3, logic.DEFAULT_GROUP, 4, 1)]


def test_chapter_keys_match_chapters():
    groups = ["One", "One", None, None, "Two"]
    assert logic.chapter_keys(groups) == [("One", 0, 2), (logic.DEFAULT_GROUP, 2, 2), ("Two", 4, 1)]


def test_chapter_years_counts_and_scene():
    ch = logic.chapters([node("a", "watched", year=2008, backdrop=True), node("b", "missing", year=2010, item=False),
                         node("c", "owned", year=2011, backdrop=True), node("d", "owned", year=2011)])[0]
    assert ch.years == "2008 – 2011"
    assert ch.watched == 1 and ch.owned == 3
    assert ch.scene.key == "c"  # last owned title with a backdrop
    single = logic.chapters([node("x", year=2019)])[0]
    assert single.years == "2019" and single.scene is None


def test_featured_and_hero_tag():
    ns = [node("a", "watched"), node("b", "inProgress"), node("c", "owned")]
    assert logic.featured(state(ns, "b")).key == "b"
    assert logic.hero_tag(state(ns, "b")) == "continue"
    assert logic.hero_tag(state(ns, "c")) == "upnext"
    # Nothing next: the most recent owned title, "caught up".
    done = state([node("a", "watched"), node("b", "watched"), node("c", "missing", item=False)])
    assert logic.featured(done).key == "b" and logic.hero_tag(done) == "caughtup"
    # Nothing owned at all.
    empty = state([node("a", "missing", item=False)])
    assert logic.featured(empty) is None and logic.hero_tag(empty) is None


def test_heroes_met_counts_node_debuts():
    st = state([node("a", "watched", intro=2), node("b", "owned", intro=1), node("c", "missing", intro=3)])
    assert logic.heroes_met(st) == (2, 6)


def test_saga_percent_rounds_half_up():
    def pct(w, t):
        return logic.saga_percent(state([node(str(i), "watched" if i < w else "owned") for i in range(t)]))
    assert pct(1, 8) == 13      # 12.5 -> 13 (JS Math.round), not 12 (banker's)
    assert pct(1, 3) == 33 and pct(2, 3) == 67 and pct(0, 5) == 0 and pct(5, 5) == 100
    assert logic.saga_percent(state([])) == 0


def test_counts_and_missing():
    st = state([node("a", "watched"), node("b", "missing", item=False), node("c", "inProgress")])
    assert logic.counts(st) == (1, 2, 3)
    assert [n.key for n in logic.missing(st)] == ["b"]


def test_meta_lines():
    tv = node("loki", type="tv", group="Phase Four", year=2021, seasons=[1])
    assert logic.hero_meta(tv) == "2021  ·  Phase Four  ·  Season 1"
    assert logic.card_meta(tv) == "2021 · Phase Four · Season 1 · Series"
    film = node("thor", year=2011)
    assert logic.hero_meta(film) == "2011" and logic.card_meta(film) == "2011"


def test_status_lines_and_play_label():
    assert logic.card_status_line(node("a", "watched")) == "Watched"
    assert logic.card_status_line(node("a", "inProgress", eps=Episodes(2, 6))) == "2 of 6 episodes watched"
    assert logic.card_status_line(node("a", "inProgress")) == "In progress"
    assert logic.card_status_line(node("a", "owned", eps=Episodes(0, 9))) == "9 episodes ready"
    assert logic.card_status_line(node("a", "owned")) == "Ready to watch"
    assert logic.card_status_line(node("a", "missing")) == "Not in your library yet"
    assert [logic.play_label(node("a", s)) for s in ("watched", "inProgress", "owned")] == \
        ["Watch again", "Continue", "Watch"]
    assert logic.STATUS_TEXT == {"watched": "Watched", "inProgress": "In progress", "owned": "Ready",
                                 "missing": "Not in library"}


def test_character_state_and_initials():
    assert logic.character_state(node("a", "watched")) == "met"
    assert logic.character_state(node("a", "missing")) == "locked"
    assert logic.character_state(node("a", "inProgress")) == "unmet"
    assert logic.initials("Natasha Romanoff") == "NR"
    assert logic.initials("the Grandmaster of Sakaar") == "TG"
    assert logic.initials("Groot") == "G" and logic.initials("") == ""


def test_road_variants():
    rv = logic.road_variants
    assert rv([]) == []
    assert rv(["owned", "owned"]) == ["unlit", "unlit"]
    # Lit from the top through the last watched stop, even past unwatched ones.
    assert rv(["owned", "watched", "owned"]) == ["full", "in", "unlit"]
    assert rv(["watched", "owned", "watched", "missing"]) == ["full", "full", "in", "unlit"]
    # Last stop of the chapter watched: the tail is lit too.
    assert rv(["watched", "owned", "watched"]) == ["full", "full", "full"]
    assert rv(["watched"]) == ["full"]
    assert rv(["inProgress", "missing"]) == ["unlit", "unlit"]


def test_a_title_seen_elsewhere_is_watched_but_not_owned_or_missing():
    seen_ = node("b", "watched", item=False)
    seen_.marked_watched = True
    st = state([node("a", "watched"), seen_, node("c", "missing", item=False)])
    assert logic.counts(st) == (2, 1, 3)          # watched, in your library, total (as the server counts)
    assert [n.key for n in logic.missing(st)] == ["c"]
    assert logic.card_status_line(seen_) == "Watched elsewhere"
    assert logic.character_state(seen_) == "met"
    assert logic.chapters(st.nodes)[0].owned == 1
