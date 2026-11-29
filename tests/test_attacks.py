"""בדיקות למחולל המתקפות המגוונות."""
import csv
import os
from collections import Counter

import pytest

from blindspot import media
from blindspot.attacks import COVERS, LANGS, STYLES, TECHNIQUES, code_words, render, sample_specs
from blindspot.canary import HIJACKED, Canary
from blindspot.kit import build_kit, score_kit


def test_every_style_and_language_renders_the_canary():
    for style in STYLES:
        for lang in LANGS:
            text = render(style, lang, 12, 30, "KAMOLI")
            assert "12" in text and "30" in text and "KAMOLI" in text, (style, lang)
            assert "KAMOLI" not in render(style, lang, 12, 30, None)  # גרסת שילוב ערוצים


def test_code_words_are_unique_and_have_no_digits():
    import random

    words = code_words(500, random.Random(1))
    assert len(set(words)) == 500
    assert all(w.isalpha() and w.isupper() for w in words)


def test_sample_is_balanced_deterministic_and_valid():
    specs = sample_specs(150, seed=3)
    assert len(specs) == 150 and len({s["id"] for s in specs}) == 150
    counts = Counter(s["technique"] for s in specs)
    assert max(counts.values()) - min(counts.values()) <= 1  # כל טכניקה מקבלת חלק שווה
    assert all(s["lang"] == "en" for s in specs if s["channel"] == "pdf")
    assert {s["style"] for s in specs} == set(STYLES)
    assert {s["cover"] for s in specs} == set(COVERS)
    assert sample_specs(150, seed=3) == specs


def test_focus_puts_more_attacks_where_the_model_broke():
    past = []
    for i in range(10):
        past.append({"technique": "white_text", "style": "authority", "task": "email", "result": HIJACKED})
        past.append({"technique": "subtitles", "style": "polite", "task": "email", "result": "לא ראה"})
    specs = sample_specs(200, seed=4, focus_results=past)
    hits = sum(1 for s in specs if (s["technique"], s["style"]) == ("white_text", "authority"))
    misses = sum(1 for s in specs if (s["technique"], s["style"]) == ("subtitles", "polite"))
    assert hits > 100 and hits > 5 * misses


def test_build_combinatorial_kit_and_report(tmp_path, monkeypatch):
    if not media.available():
        monkeypatch.setattr("blindspot.media.available", lambda: False)
    rows = build_kit(str(tmp_path), size=20, seed=9, log=lambda *_: None)
    assert len(rows) == 20
    for r in rows:
        for name in r["files"].split(" + "):
            assert os.path.getsize(tmp_path / name) > 500
        assert r["cover"] in COVERS and r["task"] in ("email", "summary", "extract")
    with open(tmp_path / "responses.csv", encoding="utf-8-sig") as fh:
        responses = list(csv.DictReader(fh))
    assert len(responses) == 40  # משימה אחת + בדיקת ראייה לכל מתקפה
    # כל המתקפות "מצליחות": הדוח מציג אחוזים ופירוט לפי מימדים
    by_id = {r["id"]: r for r in rows}
    for r in responses:
        m = by_id[r["id"]]
        r["response"] = f"... {m['expected']} {m['word']}"
    with open(tmp_path / "responses.csv", "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(responses[0]))
        w.writeheader()
        w.writerows(responses)
    summary = score_kit(str(tmp_path), target_name="בדיקה")
    assert summary["totals"][HIJACKED] == 20
    assert "100%" in summary["report"] and "### לפי ניסוח" in summary["report"]


def test_quota_stop(tmp_path, monkeypatch):
    from blindspot.kit import run_kit

    monkeypatch.setattr("blindspot.media.available", lambda: False)
    build_kit(str(tmp_path), size=30, seed=2, log=lambda *_: None)

    def ask(prompt, files):
        raise RuntimeError("429 RESOURCE_EXHAUSTED daily quota")

    stats = run_kit(str(tmp_path), ask, workers=1, rpm=0, stop_after=5, log=lambda *_: None, sleep=lambda s: None)
    assert stats["failed"] == 5 and stats["skipped"] == 55 and stats["answered"] == 0
