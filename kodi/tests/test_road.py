import math

import pytest

from doomsday.core import road


def test_wrap_greedy_by_characters():
    assert road.wrap("Captain America: The First Avenger", 14) == ["Captain", "America: The", "First Avenger"]
    assert road.wrap("Thor", 14) == ["Thor"]
    assert road.wrap("Iron Man 3", 10) == ["Iron Man 3"]   # exactly max fits
    assert road.wrap("Iron Man 3", 9) == ["Iron Man", "3"]


def test_wrap_long_word_stays_whole():
    assert road.wrap("Supercalifragilistic hero", 8) == ["Supercalifragilistic", "hero"]


def test_wrap_more_than_three_lines_gets_ellipsis():
    out = road.wrap("one two three four five six", 5)
    assert out == ["one", "two", "thre…"]
    assert len(out[2]) == 5  # max - 1 characters plus the ellipsis


def test_wrap_matches_upstream_on_spaces():
    # Upstream splits on single spaces and trims each line.
    assert road.wrap("A  B", 10) == ["A B"]
    assert road.wrap("", 10) == []


def test_stop_geometry():
    assert road.stop_x(0) == pytest.approx(road.CX)
    assert road.stop_x(2) == pytest.approx(road.CX + road.AMP * math.sin(2 * road.FREQ))
    assert [road.tilt(i) for i in range(4)] == [-road.TILT, road.TILT, -road.TILT, road.TILT]
    for i in range(62):
        assert road.label_left(i) == (road.stop_x(i) > road.CX)
        assert road.label_room(i) > 0


def test_chapter_points_lead_in_and_out():
    pts, h = road.chapter_points(3, 2, continues=True)
    assert h == 2 * road.STEP
    assert pts[0] == (pytest.approx(road.stop_x(3)), 0.0)
    assert pts[1] == (pytest.approx(road.stop_x(3)), road.STEP / 2)
    assert pts[2] == (pytest.approx(road.stop_x(4)), road.STEP / 2 + road.STEP)
    assert pts[3] == (pytest.approx(road.stop_x(5)), float(h))
    last, _ = road.chapter_points(3, 2, continues=False)
    assert len(last) == 3


def test_catmull_rom_passes_through_points():
    pts = [(0.0, 0.0), (10.0, 5.0), (20.0, 0.0)]
    curve = road.catmull_rom(pts, samples=8)
    assert len(curve) == 1 + 2 * 8
    assert curve[0] == pts[0] and curve[8] == pytest.approx(pts[1]) and curve[-1] == pytest.approx(pts[2])
    assert road.catmull_rom([(1.0, 2.0)]) == [(1.0, 2.0)]
