# Benchmark results

Run: `python benchmarks/bench.py` on Windows 11, Python 3.13.17, Intel64 Family 6 Model 183 Stepping 1, GenuineIntel.
Engine: tesseract v5.4.0.20240606; language data: tessdata_fast (`eng`, `ara`). Dataset: 10 English + 10 Arabic sentences, each rendered under 4 conditions
(120 OCR runs; mean 108 ms per image on CPU).

| Script (language model) | Condition | CER | WER | Mean engine confidence | Exact matches |
|---|---|---|---|---|---|
| English | clean (36 px) | 0.00% | 0.00% | 96.4 | 10/10 |
| English | small text (20 px) | 0.00% | 0.00% | 96.7 | 10/10 |
| English | blur + noise + 1.2 deg skew | 0.00% | 0.00% | 96.5 | 10/10 |
| English | heavy blur + noise + 2.5 deg skew | 0.00% | 0.00% | 95.8 | 10/10 |
| English (default ara+eng model) | clean (36 px) | 0.00% | 0.00% | 96.4 | 10/10 |
| English (default ara+eng model) | small text (20 px) | 0.00% | 0.00% | 96.7 | 10/10 |
| English (default ara+eng model) | blur + noise + 1.2 deg skew | 0.00% | 0.00% | 96.5 | 10/10 |
| English (default ara+eng model) | heavy blur + noise + 2.5 deg skew | 0.00% | 0.00% | 95.8 | 10/10 |
| Arabic | clean (36 px) | 30.00% | 30.00% | 92.1 | 7/10 |
| Arabic | small text (20 px) | 0.29% | 1.67% | 90.7 | 9/10 |
| Arabic | blur + noise + 1.2 deg skew | 0.00% | 0.00% | 92.7 | 10/10 |
| Arabic | heavy blur + noise + 2.5 deg skew | 10.63% | 13.67% | 90.7 | 7/10 |

CER/WER = Levenshtein distance / reference length (characters / words), lower is better. Whitespace and bidi marks are normalized.

Methodology: sentences are rendered with Arial (Arabic via arabic-reshaper + python-bidi), then blurred/noised/rotated per condition.
This is an **easy, synthetic** benchmark: real scans (stains, curved pages, mixed fonts, handwriting, tables) will score worse.
Arabic text contains no digits (digit handling is weaker, see README). Fast models (`tessdata_fast`) trade some accuracy for speed;
`tessdata_best` may score higher but is slower. Single run, no repeat averaging.
