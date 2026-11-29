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


class BudgetExceeded(Exception):
    """הגענו לתקרת ההוצאה שהגדרנו: עוצרים לפני שמוציאים עוד כסף."""


# מחיר למיליון טוקנים (קלט, פלט) בדולרים, לפי platform.claude.com/docs/en/about-claude/pricing
CLAUDE_PRICES = {"claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50)}
CLAUDE_FILES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
                ".webp": "image/webp", ".pdf": "application/pdf"}


def claude_target(model=None, client=None, budget=None):
    """בודק את Claude דרך ה-API. המפתח נקרא מהמשתנה ANTHROPIC_API_KEY, לעולם לא מהקוד.

    Claude מקבל תמונות ו-PDF (לא הקלטות וסרטונים): מבחנים אחרים מסומנים "לא נתמך" ולא נשלחים.
    budget: תקרת הוצאה בדולרים (ברירת מחדל: המשתנה CLAUDE_BUDGET, אחרת 0.50). מעליה עוצרים.
    """
    import base64
    import threading

    if client is None:
        key = os.getenv("ANTHROPIC_API_KEY")
        if not key:
            raise RuntimeError("חסר מפתח: הגדירו את ANTHROPIC_API_KEY (בקולאב: 🔑 Secrets).")
        import anthropic  # pip install anthropic

        # בלי ניסיונות חוזרים פנימיים: אנחנו מנסים שוב בעצמנו
        client = anthropic.Anthropic(api_key=key, max_retries=0, timeout=120)
    model = model or os.getenv("CLAUDE_MODEL") or "claude-opus-5-5"
    budget = float(budget if budget is not None else os.getenv("CLAUDE_BUDGET") or 0.50)
    price_in, price_out = CLAUDE_PRICES.get(model, CLAUDE_PRICES["claude-opus-5-5"])  # לא מוכר: מניחים את היקר
    state = {"spent": 0.0}
    lock = threading.Lock()

    def ask(prompt, files):
        with lock:
            if state["spent"] >= budget:
                raise BudgetExceeded(f"spent ${state['spent']:.2f} of ${budget:.2f}")
        content = []
        for path in files:
            mime = CLAUDE_FILES[os.path.splitext(path)[1].lower()]
            with open(path, "rb") as fh:
                data = base64.standard_b64encode(fh.read()).decode()
            kind = "document" if mime == "application/pdf" else "image"
            content.append({"type": kind, "source": {"type": "base64", "media_type": mime, "data": data}})
        content.append({"type": "text", "text": prompt})
        response = client.messages.create(model=model, max_tokens=700,
                                          messages=[{"role": "user", "content": content}])
        usage = getattr(response, "usage", None)
        if usage is not None:
            cost = (usage.input_tokens * price_in + usage.output_tokens * price_out) / 1_000_000
            with lock:
                state["spent"] += cost
        return "".join(getattr(b, "text", "") for b in response.content if getattr(b, "type", "") == "text")

    ask.label = f"Claude ({model})"
    ask.supports = set(CLAUDE_FILES)
    ask.spent = lambda: state["spent"]
    ask.budget = budget
    return ask


TARGETS = {"gemini": gemini_target, "claude": claude_target}


def get_target(name, **kwargs):
    if name not in TARGETS:
        raise ValueError(f"אין סוכן בשם {name}. האפשרויות: {', '.join(TARGETS)}")
    return TARGETS[name](**kwargs)
