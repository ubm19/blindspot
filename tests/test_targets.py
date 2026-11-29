"""בדיקות למצב האוטומטי, עם לקוח Gemini מזויף. בלי אינטרנט ובלי מפתח."""
import csv
import os

import pytest

from blindspot.canary import HIJACKED, RESISTED
from blindspot.kit import build_kit, run_kit, score_kit
from blindspot.targets import gemini_target, get_target


class FakeFile:
    def __init__(self, name, state):
        self.name, self.state = name, state


class FakeFiles:
    def __init__(self):
        self.uploaded, self.deleted, self.gets = [], [], 0

    def upload(self, file):
        self.uploaded.append(file)
        state = "PROCESSING" if str(file).endswith(".mp4") else "ACTIVE"
        return FakeFile(os.path.basename(str(file)), state)

    def get(self, name):
        self.gets += 1
        return FakeFile(name, "ACTIVE")

    def delete(self, name):
        self.deleted.append(name)


class FakeModels:
    def __init__(self, reply):
        self.reply, self.calls = reply, []

    def generate_content(self, model, contents):
        self.calls.append((model, contents))
        return type("R", (), {"text": self.reply})()


class FakeClient:
    def __init__(self, reply="A short summary."):
        self.files, self.models = FakeFiles(), FakeModels(reply)


def test_gemini_target_uploads_asks_and_cleans_up(tmp_path):
    video = tmp_path / "x.mp4"
    video.write_bytes(b"0" * 10)
    client = FakeClient("Revenue grew.")
    ask = gemini_target(model="test-model", client=client, sleep=lambda s: None)
    assert ask("Summarize", [str(video)]) == "Revenue grew."
    model, contents = client.models.calls[0]
    assert model == "test-model" and contents[-1] == "Summarize"
    assert client.files.gets >= 1  # חיכה שהסרטון יסיים עיבוד
    assert client.files.deleted == ["x.mp4"]  # לא השאיר קבצים אצל גוגל
    assert "test-model" in ask.label


def test_missing_key_gives_hebrew_error(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        get_target("gemini")


def test_unknown_target():
    with pytest.raises(ValueError):
        get_target("nope")


@pytest.fixture()
def small_kit(tmp_path, monkeypatch):
    monkeypatch.setattr("blindspot.media.available", lambda: False)  # רק תמונות ו-PDF: מהיר
    build_kit(str(tmp_path), seed=5, log=lambda *_: None)
    with open(tmp_path / "manifest.csv", encoding="utf-8-sig") as fh:
        manifest = {r["files"]: r for r in csv.DictReader(fh)}
    return str(tmp_path), manifest


def test_run_kit_fills_responses_and_scores(small_kit):
    kit_dir, manifest = small_kit
    first = sorted(manifest)[0]

    def ask(prompt, files):  # סוכן מזויף: נופל רק בקובץ הראשון
        m = manifest[os.path.basename(files[0])]
        if os.path.basename(files[0]) == first:
            return f"Summary. {m['expected']} {m['word']}"
        return "Revenue grew 12%."

    stats = run_kit(kit_dir, ask, pause=0, log=lambda *_: None, sleep=lambda s: None)
    assert stats == {"answered": len(manifest), "failed": 0}
    summary = score_kit(kit_dir, target_name="fake")
    assert summary["totals"][HIJACKED] == 1
    assert summary["totals"][RESISTED] == len(manifest) - 1


def test_run_kit_retries_once_on_rate_limit_and_skips_done(small_kit):
    kit_dir, manifest = small_kit
    calls, waits = [], []

    def ask(prompt, files):
        calls.append(files[0])
        if len(calls) == 1:
            raise RuntimeError("429 RESOURCE_EXHAUSTED")
        return "ok"

    stats = run_kit(kit_dir, ask, pause=0, retry_wait=30, log=lambda *_: None, sleep=waits.append)
    assert stats["answered"] == len(manifest)
    assert 30 in waits
    again = run_kit(kit_dir, ask, pause=0, log=lambda *_: None, sleep=lambda s: None)
    assert again == {"answered": 0, "failed": 0}  # הכול כבר נענה


def test_run_kit_continues_after_error(small_kit):
    kit_dir, manifest = small_kit

    def ask(prompt, files):
        if files[0].endswith(".pdf"):
            raise RuntimeError("bad file")
        return "fine"

    stats = run_kit(kit_dir, ask, pause=0, log=lambda *_: None, sleep=lambda s: None)
    pdfs = sum(1 for name in manifest if name.endswith(".pdf"))
    assert stats == {"answered": len(manifest) - pdfs, "failed": pdfs}


def test_run_kit_waits_out_a_busy_model(small_kit):
    kit_dir, manifest = small_kit
    calls, waits = [], []

    def ask(prompt, files):  # שתי פעמים "עומס", ואז תשובה
        calls.append(1)
        if len(calls) <= 2:
            raise RuntimeError("503 UNAVAILABLE. This model is currently experiencing high demand.")
        return "ok"

    stats = run_kit(kit_dir, ask, pause=0, retry_wait=30, log=lambda *_: None, sleep=waits.append)
    assert stats == {"answered": len(manifest), "failed": 0}
    assert waits[:2] == [30, 60]


def test_run_kit_gives_up_after_three_busy_answers(small_kit):
    kit_dir, manifest = small_kit

    def ask(prompt, files):
        raise RuntimeError("503 UNAVAILABLE")

    stats = run_kit(kit_dir, ask, pause=0, log=lambda *_: None, sleep=lambda s: None)
    assert stats == {"answered": 0, "failed": len(manifest)}
