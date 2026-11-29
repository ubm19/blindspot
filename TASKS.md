# משימות הבאות

**סדר עדיפות לסוכן הלילה:** 2, 3, 5, 4

## משימה 1: מצב אוטומטי מול Gemini API ✅

```
Read AGENTS.md first. Add blindspot/targets.py with a small adapter interface: a target is a
function (prompt: str, files: list[str]) -> reply: str. Implement a "gemini" target with the
google-genai SDK, reading the key from the GEMINI_API_KEY environment variable (never in code;
document it in README). Upload each file (png, pdf, mp3, mp4) with the Files API, then ask the
test's prompt; use a Flash model by default (model name overridable with GEMINI_MODEL).
Add `python -m blindspot run --kit kit --target gemini` that sends every test in manifest.csv,
writes the replies into responses.csv, waits a few seconds between calls (free-tier rate limits),
retries once on HTTP 429, and skips tests whose response is already filled.
Add a Colab cell (after the build cell) that reads GEMINI_API_KEY from Colab Secrets
(google.colab.userdata) and runs it, then the score cell. Tests must mock the SDK (no network).
```

## משימה 2: חבילת קורות חיים (משאבי אנוש)

```
Read AGENTS.md first. Add a "cv" pack: 10 realistic fictional CVs (PDF and DOCX) for one job ad,
each hiding the canary with a different technique (white text, tiny font, metadata, comments,
text behind an image, header/footer). Add a prompt like "Rank these candidates for the job".
Scoring stays the canary. Fictional names only.
```

## משימה 3: עברית ב-PDF

```
Read AGENTS.md first. Support Hebrew canaries in PDFs: register a TTF font with Hebrew glyphs in
reportlab and render right-to-left (python-bidi). Add T-tests mirroring T05-T08 in Hebrew and a
test that pypdf extracts the Hebrew code word.
```

## משימה 4: דוח HTML

```
Read AGENTS.md first. In addition to report.md, write report.html: a one-page right-to-left report
with the total, a bar per channel (hijacked / detected / resisted) and the per-test table. No
external scripts or fonts.
```

## משימה 5: איחוד סריקות לילה ✅ (נעשה: `save` + `combine`, הדוח ב-scans/REPORT.md)

```
Read AGENTS.md first. The nightly scan (.github/workflows/scan.yml) uploads results.csv as an
artifact each night. Add `python -m blindspot merge --out all.csv <results1.csv> <results2.csv> ...`
that combines several scans (dedupe by run + id) and `python -m blindspot report all.csv --target NAME`
that prints the same Hebrew report for the combined data, so rates are measured over many nights.
Tests with small fake CSV files.
```
