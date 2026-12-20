"""
ui/theme.py
Uygulamanın ortak görünümü: siber punk teması (derin mat siyah zemin + elektrik sarısı vurgu,
endüstriyel bilimkurgu HUD dili).

  COLORS      : tüm renkler (başka dosyalar da buradan alır: kod editörü, durum renkleri...)
  STYLESHEET  : Qt stil dosyası. Butonların köşesi kesik (chamfer) çokgen çizimi ve glitch hover
                efekti Qt stil dosyasıyla yapılamadığı için ui/cyber.py'de çizilir; burada
                butonlar için yalnızca boyut/yazı tipi tanımlanır.
Görünümü değiştirmek için COLORS ve STYLESHEET düzenlenir.
"""

import base64
import tempfile
from pathlib import Path
from string import Template

COLORS = {
    "bg": "#0A0A0C",            # derin mat siyah: pencere zemini
    "surface": "#121216",       # kart, form, tablo yüzeyi
    "surface2": "#18181E",      # ikinci yüzey (başlık satırı, alan zemini)
    "ink": "#ECE8D8",           # ana yazı (kırık beyaz)
    "muted": "#8C8875",         # ikincil yazı
    "border": "#2C2C34",
    "hover": "#1E1E25",
    "primary": "#FCEE0A",       # elektrik sarısı
    "primary_hover": "#FFF35C",
    "primary_press": "#C9BD08",
    "primary_soft": "#2A2706",  # sarının koyu tonu (seçim zemini)
    "on_primary": "#0A0A0C",    # sarı üstündeki yazı
    "cyan": "#00F0FF",          # glitch / vurgu
    "magenta": "#FF2A6D",       # glitch / vurgu
    "brand": "#0D0D10",         # giriş ekranı sol panel
    "brand_text": "#A9A58F",
    "danger": "#FF3B3B",
    "success": "#5CFF9D",
    "warning": "#FF9F1C",
    "mono": "Consolas, 'Cascadia Mono', 'JetBrains Mono', 'DejaVu Sans Mono', monospace",
}

# Açılır kutu oku (12x8 PNG, sarı). Qt stil dosyası yalnızca dosya yolu kabul ettiği için
# çalışma anında geçici klasöre yazılır.
_ARROW_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAwAAAAICAYAAADN5B7xAAAAOUlEQVR4nGP8847rPwMJgIlF6BsjsYpZhL4xMpGimAFkAzKHkGK4BmI0YWjApQldDK8fiA4QfEENAFp9D2kXyAKzAAAAAElFTkSuQmCC"
)


def _arrow_path():
    path = Path(tempfile.gettempdir()) / "sinav_sistemi_arrow_down_sari.png"
    try:
        path.write_bytes(base64.b64decode(_ARROW_PNG_B64))
    except OSError:
        pass  # yazılamazsa ok görünmez ama uygulama çalışır
    return path.as_posix()


_STYLESHEET = Template("""
QWidget {
    color: $ink;
    font-family: "Bahnschrift", "Segoe UI", "Noto Sans", "DejaVu Sans", sans-serif;
    font-size: 15px;
}
QMainWindow, QDialog { background: $bg; }
QWidget#appChooser { background: $bg; }
QLabel { background: transparent; }
QToolTip { background: $surface2; color: $primary; border: 1px solid $primary; padding: 4px 8px; }

QLineEdit, QPlainTextEdit, QTextEdit, QDoubleSpinBox, QSpinBox, QComboBox {
    background: $surface2;
    border: 1px solid $border;
    border-left: 2px solid $border;
    border-radius: 0px;
    padding: 10px 12px;
    min-height: 22px;
    selection-background-color: $primary;
    selection-color: $on_primary;
}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QDoubleSpinBox:focus, QSpinBox:focus,
QComboBox:focus { border: 1px solid $primary; border-left: 2px solid $primary; }
QLineEdit::placeholder { color: $muted; }

/* Butonlar ui/cyber.py tarafından çizilir (köşesi kesik çokgen + glitch). Burada yalnızca
   boyut ve yazı tipi: */
QPushButton {
    border: none;
    background: transparent;
    padding: 10px 22px;
    min-height: 22px;
    font-weight: 700;
}
QPushButton[variant="link"] { padding: 8px; }
QPushButton[variant="icon"] { padding: 6px 10px; font-size: 18px; }
QPushButton[nav] { padding: 0px; min-height: 42px; min-width: 46px; }

QFrame#brandPanel { background: $brand; border-right: 1px solid $border; }
QLabel#brandTitle { color: $primary; font-size: 36px; font-weight: 800; }
QLabel#brandText { color: $brand_text; font-size: 16px; }
QLabel#brandFoot { color: $muted; font-size: 12px; font-family: $mono; }

QFrame#formArea { background: $surface; }
QLabel#formTitle { font-size: 28px; font-weight: 800; color: $ink; }
QLabel#formHint { color: $muted; font-size: 15px; }
QLabel#fieldLabel { font-size: 12px; font-weight: 700; color: $primary; font-family: $mono; }

QFrame#topBar { background: $brand; border-bottom: 1px solid $primary; }
QLabel#appName { font-size: 19px; font-weight: 800; color: $primary; }
QLabel#appSubName { color: $muted; font-size: 12px; font-family: $mono; }
QLabel#brandLogo { background: #F4F1E6; border: 2px solid $primary; padding: 8px; }
QLabel#brandUni { color: $ink; font-size: 15px; font-weight: 700; }
QLabel#chooserUni { color: $muted; font-size: 15px; font-weight: 700; font-family: $mono; }
QLabel#userName { font-weight: 700; }
QLabel#userRole { color: $muted; font-size: 13px; }

QFrame#card {
    background: $surface;
    border: 1px solid $border;
    border-top: 2px solid $primary;
    border-radius: 0px;
}
QLabel#welcome { font-size: 30px; font-weight: 800; color: $ink; }
QLabel#hint { color: $muted; font-size: 16px; }

QLabel#msgTitle { font-size: 20px; font-weight: 800; }
QLabel#msgTitle[kind="error"] { color: $danger; }
QLabel#msgTitle[kind="info"] { color: $primary; }
QLabel#msgText { font-size: 15px; color: $ink; }

QLabel#sectionTitle { font-size: 17px; font-weight: 800; color: $ink; }
QLabel#statusOk { color: $success; font-weight: 700; }
QLabel#serverAddress { font-size: 32px; font-weight: 800; color: $primary; font-family: $mono; }

QTableWidget, QTableView {
    background: $surface;
    alternate-background-color: $surface2;
    border: 1px solid $border;
    border-radius: 0px;
    gridline-color: transparent;
    selection-background-color: $primary_soft;
    selection-color: $primary;
}
QTableWidget::item { padding: 6px 10px; border-bottom: 1px solid #1B1B21; }
QHeaderView::section {
    background: $bg;
    color: $primary;
    border: none;
    border-bottom: 1px solid $primary;
    padding: 8px 10px;
    font-weight: 700;
    font-family: $mono;
    font-size: 13px;
}
QTableCornerButton::section { background: $bg; border: none; }

QLabel#pageTitle { font-size: 24px; font-weight: 800; color: $ink; }
QLabel#optionLetter { font-weight: 800; color: $primary; min-width: 18px; font-family: $mono; }
QLabel#countLabel { color: $muted; font-family: $mono; font-size: 13px; }
QLabel#errorText { color: $danger; font-weight: 700; }
QLabel#emptyState { color: $muted; font-size: 16px; }
QRadioButton { spacing: 8px; }
QCheckBox { spacing: 8px; }
QCheckBox::indicator, QRadioButton::indicator {
    width: 16px; height: 16px; border: 1px solid $muted; background: $surface2;
}
QCheckBox::indicator:checked, QRadioButton::indicator:checked { background: $primary; border-color: $primary; }

QListWidget {
    background: $surface; border: 1px solid $border; border-radius: 0px; padding: 4px; outline: none;
}
QListWidget::item { padding: 10px 12px; }
QListWidget::item:selected { background: $primary_soft; color: $primary; }
QComboBox QAbstractItemView {
    background: $surface2; border: 1px solid $primary;
    selection-background-color: $primary; selection-color: $on_primary; outline: none;
}

QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: $bg; width: 10px; margin: 0; }
QScrollBar::handle:vertical { background: #3A3A44; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: $primary; }
QScrollBar:horizontal { background: $bg; height: 10px; margin: 0; }
QScrollBar::handle:horizontal { background: #3A3A44; min-width: 30px; }
QScrollBar::handle:horizontal:hover { background: $primary; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0px; height: 0px; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }

QTabWidget::pane { border: none; border-top: 1px solid $border; }
QTabWidget::tab-bar { left: 28px; }
QTabBar::tab {
    padding: 14px 22px; margin-right: 4px; font-weight: 700; color: $muted;
    background: transparent; border: none; border-bottom: 3px solid transparent;
    font-family: $mono; font-size: 14px;
}
QTabBar::tab:selected { color: $primary; border-bottom: 3px solid $primary; background: $primary_soft; }
QTabBar::tab:hover:!selected { color: $ink; border-bottom: 3px solid #3A3A44; }

QComboBox { padding-right: 36px; }
QComboBox::drop-down { border: none; background: transparent; width: 34px; }
QComboBox::down-arrow { image: url($arrow); width: 12px; height: 8px; margin-right: 14px; }
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button,
QSpinBox::up-button, QSpinBox::down-button { width: 0px; border: none; }

QLabel#examTimer { font-size: 32px; font-weight: 800; color: $primary; font-family: $mono; }
QLabel#examTimer[urgent="true"] { color: $danger; }

QFrame#choiceCard { background: $surface; border: 1px solid $border; border-left: 3px solid $border; }
QFrame#choiceCard:hover { border-color: #5A5630; border-left: 3px solid $primary; }
QFrame#choiceCard[selected="true"] { background: $primary_soft; border-color: $primary; border-left: 3px solid $primary; }

QLabel#statusPending { color: $warning; font-weight: 700; }
QFrame#answerBox { background: $surface2; border: 1px solid $border; border-left: 2px solid $primary; }

/* Raporlar yazdırılabilir beyaz HTML'dir: koyu temada "kâğıt" gibi gösterilir */
QTextBrowser#paper { background: #F4F1E6; color: #111111; border: 1px solid $primary; }

/* Kod editörü ve log ekranı: terminal görünümü */
QPlainTextEdit#codeEditor, QPlainTextEdit#terminal {
    background: #060607; color: $ink; border: 1px solid $border; border-left: 2px solid $primary;
    font-family: $mono;
}
""")

STYLESHEET = _STYLESHEET.substitute(COLORS, arrow=_arrow_path())
