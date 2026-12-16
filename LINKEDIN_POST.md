Cloud OCR means uploading your invoices and contracts to someone else's server. I built ScanToText to do Arabic and English OCR entirely offline, on top of a local Tesseract install.

It handles images and scanned PDFs (text layer if present, otherwise OCR of the embedded page images), writes one .txt per file, and reports a mean confidence score so you know which pages to proofread. Missing language data gives a clear fix-it message instead of a stack trace. It calls the tesseract program directly (no Python OCR package), and an optional read-only MCP server restricted to folders you allow can expose it to AI assistants.

Measured on my machine (Windows 11, Tesseract 5.4 with tessdata_fast) on rendered sentences with known ground truth, 120 OCR runs, about 145 ms per image:
- English: 0% character error rate on all four degradation levels (blur, noise, skew up to 2.5 degrees)
- Arabic: 0.0% to 0.3% CER on small and moderately degraded text, 10.6% under heavy degradation
- But clean 36 px Arabic lines hit 30% CER: 3 of 10 lines came back empty. I left that in the results and the README.
- The benchmark also made me remove default upscaling, which had hurt Arabic accuracy.

Caveat: this is synthetic rendered text, an easy case. Real scans, handwriting and Arabic digits will do worse, so proofread.

Try it: `python -m scantotext demo` (needs Tesseract)

Repo: [GitHub URL placeholder]

#Python #OCR #Arabic #Tesseract #OpenSource #Privacy
