"""Generate synthetic 'scanned' PDFs for testing / demoing booklet-unbind.

Each sheet gets its four target page numbers drawn as "p{page}".  The generator
encodes the SAME physical conventions as ``pdf.make_output``:

* portrait  -> sheets are A3 landscape; start page S on the RIGHT, both faces
* landscape -> sheets are A3 portrait;  start page S on the TOP half, AND the
               covers face carries an inherent 180-degree rotation (mirror of
               the inside face across the horizontal fold)

Every label is placed in the TOP area of its own half so a page is "upright"
when its label sits in the upper part of the output page.

``back_upside_down`` / ``global_flip`` simulate scanner/feed-direction flips
which move content to the opposite half AND rotate it.
"""

from __future__ import annotations

import pymupdf as fitz

from . import core

# portrait: A3 landscape = 2 A4 portrait side by side (1190 x 842)
P_SHEET = (1190.0, 842.0)
# landscape: A3 portrait = 2 A4 landscape stacked (842 x 1190)
L_SHEET = (842.0, 1190.0)


def _half_label_anchor(page_orientation: str, start_end: str, face: str, W: float, H: float):
    """Position (x, y) of the label in the RAW scan so it ends near the TOP of
    the corrected output page.

    The half is assigned per the booklet layout (START S on the RIGHT half for
    portrait, on the TOP half for landscape).  The landscape covers face is later
    rotated 180 by ``pdf`` to undo its structural mirror, so its label must be
    placed near the BOTTOM of the half in the raw scan (rotating it 180 then
    brings it back to the top).
    """
    base_rot = 180 if (page_orientation == "landscape" and face == "front") else 0
    frac = 0.14 if base_rot == 0 else 0.86
    if page_orientation == "portrait":
        cx = W * 0.75 if start_end == "S" else W * 0.25
        top, hh = 0.0, H
    else:
        cx = W * 0.5
        top = 0.0 if start_end == "S" else H * 0.5
        hh = H * 0.5
    return cx, top + frac * hh


def generate(
    n_pages: int,
    path: str,
    back_upside_down: bool = False,
    page_orientation: str = "portrait",
    global_flip: bool = False,
) -> int:
    """Write an N-page synthetic duplex scan to ``path``; returns sheet count."""
    if page_orientation not in ("portrait", "landscape"):
        raise ValueError(page_orientation)
    sheets = core.split_points(n_pages)
    W, H = P_SHEET if page_orientation == "portrait" else L_SHEET
    doc = fitz.open()
    for k in range(sheets):
        faces = core.sheet_face_pages(n_pages, k)
        doc.new_page(width=W, height=H)  # front -> index 2k
        doc.new_page(width=W, height=H)  # back  -> index 2k+1
        front_idx, back_idx = 2 * k, 2 * k + 1
        for page, se, face_idx in (
            (faces["front"]["end"], "E", front_idx),
            (faces["front"]["start"], "S", front_idx),
            (faces["back"]["end"], "E", back_idx),
            (faces["back"]["start"], "S", back_idx),
        ):
            face = doc[face_idx]
            is_back = face_idx == back_idx
            # inherent landscape mirror (purely layout; never a user flag)
            base_rot = 180 if (page_orientation == "landscape" and not is_back) else 0
            # scan/feed-direction flip (two 180 axes compose mod 2)
            scan_flip = bool(global_flip) != (is_back and bool(back_upside_down))
            x, y = _half_label_anchor(
                page_orientation, se, "front" if not is_back else "back", W, H
            )
            if scan_flip:
                x, y = W - x, H - y
            rot = (base_rot + (180 if scan_flip else 0)) % 360
            _put(face, x, y, f"p{page}", rotate=rot)
    doc.save(path)
    doc.close()
    return sheets


def _put(page, x, y, text, rotate=0):
    page.insert_text((x, y), text, fontsize=42, rotate=rotate)
