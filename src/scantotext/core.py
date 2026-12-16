"""ScanToText engine: thin, safe wrapper around a local Tesseract install (no network, no Python OCR package)."""
from __future__ import annotations

import csv
import io
import os
import shutil
import statistics
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}
DOC_EXT = IMAGE_EXT | {".pdf"}
WIN_PATHS = [r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"]
LANG_RE = r"^[A-Za-z_]+(\+[A-Za-z_]+)*$"


class ScanError(Exception):
    pass


def find_tesseract() -> str:
    p = os.environ.get("TESSERACT_BIN") or shutil.which("tesseract") or next((x for x in WIN_PATHS if Path(x).exists()), None)
    if not p:
        raise ScanError("Tesseract not found. Install it (Windows: winget install UB-Mannheim.TesseractOCR; macOS: brew install tesseract; "
                        "Linux: apt install tesseract-ocr) or set TESSERACT_BIN.")
    return p


def _env(tessdata: str | None) -> dict:
    e = dict(os.environ)
    if tessdata:
        e["TESSDATA_PREFIX"] = str(tessdata)
    return e


def available_languages(tessdata: str | None = None) -> list[str]:
    p = subprocess.run([find_tesseract(), "--list-langs"], capture_output=True, text=True, env=_env(tessdata))
    return [l.strip() for l in p.stdout.splitlines()[1:] if l.strip() and l.strip() != "osd"]


def check_langs(lang: str, tessdata: str | None) -> None:
    import re
    if not re.match(LANG_RE, lang):
        raise ScanError(f"invalid language spec {lang!r}; use e.g. eng or ara+eng")
    have = set(available_languages(tessdata))
    missing = [l for l in lang.split("+") if l not in have]
    if missing:
        raise ScanError(f"language data missing: {', '.join(missing)} (installed: {', '.join(sorted(have)) or 'none'}). "
                        f"Download <lang>.traineddata from https://github.com/tesseract-ocr/tessdata_fast into your tessdata folder "
                        f"or pass --tessdata.")


def preprocess(im: Image.Image, upscale: float = 1.0) -> Image.Image:
    """Grayscale + autocontrast (+ optional upscale). Upscaling is opt-in: it helped nothing and hurt Arabic in benchmarks."""
    im = ImageOps.exif_transpose(im).convert("L")
    if upscale and upscale != 1.0:
        im = im.resize((int(im.width * upscale), int(im.height * upscale)), Image.LANCZOS)
    return ImageOps.autocontrast(im)


@dataclass
class OcrResult:
    source: str
    text: str = ""
    confidence: float | None = None
    words: int = 0
    pages: int = 1
    seconds: float = 0.0
    method: str = "ocr"        # ocr | pdf-text
    error: str | None = None
    warnings: list = field(default_factory=list)


def _tesseract_tsv(img_path: Path, lang: str, psm: int, tessdata: str | None) -> tuple[str, float | None, int]:
    p = subprocess.run([find_tesseract(), str(img_path), "stdout", "-l", lang, "--psm", str(psm), "-c", "tessedit_create_tsv=1"],
                       capture_output=True, text=True, encoding="utf-8", env=_env(tessdata))
    if p.returncode != 0:
        raise ScanError(f"tesseract failed: {p.stderr.strip().splitlines()[-1] if p.stderr.strip() else p.returncode}")
    rows = list(csv.DictReader(io.StringIO(p.stdout), delimiter="\t", quoting=csv.QUOTE_NONE))
    lines: dict[tuple, list[str]] = {}
    confs = []
    for r in rows:
        t = (r.get("text") or "").strip()
        if r.get("level") == "5" and t:
            lines.setdefault((r["page_num"], r["block_num"], r["par_num"], r["line_num"]), []).append(t)
            try:
                c = float(r["conf"])
                if c >= 0:
                    confs.append(c)
            except (TypeError, ValueError):
                pass
    text = "\n".join(" ".join(w) for w in lines.values())
    return text, (round(statistics.mean(confs), 1) if confs else None), len(confs)


def ocr_image(im: Image.Image, lang="ara+eng", psm=3, tessdata=None, do_preprocess=True) -> tuple[str, float | None, int]:
    if do_preprocess:
        im = preprocess(im)
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "page.png"
        im.save(f)
        return _tesseract_tsv(f, lang, psm, tessdata)


def ocr_file(path, lang="ara+eng", psm=3, tessdata=None, do_preprocess=True, force_ocr=False) -> OcrResult:
    p = Path(path)
    res = OcrResult(str(p))
    t0 = time.perf_counter()
    try:
        if not p.is_file():
            raise ScanError(f"file not found: {p}")
        ext = p.suffix.lower()
        if ext == ".pdf":
            _ocr_pdf(p, res, lang, psm, tessdata, do_preprocess, force_ocr)
        elif ext in IMAGE_EXT:
            with Image.open(p) as im:
                im.load()
                res.text, res.confidence, res.words = ocr_image(im, lang, psm, tessdata, do_preprocess)
        else:
            raise ScanError(f"unsupported format {ext!r}")
        if not res.text.strip():
            res.warnings.append("no text recognized (blank page, very low quality, or wrong language)")
    except (ScanError, UnidentifiedImageError, OSError, Image.DecompressionBombError) as e:
        res.error = f"{type(e).__name__}: {e}" if not isinstance(e, ScanError) else str(e)
    res.seconds = time.perf_counter() - t0
    return res


def _ocr_pdf(p: Path, res: OcrResult, lang, psm, tessdata, do_pre, force_ocr) -> None:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError
    try:
        r = PdfReader(str(p))
        if r.is_encrypted and r.decrypt("") == 0:
            raise ScanError("PDF is password protected")
        pages = list(r.pages)
    except PyPdfError as e:
        raise ScanError(f"cannot read PDF: {e}") from e
    res.pages = len(pages)
    texts, confs, words = [], [], 0
    for i, pg in enumerate(pages, 1):
        layer = (pg.extract_text() or "").strip()
        if layer and not force_ocr:
            texts.append(layer); res.method = "pdf-text"
            continue
        imgs = list(pg.images)
        if not imgs:
            res.warnings.append(f"page {i}: no text layer and no embedded image to OCR")
            texts.append("")
            continue
        page_txt = []
        for im_obj in imgs:
            t, c, w = ocr_image(im_obj.image, lang, psm, tessdata, do_pre)
            page_txt.append(t); words += w
            if c is not None:
                confs.append(c)
        texts.append("\n".join(page_txt))
        res.method = "ocr"
    res.text = "\n\n".join(f"--- page {i} ---\n{t}" for i, t in enumerate(texts, 1)) if len(texts) > 1 else (texts[0] if texts else "")
    res.words = words
    res.confidence = round(statistics.mean(confs), 1) if confs else None


def run_batch(src, dest, lang="ara+eng", psm=3, tessdata=None, do_preprocess=True, force_ocr=False, overwrite=False,
              recursive=False) -> list[OcrResult]:
    src, dest = Path(src).resolve(), Path(dest).resolve()
    check_langs(lang, tessdata)
    if src.is_file():
        files, base = [src], src.parent
    elif src.is_dir():
        if dest == src or src in dest.parents or dest in src.parents:
            raise ScanError("destination must be a separate folder, not inside or around the source")
        it = src.rglob("*") if recursive else src.iterdir()
        files, base = sorted(p for p in it if p.is_file() and p.suffix.lower() in DOC_EXT), src
    else:
        raise ScanError(f"not found: {src}")
    dest.mkdir(parents=True, exist_ok=True)
    out = []
    for f in files:
        target = dest / f.relative_to(base).with_suffix(".txt")
        if target.exists() and not overwrite:
            r = OcrResult(str(f)); r.warnings.append("skipped: output exists (use --overwrite)"); out.append(r); continue
        r = ocr_file(f, lang, psm, tessdata, do_preprocess, force_ocr)
        if not r.error:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(r.text, encoding="utf-8")
        out.append(r)
    return out
