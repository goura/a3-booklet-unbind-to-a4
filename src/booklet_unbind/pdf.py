"""PyMuPDF I/O for booklet-unbind.

Splits each scanned sheet into ordered A4 pages.  Two page orientations:

* ``portrait``  -> sheets are A3 landscape, pages sit LEFT/RIGHT  (A4 portrait)
* ``landscape`` -> sheets are A3 portrait,  pages sit TOP/BOTTOM (A4 landscape)

Auto-detection: a sheet that is wider than tall is A3 landscape (portrait
pages); taller than wide is A3 portrait (landscape pages).
"""

from __future__ import annotations

import functools

import pymupdf as fitz

from . import core

A4_PORTRAIT = (595.0, 842.0)  # w, h in points
A4_LANDSCAPE = (842.0, 595.0)


def _opposite(se: str) -> str:
    return "E" if se == "S" else "S"


def _base_rotation(orientation: str, face: str) -> int:
    """Inherent per-face rotation of the booklet layout (not a scan-flip flag).

    For a LANDSCAPE booklet the fold is horizontal, so a sheet's two faces are
    mirror images of each other across the fold: the covers face's content is
    rotated 180 degrees relative to the inside face.  This is structural and
    handled automatically (the user never sets it); the scan-direction flags
    (--back-rotate / --rotate-all) are handled separately.
    """
    if orientation == "landscape" and face == "front":
        return 180
    return 0


def resolve_orientation(src_path: str, orientation: str, rotate_all: int = 0) -> str:
    """Decide output page orientation (portrait/landscape), auto-detecting."""
    if rotate_all not in (0, 90, 180, 270):
        raise ValueError("rotate_all must be 0, 90, 180 or 270")
    if orientation != "auto":
        if orientation not in ("portrait", "landscape"):
            raise ValueError(f"orientation must be auto|portrait|landscape, got {orientation!r}")
        return orientation
    doc = fitz.open(src_path)
    try:
        r = doc.load_page(0).rect
    finally:
        doc.close()
    w, h = (r.height, r.width) if rotate_all in (90, 270) else (r.width, r.height)
    # wider-than-tall sheet -> pages side by side (portrait pages)
    return "landscape" if h > w else "portrait"


def _geometry(orientation: str, face: str, start_end: str, rotate: int, rotate_all: int):
    """Resolve (crop-half, display-rotation) for one slot.

    Single source of truth for the geometry; both ``make_output`` and ``--plan``
    route through it so they can't drift apart.
    """
    scan_rot = (rotate + rotate_all) % 360
    raw_se = _opposite(start_end) if scan_rot == 180 else start_end
    if orientation == "portrait":  # halves are left/right; start on the right
        half = "right" if raw_se == "S" else "left"
    else:  # halves are top/bottom; start on the top
        half = "top" if raw_se == "S" else "bottom"
    show_rot = (scan_rot + _base_rotation(orientation, face)) % 360
    return half, show_rot


@functools.lru_cache(maxsize=None)
def _half_map(protp: int) -> dict[str, str]:
    """Mapping of DISPLAY-space half names to RAW (un-rotated) half names."""
    if protp == 0:
        return {"left": "left", "right": "right", "top": "top", "bottom": "bottom"}
    if protp == 180:
        return {"left": "right", "right": "left", "top": "bottom", "bottom": "top"}
    if protp == 90:
        return {"top": "right", "bottom": "left", "left": "bottom", "right": "top"}
    if protp == 270:
        return {"top": "left", "bottom": "right", "left": "top", "right": "bottom"}
    raise ValueError(f"unsupported /Rotate {protp}")


def _rotate_sheet(src: fitz.Document, idx: int, deg: int):
    """Return (doc, page_index) holding src page ``idx`` turned CLOCKWISE by ``deg``.

    Bakes /Rotate + an extra sheet rotation into raw pixels, so the rest of the
    pipeline (which only understands 0/180) sees a plain upright-oriented sheet.
    """
    page = src.load_page(idx)
    net = (page.rotation + deg) % 360
    if not net:
        return src, idx
    r = page.mediabox
    d = fitz.open()
    if net in (90, 270):
        np = d.new_page(width=r.height, height=r.width)
    else:
        np = d.new_page(width=r.width, height=r.height)
    # show_pdf_page's rotate is counter-clockwise; 90/270 sheets are the sideways case
    np.show_pdf_page(np.rect, src, idx, rotate=(360 - net) % 360)
    return d, 0


def make_output(
    src_path: str,
    dst_path: str,
    slots: list[core.Slot],
    orientation: str = "auto",
    rotate_all: int = 0,
) -> int:
    """Produce an A4 PDF of len(slots) ordered pages from the scanned src.

    ``rotate_all`` (0/90/180/270) rotates every scanned sheet clockwise before
    splitting (a 180 flip is the usual "whole scan upside down" fix; 90/270 is
    for sheets scanned sideways).  This axis is determined by the scanner's
    feed direction / how the stack was loaded, not by the booklet structure --
    it is NOT auto-detectable from ink density, so it is a manual flag (see
    README).
    """
    if rotate_all not in (0, 90, 180, 270):
        raise ValueError("rotate_all must be 0, 90, 180 or 270")
    ori = resolve_orientation(src_path, orientation, rotate_all)
    src = fitz.open(src_path)
    try:
        n_in = src.page_count
        for s in slots:
            if s.input_index >= n_in:
                raise ValueError(
                    f"plan needs scan page {s.input_index} but input has {n_in} pages"
                )
        W, H = A4_PORTRAIT if ori == "portrait" else A4_LANDSCAPE
        dst = fitz.open()
        for s in slots:
            geom_ra = rotate_all
            if rotate_all in (90, 270):
                src_doc, idx = _rotate_sheet(src, s.input_index, rotate_all)
                geom_ra = 0
            else:
                src_doc, idx = src, s.input_index
            try:
                page = src_doc.load_page(idx)
                protp = page.rotation  # viewer display = raw rotated by this
                page.set_rotation(0)  # show_pdf_page works in raw coords only
                mb = page.mediabox
                half, show_rot = _geometry(ori, s.face, s.start_end, s.rotate, geom_ra)
                midx = (mb.x0 + mb.x1) / 2.0
                midy = (mb.y0 + mb.y1) / 2.0
                # plan halves are in DISPLAY space; map them to raw halves
                if protp == 180:
                    half = {"left": "right", "right": "left", "top": "bottom", "bottom": "top"}[half]
                elif protp == 90:
                    half = {"top": "right", "bottom": "left", "left": "bottom", "right": "top"}[half]
                elif protp == 270:
                    half = {"top": "left", "bottom": "right", "left": "top", "right": "bottom"}[half]
                elif protp != 0:
                    raise ValueError(f"scan page {s.input_index} has unsupported /Rotate {protp}")
                show_rot = (show_rot + protp) % 360
                if half == "left":
                    clip = fitz.Rect(mb.x0, mb.y0, midx, mb.y1)
                elif half == "right":
                    clip = fitz.Rect(midx, mb.y0, mb.x1, mb.y1)
                elif half == "top":
                    clip = fitz.Rect(mb.x0, mb.y0, mb.x1, midy)
                else:  # bottom
                    clip = fitz.Rect(mb.x0, midy, mb.x1, mb.y1)
                pg = dst.new_page(width=W, height=H)
                pg.show_pdf_page(
                    fitz.Rect(0, 0, W, H), src_doc, idx, clip=clip, rotate=show_rot
                )
                if src_doc is src:
                    page.set_rotation(protp)  # set_rotation persists in the doc; restore
            finally:
                if src_doc is not src:
                    src_doc.close()
        dst.save(dst_path)
    finally:
        src.close()
    return len(slots)
