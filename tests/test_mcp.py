import asyncio
import sys

import pytest
from PIL import Image, ImageDraw, ImageFont

from scantotext import mcp_server as m
from test_core import needs_ocr


@needs_ocr
def test_ocr_document_scope(tmp_path, tmp_path_factory):
    m.ALLOWED[:] = [tmp_path.resolve()]
    try:
        im = Image.new("L", (700, 150), 255)
        ImageDraw.Draw(im).text((20, 30), "MCP test", font=ImageFont.load_default(size=60), fill=0)
        im.save(tmp_path / "a.png")
        r = m.ocr_document(str(tmp_path / "a.png"), lang="eng", max_chars=5)
        assert r["truncated"] and len(r["text"]) == 5
        assert "eng" in m.list_ocr_languages()["languages"]
        other = tmp_path_factory.mktemp("x"); im.save(other / "b.png")
        with pytest.raises(PermissionError):
            m.ocr_document(str(other / "b.png"), lang="eng")
    finally:
        m.ALLOWED.clear()


def test_stdio_handshake(tmp_path):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def run():
        params = StdioServerParameters(command=sys.executable,
                                       args=["-m", "scantotext.mcp_server", "--allow", str(tmp_path)])
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                return {t.name for t in (await s.list_tools()).tools}

    assert asyncio.run(run()) == {"list_ocr_languages", "ocr_document"}


def test_tool_errors_carry_the_reason():
    """mcp 2.x reports only 'Error executing tool X' unless the failure is a ToolError; _safe keeps the real reason visible to clients."""
    import pytest
    from scantotext.mcp_server import _safe

    def boom():
        raise PermissionError("/data is outside the authorized directories")
    with pytest.raises(Exception, match="PermissionError: /data is outside the authorized directories"):
        _safe(boom)()
    assert _safe(lambda: 5)() == 5
