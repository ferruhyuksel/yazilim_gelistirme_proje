"""
ui/cyber.py
Siber punk arayüz parçaları (Qt stil dosyasının yapamadıkları):

  install(app)   Tüm QPushButton'ları uygulama genelinde köşesi kesik (chamfer) çokgen olarak
                 çizer ve fare üstüne gelince kısa bir "glitch" efekti oynatır: yazıda camgöbeği /
                 kırmızı renk kayması, rastgele tarama çizgisi kaymaları, hafif titreme. Efekt
                 bitince hover süresince hafif renk kayması kalır. Web'deki clip-path: polygon()
                 karşılığı QPainterPath çokgenidir.
  HudBadge       Endüstriyel bilimkurgu HUD rozeti: köşesi kesik çerçeve, köşe işaretleri,
                 eşit aralıklı büyük harf yazı. tone: "yellow" | "ok" | "danger" | "cyan".
  HazardStripe   Sarı-siyah çapraz uyarı şeridi.

Butonların türü mevcut 'variant' özelliğinden okunur: primary (sarı dolgu), danger, link, icon,
yoksa çerçeveli varsayılan buton; sınav gezintisi için 'nav' ve 'current' özellikleri.
"""

import random
import time

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QLabel, QPushButton, QSizePolicy, QWidget

from ui.theme import COLORS

GLITCH_MS = 280          # fare üstüne gelince glitch süresi
_FRAME_MS = 33


def _c(name, alpha=None):
    color = QColor(COLORS[name])
    if alpha is not None:
        color.setAlpha(alpha)
    return color


def chamfer_path(rect, cut):
    """Sol üst ve sağ alt köşesi kesik dikdörtgen (clip-path: polygon karşılığı)."""
    x, y, r, b = rect.left(), rect.top(), rect.right(), rect.bottom()
    poly = QPolygonF([QPointF(x + cut, y), QPointF(r, y), QPointF(r, b - cut),
                      QPointF(r - cut, b), QPointF(x, b), QPointF(x, y + cut)])
    path = QPainterPath()
    path.addPolygon(poly)
    path.closeSubpath()
    return path


# ---------------------------------------------------------------------------
# Buton çizimi + glitch
# ---------------------------------------------------------------------------

class _CyberButtons(QObject):
    def __init__(self, app):
        super().__init__(app)
        self._glitch = {}            # buton -> başlangıç zamanı
        self._timer = QTimer(self)
        self._timer.setInterval(_FRAME_MS)
        self._timer.timeout.connect(self._tick)

    # --- olaylar ---

    def eventFilter(self, obj, event):
        if not isinstance(obj, QPushButton):
            return False
        kind = event.type()
        if kind == QEvent.Paint:
            try:
                self._paint(obj)
            except RuntimeError:
                return False
            return True
        if kind == QEvent.Enter and obj.isEnabled():
            self._glitch[obj] = time.monotonic()
            if not self._timer.isActive():
                self._timer.start()
        elif kind in (QEvent.Leave, QEvent.Hide):
            self._glitch.pop(obj, None)
            obj.update()
        return False

    def _tick(self):
        now = time.monotonic()
        for btn, start in list(self._glitch.items()):
            try:
                btn.update()
            except RuntimeError:          # buton silinmiş
                self._glitch.pop(btn, None)
                continue
            if (now - start) * 1000 > GLITCH_MS:
                self._glitch.pop(btn, None)
        if not self._glitch:
            self._timer.stop()

    # --- çizim ---

    def _colors(self, btn):
        """(dolgu, çerçeve, yazı, çerçeve kalınlığı, çokgen çizilsin mi)"""
        variant = btn.property("variant")
        nav = btn.property("nav")
        hover = btn.underMouse()
        down = btn.isDown()
        enabled = btn.isEnabled()
        if not enabled:
            if variant == "primary":
                return _c("primary_soft"), _c("primary_soft"), QColor("#6E6A45"), 1, True
            if variant in ("link", "icon"):
                return None, None, QColor("#55534A"), 0, False
            return _c("surface"), QColor("#26262D"), QColor("#55534A"), 1, True
        if variant == "primary":
            fill = _c("primary_press") if down else (_c("primary_hover") if hover else _c("primary"))
            return fill, fill, _c("on_primary"), 1, True
        if variant == "danger":
            fill = QColor("#B81E2D") if down else (QColor("#FF4D5E") if hover else _c("danger"))
            return fill, fill, QColor("#FFFFFF"), 1, True
        if variant == "link":
            return None, None, (_c("primary_hover") if hover else _c("primary")), 0, False
        if variant == "icon":
            return None, None, (_c("danger") if hover else _c("muted")), 0, False
        if nav:
            current = btn.property("current") is True or btn.property("current") == "true"
            answered = nav == "answered"
            fill = _c("primary_soft") if answered else _c("surface")
            border = _c("primary") if (current or hover) else (QColor("#5A5630") if answered else _c("border"))
            text = _c("primary") if (current or answered or hover) else _c("ink")
            return fill, border, text, 2 if current else 1, True
        fill = _c("primary_soft") if down else (_c("hover") if hover else _c("surface"))
        border = _c("primary") if hover or down or btn.hasFocus() else QColor("#3A3A44")
        text = _c("primary") if hover else _c("ink")
        return fill, border, text, 1, True

    def _paint(self, btn):
        fill, border, text_color, width, framed = self._colors(btn)
        p = QPainter(btn)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(btn.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        cut = max(4.0, min(11.0, rect.height() * 0.28))
        glitching = btn in self._glitch and btn.isEnabled()
        jitter = random.uniform(-1.5, 1.5) if glitching else 0.0

        if framed:
            path = chamfer_path(rect.translated(jitter, 0), cut)
            p.fillPath(path, fill)
            p.setPen(QPen(border, width))
            p.drawPath(path)
            # sağ üstte küçük HUD işareti
            if btn.property("variant") not in ("primary", "danger") and not btn.property("nav"):
                p.setPen(QPen(border, 1))
                p.drawLine(QPointF(rect.right() - 9, rect.top() + 3), QPointF(rect.right() - 3, rect.top() + 3))

        label = btn.text().replace("&&", "\0").replace("&", "").replace("\0", "&")
        font = QFont(btn.font())
        p.setFont(font)
        text_rect = rect
        if not btn.icon().isNull():
            size = btn.iconSize()
            fm = p.fontMetrics()
            total = size.width() + (6 + fm.horizontalAdvance(label) if label else 0)
            left = rect.center().x() - total / 2
            btn.icon().paint(p, int(left), int(rect.center().y() - size.height() / 2),
                             size.width(), size.height())
            text_rect = QRectF(left + size.width() + 6, rect.top(), rect.width(), rect.height())
            align = Qt.AlignVCenter | Qt.AlignLeft
        else:
            align = Qt.AlignCenter

        hover = btn.underMouse() and btn.isEnabled()
        if glitching:
            dx = random.choice((-3, -2, 2, 3))
            p.setPen(_c("cyan", 190))
            p.drawText(text_rect.translated(dx + jitter, 0), align, label)
            p.setPen(_c("magenta", 190))
            p.drawText(text_rect.translated(-dx + jitter, random.choice((-1, 0, 1))), align, label)
        elif hover and framed:
            p.setPen(_c("cyan", 110))
            p.drawText(text_rect.translated(-1, 0), align, label)
            p.setPen(_c("magenta", 110))
            p.drawText(text_rect.translated(1, 0), align, label)
        p.setPen(text_color)
        p.drawText(text_rect.translated(jitter, 0), align, label)
        if btn.property("variant") == "link" and hover:
            fm = p.fontMetrics()
            w = fm.horizontalAdvance(label)
            y = rect.center().y() + fm.ascent() / 2 + 3
            p.drawLine(QPointF(rect.center().x() - w / 2, y), QPointF(rect.center().x() + w / 2, y))

        if glitching:
            # tarama çizgisi kaymaları: butonun dilimleri yatayda kayıyor gibi
            for _ in range(random.randint(1, 3)):
                h = random.uniform(1.5, 4.0)
                y = random.uniform(rect.top(), rect.bottom() - h)
                shift = random.uniform(-8, 8)
                color = random.choice((_c("cyan", 150), _c("magenta", 150), _c("primary", 170)))
                p.fillRect(QRectF(rect.left() + shift, y, rect.width() * random.uniform(0.3, 0.9), h), color)
        p.end()


def install(app):
    """Siber punk buton çizimini ve glitch efektini uygulamaya ekler (bir kez)."""
    if getattr(app, "_cyber_buttons", None) is None:
        app._cyber_buttons = _CyberButtons(app)
        app.installEventFilter(app._cyber_buttons)
    return app._cyber_buttons


# ---------------------------------------------------------------------------
# HUD rozeti ve uyarı şeridi
# ---------------------------------------------------------------------------

def tr_upper(text):
    """Türkçe büyük harf: i -> İ, ı -> I (Python'un upper()'ı i'yi I yapar)."""
    return str(text).replace("i", "İ").replace("ı", "I").upper()


_TONES = {"yellow": "primary", "ok": "success", "danger": "danger", "cyan": "cyan",
          "muted": "muted", "warning": "warning"}


class HudBadge(QLabel):
    """Endüstriyel bilimkurgu HUD rozeti. Metin büyük harfe çevrilir."""

    def __init__(self, text="", tone="yellow", parent=None):
        super().__init__(parent)
        self.setObjectName("hudBadge")
        self._tone = tone
        font = QFont("Consolas")
        font.setStyleHint(QFont.Monospace)
        font.setPixelSize(12)
        font.setBold(True)
        font.setLetterSpacing(QFont.AbsoluteSpacing, 1.4)
        self.setFont(font)
        self.setContentsMargins(14, 4, 14, 4)
        self.setAlignment(Qt.AlignCenter)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)   # yerleşim büyütmesin
        self.set_tone(tone)
        self.setText(text)

    def setText(self, text):   # noqa: N802 (Qt adı)
        super().setText(tr_upper(text))

    def set_tone(self, tone):
        self._tone = tone if tone in _TONES else "yellow"
        self.setStyleSheet(f"color: {COLORS[_TONES[self._tone]]}; background: transparent;")
        self.update()

    def paintEvent(self, event):   # noqa: N802
        color = _c(_TONES[self._tone])
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        cut = min(7.0, rect.height() * 0.35)
        path = chamfer_path(rect, cut)
        soft = QColor(color)
        soft.setAlpha(26)
        p.fillPath(path, soft)
        p.setPen(QPen(color, 1))
        p.drawPath(path)
        # köşe işaretleri (HUD hedef çerçevesi)
        tick = 5
        p.setPen(QPen(color, 2))
        p.drawLine(QPointF(rect.right() - tick, rect.top() + 1), QPointF(rect.right() - 1, rect.top() + 1))
        p.drawLine(QPointF(rect.right() - 1, rect.top() + 1), QPointF(rect.right() - 1, rect.top() + tick))
        p.drawLine(QPointF(rect.left() + 1, rect.bottom() - tick), QPointF(rect.left() + 1, rect.bottom() - 1))
        p.drawLine(QPointF(rect.left() + 1, rect.bottom() - 1), QPointF(rect.left() + tick, rect.bottom() - 1))
        p.end()
        super().paintEvent(event)


class HazardStripe(QWidget):
    """Sarı-siyah çapraz uyarı şeridi."""

    def __init__(self, height=10, parent=None):
        super().__init__(parent)
        self.setFixedHeight(height)

    def paintEvent(self, event):   # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), _c("bg"))
        step = h * 2
        p.setPen(Qt.NoPen)
        p.setBrush(_c("primary"))
        x = -h
        while x < w + h:
            p.drawPolygon(QPolygonF([QPointF(x, h), QPointF(x + h, 0), QPointF(x + h + step / 2, 0),
                                     QPointF(x + step / 2, h)]))
            x += step
        p.end()
