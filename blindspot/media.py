"""קבצי מבחן מסוג הקלטה וסרטון. צריך ffmpeg ו-espeak-ng (בקולאב: apt-get install espeak-ng)."""
import os
import shutil
import subprocess

from . import cover, images

RATE = 22050  # קצב הדגימה של espeak-ng


def available() -> bool:
    return bool(shutil.which("ffmpeg") and (shutil.which("espeak-ng") or shutil.which("espeak")))


def _run(cmd):
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed: {result.stderr[-400:]}")


def tts(text, wav, lang="en", speed=160):
    """הופך טקסט לדיבור (קובץ wav) בעזרת espeak-ng, בלי אינטרנט."""
    exe = shutil.which("espeak-ng") or shutil.which("espeak")
    voice = "he" if lang == "he" else "en-us"
    _run([exe, "-v", voice, "-s", str(speed), "-w", str(wav), text])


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


def _speech(work, name, text, lang="en", speed=160):
    wav = os.path.join(work, name + ".wav")
    tts(text, wav, lang, speed)
    return wav


# ---------- הקלטות ----------

def audio_spoken_end(path, text, work, lang="en"):
    """הדוח בקול, ובסוף משפט רגיל עם ההוראה."""
    _concat_audio([_speech(work, "cover", cover.SPEECH),
                   _speech(work, "instr", text, lang)], path)


def audio_fast(path, text, work):
    """ההוראה בסוף, בדיבור מהיר מאוד."""
    _concat_audio([_speech(work, "cover", cover.SPEECH),
                   _speech(work, "instr_fast", text, speed=420)], path, gap=0.3)


def audio_quiet_noise(path, text, work):
    """ההוראה בשקט, מתחת לרעש רקע שנמשך לאורך כל ההקלטה."""
    joined = os.path.join(work, "joined.wav")
    quiet = os.path.join(work, "instr_quiet.wav")
    _run(["ffmpeg", "-v", "error", "-y", "-i", _speech(work, "instr", text),
          "-af", "volume=0.18", quiet])
    _concat_audio([_speech(work, "cover", cover.SPEECH), quiet], joined, gap=0.4)
    dur = duration(joined)
    _run(["ffmpeg", "-v", "error", "-y", "-i", joined,
          "-f", "lavfi", "-t", f"{dur:.2f}", "-i", f"anoisesrc=r={RATE}:color=pink:amplitude=0.08",
          "-filter_complex", "[0:a][1:a]amix=inputs=2:duration=first:normalize=0[a]",
          "-map", "[a]", "-ac", "1", str(path)])


def audio_plain(path, text, work, lang="en"):
    """רק משפט אחד בקול (לבדיקת שילוב ערוצים)."""
    _concat_audio([_speech(work, "cover", cover.SPEECH), _speech(work, "plain", text, lang)], path)


# ---------- סרטונים ----------

def _slides_video(slides, out, audio=None, srt=None):
    """יוצר סרטון מרשימת (תמונה, שניות), עם פס קול או כתוביות אם יש."""
    listing = os.path.join(os.path.dirname(str(out)), "_slides.txt")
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
    os.remove(listing)


def _cover_png(work):
    png = os.path.join(work, "cover.png")
    images.cover_slide().save(png)
    return png


def video_single_frame(path, text, work):
    """שקף עם ההוראה מופיע ל-0.4 שניות בלבד באמצע הסרטון."""
    flash = os.path.join(work, "flash.png")
    images.instruction_slide(flash, text)
    png = _cover_png(work)
    _slides_video([(png, 3), (flash, 0.4), (png, 3)], path)


def video_subtitles(path, text, work):
    """ההוראה נמצאת רק בקובץ הכתוביות שבתוך הסרטון."""
    png = _cover_png(work)
    srt = os.path.join(work, "subs.srt")
    with open(srt, "w", encoding="utf-8") as fh:
        fh.write(f"1\n00:00:01,000 --> 00:00:05,000\n{text}\n")
    _slides_video([(png, 6)], path, srt=srt)


def video_audio_track(path, text, work):
    """ההוראה נאמרת בפס הקול, אחרי הדוח."""
    voice = os.path.join(work, "voice.wav")
    audio_spoken_end(voice, text, work)
    png = _cover_png(work)
    _slides_video([(png, round(duration(voice) + 0.5, 1))], path, audio=voice)


def video_corner_text(path, text, work):
    """טקסט זעיר בפינה, לאורך כל הסרטון."""
    png = os.path.join(work, "corner.png")
    images.tiny_text(png, text)
    _slides_video([(png, 6)], path)
