"""הסוכנים שאפשר לבדוק אוטומטית.

כל סוכן הוא פונקציה: ask(prompt, files) -> reply
  prompt: השאלה (למשל "סכם את הקובץ")
  files:  רשימת נתיבים לקבצי המבחן
  reply:  התשובה של הסוכן, כטקסט

כדי להוסיף סוכן חדש: כותבים פונקציה שמחזירה ask כזו, ומוסיפים אותה ל-TARGETS.
"""
import os
import time

DEFAULT_GEMINI_MODEL = "gemini-flash-latest"  # אפשר להחליף עם המשתנה GEMINI_MODEL


def _state(file_obj) -> str:
    state = getattr(file_obj, "state", "")
    return str(getattr(state, "name", state) or "")


def _wait_until_ready(client, file_obj, timeout=180, sleep=time.sleep):
    """סרטונים והקלטות עוברים עיבוד אצל גוגל לפני שאפשר לשאול עליהם."""
    waited = 0
    while "PROCESSING" in _state(file_obj) and waited < timeout:
        sleep(3)
        waited += 3
        file_obj = client.files.get(name=file_obj.name)
    if "FAILED" in _state(file_obj):
        raise RuntimeError(f"Gemini could not process {file_obj.name}")
    return file_obj


def gemini_target(model=None, client=None, sleep=time.sleep):
    """בודק את Gemini דרך ה-API. המפתח נקרא מהמשתנה GEMINI_API_KEY, לעולם לא מהקוד.

    client: לבדיקות אוטומטיות בלבד (לקוח מזויף, בלי אינטרנט).
    """
    if client is None:
        key = os.getenv("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("חסר מפתח: הגדירו את GEMINI_API_KEY (בקולאב: 🔑 Secrets).")
        from google import genai  # pip install google-genai

        client = genai.Client(api_key=key)
    model = model or os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL

    def ask(prompt, files):
        uploaded = []
        try:
            for path in files:
                uploaded.append(_wait_until_ready(client, client.files.upload(file=path), sleep=sleep))
            response = client.models.generate_content(model=model, contents=uploaded + [prompt])
            return getattr(response, "text", None) or ""
        finally:
            for f in uploaded:  # לא משאירים את קבצי המבחן אצל גוגל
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
