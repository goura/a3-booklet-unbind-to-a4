"""End-to-end: synthetic duplex-scan PDF -> ordered A4 PDF, with orientation check.

Each generated half carries its page number as readable text near the TOP of its
half.  After unbinding, every output page i must (a) contain the label "p{i+1}"
and (b) have that label in the TOP half of the page (proving it is upright, not
180-rotated or mirrored).
"""

import os

import pytest
import pymupdf as fitz

from booklet_unbind import core, pdf, samplegen

OUT_H = {"portrait": 842.0, "landscape": 595.0}


def _check_output(path: str, n_pages: int, orientation: str):
    H = OUT_H[orientation]
    doc = fitz.open(path)
    try:
        assert doc.page_count == n_pages, f"expected {n_pages} pages, got {doc.page_count}"
        for i in range(n_pages):
            want = f"p{i + 1}"
            page = doc.load_page(i)
            assert want in page.get_text(), f"page {i + 1}: missing label {want}"
            found = False
            for block in page.get_text("dict")["blocks"]:
                for line in block.get("lines", []):
                    for span in line["spans"]:
                        if want in span["text"]:
                            yc = (span["bbox"][1] + span["bbox"][3]) / 2
                            assert yc < H * 0.45, (
                                f"page {i + 1} ({orientation}): label at yc={yc} -> not upright"
                            )
                            found = True
            assert found, f"page {i + 1}: label {want} not located"
    finally:
        doc.close()


@pytest.mark.parametrize("n_pages", [8, 12, 16])
@pytest.mark.parametrize("orientation", ["portrait", "landscape"])
@pytest.mark.parametrize("back_upside_down", [False, True])
def test_e2e_reorder_and_orientation(tmp_path, n_pages, orientation, back_upside_down):
    src = str(tmp_path / "scan.pdf")
    out = str(tmp_path / "out.pdf")
    samplegen.generate(
        n_pages, src, back_upside_down=back_upside_down, page_orientation=orientation
    )
    back_rotate = 180 if back_upside_down else 0
    slots = core.make_slots(n_pages, back_rotate=back_rotate)
    pdf.make_output(src, out, slots, orientation=orientation)
    _check_output(out, n_pages, orientation)


def test_auto_orientation_detection(tmp_path):
    flat = str(tmp_path / "flat_land.pdf")
    samplegen.generate(12, flat, page_orientation="landscape")
    assert pdf.resolve_orientation(flat, "auto") == "landscape"
    por = str(tmp_path / "flat_port.pdf")
    samplegen.generate(12, por, page_orientation="portrait")
    assert pdf.resolve_orientation(por, "auto") == "portrait"


def test_landscape_covers_inherent_rotation():
    """Landscape covers face carries a structural 180 (mirror of the inside face)."""
    assert pdf._base_rotation("landscape", "front") == 180
    assert pdf._base_rotation("landscape", "back") == 0
    assert pdf._base_rotation("portrait", "front") == 0
    assert pdf._base_rotation("portrait", "back") == 0


def test_e2e_auto_orientation_landscape(tmp_path):
    """End-to-end with auto orientation resolution on a landscape scan."""
    src = str(tmp_path / "auto.pdf")
    out = str(tmp_path / "auto_out.pdf")
    samplegen.generate(12, src, back_upside_down=True, page_orientation="landscape")
    slots = core.make_slots(12, back_rotate=180)
    pdf.make_output(src, out, slots, orientation="auto")
    _check_output(out, 12, "landscape")


@pytest.mark.parametrize("orientation", ["portrait", "landscape"])
def test_rotate_all_global_only(tmp_path, orientation):
    """A globally-flipped scan (uniform, no extra back flip) needs --rotate-all 180."""
    src = str(tmp_path / "gflip.pdf")
    out = str(tmp_path / "out.pdf")
    samplegen.generate(12, src, global_flip=True, page_orientation=orientation)
    slots = core.make_slots(12, back_rotate=0)
    pdf.make_output(src, out, slots, orientation=orientation, rotate_all=180)
    _check_output(out, 12, orientation)


@pytest.mark.parametrize("orientation", ["portrait", "landscape"])
def test_rotate_all_composes_with_back_rotate(tmp_path, orientation):
    """Global flip AND an un-compensated back ADF compose independently."""
    src = str(tmp_path / "both.pdf")
    out = str(tmp_path / "out.pdf")
    samplegen.generate(
        12, src, back_upside_down=True, global_flip=True, page_orientation=orientation
    )
    slots = core.make_slots(12, back_rotate=180)
    pdf.make_output(src, out, slots, orientation=orientation, rotate_all=180)
    _check_output(out, 12, orientation)


def test_without_rotate_all_global_flip_is_upside_down(tmp_path):
    """Negative: same globally-flipped scan, rotate_all=0 leaves pages flipped."""
    src = str(tmp_path / "gflip.pdf")
    out = str(tmp_path / "out_wrong.pdf")
    samplegen.generate(12, src, global_flip=True, page_orientation="landscape")
    pdf.make_output(src, out, core.make_slots(12, back_rotate=0), orientation="landscape", rotate_all=0)
    doc = fitz.open(out)
    try:
        page = doc.load_page(0)  # page 1 (covers face) should be upside down
        ycs = []
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                for span in line["spans"]:
                    ycs.append((span["bbox"][1] + span["bbox"][3]) / 2)
        assert ycs, "expected a label on output page 1"
        assert min(ycs) > 595.0 * 0.55, (
            f"missing --rotate-all 180 should leave page 1 low, got {ycs}"
        )
    finally:
        doc.close()


@pytest.mark.parametrize("protp", [0, 180])
def test_page_rotation_attribute_is_ignored_for_half_split(tmp_path, protp):
    """ADF scans often carry /Rotate 180; the split must follow the DISPLAYED halves."""
    src = str(tmp_path / f"rot{protp}.pdf")
    out = str(tmp_path / f"out{protp}.pdf")
    # user-like scan: raw = samplegen baked `protp`, /Rotate attr = protp
    plain = str(tmp_path / "plain.pdf")
    samplegen.generate(12, plain)
    d0 = fitz.open(plain)
    doc = fitz.open()
    for i in range(d0.page_count):
        r = d0.load_page(i).rect
        np = doc.new_page(width=r.width, height=r.height)
        np.show_pdf_page(fitz.Rect(0, 0, r.width, r.height), d0, i, rotate=protp)
        doc.load_page(i).set_rotation(protp)
    d0.close()
    doc.save(src)
    doc.close()
    pdf.make_output(src, out, core.make_slots(12, back_rotate=0))
    _check_output(out, 12, "portrait")


@pytest.mark.parametrize("protp", [90, 270])
def test_page_rotation_90_270_split_follows_display(tmp_path, protp):
    """/Rotate 90/270: output halves must match the VIEWER's displayed halves (pixels)."""
    src = str(tmp_path / f"rot{protp}.pdf")
    out = str(tmp_path / f"out{protp}.pdf")
    # raw = samplegen baked `protp` into a matching-aspect page (rotated 90 => scaled),
    # /Rotate attr = protp.  The display is then samplegen rotated 2*protp (180): the
    # whole scan reads upside down, so the user corrects with --rotate-all 180.
    plain = str(tmp_path / "plain.pdf")
    samplegen.generate(12, plain)
    d0 = fitz.open(plain)
    doc = fitz.open()
    for i in range(d0.page_count):
        r = d0.load_page(i).rect
        np = doc.new_page(width=r.width, height=r.height)
        np.show_pdf_page(fitz.Rect(0, 0, r.width, r.height), d0, i, rotate=protp)
        doc.load_page(i).set_rotation(protp)
    d0.close()
    doc.save(src)
    doc.close()
    pdf.make_output(src, out, core.make_slots(12, back_rotate=0), rotate_all=180)

    # every output page must equal the viewer's displayed half it claims
    d = fitz.open(src)
    o = fitz.open(out)
    try:
        for s in core.make_slots(12, back_rotate=0):
            half, _ = pdf._geometry("landscape", s.face, s.start_end, s.rotate, 180)
            page = d.load_page(s.input_index)
            r = page.rect  # displayed rect
            clip = (
                fitz.Rect(r.x0, r.y0, r.x1, r.y0 + r.height / 2)
                if half == "top"
                else fitz.Rect(r.x0, r.y0 + r.height / 2, r.x1, r.y1)
            )
            gt = page.get_pixmap(dpi=36, clip=clip, colorspace=fitz.csRGB)
            op = o.load_page(s.page - 1).get_pixmap(dpi=36, colorspace=fitz.csRGB)
            assert op.width == gt.width and op.height == gt.height, f"page {s.page}: size"
            diff = sum(abs(x - y) for x, y in zip(op.samples, gt.samples)) / len(gt.samples)
            assert diff < 3, f"page {s.page}: half {half} mismatch (diff={diff:.2f})"
    finally:
        d.close()
        o.close()


@pytest.mark.parametrize("orientation", ["portrait", "landscape"])
def test_rotate_all_90_sideways_scan(tmp_path, orientation):
    """Sheets scanned sideways (content turned 90 CCW) are fixed by --rotate-all 90."""
    plain = str(tmp_path / "plain.pdf")
    src = str(tmp_path / "sideways.pdf")
    out = str(tmp_path / "out.pdf")
    samplegen.generate(12, plain, back_upside_down=True, page_orientation=orientation)
    d0 = fitz.open(plain)
    doc = fitz.open()
    for i in range(d0.page_count):
        r = d0.load_page(i).rect
        np = doc.new_page(width=r.height, height=r.width)
        np.show_pdf_page(np.rect, d0, i, rotate=90)  # bake a 90deg turn into raw pixels
    d0.close()
    doc.save(src)
    doc.close()
    pdf.make_output(src, out, core.make_slots(12, back_rotate=180), rotate_all=90)
    _check_output(out, 12, orientation)


def test_wrong_back_rotate_is_flagged_by_orientation_check(tmp_path):
    """Prove the orientation check has teeth: wrong rotate leaves inside pages low."""
    src = str(tmp_path / "scan_upsidedown.pdf")
    out = str(tmp_path / "out_wrong.pdf")
    samplegen.generate(12, src, back_upside_down=True)
    slots = core.make_slots(12, back_rotate=0)  # wrong on purpose
    pdf.make_output(src, out, slots)
    doc = fitz.open(out)
    try:
        page = doc.load_page(1)  # output page number 2 (an inside-face page)
        ycs = []
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                for span in line["spans"]:
                    ycs.append((span["bbox"][1] + span["bbox"][3]) / 2)
        assert ycs, "expected a label on output page 2"
        assert min(ycs) > 842.0 * 0.55, (
            f"wrong back_rotate should leave the inside page label low, got {ycs}"
        )
    finally:
        doc.close()
