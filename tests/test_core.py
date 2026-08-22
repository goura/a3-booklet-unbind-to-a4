"""Unit tests for the signature math (no PDF involved)."""

import pytest

from booklet_unbind import core


def test_split_points():
    assert core.split_points(8) == 2
    assert core.split_points(12) == 3
    with pytest.raises(ValueError):
        core.split_points(10)
    with pytest.raises(ValueError):
        core.split_points(0)
    with pytest.raises(ValueError):
        core.split_points(-4)


def test_sheet_face_pages():
    f0 = core.sheet_face_pages(12, 0)
    assert f0["front"] == {"start": 1, "end": 12}
    assert f0["back"] == {"start": 2, "end": 11}
    f1 = core.sheet_face_pages(12, 1)
    assert f1["front"] == {"start": 3, "end": 10}
    assert f1["back"] == {"start": 4, "end": 9}
    f2 = core.sheet_face_pages(12, 2)
    assert f2["front"] == {"start": 5, "end": 8}
    assert f2["back"] == {"start": 6, "end": 7}


def test_make_slots_ascending():
    for n in (8, 12, 16, 24):
        slots = core.make_slots(n)
        assert [s.page for s in slots] == list(range(1, n + 1))
        assert len(slots) == n


def test_make_slots_mapping_n8_default():
    s = {x.page: x for x in core.make_slots(8)}
    # covers face (input 0): start -> page 1, end -> page 8
    assert (s[1].input_index, s[1].start_end, s[1].rotate) == (0, "S", 0)
    assert (s[8].input_index, s[8].start_end, s[8].rotate) == (0, "E", 0)
    # inside face (input 1), back_rotate=0: start -> 2, end -> 7
    assert (s[2].input_index, s[2].start_end, s[2].rotate) == (1, "S", 0)
    assert (s[7].input_index, s[7].start_end, s[7].rotate) == (1, "E", 0)


def test_back_rotate_180_only_rotates_inside_faces():
    a = {x.page: x for x in core.make_slots(12, back_rotate=0)}
    b = {x.page: x for x in core.make_slots(12, back_rotate=180)}
    for p in range(1, 13):
        assert a[p].page == b[p].page
        assert a[p].input_index == b[p].input_index
        assert a[p].start_end == b[p].start_end  # structure identical
        if a[p].input_index % 2 == 1:  # inside face
            assert (a[p].rotate, b[p].rotate) == (0, 180)
        else:  # covers face unaffected
            assert a[p].rotate == b[p].rotate == 0
    with pytest.raises(ValueError):
        core.make_slots(12, back_rotate=90)


def test_swap_faces_swaps_input_index():
    a = {x.page: x for x in core.make_slots(8)}
    b = {x.page: x for x in core.make_slots(8, swap_faces=True)}
    assert a[1].input_index == 0
    assert b[1].input_index == 1


def test_resolve_page_count():
    assert core.resolve_page_count(6, None) == 12
    assert core.resolve_page_count(6, 8) == 8
    with pytest.raises(ValueError):
        core.resolve_page_count(5, None)  # odd page count can't be inferred
