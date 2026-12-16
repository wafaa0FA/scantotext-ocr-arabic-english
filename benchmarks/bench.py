"""Reproducible benchmark: python benchmarks/bench.py [--write]
Requires: Tesseract with eng + ara data (set TESSDATA_PREFIX if needed), arial.ttf/DejaVu, pip install arabic-reshaper python-bidi.

Renders known sentences to images under four degradation levels, runs ScanToText, and scores character error rate (CER)
and word error rate (WER) against the ground truth (Levenshtein distance). Also reports speed and mean engine confidence.
Synthetic rendered text is an EASY case compared with real scans.
"""
import platform
import random
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import arabic_reshaper
from bidi.algorithm import get_display
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from scantotext import core  # noqa: E402

FONT = next(p for p in ("C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                        "/System/Library/Fonts/Supplemental/Arial.ttf") if Path(p).exists())
EN = ["The quarterly report is due on Friday afternoon.", "Please send the signed contract back to our office.",
      "Customer support is available every weekday morning.", "Invoices are payable within thirty days of receipt.",
      "The meeting has moved to the large conference room.", "All employees must complete the safety training.",
      "Our warehouse ships orders within two business days.", "Remember to back up your important files regularly.",
      "The new software update fixes several known issues.", "Thank you for choosing our company for your project."]
AR = ["الدفع مستحق خلال ثلاثين يوما", "شكرا لتعاملكم معنا", "تم استلام الطلب بنجاح", "يرجى مراجعة العقد قبل التوقيع",
      "المكتبة مفتوحة من الصباح حتى المساء", "سيتم إرسال التقرير يوم الخميس", "هذا المستند سري ومخصص للاستخدام الداخلي",
      "نحن نقدم خدمات الدعم الفني على مدار الساعة", "الاجتماع القادم سيعقد في قاعة المؤتمرات", "نرجو تأكيد الحضور قبل نهاية الأسبوع"]
CONDITIONS = {  # name: (font size, blur, noise, rotation degrees)
    "clean (36 px)": (36, 0.0, 0, 0.0), "small text (20 px)": (20, 0.0, 0, 0.0),
    "blur + noise + 1.2 deg skew": (32, 0.8, 40, 1.2), "heavy blur + noise + 2.5 deg skew": (32, 1.4, 70, 2.5)}


def render(text, rtl, size, blur, noise, angle, seed):
    font = ImageFont.truetype(FONT, size)
    s = get_display(arabic_reshaper.reshape(text)) if rtl else text
    w = 1400
    im = Image.new("L", (w, size * 3), 245)
    d = ImageDraw.Draw(im)
    tw = d.textlength(s, font=font)
    d.text((w - 50 - tw if rtl else 50, size), s, font=font, fill=20)
    if angle:
        im = im.rotate(angle, fillcolor=245)
    if blur:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    if noise:
        rnd = random.Random(seed)
        px = im.load()
        for _ in range(im.width * im.height // 40):
            x, y = rnd.randrange(im.width), rnd.randrange(im.height)
            px[x, y] = max(0, min(255, px[x, y] + rnd.randint(-noise, noise)))
    return im


def lev(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def norm(s):
    return " ".join(s.replace("\u200f", "").replace("\u200e", "").split())


def score(truth, got):
    t, g = norm(truth), norm(got)
    cer = lev(t, g) / max(1, len(t))
    wt, wg = t.split(), g.split()
    wer = lev(wt, wg) / max(1, len(wt))
    return cer, wer


core.check_langs("ara+eng", None)
rows, total_t, total_imgs = [], 0.0, 0
tmp = Path(tempfile.mkdtemp(prefix="scantotext-bench-"))
for script, corpus, rtl, lang in (("English", EN, False, "eng"), ("English (default ara+eng model)", EN, False, "ara+eng"),
                                  ("Arabic", AR, True, "ara+eng")):
    for cname, (size, blur, noise, angle) in CONDITIONS.items():
        cers, wers, confs, ts = [], [], [], []
        for i, sent in enumerate(corpus):
            f = tmp / f"{abs(hash((script, cname, i)))}.png"
            render(sent, rtl, size, blur, noise, angle, i).save(f)
            t0 = time.perf_counter()
            r = core.ocr_file(f, lang=lang)
            ts.append(time.perf_counter() - t0)
            c, w = score(sent, r.text)
            cers.append(c); wers.append(w)
            if r.confidence is not None:
                confs.append(r.confidence)
        total_t += sum(ts); total_imgs += len(ts)
        rows.append((script, cname, statistics.mean(cers), statistics.mean(wers), statistics.mean(confs) if confs else float("nan"),
                     sum(1 for x in cers if x == 0), len(corpus)))

tess = subprocess.run([core.find_tesseract(), "--version"], capture_output=True, text=True).stdout.splitlines()[0]
body = "\n".join(f"| {s} | {c} | {100 * cer:.2f}% | {100 * wer:.2f}% | {cf:.1f} | {ex}/{n} |" for s, c, cer, wer, cf, ex, n in rows)
report = f"""# Benchmark results

Run: `python benchmarks/bench.py` on {platform.system()} {platform.release()}, Python {platform.python_version()}, {platform.processor() or platform.machine()}.
Engine: {tess}; language data: tessdata_fast (`eng`, `ara`). Dataset: {len(EN)} English + {len(AR)} Arabic sentences, each rendered under 4 conditions
({total_imgs} OCR runs; mean {1000 * total_t / total_imgs:.0f} ms per image on CPU).

| Script (language model) | Condition | CER | WER | Mean engine confidence | Exact matches |
|---|---|---|---|---|---|
{body}

CER/WER = Levenshtein distance / reference length (characters / words), lower is better. Whitespace and bidi marks are normalized.

Methodology: sentences are rendered with Arial (Arabic via arabic-reshaper + python-bidi), then blurred/noised/rotated per condition.
This is an **easy, synthetic** benchmark: real scans (stains, curved pages, mixed fonts, handwriting, tables) will score worse.
Arabic text contains no digits (digit handling is weaker, see README). Fast models (`tessdata_fast`) trade some accuracy for speed;
`tessdata_best` may score higher but is slower. Single run, no repeat averaging.
"""
print(report)
if "--write" in sys.argv:
    (Path(__file__).resolve().parents[1] / "BENCHMARK_RESULTS.md").write_text(report, encoding="utf-8")
