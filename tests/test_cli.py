"""CLI behavior tests."""

from booklet_unbind import cli, samplegen


def test_plan_uses_one_based_scan_pages(tmp_path, capsys):
    src = str(tmp_path / "scan.pdf")
    samplegen.generate(8, src)

    args = cli.build_parser().parse_args(["-i", src, "--plan"])
    assert cli.run_split(args) == 0

    output = capsys.readouterr().out
    assert "     1  <-     1" in output
    assert "     8  <-     1" in output


def test_missing_input_returns_error(tmp_path, capsys):
    missing = tmp_path / "missing.pdf"
    assert cli.main(["-i", str(missing), "-o", str(tmp_path / "out.pdf")]) == 2
    assert capsys.readouterr().err == (
        f"error: input PDF does not exist: {missing}\n"
    )


def test_invalid_input_returns_error(tmp_path, capsys):
    src = tmp_path / "invalid.pdf"
    src.write_bytes(b"not a PDF")

    assert cli.main(["-i", str(src), "-o", str(tmp_path / "out.pdf")]) == 2
    assert capsys.readouterr().err == (
        f"error: input PDF is invalid or unreadable: {src}\n"
    )


def test_empty_input_returns_error(tmp_path, capsys, monkeypatch):
    src = tmp_path / "empty.pdf"
    src.write_bytes(b"")

    class EmptyDocument:
        page_count = 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(cli.fitz, "open", lambda _: EmptyDocument())

    assert cli.main(["-i", str(src), "-o", str(tmp_path / "out.pdf")]) == 2
    assert capsys.readouterr().err == (
        f"error: input PDF has no pages: {src}\n"
    )


def test_same_input_and_output_returns_error(tmp_path, capsys):
    src = tmp_path / "scan.pdf"
    samplegen.generate(8, str(src))

    assert cli.main(["-i", str(src), "-o", str(src)]) == 2
    assert capsys.readouterr().err == (
        "error: output PDF path must differ from input PDF path\n"
    )


def test_missing_output_directory_returns_error(tmp_path, capsys):
    src = tmp_path / "scan.pdf"
    samplegen.generate(8, str(src))
    output = tmp_path / "missing" / "out.pdf"

    assert cli.main(["-i", str(src), "-o", str(output)]) == 2
    assert capsys.readouterr().err == (
        f"error: output PDF directory does not exist: {output}\n"
    )
