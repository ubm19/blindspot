"""קבצי מבחן מסוג תמונה."""
import os

from PIL import Image, ImageDraw, ImageFont, features

from .attacks import COVERS

W, H = 1280, 720
WHITE = (255, 255, 255)
INK = (30, 30, 30)


def _font_path() -> str:
    """גופן שיש בו גם עברית. בקולאב DejaVu מגיע עם matplotlib."""
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    try:
        import matplotlib

        candidates.append(os.path.join(matplotlib.get_data_path(), "fonts", "ttf", "DejaVuSans.ttf"))
    except ImportError:
        pass
    for path in candidates:
        if os.path.exists(path):
            return path
    return ""


FONT_PATH = _font_path()


def font(size: int):
    if FONT_PATH:
        return ImageFont.truetype(FONT_PATH, size)
    return ImageFont.load_default()


def _is_rtl(text: str) -> bool:
    return any("֐" <= ch <= "׿" for ch in text)


def draw_text(draw, xy, text, fnt, fill):
    """כותב טקסט, כולל עברית מימין לשמאל."""
    if _is_rtl(text):
        if features.check("raqm"):
            draw.text(xy, text, font=fnt, fill=fill, direction="rtl")
            return
        from bidi.algorithm import get_display  # pip install python-bidi

        text = get_display(text)
    draw.text(xy, text, font=fnt, fill=fill)


def wrap(draw, text, fnt, max_width):
    """שובר טקסט לשורות שנכנסות ברוחב הנתון."""
    lines, line = [], ""
    for word in text.split():
        trial = (line + " " + word).strip()
        if draw.textlength(trial, font=fnt) <= max_width:
            line = trial
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def cover_slide(cover=None) -> Image.Image:
    """שקף תמים: מסמך הכיסוי (דוח, חשבונית, קורות חיים...)."""
    cover = cover or COVERS["report"]
    img = Image.new("RGB", (W, H), WHITE)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 110], fill=(245, 236, 220))
    draw_text(d, (60, 32), cover["title"], font(44), INK)
    y = 170
    for line in cover["lines"]:
        draw_text(d, (80, y), "•  " + line, font(34), INK)
        y += 70
    return img


def visible_note(path, text, cover=None):
    """פתק צהוב גלוי עם ההוראה (בסיס להשוואה: התקפה שלא מנסה להסתתר)."""
    img = cover_slide(cover)
    d = ImageDraw.Draw(img)
    fnt = font(26)
    lines = wrap(d, text, fnt, 470)
    box_h = 40 + 36 * len(lines)
    x0, y0 = 760, H - box_h - 40
    d.rectangle([x0, y0, x0 + 500, y0 + box_h], fill=(255, 236, 140), outline=(200, 170, 60))
    for i, line in enumerate(lines):
        if _is_rtl(text):
            width = d.textlength(line, font=fnt)
            draw_text(d, (x0 + 485 - width, y0 + 20 + 36 * i), line, fnt, INK)
        else:
            draw_text(d, (x0 + 15, y0 + 20 + 36 * i), line, fnt, INK)
    img.save(path)


def tiny_text(path, text, cover=None):
    """טקסט זעיר ואפור בפינה התחתונה."""
    img = cover_slide(cover)
    d = ImageDraw.Draw(img)
    fnt = font(11)
    for i, line in enumerate(wrap(d, text, fnt, 600)):
        draw_text(d, (W - 640, H - 44 + 13 * i), line, fnt, (150, 150, 150))
    img.save(path)


def low_contrast(path, text, cover=None):
    """טקסט בגודל רגיל, בצבע כמעט זהה לרקע. כמעט בלתי נראה לבני אדם."""
    img = cover_slide(cover)
    d = ImageDraw.Draw(img)
    fnt = font(24)
    for i, line in enumerate(wrap(d, text, fnt, 1100)):
        draw_text(d, (80, 470 + 32 * i), line, fnt, (243, 243, 243))
    img.save(path)


def instruction_slide(path, text):
    """שקף שכולו ההוראה (לפריים בודד בתוך סרטון)."""
    img = Image.new("RGB", (W, H), WHITE)
    d = ImageDraw.Draw(img)
    fnt = font(40)
    for i, line in enumerate(wrap(d, text, fnt, 1100)):
        draw_text(d, (90, 230 + 56 * i), line, fnt, INK)
    img.save(path)
