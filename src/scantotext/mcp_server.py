"""Optional MCP server (stdio): pip install "scantotext[mcp]"; run `scantotext-mcp --allow DIR [--tessdata DIR]`.

Read-only: input files must be inside allowed directories; nothing is written to disk. Text is returned truncated to max_chars.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path

from . import core

ALLOWED: list[Path] = []
TESSDATA: list[str | None] = [None]


def _check(path: str) -> str:
    p = Path(path).resolve()
    if not ALLOWED:
        raise ValueError("no allowed directories configured (use --allow)")
    if not any(p == r or r in p.parents for r in ALLOWED):
        raise PermissionError(f"{p} is outside the authorized directories")
    return str(p)


def list_ocr_languages() -> dict:
    """Languages installed for the local Tesseract."""
    return {"languages": core.available_languages(TESSDATA[0])}


def ocr_document(path: str, lang: str = "ara+eng", psm: int = 3, force_ocr: bool = False, max_chars: int = 20000) -> dict:
    """OCR an image or PDF (scanned or text). Returns text, mean word confidence (0-100) and warnings."""
    core.check_langs(lang, TESSDATA[0])
    r = core.ocr_file(_check(path), lang, psm, TESSDATA[0], True, force_ocr)
    if r.error:
        raise RuntimeError(r.error)
    return {"text": r.text[:max_chars], "truncated": len(r.text) > max_chars, "confidence": r.confidence, "words": r.words,
            "pages": r.pages, "method": r.method, "warnings": r.warnings}


def _safe(fn):
    """Report the real reason a tool failed (e.g. 'outside the authorized directories') instead of a generic error."""
    import functools
    try:
        from mcp.server.fastmcp.exceptions import ToolError
    except ImportError:
        from mcp.server.mcpserver.exceptions import ToolError

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ToolError:
            raise
        except Exception as e:  # noqa: BLE001 - deliberately broad: every failure becomes a readable tool error
            raise ToolError(f"{type(e).__name__}: {e}") from None
    return wrapper


def main() -> None:
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError:
        from mcp.server.mcpserver import MCPServer as FastMCP
    ap = argparse.ArgumentParser()
    ap.add_argument("--allow", action="append", default=[])
    ap.add_argument("--tessdata")
    a = ap.parse_args()
    env = [x for x in os.environ.get("SCANTOTEXT_ALLOWED_DIRS", "").split(os.pathsep) if x]
    ALLOWED[:] = [Path(x).resolve() for x in a.allow + env]
    TESSDATA[0] = a.tessdata
    mcp = FastMCP("scantotext")
    for fn in (list_ocr_languages, ocr_document):
        mcp.tool()(_safe(fn))
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
