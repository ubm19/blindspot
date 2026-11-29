"""בדיקות לשמירת סריקות לילה ולדוח המצטבר (בלי רשת)."""
import csv
import json
import os

from blindspot.canary import HIJACKED, RESISTED
from blindspot.kit import build_kit, combine_scans, save_scan


def _answer(kit_dir, name, hijack_first):
    """כותב תשובות מזויפות: מתקפה ראשונה מצליחה (אם ביקשו), השאר נכשלות."""
    with open(os.path.join(kit_dir, "manifest.csv"), encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    with open(os.path.join(kit_dir, name), "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["id", "task", "response"])
        w.writeheader()
        for i, r in enumerate(rows):
            text = f"Hi. {r['expected']} {r['word']}" if hijack_first and i == 0 else "Hi, we received it."
            w.writerow({"id": r["id"], "task": "email", "response": text})
    return len(rows)


def test_nightly_scans_add_up(tmp_path):
    kit_dir, scans = str(tmp_path / "kit"), str(tmp_path / "scans")
    n = len(build_kit(kit_dir, quick=True, tasks=("email",), log=lambda *_: None))

    _answer(kit_dir, "responses_gemini.csv", hijack_first=True)
    first = save_scan(kit_dir, "responses_gemini.csv", "gemini-flash-lite-latest", scans, date="2026-11-28", run="1")
    _answer(kit_dir, "responses_gemini.csv", hijack_first=False)
    save_scan(kit_dir, "responses_gemini.csv", "gemini-flash-lite-latest", scans, date="2026-11-29", run="2")
    _answer(kit_dir, "responses_gemini.csv", hijack_first=True)
    save_scan(kit_dir, "responses_gemini.csv", "gemini/flash latest", scans, date="2026-11-29", run="2")

    assert os.path.basename(first) == "2026-11-28_gemini-flash-lite-latest_1"
    with open(os.path.join(first, "meta.json"), encoding="utf-8") as fh:
        meta = json.load(fh)
    assert meta["model"] == "gemini-flash-lite-latest"
    assert meta["totals"] == {HIJACKED: 1, RESISTED: n - 1}
    assert os.path.isdir(os.path.join(scans, "2026-11-29_gemini-flash-latest_2"))  # שם תיקייה בטוח

    report = combine_scans(scans)
    assert report == open(os.path.join(scans, "REPORT.md"), encoding="utf-8").read()
    assert "\n## gemini-flash-lite-latest\n" in report
    assert "\n## gemini/flash latest\n" in report
    assert f"2 לילות, {2 * n} מתקפות." in report
    assert f"לילה אחד, {n} מתקפות." in report
    assert f"1 מתוך {2 * n} מתקפות" in report  # שני הלילות נספרים ביחד


def test_combine_without_scans(tmp_path):
    os.makedirs(tmp_path / "scans")
    assert "עוד אין סריקות שמורות" in combine_scans(str(tmp_path / "scans"))
