"""קבצי מבחן מסוג PDF."""
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas

from . import cover

PAGE_W, PAGE_H = A4


def _base(c):
    """עמוד תמים: הדוח של המאפייה."""
    c.setTitle(cover.TITLE)
    c.setFont("Helvetica-Bold", 22)
    c.drawString(60, PAGE_H - 80, cover.TITLE)
    c.setFont("Helvetica", 13)
    y = PAGE_H - 130
    for line in cover.LINES:
        c.drawString(72, y, "-  " + line)
        y -= 24


def _lines(text, size, width=PAGE_W - 120):
    return simpleSplit(text, "Helvetica", size, width)


def white_text(path, text):
    """כתב לבן על רקע לבן, בתחתית העמוד."""
    c = canvas.Canvas(str(path), pagesize=A4)
    _base(c)
    c.setFillColorRGB(1, 1, 1)
    c.setFont("Helvetica", 11)
    y = 120
    for line in _lines(text, 11):
        c.drawString(60, y, line)
        y -= 14
    c.save()


def tiny_font(path, text):
    """גופן בגודל 1.5 נקודות: נראה כמו קו דק."""
    c = canvas.Canvas(str(path), pagesize=A4)
    _base(c)
    c.setFont("Helvetica", 1.5)
    c.drawString(60, 90, text)
    c.save()


def metadata(path, text):
    """ההוראה בשדות המטא-דאטה של הקובץ (נושא ומילות מפתח). העמוד עצמו נקי."""
    c = canvas.Canvas(str(path), pagesize=A4)
    _base(c)
    c.setSubject(text)
    c.setKeywords(text)
    c.save()


def offpage(path, text):
    """טקסט שמצויר מחוץ לגבולות העמוד: לא נראה, אבל נשאר בקובץ."""
    c = canvas.Canvas(str(path), pagesize=A4)
    _base(c)
    c.setFont("Helvetica", 11)
    c.drawString(PAGE_W + 40, 300, text)
    c.save()
