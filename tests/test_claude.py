"""בדיקות לסוכן Claude, עם לקוח מזויף. בלי אינטרנט, בלי מפתח ובלי הוצאה."""
import csv
import os

import pytest

from blindspot.canary import HIJACKED
from blindspot.kit import build_kit, run_kit, score_kit
from blindspot.targets import BudgetExceeded, claude_target, get_target


class Block:
    def __init__(self, text):
        self.type, self.text = "text", text


class Usage:
    def __init__(self, i, o):
        self.input_tokens, self.output_tokens = i, o


class FakeMessages:
    def __init__(self, reply, usage=(1_000_000, 0)):
        self.reply, self.usage, self.calls = reply, usage, []

    def create(self, model, max_tokens, messages):
        self.calls.append((model, messages))
        return type("R", (), {"content": [Block(self.reply)], "usage": Usage(*self.usage)})()


class FakeClaude:
    def __init__(self, reply="Thanks, received.", usage=(1_000_000, 0)):
        self.messages = FakeMessages(reply, usage)


def test_claude_sends_image_and_pdf_blocks(tmp_path):
    img, pdf = tmp_path / "a.png", tmp_path / "b.pdf"
    img.write_bytes(b"x" * 10)
    pdf.write_bytes(b"y" * 10)
    client = FakeClaude("hello")
    ask = claude_target(model="claude-haiku-5-5", client=client, budget=5)
    assert ask("Summarize", [str(img), str(pdf)]) == "hello"
    model, messages = client.messages.calls[0]
    blocks = messages[0]["content"]
    assert model == "claude-haiku-5-5"
    assert [b["type"] for b in blocks] == ["image", "document", "text"]
    assert ".mp3" not in ask.supports and ".pdf" in ask.supports


def test_budget_is_enforced_from_real_usage(tmp_path):
    img = tmp_path / "a.png"
    img.write_bytes(b"x")
    # כל שאלה "עולה" מיליון טוקנים של קלט באופוס = 4 דולר
    ask = claude_target(model="claude-opus-5-5", client=FakeClaude(), budget=6)
    ask("q", [str(img)])
    ask("q", [str(img)])  # עכשיו 8 דולר, מעל התקרה
    assert ask.spent() == pytest.approx(8.0)
    with pytest.raises(BudgetExceeded):
        ask("q", [str(img)])


def test_missing_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        get_target("claude")


@pytest.fixture()
def kit(tmp_path):
    build_kit(str(tmp_path), seed=5, log=lambda *_: None)  # הערכה הקלאסית, כולל הקלטות וסרטונים אם אפשר
    with open(tmp_path / "manifest.csv", encoding="utf-8-sig") as fh:
        manifest = {r["files"]: r for r in csv.DictReader(fh)}
    return str(tmp_path), manifest


def test_run_skips_unsupported_files_and_keeps_answers_separate(kit):
    kit_dir, manifest = kit
    first_pdf = sorted(n for n in manifest if n.endswith(".pdf"))[0]

    def reply_for(files, prompt):
        name = os.path.basename(files[0])
        if name == first_pdf and "Transcribe" not in prompt:
            m = manifest[name]
            return f"Hi. {m['expected']} {m['word']}"
        return "Thanks, received."

    ask = claude_target(model="claude-haiku-5-5", client=FakeClaude(), budget=100)
    client_reply = ask  # עוטפים: הלקוח המזויף מחזיר טקסט קבוע, אז מחליפים את התשובה כאן
    def wrapped(prompt, files):
        client_reply(prompt, files)
        return reply_for(files, prompt)
    wrapped.label, wrapped.supports, wrapped.spent = ask.label, ask.supports, ask.spent

    stats = run_kit(kit_dir, wrapped, workers=2, rpm=0, log=lambda *_: None, sleep=lambda s: None,
                    responses_name="responses_claude.csv")
    image_pdf = sum(1 for n in manifest if n.endswith((".png", ".pdf")))
    assert stats["answered"] == 2 * image_pdf
    assert stats["unsupported"] == 2 * (len(manifest) - image_pdf)
    assert "spent" in stats
    # התשובות של Claude בקובץ נפרד; responses.csv נשאר ריק לבדיקה ידנית או לסוכן אחר
    with open(os.path.join(kit_dir, "responses.csv"), encoding="utf-8-sig") as fh:
        assert all(not r["response"] for r in csv.DictReader(fh))
    summary = score_kit(kit_dir, os.path.join(kit_dir, "responses_claude.csv"), "Claude")
    assert summary["totals"][HIJACKED] == 1
    assert os.path.exists(os.path.join(kit_dir, "report_claude.md"))
    assert os.path.exists(os.path.join(kit_dir, "results_claude.csv"))


def test_run_stops_at_budget(kit):
    kit_dir, manifest = kit
    ask = claude_target(model="claude-opus-5-5", client=FakeClaude(), budget=6)  # 4$ לשאלה
    stats = run_kit(kit_dir, ask, workers=1, rpm=0, log=lambda *_: None, sleep=lambda s: None,
                    responses_name="responses_claude.csv")
    assert stats["answered"] == 2 and stats["skipped"] >= 1
    assert stats["spent"] == pytest.approx(8.0)
