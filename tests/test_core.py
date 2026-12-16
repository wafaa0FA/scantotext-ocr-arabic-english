import subprocess
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from scantotext import core
from scantotext.cli import main


def _have(lang="eng"):
    try:
        return lang in core.available_languages()
    except Exception:
        return False


needs_ocr = pytest.mark.skipif(not _have("eng"), reason="Tesseract with eng data not available")


def text_image(path: Path, lines=("Hello world", "Invoice 12345"), size=44):
    font = ImageFont.load_default(size=size)
    im = Image.new("L", (900, 40 + int(size * 1.6) * len(lines)), 255)
    d = ImageDraw.Draw(im)
    for i, l in enumerate(lines):
        d.text((30, 20 + int(size * 1.6) * i), l, font=font, fill=0)
    im.save(path)
    return path


# ---------- no Tesseract needed ----------
def test_missing_tesseract_message(monkeypatch):
    import shutil
    monkeypatch.setattr(shutil, "which", lambda n: None)
    monkeypatch.setattr(core, "WIN_PATHS", [])
    monkeypatch.delenv("TESSERACT_BIN", raising=False)
    with pytest.raises(core.ScanError, match="Tesseract not found"):
        core.find_tesseract()


def test_language_spec_validation(monkeypatch):
    monkeypatch.setattr(core, "available_languages", lambda t=None: ["eng"])
    for bad in ("eng;rm -rf", "eng+", "", "../x"):
        with pytest.raises(core.ScanError):
            core.check_langs(bad, None)
    with pytest.raises(core.ScanError, match="missing: ara"):
        core.check_langs("ara+eng", None)
    core.check_langs("eng", None)


def test_tsv_parsing_groups_lines_and_confidence(monkeypatch):
    tsv = ("level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
           "1\t1\t0\t0\t0\t0\t0\t0\t10\t10\t-1\t\n"
           "5\t1\t1\t1\t1\t1\t0\t0\t5\t5\t90\tHello\n"
           "5\t1\t1\t1\t1\t2\t0\t0\t5\t5\t80\tworld\n"
           "5\t1\t1\t1\t2\t1\t0\t0\t5\t5\t70\tBye\n"
           "5\t1\t1\t1\t2\t2\t0\t0\t5\t5\t-1\t \n")
    monkeypatch.setattr(core, "find_tesseract", lambda: "tesseract")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, tsv, ""))
    text, conf, n = core._tesseract_tsv(Path("x.png"), "eng", 3, None)
    assert text == "Hello world\nBye" and conf == 80.0 and n == 3


def test_tesseract_failure_surfaces(monkeypatch):
    monkeypatch.setattr(core, "find_tesseract", lambda: "tesseract")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "boom\nfatal problem"))
    with pytest.raises(core.ScanError, match="fatal problem"):
        core._tesseract_tsv(Path("x.png"), "eng", 3, None)


def test_preprocess_gray_and_optional_upscale():
    im = core.preprocess(Image.new("RGB", (100, 50), (200, 10, 10)))
    assert im.mode == "L" and im.size == (100, 50)
    assert core.preprocess(Image.new("RGB", (100, 50)), upscale=2).size == (200, 100)


def test_ocr_file_errors_are_captured(tmp_path):
    assert "not found" in core.ocr_file(tmp_path / "nope.png").error
    (tmp_path / "x.xyz").write_text("a")
    assert "unsupported" in core.ocr_file(tmp_path / "x.xyz").error
    (tmp_path / "bad.png").write_bytes(b"junk")
    assert core.ocr_file(tmp_path / "bad.png").error


# ---------- integration with real Tesseract ----------
@needs_ocr
def test_ocr_english_image(tmp_path):
    r = core.ocr_file(text_image(tmp_path / "a.png"), lang="eng")
    assert not r.error and "Hello world" in r.text and "12345" in r.text
    assert r.confidence and r.confidence > 70 and r.words >= 4


@needs_ocr
def test_blank_image_warns(tmp_path):
    Image.new("L", (400, 300), 255).save(tmp_path / "blank.png")
    r = core.ocr_file(tmp_path / "blank.png", lang="eng")
    assert not r.error and r.warnings


@needs_ocr
def test_scanned_pdf_uses_ocr(tmp_path):
    img = Image.open(text_image(tmp_path / "a.png")).convert("RGB")
    img.save(tmp_path / "scan.pdf")  # image-only PDF, no text layer
    r = core.ocr_file(tmp_path / "scan.pdf", lang="eng")
    assert r.method == "ocr" and "Hello" in r.text


@needs_ocr
def test_pdf_with_text_layer_skips_ocr_unless_forced(tmp_path):
    rl = pytest.importorskip("reportlab.pdfgen.canvas")
    c = rl.Canvas(str(tmp_path / "t.pdf")); c.drawString(72, 700, "Native text layer"); c.save()
    r = core.ocr_file(tmp_path / "t.pdf", lang="eng")
    assert r.method == "pdf-text" and "Native text layer" in r.text and r.confidence is None
    r2 = core.ocr_file(tmp_path / "t.pdf", lang="eng", force_ocr=True)
    assert r2.method == "ocr" or r2.warnings  # no embedded image to OCR -> warning, not a crash


@needs_ocr
def test_batch_skip_overwrite_and_error_isolation(tmp_path):
    d = tmp_path / "in"; d.mkdir()
    text_image(d / "a.png"); (d / "bad.png").write_bytes(b"junk")
    res = core.run_batch(d, tmp_path / "o", lang="eng")
    assert [bool(r.error) for r in res] == [False, True]
    assert (tmp_path / "o/a.txt").exists() and not (tmp_path / "o/bad.txt").exists()
    again = core.run_batch(d, tmp_path / "o", lang="eng")
    assert any("skipped" in " ".join(r.warnings) for r in again)
    with pytest.raises(core.ScanError):
        core.run_batch(d, d / "sub", lang="eng")


@pytest.mark.skipif(not _have("ara"), reason="Arabic data not installed")
def test_arabic_recognition(tmp_path):
    import arabic_reshaper
    from bidi.algorithm import get_display
    font_path = next((p for p in ("C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf") if Path(p).exists()), None)
    if not font_path:
        pytest.skip("no Arabic-capable font")
    font = ImageFont.truetype(font_path, 48)
    im = Image.new("L", (900, 160), 255)
    s = get_display(arabic_reshaper.reshape("الدفع مستحق خلال ثلاثين يوما"))
    ImageDraw.Draw(im).text((900 - 40 - ImageDraw.Draw(im).textlength(s, font=font), 40), s, font=font, fill=0)
    im.save(tmp_path / "ar.png")
    r = core.ocr_file(tmp_path / "ar.png", lang="ara+eng")
    import subprocess
    raw = subprocess.run([core.find_tesseract(), str(tmp_path / "ar.png"), "-", "-l", "ara", "--psm", "3"], capture_output=True, text=True, encoding="utf-8")
    diag = f"font={font_path} im={im.size} warnings={r.warnings} raw_ara={raw.stdout!r}"
    if not r.text.strip() and not raw.stdout.strip():
        # Tesseract itself returns nothing for this rendering (seen with DejaVu Sans + Ubuntu's tesseract-ocr-ara on CI): an engine/font/data
        # limitation, not a wrapper bug. A wrapper bug (raw output present, ours empty) still fails below.
        pytest.skip("Tesseract returned no text for this font rendering even when called directly: " + diag)
    assert "مستحق" in r.text, diag


@needs_ocr
def test_cli(tmp_path, capsys):
    f = text_image(tmp_path / "a.png")
    assert main(["text", str(f), "--lang", "eng"]) == 0
    assert "Hello world" in capsys.readouterr().out
    assert main(["run", str(f), str(tmp_path / "o"), "--lang", "eng"]) == 0
    assert main(["run", str(f), str(tmp_path / "o2"), "--lang", "zzz"]) == 2
    assert main(["langs"]) == 0
    assert main(["demo"]) == 0
