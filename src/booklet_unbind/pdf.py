"""PyMuPDF I/O for booklet-unbind.

Splits each scanned sheet into ordered A4 pages.  Two page orientations:

* ``portrait``  -> sheets are A3 landscape, pages sit LEFT/RIGHT  (A4 portrait)
* ``landscape`` -> sheets are A3 portrait,  pages sit TOP/BOTTOM (A4 landscape)

Auto-detection: a sheet that is wider than tall is A3 landscape (portrait
pages); taller than wide is A3 portrait (landscape pages).
"""

from __future__ import annotations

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


def resolve_orientation(src_path: str, orientation: str) -> str:
    """Decide output page orientation (portrait/landscape), auto-detecting."""
    if orientation != "auto":
        if orientation not in ("portrait", "landscape"):
            raise ValueError(f"orientation must be auto|portrait|landscape, got {orientation!r}")
        return orientation
    doc = fitz.open(src_path)
    try:
        r = doc.load_page(0).rect
    finally:
        doc.close()
    # wider-than-tall sheet -> pages side by side (portrait pages)
    return "landscape" if r.height > r.width else "portrait"


def make_output(
    src_path: str,
    dst_path: str,
    slots: list[core.Slot],
    orientation: str = "auto",
    rotate_all: int = 0,
) -> int:
    """Produce an A4 PDF of len(slots) ordered pages from the scanned src.

    ``rotate_all`` (0 or 180) applies a global 180-degree flip to every page,
    independent of the per-face ``back_rotate``.  This is the axis determined by
    the scanner's feed direction / how the stack was loaded, not by the booklet
    structure -- it is NOT auto-detectable from ink density, so it is a manual
    flag (see README).
    """
    if rotate_all not in (0, 180):
        raise ValueError("rotate_all must be 0 or 180")
    ori = resolve_orientation(src_path, orientation)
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
            page = src.load_page(s.input_index)
            mb = page.mediabox
            midx = (mb.x0 + mb.x1) / 2.0
            midy = (mb.y0 + mb.y1) / 2.0
            # scan-flip rotation (from ADF/feed direction): drives the half-mirror
            scan_rot = (s.rotate + rotate_all) % 360
            raw_se = _opposite(s.start_end) if scan_rot == 180 else s.start_end
            if ori == "portrait":  # halves are left/right; start on the right
                clip = fitz.Rect(mb.x0, mb.y0, midx, mb.y1) if raw_se == "E" else fitz.Rect(
                    midx, mb.y0, mb.x1, mb.y1
                )
            else:  # halves are top/bottom; start on the top
                clip = (
                    fitz.Rect(mb.x0, mb.y0, mb.x1, midy)
                    if raw_se == "S"
                    else fitz.Rect(mb.x0, midy, mb.x1, mb.y1)
                )
            # display rotation = scan-flip rotation + inherent landscape mirror
            show_rot = (scan_rot + _base_rotation(ori, s.face)) % 360
            pg = dst.new_page(width=W, height=H)
            pg.show_pdf_page(
                fitz.Rect(0, 0, W, H), src, s.input_index, clip=clip, rotate=show_rot
            )
        dst.save(dst_path)
    finally:
        src.close()
    return len(slots)


# ---------------------------------------------------------------------------
# best-effort inside-face orientation detection (--infer-sheets)
# ---------------------------------------------------------------------------

def _top_bottom_ink(page) -> tuple[float, float]:
    """Fraction of dark pixels in the top and bottom 20% bands of a page.

    Upright pages put body text toward the top and leave a comparatively empty
    bottom margin, so upright pages tend to have higher top-band ink density.
    """
    pix = page.get_pixmap(
        matrix=fitz.Matrix(0.15, 0.15), alpha=False, colorspace=fitz.csGRAY
    )
    w, h = pix.width, pix.height
    n = w * h
    if n == 0:
        return 0.0, 0.0
    band = max(1, int(h * 0.2))
    top = bottom = 0
    s = pix.samples
    for y in range(band):
        row = y * w
        for x in range(w):
            if s[row + x] < 128:
                top += 1
    for y in range(h - band, h):
        row = y * w
        for x in range(w):
            if s[row + x] < 128:
                bottom += 1
    return top / (w * band), bottom / (w * band)


def infer_back_rotate(src_path: str, swap_faces: bool = False) -> int:
    """Guess whether inside-face scans are upside-down (0 or 180).

    Best-effort: compares mean top-minus-bottom asymmetry of covers faces
    against inside faces.
    """
    doc = fitz.open(src_path)
    try:
        asym = []
        for i in range(doc.page_count):
            t, b = _top_bottom_ink(doc.load_page(i))
            asym.append(t - b)
        if doc.page_count < 2:
            return 0
        front_idx = 1 if swap_faces else 0
        front = asym[front_idx::2]
        back = asym[1 - front_idx::2]
        if not front or not back:
            return 0
        mf = sum(front) / len(front)
        mb = sum(back) / len(back)
        return 180 if (mf - mb) > 0.005 else 0
    finally:
        doc.close()
