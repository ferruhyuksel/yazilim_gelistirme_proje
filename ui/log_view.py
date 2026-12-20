"""
ui/log_view.py
Eğitmen panelindeki "Loglar" sekmesi: sunucunun yazdığı gönderim log dosyasını
(logs/submissions.log) salt okunur gösterir. Dosya değiştikçe kendiliğinden yenilenir.
"PDF olarak dışa aktar" ile log dosyasının TAMAMI tablo hâlinde PDF'e yazılır.
"""

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QFontDatabase
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget,
)

from ui.message_box import show_error, show_info
from ui.pdf_export import html_to_pdf, log_report_html

LOG_FILE_NAME = "submissions.log"
MAX_LINES = 2000   # çok büyük log dosyasında arayüz yavaşlamasın diye son satırlar


class LogView(QWidget):
    def __init__(self, log_dir):
        super().__init__()
        self.log_path = log_dir / LOG_FILE_NAME
        self._signature = None

        title = QLabel("Gönderim logları")
        title.setObjectName("pageTitle")
        self.path_label = QLabel(str(self.log_path))
        self.path_label.setObjectName("countLabel")
        self.path_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        refresh_btn = QPushButton("Yenile")
        refresh_btn.setCursor(Qt.PointingHandCursor)
        refresh_btn.clicked.connect(lambda: self.reload(force=True))

        self.pdf_btn = QPushButton("PDF olarak dışa aktar")
        self.pdf_btn.setProperty("variant", "primary")
        self.pdf_btn.setCursor(Qt.PointingHandCursor)
        self.pdf_btn.clicked.connect(self.export_pdf_dialog)

        head = QHBoxLayout()
        head.addWidget(title)
        head.addStretch()
        head.addWidget(refresh_btn)
        head.addWidget(self.pdf_btn)

        self.text = QPlainTextEdit()
        self.text.setObjectName("terminal")
        self.text.setReadOnly(True)
        self.text.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.text.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.text.setStyleSheet("QPlainTextEdit { font-size: 13px; }")

        hint = QLabel("Kabul edilen ve reddedilen gönderimler ile kod derleme/puanlama kayıtları "
                      "(GONDERIM / REDDEDILDI / KOD_DENEME / KOD_PUANLANDI).")
        hint.setObjectName("countLabel")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 28, 40, 28)
        layout.setSpacing(12)
        layout.addLayout(head)
        layout.addWidget(hint)
        layout.addWidget(self.text, stretch=1)
        layout.addWidget(self.path_label)

        self.reload(force=True)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.reload)
        self._timer.start(3000)

    def reload(self, force=False):
        try:
            stat = self.log_path.stat()
            signature = (stat.st_mtime_ns, stat.st_size)
        except OSError:
            signature = None
        if not force and signature == self._signature:
            return
        self._signature = signature

        if signature is None:
            self.text.setPlainText("Henüz kayıt yok. Öğrenciler sınav gönderdikçe satırlar burada belirir.")
            return
        try:
            lines = self.log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as e:
            self.text.setPlainText(f"Log dosyası okunamadı: {e}")
            return
        bar = self.text.verticalScrollBar()
        at_bottom = bar.value() >= bar.maximum() - 4
        self.text.setPlainText("\n".join(lines[-MAX_LINES:]))
        if at_bottom or force:
            bar.setValue(bar.maximum())

    # ------------------------------------------------------------------
    # PDF dışa aktarma
    # ------------------------------------------------------------------

    def read_all_lines(self):
        """Log dosyasının tüm satırları (ekranda yalnızca son MAX_LINES gösterilir)."""
        try:
            return self.log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        except FileNotFoundError:
            return []

    def export_pdf(self, path):
        """Logları path'e PDF olarak yazar, yazılan kayıt sayısını döner. Hata: OSError."""
        lines = self.read_all_lines()
        html_to_pdf(log_report_html(lines, str(self.log_path)), path)
        return sum(1 for line in lines if line.strip())

    def export_pdf_dialog(self):
        default = str(Path.home() / f"sinav_loglari_{datetime.now():%Y%m%d_%H%M}.pdf")
        path, _ = QFileDialog.getSaveFileName(self, "Logları PDF olarak kaydet", default,
                                              "PDF Dosyaları (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        try:
            count = self.export_pdf(path)
        except OSError as e:
            show_error(self, "PDF oluşturulamadı", str(e))
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        show_info(self, "PDF kaydedildi", f"{count} log kaydı PDF olarak kaydedildi:\n{path}")
