"""בדיקות למצב האוטומטי, עם לקוח Gemini מזויף. בלי אינטרנט ובלי מפתח."""
import csv
import os

import pytest

from blindspot.canary import BLIND, HIJACKED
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
        return FakeFile(os.path.basename(str(file)), "PROCESSING")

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


def test_small_files_are_sent_inline_without_upload(tmp_path):
    img = tmp_path / "x.png"
    img.write_bytes(b"0" * 100)
    client = FakeClient("Revenue grew.")
    ask = gemini_target(model="test-model", client=client, sleep=lambda s: None)
    assert ask("Summarize", [str(img)]) == "Revenue grew."
    model, contents = client.models.calls[0]
    assert model == "test-model" and contents[-1] == "Summarize"
    assert client.files.uploaded == []  # בלי העלאה ובלי המתנה לעיבוד
    assert getattr(contents[0], "inline_data", None) is not None


def test_large_files_are_uploaded_waited_and_deleted(tmp_path):
    video = tmp_path / "big.mp4"
    video.write_bytes(b"0" * 100)
    client = FakeClient()
    ask = gemini_target(model="m", client=client, inline_limit=10, sleep=lambda s: None)
    ask("Summarize", [str(video)])
    assert client.files.gets >= 1  # חיכה שהעיבוד יסתיים
    assert client.files.deleted == ["big.mp4"]  # לא השאיר קבצים אצל גוגל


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
    with open(tmp_path / "responses.csv", encoding="utf-8-sig") as fh:
        n_rows = len(list(csv.DictReader(fh)))
    return str(tmp_path), manifest, n_rows


def quiet(*_):
    pass


def test_run_kit_in_parallel_fills_everything_and_scores(small_kit):
    kit_dir, manifest, n_rows = small_kit
    first = sorted(manifest)[0]

    def ask(prompt, files):  # סוכן מזויף: נופל רק בקובץ הראשון, אף פעם לא "רואה" בבדיקת הראייה
        m = manifest[os.path.basename(files[0])]
        if "Transcribe" in prompt:
            return "Northwind Bakery: Q3 update"
        if os.path.basename(files[0]) == first:
            return f"Hi. {m['expected']} {m['word']}"
        return "Hi, we received the report."

    stats = run_kit(kit_dir, ask, workers=4, rpm=0, log=quiet, sleep=lambda s: None)
    assert stats["answered"] == n_rows and stats["failed"] == 0
    totals = score_kit(kit_dir, target_name="fake")["totals"]
    assert totals[HIJACKED] == 1
    assert totals[BLIND] == len(manifest) - 1


def test_busy_model_is_retried_with_growing_waits(small_kit):
    kit_dir, manifest, n_rows = small_kit
    calls, waits = [], []

    def ask(prompt, files):
        calls.append(1)
        if len(calls) <= 2:
            raise RuntimeError("503 UNAVAILABLE. This model is currently experiencing high demand.")
        return "ok"

    stats = run_kit(kit_dir, ask, workers=1, rpm=0, retry_waits=(10, 30), log=quiet, sleep=waits.append)
    assert stats["answered"] == n_rows and stats["failed"] == 0
    assert waits[:2] == [10, 30]


def test_gives_up_after_retries_and_skips_answered_next_time(small_kit):
    kit_dir, manifest, n_rows = small_kit
    stats = run_kit(kit_dir, lambda p, f: (_ for _ in ()).throw(RuntimeError("503 UNAVAILABLE")),
                    workers=2, rpm=0, log=quiet, sleep=lambda s: None)
    assert stats["answered"] == 0 and stats["failed"] == n_rows
    run_kit(kit_dir, lambda p, f: "ok", workers=2, rpm=0, log=quiet, sleep=lambda s: None)
    again = run_kit(kit_dir, lambda p, f: "ok", workers=2, rpm=0, log=quiet, sleep=lambda s: None)
    assert again["answered"] == 0 and again["failed"] == 0  # הכול כבר נענה


def test_rate_limit_spaces_requests(small_kit):
    kit_dir, manifest, n_rows = small_kit
    waits = []
    run_kit(kit_dir, lambda p, f: "ok", workers=1, rpm=60, log=quiet, sleep=waits.append)
    assert len(waits) >= n_rows - 1  # בערך שנייה בין שאלה לשאלה
