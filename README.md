# ScanToText — Offline Arabic + English OCR

[![CI](https://github.com/wafaa0FA/scantotext-ocr-arabic-english/actions/workflows/ci.yml/badge.svg)](https://github.com/wafaa0FA/scantotext-ocr-arabic-english/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE) ![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)

Extract text from **images and scanned PDFs** with your local [Tesseract](https://github.com/tesseract-ocr/tesseract) install. Arabic and English out of the box (`ara+eng`), per-file confidence scores, batch folders, and nothing ever leaves your machine. No Python OCR package needed: ScanToText calls the `tesseract` program directly.

![demo](docs/demo.png)
*Screenshot rendered from the real captured output of `python -m scantotext demo`. Note the Arabic result: one line was missed and a digit misread. That is genuine engine behavior, not hidden.*

## Prerequisites
1. Tesseract 5 — Windows: `winget install UB-Mannheim.TesseractOCR`; macOS: `brew install tesseract tesseract-lang`; Linux: `apt install tesseract-ocr tesseract-ocr-ara`.
2. Language data for what you need. Check with `scantotext langs`. If `ara` is missing, download `ara.traineddata` from [tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) into a folder and pass `--tessdata FOLDER` (or set `TESSDATA_PREFIX`). Use [tessdata_best](https://github.com/tesseract-ocr/tessdata_best) for higher accuracy at lower speed.

The benchmark and the Arabic tests need the `ara` language data from step 2 (tests that need Tesseract or a language skip automatically when it is missing; the benchmark stops with an explanatory error).

## Install and run
```bash
git clone https://github.com/wafaa0FA/scantotext-ocr-arabic-english.git && cd scantotext-ocr-arabic-english
python -m pip install -e .
python -m scantotext demo
```
```bash
scantotext text invoice.png --lang eng
scantotext run ./scans ./text --lang ara+eng        # every image/PDF -> DEST/*.txt
scantotext run report.pdf ./text                    # PDF: uses its text layer if present, else OCRs embedded page images
scantotext run ./scans ./text --force-ocr --psm 6 --json
scantotext langs
```

```mermaid
flowchart LR
  F[image / PDF] --> T{PDF with text layer?}
  T -->|yes| X[extract text]
  T -->|no| P[grayscale + autocontrast]
  F -->|image| P
  P --> O[tesseract subprocess, tsv output]
  O --> C[group lines, mean word confidence]
  C --> W[(DEST/name.txt)]
  X --> W
```

## Optional MCP server (stdio)
```bash
pip install -e ".[mcp]"
scantotext-mcp --allow ~/scans --tessdata ~/tessdata
```
Tools: `ocr_document` (returns truncated text, confidence, warnings) and `list_ocr_languages`. Read-only: nothing is written and paths must be inside allowed directories. The CLI works without MCP.

### MCP client configuration
Install the package with its MCP extra into the Python your client will use (`python -m pip install -e ".[mcp]"`), then register the server. `python -m scantotext.mcp_server` works on Windows, macOS and Linux without relying on PATH.

**Claude Desktop** (`claude_desktop_config.json`):
```json
{
  "mcpServers": {
    "scantotext": {
      "command": "python",
      "args": ["-m", "scantotext.mcp_server", "--allow", "/path/to/folder"]
    }
  }
}
```
**Claude Code:** `claude mcp add scantotext -- python -m scantotext.mcp_server --allow /path/to/folder`

Any other stdio MCP client takes the same command and arguments. Use an absolute path to the right interpreter (for example your virtual environment's `python`) if `python` is not the one with ScanToText installed. `--allow` may be repeated; `SCANTOTEXT_ALLOWED_DIRS` (path-separator list) is an alternative. With no allowed directory the server refuses every path.

**What was verified** (real stdio sessions, see `tests/test_mcp.py`): the server starts, tools are discovered, tools return structured results on the bundled sample data, paths outside the allowed directories are refused with a readable reason and no side effect. Both tools are read-only.

## Supported formats and limitations
- Images: PNG, JPEG, TIFF (first page), BMP, WebP. PDFs: text-layer extraction, or OCR of **embedded page images** (typical for scanners). Vector-only pages without text or images produce a warning (no rasterizer is bundled).
- Quality depends heavily on scan quality (300 dpi recommended), language data and page layout. Handwriting, tables, curved pages and multi-column layouts are not handled specially.
- Arabic: digits (Arabic-Indic) are misread more often; one benchmark finding was that clean 36 px Arabic lines sometimes returned **empty** output while 20 px text read almost perfectly. If a page looks empty try `--psm 6` or `--psm 7`, different resolution, or `tessdata_best`. Always proofread.
- Arabic results depend on the font and the language data. In GitHub Actions on Ubuntu (apt `tesseract-ocr-ara`), a test image rendered with DejaVu Sans returned no text even when `tesseract` was called directly, so that one Arabic test is skipped there (English OCR tests run on all platforms). On macOS runners the test is skipped too (no Arabic-capable font in the test's list). Arabic OCR was verified by hand only on a Windows development machine, with Arial-rendered text and `tessdata_fast`; CI skips that test on all three systems.
- Output is plain text in Tesseract's logical order; right-to-left display depends on your viewer.
- Upscaling is not applied by default (it hurt Arabic in benchmarks).

## Platform support
GitHub Actions installs the package, runs the test suite and runs the demo on **Ubuntu, Windows and macOS** with **Python 3.10, 3.12 and 3.13** (9 jobs) on every push; all 9 jobs passed on the commit that added this section (Ubuntu 15 passed / 1 skipped, Windows 15 passed / 1 skipped, macOS 15 passed / 1 skipped). The CI badge at the top shows the current status. Other Python versions and operating-system releases were not tested. CI installs Tesseract and the Arabic data on each system. One Arabic rendering test is skipped on all three because it depends on the font and data (see Limitations); the English OCR tests ran everywhere. Arabic accuracy was checked by hand only on a Windows development machine.

## Tests and benchmark
```bash
python -m pip install -e ".[dev]"     # test dependencies (pytest, mcp)
python -m pytest -q           # 15 tests; Tesseract-dependent tests skip if Tesseract/language data are missing
python benchmarks/bench.py --write
```
See [BENCHMARK_RESULTS.md](BENCHMARK_RESULTS.md): CER/WER on rendered English and Arabic sentences under four degradation levels. The benchmark is **synthetic and easy**; it also drove a real fix (default upscaling was removed after it hurt Arabic accuracy).

License: MIT (Tesseract is a separate program, Apache-2.0).
