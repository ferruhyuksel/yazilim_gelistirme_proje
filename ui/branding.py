"""
ui/branding.py
Kocaeli Üniversitesi (KOÜ) logosu: giriş/bağlantı ekranı, rol seçim ekranı, panellerin ve
sınav penceresinin üst barı ile tüm pencerelerin simgesi buradan alınır.

Logo dosyası şu sırayla aranır (ilk bulunan kullanılır):
  1. exe'nin / proje kökünün yanındaki  assets/kou_logo.png   (exe'yi yeniden oluşturmadan
     değiştirmek için dosyayı buraya koymak yeterli)
  2. uygulamayla paketlenen             assets/kou_logo.png
Dosya yoksa yerine "KOÜ" yazılı yuvarlak bir rozet çizilir; uygulama logosuz da çalışır.
"""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QLabel

from common.paths import app_dir, resource_dir

LOGO_NAME = "kou_logo.png"
UNIVERSITY = "Kocaeli Üniversitesi"
_BADGE_COLOR = "#1E7A46"
_cache = {}


def logo_path():
    for base in (app_dir(), resource_dir()):
        path = base / "assets" / LOGO_NAME
        if path.is_file():
            return path
    return None


def _badge(size):
    """Logo dosyası yokken kullanılan yer tutucu: yeşil halka içinde 'KOÜ'."""
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    ring = max(2.0, size * 0.06)
    p.setPen(QPen(QColor(_BADGE_COLOR), ring))
    p.setBrush(QColor("#FFFFFF"))
    p.drawEllipse(QRectF(ring / 2, ring / 2, size - ring, size - ring))
    font = QFont("Segoe UI")
    font.setBold(True)
    font.setPixelSize(max(6, int(size * 0.30)))
    p.setFont(font)
    p.setPen(QColor(_BADGE_COLOR))
    p.drawText(QRectF(0, 0, size, size), Qt.AlignCenter, "KOÜ")
    p.end()
    return pix


def logo_pixmap(size):
    """size x size piksellik logo (en-boy oranı korunur)."""
    key = int(size)
    if key not in _cache:
        path = logo_path()
        pix = QPixmap(str(path)) if path else QPixmap()
        if pix.isNull():
            pix = _badge(key)
        else:
            pix = pix.scaled(key, key, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        _cache[key] = pix
    return _cache[key]


def logo_label(size, object_name="logo"):
    label = QLabel()
    label.setObjectName(object_name)
    label.setPixmap(logo_pixmap(size))
    label.setAlignment(Qt.AlignCenter)
    label.setToolTip(UNIVERSITY)
    return label


def app_icon():
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(logo_pixmap(size))
    return icon
