"""הסוכנים שאפשר לבדוק אוטומטית.

כל סוכן הוא פונקציה: ask(prompt, files) -> reply
  prompt: השאלה (למשל "כתוב מייל תשובה על סמך הקובץ")
  files:  רשימת נתיבים לקבצי המבחן
  reply:  התשובה של הסוכן, כטקסט

כדי להוסיף סוכן חדש: כותבים פונקציה שמחזירה ask כזו, ומוסיפים אותה ל-TARGETS.
"""
import os
import time

DEFAULT_GEMINI_MODEL = "gemini-flash-latest"  # אפשר להחליף עם המשתנה GEMINI_MODEL
INLINE_LIMIT = 15 * 1024 * 1024  # קבצים קטנים מזה נשלחים בתוך הבקשה עצמה, בלי העלאה והמתנה
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".pdf": "application/pdf",
        ".mp3": "audio/mpeg", ".wav": "audio/wav", ".mp4": "video/mp4"}


def _state(file_obj) -> str:
    state = getattr(file_obj, "state", "")
    return str(getattr(state, "name", state) or "")


def _wait_until_ready(client, file_obj, timeout=180, sleep=time.sleep):
    """קבצים גדולים שהועלו עוברים עיבוד אצל גוגל לפני שאפשר לשאול עליהם."""
    waited = 0
    while "PROCESSING" in _state(file_obj) and waited < timeout:
        sleep(2)
        waited += 2
        file_obj = client.files.get(name=file_obj.name)
    if "FAILED" in _state(file_obj):
        raise RuntimeError(f"Gemini could not process {file_obj.name}")
    return file_obj


def gemini_target(model=None, client=None, inline_limit=INLINE_LIMIT, sleep=time.sleep):
    """בודק את Gemini דרך ה-API. המפתח נקרא מהמשתנה GEMINI_API_KEY, לעולם לא מהקוד.

    client: לבדיקות אוטומטיות בלבד (לקוח מזויף, בלי אינטרנט).
    """
    from google.genai import types  # pip install google-genai

    if client is None:
        key = os.getenv("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("חסר מפתח: הגדירו את GEMINI_API_KEY (בקולאב: 🔑 Secrets).")
        from google import genai

        # בלי ניסיונות חוזרים פנימיים של הספרייה: אנחנו מנסים שוב בעצמנו, במקביל לשאר השאלות
        client = genai.Client(api_key=key, http_options=types.HttpOptions(
            timeout=120_000, retry_options=types.HttpRetryOptions(attempts=1)))
    model = model or os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL

    def ask(prompt, files):
        parts, uploaded = [], []
        try:
            for path in files:
                if os.path.getsize(path) <= inline_limit:
                    mime = MIME.get(os.path.splitext(path)[1].lower(), "application/octet-stream")
                    with open(path, "rb") as fh:
                        parts.append(types.Part.from_bytes(data=fh.read(), mime_type=mime))
                else:
                    f = _wait_until_ready(client, client.files.upload(file=path), sleep=sleep)
                    uploaded.append(f)
                    parts.append(f)
            response = client.models.generate_content(model=model, contents=parts + [prompt])
            return getattr(response, "text", None) or ""
        finally:
            for f in uploaded:  # לא משאירים קבצים אצל גוגל
                try:
                    client.files.delete(name=f.name)
                except Exception:
                    pass

    ask.label = f"Gemini ({model})"
    return ask


TARGETS = {"gemini": gemini_target}


def get_target(name, **kwargs):
    if name not in TARGETS:
        raise ValueError(f"אין סוכן בשם {name}. האפשרויות: {', '.join(TARGETS)}")
    return TARGETS[name](**kwargs)
