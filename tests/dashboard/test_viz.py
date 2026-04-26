from cube import SOLVED
from dashboard.viz import render_cube


def test_render_solved_snapshot(snapshot):
    svg = render_cube(SOLVED)
    assert svg == snapshot


def test_render_has_54_rects():
    svg = render_cube(SOLVED)
    # 54 sticker rects + 1 background rect
    assert svg.count("<rect") == 55
