"""
ui/report_dialog.py
Sınavın sınıf bazlı ve öğrenci bazlı doğruluk, süre, bellek ve karmaşıklık raporu.
HTML (yazdırılabilir, tüm kod raporları dahil), PDF ve CSV (Excel uyumlu) dışa aktarım sunar.
"""

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QHBoxLayout, QLabel, QPushButton, QTextBrowser, QVBoxLayout,
)

from db import reports
from ui.message_box import show_error, show_info
from ui.pdf_export import html_to_pdf


def _button(text, variant=None):
    btn = QPushButton(text)
    if variant:
        btn.setProperty("variant", variant)
    btn.setCursor(Qt.PointingHandCursor)
    return btn


class ReportDialog(QDialog):
    def __init__(self, exam_id, parent=None):
        super().__init__(parent)
        self.exam_id = exam_id
        self.data = reports.exam_report(exam_id)
        self.html = reports.exam_report_html(exam_id, include_details=True)

        title = self.data["exam"]["title"]
        self.setWindowTitle(f"Sınıf ve Karmaşıklık Raporu - {title}")
        self.resize(1120, 820)
        self.setMinimumSize(860, 580)

        heading = QLabel(f"Sınav raporu: {title}")
        heading.setObjectName("pageTitle")
        subtitle = QLabel(
            f"Sınıf sayısı: {len(self.data['classes'])}     "
            f"Gönderim: {self.data['overall']['student_count']}     "
            f"Oluşturulma: {self.data['generated_at']}"
        )
        subtitle.setObjectName("countLabel")

        self.browser = QTextBrowser()
        self.browser.setObjectName("paper")
        self.browser.setHtml(self.html)

        html_btn = _button("HTML olarak kaydet")
        html_btn.clicked.connect(self._save_html)
        pdf_btn = _button("PDF olarak kaydet")
        pdf_btn.clicked.connect(self._save_pdf)
        csv_btn = _button("CSV (Excel) olarak kaydet")
        csv_btn.clicked.connect(self._save_csv)
        close_btn = _button("Kapat", "primary")
        close_btn.clicked.connect(self.accept)

        footer = QHBoxLayout()
        footer.setSpacing(10)
        footer.addWidget(html_btn)
        footer.addWidget(pdf_btn)
        footer.addWidget(csv_btn)
        footer.addStretch()
        footer.addWidget(close_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(14)
        layout.addWidget(heading)
        layout.addWidget(subtitle)
        layout.addWidget(self.browser, stretch=1)
        layout.addLayout(footer)

    def _safe_name(self):
        raw = self.data["exam"]["title"]
        return "".join(c if c.isalnum() or c in " -_" else "_" for c in raw).strip() or "rapor"

    def _save_html(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "HTML raporu kaydet", f"{self._safe_name()}_rapor.html",
            "HTML Dosyaları (*.html)",
        )
        if not path:
            return
        try:
            Path(path).write_text(self.html, encoding="utf-8")
        except OSError as e:
            show_error(self, "Kaydedilemedi", str(e))
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        show_info(self, "Rapor kaydedildi", f"HTML raporu kaydedildi:\n{path}")

    def _save_pdf(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "PDF raporu kaydet", f"{self._safe_name()}_rapor.pdf", "PDF Dosyaları (*.pdf)",
        )
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        try:
            html_to_pdf(self.html, path, landscape=False)
        except OSError as e:
            show_error(self, "Kaydedilemedi", str(e))
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        show_info(self, "Rapor kaydedildi", f"PDF raporu kaydedildi:\n{path}")

    def _save_csv(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "CSV raporu kaydet", f"{self._safe_name()}_rapor.csv",
            "CSV Dosyaları (*.csv)",
        )
        if not path:
            return
        try:
            # UTF-8 BOM: Excel Türkçe karakterleri doğru açsın
            Path(path).write_text("\ufeff" + reports.exam_report_csv(self.exam_id), encoding="utf-8")
        except OSError as e:
            show_error(self, "Kaydedilemedi", str(e))
            return
        show_info(self, "Rapor kaydedildi", f"CSV raporu kaydedildi:\n{path}")
