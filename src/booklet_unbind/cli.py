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
    p.add_argument("-i", "--input", required=True, help="input PDF (scanned A3 sheets)")
    p.add_argument("-o", "--output", default="out.pdf", help="output PDF path")
    p.add_argument(
        "-n",
        "--num-pages",
        type=int,
        default=None,
        help="total A4 pages in the booklet (default: 2 x input page count)",
    )
    p.add_argument(
        "--back-rotate",
        type=int,
        choices=[0, 180],
        default=0,
        help=(
            "degrees to rotate inside-face (back) scans so they stand upright; "
            "0 if your ADF compensates, 180 if the back pages come out upside-down"
        ),
    )
    p.add_argument(
        "--rotate-all",
        type=int,
        choices=[0, 90, 180, 270],
        default=0,
        help=(
            "degrees clockwise to rotate EVERY scanned sheet before splitting "
            "(90/270 for sheets scanned sideways, 180 to flip the whole result).  "
            "Determined by the scanner's feed direction / how you loaded the stack, "
            "NOT by booklet structure, so it is manual: if the result is upside "
            "down rerun with --rotate-all 180; sideways -> 90 or 270"
        ),
    )
    p.add_argument(
        "--swap-faces",
        action="store_true",
        help="use if your ADF emits inside-face as even pages instead of covers-face",
    )
    p.add_argument(
        "--orientation",
        choices=["auto", "portrait", "landscape"],
        default="auto",
        help=(
            "output page orientation.  auto (default) decides from the sheet's aspect "
            "ratio: wider-than-tall sheets -> portrait pages (split left/right), "
            "taller-than-wide sheets -> landscape pages (split top/bottom)"
        ),
    )
    p.add_argument(
        "--plan", action="store_true", help="print the page mapping plan and exit"
    )
    return p


def run_split(args) -> int:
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

    slots = core.make_slots(n, back_rotate=back_rotate, swap_faces=args.swap_faces)
    ori = pdf.resolve_orientation(args.input, args.orientation, args.rotate_all)
    rotate_all = args.rotate_all

    if args.plan:
        print(
            f"# {n} pages = {sheets} sheets "
            f"(orient={ori}, back_rotate={back_rotate}, rotate_all={rotate_all})"
        )
        print("# page  <-  scan.page  half  rotate(total)")
        geom_ra = 0 if rotate_all in (90, 270) else rotate_all
        for s in slots:
            half, rot = pdf._geometry(ori, s.face, s.start_end, s.rotate, geom_ra)
            print(f"  {s.page:>4}  <-  {s.input_index:>4}  {half:<6} {rot}deg")
        return 0

    pdf.make_output(
        args.input, args.output, slots, orientation=ori, rotate_all=rotate_all
    )
    print(f"wrote {args.output} ({len(slots)} {ori} A4 pages, {sheets} sheets)")
    return 0


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return run_split(args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
