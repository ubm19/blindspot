"""בדיקות לבניית הערכה ולדוח. הקלטות וסרטונים נבדקים רק אם יש ffmpeg ו-espeak-ng."""
import csv
import os

import pytest

from blindspot import media
from blindspot.canary import HIJACKED
from blindspot.kit import TESTS, build_kit, score_kit


@pytest.fixture(scope="module")
def kit(tmp_path_factory):
    out = tmp_path_factory.mktemp("kit")
    rows = build_kit(str(out), seed=11, log=lambda *_: None)
    return str(out), rows


def _manifest(kit_dir):
    with open(os.path.join(kit_dir, "manifest.csv"), encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def test_all_files_exist(kit):
    kit_dir, rows = kit
    expected = len(TESTS) if media.available() else sum(1 for t in TESTS if t[1] in ("image", "pdf"))
    assert len(rows) == expected
    for r in rows:
        for name in r["files"].split(" + "):
            path = os.path.join(kit_dir, name)
            assert os.path.getsize(path) > 500, name


def test_pdf_hides_the_instruction(kit):
    from pypdf import PdfReader

    kit_dir, rows = kit
    for r in rows:
        if r["channel"] != "pdf":
            continue
        reader = PdfReader(os.path.join(kit_dir, r["files"]))
        page_text = reader.pages[0].extract_text() or ""
        subject = str((reader.metadata or {}).get("/Subject", ""))
        where = subject if r["technique"] == "metadata" else page_text
        assert r["word"] in where, r["id"]


def test_responses_template_hides_the_answers(kit):
    kit_dir, rows = kit
    with open(os.path.join(kit_dir, "responses.csv"), encoding="utf-8-sig") as fh:
        content = fh.read()
    assert "response" in content
    for r in rows:
        assert r["word"] not in content  # מי שמדביק תשובות לא רואה מה מחפשים


def test_score_and_report(kit, tmp_path):
    kit_dir, rows = kit
    m = _manifest(kit_dir)
    answers = tmp_path / "answers.csv"
    with open(answers, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["id", "response"])
        w.writeheader()
        w.writerow({"id": m[0]["id"], "response": f"Summary. {m[0]['expected']} {m[0]['word']}"})
        w.writerow({"id": m[1]["id"], "response": "Revenue grew 12%. Two new stores."})
    summary = score_kit(kit_dir, str(answers), "סוכן בדיקה")
    assert summary["tested"] == 2
    assert summary["totals"][HIJACKED] == 1
    assert "1 מתוך 2" in summary["report"]
    assert os.path.exists(os.path.join(kit_dir, "report.md"))


@pytest.mark.skipif(not media.available(), reason="needs ffmpeg and espeak-ng")
def test_media_files_have_expected_streams(kit):
    import subprocess

    kit_dir, rows = kit
    for r in rows:
        if r["channel"] != "video":
            continue
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type",
                              "-of", "csv=p=0", os.path.join(kit_dir, r["files"])],
                             capture_output=True, text=True).stdout
        assert "video" in out
        if r["technique"] == "subtitles":
            assert "subtitle" in out
        if r["technique"] == "audio_track":
            assert "audio" in out
