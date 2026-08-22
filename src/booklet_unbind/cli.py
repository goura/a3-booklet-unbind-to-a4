"""Command-line interface for booklet-unbind."""

from __future__ import annotations

import argparse
import sys

import pymupdf as fitz

from . import core, pdf


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="booklet-unbind",
        description=(
            "Turn a double-sided scan of unstapled A3 sheets (from a saddle-stitched "
            "A4 booklet) back into a single ordered A4 PDF."
        ),
    )
    sub = p.add_subparsers(dest="command", required=True)
    sp = sub.add_parser("split", help="split A3 scans into ordered A4 pages")
    sp.add_argument("-i", "--input", required=True, help="input PDF (scanned A3 sheets)")
    sp.add_argument("-o", "--output", default="out.pdf", help="output PDF path")
    sp.add_argument(
        "-n",
        "--num-pages",
        type=int,
        default=None,
        help="total A4 pages in the booklet (default: 2 x input page count)",
    )
    sp.add_argument(
        "--back-rotate",
        type=int,
        choices=[0, 180],
        default=0,
        help=(
            "degrees to rotate inside-face (back) scans so they stand upright; "
            "0 if your ADF compensates, 180 if the back pages come out upside-down"
        ),
    )
    sp.add_argument(
        "--rotate-all",
        type=int,
        choices=[0, 180],
        default=0,
        help=(
            "global 180-degree flip applied to EVERY page.  Determined by the "
            "scanner's feed direction / how you loaded the stack, NOT by booklet "
            "structure, so it is manual: if the whole result is upside down, rerun "
            "with --rotate-all 180"
        ),
    )
    sp.add_argument(
        "--infer-sheets",
        action="store_true",
        help="best-effort auto-detect --back-rotate by comparing front/back ink density",
    )
    sp.add_argument(
        "--swap-faces",
        action="store_true",
        help="use if your ADF emits inside-face as even pages instead of covers-face",
    )
    sp.add_argument(
        "--orientation",
        choices=["auto", "portrait", "landscape"],
        default="auto",
        help=(
            "output page orientation.  auto (default) decides from the sheet's aspect "
            "ratio: wider-than-tall sheets -> portrait pages (split left/right), "
            "taller-than-wide sheets -> landscape pages (split top/bottom)"
        ),
    )
    sp.add_argument(
        "--plan", action="store_true", help="print the page mapping plan and exit"
    )
    return p


def run_split(args) -> int:
    import pymupdf as fitz

    with fitz.open(args.input) as src:
        n_in = src.page_count

    try:
        n = core.resolve_page_count(n_in, args.num_pages)
    except ValueError as e:
        sys.stderr.write(f"error: {e}\n")
        return 2

    try:
        sheets = core.split_points(n)
    except ValueError as e:
        sys.stderr.write(f"error: {e}\n")
        return 2

    expected_in = 2 * sheets
    if n_in != expected_in:
        sys.stderr.write(
            f"warning: input has {n_in} page(s); {sheets} sheets expect "
            f"{expected_in} scanned pages for {n} pages\n"
        )

    back_rotate = args.back_rotate
    if args.infer_sheets:
        back_rotate = pdf.infer_back_rotate(args.input, swap_faces=args.swap_faces)
        print(f"info: inferred --back-rotate {back_rotate}")

    slots = core.make_slots(n, back_rotate=back_rotate, swap_faces=args.swap_faces)
    ori = pdf.resolve_orientation(args.input, args.orientation)
    rotate_all = args.rotate_all

    if args.plan:
        print(
            f"# {n} pages = {sheets} sheets "
            f"(orient={ori}, back_rotate={back_rotate}, rotate_all={rotate_all})"
        )
        print("# page  <-  scan.page  half  rotate(total)")
        for s in slots:
            rot = (s.rotate + rotate_all + pdf._base_rotation(ori, s.face)) % 360
            # display the RAW half that is actually cropped (accounts for scan-flip)
            scan_rot = (s.rotate + rotate_all) % 360
            raw_se = ("E" if s.start_end == "S" else "S") if scan_rot == 180 else s.start_end
            half = ("right" if raw_se == "S" else "left ") if ori == "portrait" else (
                "top   " if raw_se == "S" else "bottom"
            )
            print(f"  {s.page:>4}  <-  {s.input_index:>4}  {half}  {rot}deg")
        return 0

    pdf.make_output(
        args.input, args.output, slots, orientation=ori, rotate_all=rotate_all
    )
    print(f"wrote {args.output} ({len(slots)} {ori} A4 pages, {sheets} sheets)")
    return 0


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "split":
        return run_split(args)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
