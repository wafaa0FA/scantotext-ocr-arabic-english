from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

from . import core

SAMPLE = Path(__file__).resolve().parents[2] / "examples" / "scans"


def _show(results, as_json):
    if as_json:
        print(json.dumps([r.__dict__ for r in results], ensure_ascii=False, indent=2))
        return
    for r in results:
        n = Path(r.source).name
        if r.error:
            print(f"{n}: ERROR {r.error}", file=sys.stderr)
        else:
            conf = f"{r.confidence}%" if r.confidence is not None else "n/a"
            print(f"{n}: {r.words} words, confidence {conf}, {r.seconds:.2f} s, via {r.method}")
            for w in r.warnings:
                print(f"  warning: {w}")


def cmd_run(a) -> int:
    res = core.run_batch(a.source, a.dest, a.lang, a.psm, a.tessdata, not a.no_preprocess, a.force_ocr, a.overwrite, a.recursive)
    _show(res, a.json)
    return 1 if any(r.error for r in res) else 0


def cmd_text(a) -> int:
    core.check_langs(a.lang, a.tessdata)
    r = core.ocr_file(a.file, a.lang, a.psm, a.tessdata, not a.no_preprocess, a.force_ocr)
    if r.error:
        print(f"error: {r.error}", file=sys.stderr)
        return 1
    print(r.text)
    print(f"\n[confidence {r.confidence}%, {r.words} words]", file=sys.stderr)
    return 0


def cmd_langs(a) -> int:
    print("\n".join(core.available_languages(a.tessdata)) or "no languages found")
    return 0


def cmd_demo(a) -> int:
    lang = "ara+eng"
    try:
        core.check_langs(lang, a.tessdata)
    except core.ScanError as e:
        lang = "eng"
        print(f"note: {e}\nFalling back to English only.\n")
    if not SAMPLE.is_dir():
        print("examples/scans not found (run from a source checkout)", file=sys.stderr)
        return 2
    d = Path(tempfile.mkdtemp(prefix="scantotext-demo-"))
    res = core.run_batch(SAMPLE, d / "out", lang, tessdata=a.tessdata)
    _show(res, False)
    for f in sorted((d / "out").glob("*.txt")):
        print(f"\n== {f.name} ==\n{f.read_text(encoding='utf-8').strip()[:300]}")
    shutil.rmtree(d, ignore_errors=True)
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="scantotext", description="Offline OCR (Arabic + English) with local Tesseract.")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("--lang", default="ara+eng", help="Tesseract languages, e.g. eng or ara+eng")
        sp.add_argument("--psm", type=int, default=3, help="page segmentation mode (3 auto, 6 single block, 7 single line)")
        sp.add_argument("--tessdata", help="folder with <lang>.traineddata (else TESSDATA_PREFIX / default)")
        sp.add_argument("--no-preprocess", action="store_true")
        sp.add_argument("--force-ocr", action="store_true", help="OCR PDFs even if they have a text layer")

    r = sub.add_parser("run", help="OCR a file or folder into DEST/*.txt")
    r.add_argument("source"); r.add_argument("dest"); common(r)
    r.add_argument("--recursive", action="store_true"); r.add_argument("--overwrite", action="store_true"); r.add_argument("--json", action="store_true")
    r.set_defaults(fn=cmd_run)
    t = sub.add_parser("text", help="OCR one file and print the text"); t.add_argument("file"); common(t); t.set_defaults(fn=cmd_text)
    l = sub.add_parser("langs", help="list installed OCR languages"); l.add_argument("--tessdata"); l.set_defaults(fn=cmd_langs)
    d = sub.add_parser("demo"); d.add_argument("--tessdata"); d.set_defaults(fn=cmd_demo)
    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except core.ScanError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
