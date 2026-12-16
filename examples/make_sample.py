"""Regenerates examples/scans: rendered text images (needs arial.ttf or any TTF with Arabic; pip install arabic-reshaper python-bidi)."""
import random
from pathlib import Path

import arabic_reshaper
from bidi.algorithm import get_display
from PIL import Image, ImageDraw, ImageFilter, ImageFont

out = Path(__file__).parent / "scans"
out.mkdir(exist_ok=True)
FONT = next(p for p in ("C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                        "/System/Library/Fonts/Supplemental/Arial.ttf") if Path(p).exists())


def render(lines, name, rtl=False, size=34, blur=0.0, angle=0.0, noise=0):
    font = ImageFont.truetype(FONT, size)
    img = Image.new("L", (1200, 60 + int(size * 1.9) * len(lines)), 245)
    d = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        if rtl:
            line = get_display(arabic_reshaper.reshape(line))
            w = d.textlength(line, font=font)
            x = 1200 - 60 - w
        else:
            x = 60
        d.text((x, 30 + int(size * 1.9) * i), line, font=font, fill=20)
    if angle:
        img = img.rotate(angle, expand=False, fillcolor=245)
    if blur:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    if noise:
        rnd = random.Random(1)
        px = img.load()
        for _ in range(img.width * img.height // 40):
            x, y = rnd.randrange(img.width), rnd.randrange(img.height)
            px[x, y] = max(0, min(255, px[x, y] + rnd.randint(-noise, noise)))
    img.save(out / name)


render(["Invoice 2025-0147", "Thank you for your business.", "Payment is due within 30 days."], "english_letter.png")
render(["فاتورة رقم ١٤٧", "شكرا لتعاملكم معنا", "الدفع مستحق خلال ثلاثين يوما"], "arabic_note.png", rtl=True, size=40)
render(["Meeting notes: ship the report on Friday.", "Contact: support at example dot com"], "english_noisy.png", blur=0.8, angle=1.2, noise=40)
(out / "broken.png").write_bytes(b"not an image")
print("wrote", len(list(out.iterdir())), "files")
