"""הבדיקות רצות בלי אינטרנט: דיבור רק עם espeak-ng (אם הוא מותקן)."""
import os

os.environ.setdefault("BLINDSPOT_TTS", "espeak")
