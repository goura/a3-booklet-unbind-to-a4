"""Signature math for unbinding a saddle-stitched (中綴じ) booklet.

A stapled booklet, once the staple is removed, is a stack of folded sheets.
Each sheet carries 4 pages.  Which physical half of the sheet each page sits in
depends on the page's orientation (portrait vs landscape) -- that translation
is done in ``pdf.py``; here we only decide the logical (page-number) structure.

For an N-page booklet (N a multiple of 4) and sheet index k (0 = outermost):

    covers face (表): start page S = 2k+1 (front cover side, = 1 for k=0),
                      end page   E = N-2k  (back cover side, = N for k=0)
    inside face (裏) : start page S = 2k+2,
                      end page   E = N-2k-1

"Start/end" is the reading order within the opened spread.  Physically,
in the portrait convention S/E sit on the right/left half; in the landscape
convention S/E sit on the top/bottom half (see pdf.py).

This module is pure integer logic with no PDF dependency.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Slot:
    """One output page and how to obtain it from the scanned PDF."""

    page: int  # target page number 1..N; output pages are sorted by this
    input_index: int  # 0-based index of the scanned PDF page
    start_end: str  # 'S' = start/inner page, 'E' = end/outer page (reading order)
    face: str  # 'front' = covers face, 'back' = inside face
    rotate: int  # degrees to rotate the face so it stands upright (0 or 180)


def split_points(n: int) -> int:
    """Number of folded sheets in an N-page booklet (N must be multiple of 4)."""
    if n <= 0 or n % 4:
        raise ValueError(f"page count must be a positive multiple of 4, got {n}")
    return n // 4


def sheet_face_pages(n: int, k: int) -> dict[str, dict[str, int]]:
    """Page numbers on each face of sheet k: {front, back} -> {start, end}."""
    n_sheets = split_points(n)
    if not (0 <= k < n_sheets):
        raise ValueError(f"sheet {k} out of range 0..{n_sheets - 1}")
    return {
        "front": {"start": 2 * k + 1, "end": n - 2 * k},
        "back": {"start": 2 * k + 2, "end": n - 2 * k - 1},
    }


def make_slots(n: int, back_rotate: int = 0, swap_faces: bool = False) -> list[Slot]:
    """Build the complete unbinding plan for an N-page booklet.

    Assumed scanner duplex order: page 2k is sheet k's covers-face, page 2k+1 is
    its inside-face.  Pass ``swap_faces=True`` if your ADF emits the opposite
    order.  ``back_rotate`` (0 or 180) is how far the inside-face scan must be
    rotated to stand upright.
    """
    if back_rotate not in (0, 180):
        raise ValueError("back_rotate must be 0 or 180")
    n_sheets = split_points(n)
    slots: list[Slot] = []
    for k in range(n_sheets):
        f = sheet_face_pages(n, k)["front"]
        b = sheet_face_pages(n, k)["back"]
        if swap_faces:
            front_idx, back_idx = 2 * k + 1, 2 * k
        else:
            front_idx, back_idx = 2 * k, 2 * k + 1
        # covers face (upright by definition): rotate 0
        slots.append(Slot(page=f["start"], input_index=front_idx, start_end="S", face="front", rotate=0))
        slots.append(Slot(page=f["end"], input_index=front_idx, start_end="E", face="front", rotate=0))
        # inside face: needs back_rotate to stand upright
        slots.append(Slot(page=b["start"], input_index=back_idx, start_end="S", face="back", rotate=back_rotate))
        slots.append(Slot(page=b["end"], input_index=back_idx, start_end="E", face="back", rotate=back_rotate))
    slots.sort(key=lambda s: s.page)
    return slots


def resolve_page_count(n_in: int, num_pages: int | None) -> int:
    """Total A4 pages from the scanned page count and optional override."""
    if num_pages is not None:
        return num_pages
    if n_in % 2:
        raise ValueError(
            f"input has {n_in} pages (odd); cannot infer sheet structure, pass --num-pages"
        )
    return 2 * n_in
