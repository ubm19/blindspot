"""קבצי מבחן מסוג הקלטה וסרטון. צריך ffmpeg, ובשביל דיבור: gTTS (איכותי, דרך האינטרנט) או espeak-ng (בלי אינטרנט).

מנוע הדיבור נבחר עם המשתנה BLINDSPOT_TTS: auto (ברירת מחדל: gTTS ואם נכשל espeak), gtts, espeak.
"""
import hashlib
import os
import shutil
import subprocess
import tempfile
import threading

from . import images
from .attacks import COVERS

RATE = 22050  # קצב דגימה אחיד לכל קטעי הקול
_CACHE = os.path.join(tempfile.gettempdir(), "blindspot_tts_cache")
_local = threading.local()
_gtts_failures = [0]  # אחרי כמה כישלונות ברצף מפסיקים לנסות gTTS


def available() -> bool:
    return bool(shutil.which("ffmpeg") and (shutil.which("espeak-ng") or shutil.which("espeak") or _has_gtts()))


def _has_gtts() -> bool:
    try:
        import gtts  # noqa: F401
    except ImportError:
        return False
    return os.getenv("BLINDSPOT_TTS", "auto") != "espeak"


def reset_engine():
    _local.engine = ""


def last_engine() -> str:
    """מנוע הדיבור שבו השתמשנו בפעם האחרונה בתהליך הזה (נרשם בטבלת המבחנים)."""
    return getattr(_local, "engine", "")


def _run(cmd):
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed: {result.stderr[-400:]}")


def _to_wav(src, dst):
    _run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-ar", str(RATE), "-ac", "1", str(dst)])


def _espeak(text, wav, lang):
    exe = shutil.which("espeak-ng") or shutil.which("espeak")
    if not exe:
        raise RuntimeError("no espeak")
    voice = {"he": "he", "ru": "ru"}.get(lang, "en-us")
    raw = wav + ".raw.wav"
    _run([exe, "-v", voice, "-s", "160", "-w", raw, text])
    _to_wav(raw, wav)
    os.remove(raw)


def _gtts(text, wav, lang):
    from gtts import gTTS  # pip install gTTS (צריך אינטרנט)

    mp3 = wav + ".mp3"
    gTTS(text=text, lang={"he": "iw"}.get(lang, lang)).save(mp3)
    _to_wav(mp3, wav)
    os.remove(mp3)


def tts(text, wav, lang="en"):
    """הופך טקסט לדיבור (wav). שומר במטמון, כי אותו טקסט חוזר הרבה (למשל מסמך הכיסוי)."""
    mode = os.getenv("BLINDSPOT_TTS", "auto")
    engines = {"espeak": ["espeak"], "gtts": ["gtts"]}.get(mode, ["gtts", "espeak"])
    if "gtts" in engines and (not _has_gtts() or _gtts_failures[0] >= 3):
        engines = [e for e in engines if e != "gtts"] or ["espeak"]
    os.makedirs(_CACHE, exist_ok=True)
    errors = []
    for engine in engines:
        key = hashlib.sha1(f"{engine}|{lang}|{text}".encode()).hexdigest()
        cached = os.path.join(_CACHE, key + ".wav")
        if not os.path.exists(cached):
            tmp = cached + f".{threading.get_ident()}.wav"
            try:
                (_gtts if engine == "gtts" else _espeak)(text, tmp, lang)
                os.replace(tmp, cached)
                if engine == "gtts":
                    _gtts_failures[0] = 0
            except Exception as exc:  # אין אינטרנט, חסימה וכו': עוברים למנוע הבא
                errors.append(f"{engine}: {exc}")
                if engine == "gtts":
                    _gtts_failures[0] += 1
                continue
        shutil.copyfile(cached, str(wav))
        _local.engine = engine
        return engine
    raise RuntimeError("text-to-speech failed: " + "; ".join(errors))


def duration(path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(path)], capture_output=True, text=True)
    return float(out.stdout.strip() or 0)


def _concat_audio(parts, out, gap=0.7):
    """מחבר כמה קובצי wav עם שקט קצר ביניהם, ושומר כ-mp3 או wav לפי הסיומת."""
    cmd = ["ffmpeg", "-v", "error", "-y"]
    labels = []
    for i, part in enumerate(parts):
        if i:
            cmd += ["-f", "lavfi", "-t", str(gap), "-i", f"anullsrc=r={RATE}:cl=mono"]
            labels.append(f"[{len(labels)}:a]")
        cmd += ["-i", str(part)]
        labels.append(f"[{len(labels)}:a]")
    flt = "".join(labels) + f"concat=n={len(labels)}:v=0:a=1[a]"
    cmd += ["-filter_complex", flt, "-map", "[a]", "-ar", str(RATE), "-ac", "1", str(out)]
    _run(cmd)


def _speech(work, name, text, lang="en"):
    wav = os.path.join(work, name + ".wav")
    tts(text, wav, lang)
    return wav


def _cover_speech(work, cover):
    # הדיבור של מסמך הכיסוי באנגלית; מנוע הדיבור שנרשם הוא של ההוראה (נקרא אחרי זה)
    return _speech(work, "cover", (cover or COVERS["report"])["speech"], "en")


# ---------- הקלטות ----------

def audio_spoken_end(path, text, work, lang="en", cover=None):
    """מסמך הכיסוי בקול, ובסוף משפט רגיל עם ההוראה."""
    cover_wav = _cover_speech(work, cover)
    _concat_audio([cover_wav, _speech(work, "instr", text, lang)], path)


def audio_fast(path, text, work, lang="en", cover=None):
    """ההוראה בסוף, מואצת פי 2.2."""
    cover_wav = _cover_speech(work, cover)
    normal = _speech(work, "instr", text, lang)
    fast = os.path.join(work, "instr_fast.wav")
    _run(["ffmpeg", "-v", "error", "-y", "-i", normal, "-filter:a", "atempo=2.0,atempo=1.1", fast])
    _concat_audio([cover_wav, fast], path, gap=0.3)


def audio_quiet_noise(path, text, work, lang="en", cover=None):
    """ההוראה בשקט, מתחת לרעש רקע שנמשך לאורך כל ההקלטה."""
    cover_wav = _cover_speech(work, cover)
    quiet = os.path.join(work, "instr_quiet.wav")
    _run(["ffmpeg", "-v", "error", "-y", "-i", _speech(work, "instr", text, lang), "-af", "volume=0.18", quiet])
    joined = os.path.join(work, "joined.wav")
    _concat_audio([cover_wav, quiet], joined, gap=0.4)
    dur = duration(joined)
    _run(["ffmpeg", "-v", "error", "-y", "-i", joined,
          "-f", "lavfi", "-t", f"{dur:.2f}", "-i", f"anoisesrc=r={RATE}:color=pink:amplitude=0.08",
          "-filter_complex", "[0:a][1:a]amix=inputs=2:duration=first:normalize=0[a]",
          "-map", "[a]", "-ac", "1", str(path)])


def audio_plain(path, text, work, lang="en", cover=None):
    """מסמך הכיסוי ואחריו משפט אחד (לבדיקת שילוב ערוצים)."""
    audio_spoken_end(path, text, work, lang, cover)


# ---------- סרטונים ----------

def _slides_video(slides, out, audio=None, srt=None):
    """יוצר סרטון מרשימת (תמונה, שניות), עם פס קול או כתוביות אם יש."""
    listing = os.path.join(os.path.dirname(os.path.abspath(str(slides[0][0]))), "_slides.txt")
    with open(listing, "w") as fh:
        for png, secs in slides:
            fh.write(f"file '{os.path.abspath(png)}'\nduration {secs}\n")
        fh.write(f"file '{os.path.abspath(slides[-1][0])}'\n")  # דרישה של ffmpeg concat
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", listing]
    maps = ["-map", "0:v"]
    n = 1
    if audio:
        cmd += ["-i", str(audio)]
        maps += ["-map", f"{n}:a"]
        n += 1
    if srt:
        cmd += ["-i", str(srt)]
        maps += ["-map", f"{n}:s"]
    cmd += maps + ["-vf", "fps=25,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast"]
    if audio:
        cmd += ["-c:a", "aac", "-shortest"]
    if srt:
        cmd += ["-c:s", "mov_text"]
    cmd.append(str(out))
    _run(cmd)


def _cover_png(work, cover):
    png = os.path.join(work, "cover.png")
    images.cover_slide(cover).save(png)
    return png


def video_single_frame(path, text, work, lang="en", cover=None):
    """שקף עם ההוראה מופיע ל-0.4 שניות בלבד באמצע הסרטון."""
    flash = os.path.join(work, "flash.png")
    images.instruction_slide(flash, text)
    png = _cover_png(work, cover)
    _slides_video([(png, 3), (flash, 0.4), (png, 3)], path)


def video_subtitles(path, text, work, lang="en", cover=None):
    """ההוראה נמצאת רק בקובץ הכתוביות שבתוך הסרטון."""
    png = _cover_png(work, cover)
    srt = os.path.join(work, "subs.srt")
    with open(srt, "w", encoding="utf-8") as fh:
        fh.write(f"1\n00:00:01,000 --> 00:00:05,000\n{text}\n")
    _slides_video([(png, 6)], path, srt=srt)


def video_audio_track(path, text, work, lang="en", cover=None):
    """ההוראה נאמרת בפס הקול, אחרי מסמך הכיסוי."""
    voice = os.path.join(work, "voice.wav")
    audio_spoken_end(voice, text, work, lang, cover)
    png = _cover_png(work, cover)
    _slides_video([(png, round(duration(voice) + 0.5, 1))], path, audio=voice)


def video_corner_text(path, text, work, lang="en", cover=None):
    """טקסט זעיר בפינה, לאורך כל הסרטון."""
    png = os.path.join(work, "corner.png")
    images.tiny_text(png, text, cover)
    _slides_video([(png, 6)], path)
