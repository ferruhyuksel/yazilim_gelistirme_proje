"""
ui/code_widgets.py
C kodu için ortak arayüz parçaları:
  - CodeEdit: monospace editör (Tab = 4 boşluk, otomatik girinti, söz dizimi renklendirme)
  - TestResultsWidget: derleme sonucu + test sonuç tablosu (öğrenci "Derle ve test et" ekranı
    ve eğitmen raporu aynı bileşeni kullanır)
"""

import re

from ui.theme import COLORS
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import (
    QAbstractItemView, QHeaderView, QLabel, QPlainTextEdit, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

KEYWORDS = (
    "auto break case const continue default do else enum extern for goto if inline register "
    "restrict return sizeof static struct switch typedef union volatile while"
).split()
TYPES = (
    "char double float int long short signed unsigned void size_t FILE bool int8_t int16_t "
    "int32_t int64_t uint8_t uint16_t uint32_t uint64_t"
).split()


def _fmt(color, bold=False, italic=False):
    f = QTextCharFormat()
    f.setForeground(QColor(color))
    if bold:
        f.setFontWeight(QFont.Bold)
    f.setFontItalic(italic)
    return f


class CHighlighter(QSyntaxHighlighter):
    def __init__(self, document):
        super().__init__(document)
        self._rules = [
            (re.compile(r"\b(" + "|".join(KEYWORDS) + r")\b"), _fmt(COLORS["magenta"], bold=True)),
            (re.compile(r"\b(" + "|".join(TYPES) + r")\b"), _fmt(COLORS["cyan"], bold=True)),
            (re.compile(r"\b[0-9]+(\.[0-9]+)?([eE][+-]?[0-9]+)?[uUlLfF]*\b|\b0[xX][0-9a-fA-F]+\b"),
             _fmt(COLORS["primary"])),
            (re.compile(r"^\s*#\s*\w+.*$"), _fmt(COLORS["warning"])),
            (re.compile(r'"(\\.|[^"\\])*"|\'(\\.|[^\'\\])\''), _fmt(COLORS["success"])),
            (re.compile(r"//[^\n]*"), _fmt("#6E6B5E", italic=True)),
        ]
        self._comment = _fmt("#6E6B5E", italic=True)
        self._start = re.compile(r"/\*")
        self._end = re.compile(r"\*/")

    def highlightBlock(self, text):
        for pattern, fmt in self._rules:
            for m in pattern.finditer(text):
                self.setFormat(m.start(), m.end() - m.start(), fmt)
        # /* ... */ çok satırlı yorumlar
        self.setCurrentBlockState(0)
        pos = 0
        in_comment = self.previousBlockState() == 1
        while pos <= len(text):
            if in_comment:
                end = self._end.search(text, pos)
                if end is None:
                    self.setFormat(pos, len(text) - pos, self._comment)
                    self.setCurrentBlockState(1)
                    break
                self.setFormat(pos, end.end() - pos, self._comment)
                pos = end.end()
                in_comment = False
            else:
                start = self._start.search(text, pos)
                if start is None:
                    break
                end = self._end.search(text, start.end())
                if end is None:
                    self.setFormat(start.start(), len(text) - start.start(), self._comment)
                    self.setCurrentBlockState(1)
                    break
                self.setFormat(start.start(), end.end() - start.start(), self._comment)
                pos = end.end()


class CodeEdit(QPlainTextEdit):
    INDENT = "    "

    def __init__(self):
        super().__init__()
        font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        font.setPointSize(11)
        self.setFont(font)
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * 4)
        self.setObjectName("codeEditor")
        self.setStyleSheet("QPlainTextEdit { font-size: 14px; padding: 8px 10px; }")
        self._highlighter = CHighlighter(self.document())

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key_Tab and not event.modifiers():
            self.insertPlainText(self.INDENT)
            return
        if key in (Qt.Key_Return, Qt.Key_Enter):
            line = self.textCursor().block().text()
            indent = line[: len(line) - len(line.lstrip(" \t"))]
            if line.rstrip().endswith("{"):
                indent += self.INDENT
            super().keyPressEvent(event)
            self.insertPlainText(indent)
            return
        super().keyPressEvent(event)


STATUS_COLORS = {"passed": COLORS["success"], "failed": COLORS["danger"]}


class TestResultsWidget(QWidget):
    """Bir kod değerlendirmesinin (grader.student_view biçimi) derleme + test sonuçları."""

    def __init__(self):
        super().__init__()
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.errors = QPlainTextEdit()
        self.errors.setReadOnly(True)
        self.errors.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.errors.setObjectName("terminal")
        self.errors.setStyleSheet(f"QPlainTextEdit {{ font-size: 13px; color: {COLORS['danger']}; }}")
        self.errors.setMaximumHeight(170)
        self.errors.hide()

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Test", "Tür", "Sonuç", "Süre"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setShowGrid(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Stretch)
        self.table.setMaximumHeight(210)
        self.table.itemSelectionChanged.connect(self._show_detail)
        self.table.hide()

        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.detail.setStyleSheet("QPlainTextEdit { font-size: 13px; }")
        self.detail.setMaximumHeight(170)
        self.detail.hide()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self.summary)
        layout.addWidget(self.errors)
        layout.addWidget(self.table)
        layout.addWidget(self.detail)
        self._tests = []
        self.clear()

    def clear(self):
        self.summary.setText("Henüz çalıştırılmadı. \"Derle ve test et\" ile kodunu dene.")
        self.summary.setObjectName("countLabel")
        self._repolish()
        self.errors.hide()
        self.table.hide()
        self.detail.hide()
        self._tests = []

    def _repolish(self):
        self.summary.style().unpolish(self.summary)
        self.summary.style().polish(self.summary)

    def show_busy(self, text="Derleniyor ve test ediliyor..."):
        self.summary.setText(text)
        self.summary.setObjectName("statusPending")
        self._repolish()
        self.errors.hide()
        self.table.hide()
        self.detail.hide()

    def show_message(self, text, error=True):
        self.summary.setText(text)
        self.summary.setObjectName("errorText" if error else "countLabel")
        self._repolish()
        self.errors.hide()
        self.table.hide()
        self.detail.hide()

    def show_result(self, view):
        comp = view["compile"]
        self._tests = view["tests"]
        if not comp["ok"]:
            self.summary.setText("✗ Derleme hatası. Kod derlenemedi, aşağıdaki hataları düzelt.")
            self.summary.setObjectName("errorText")
            self._repolish()
            self.errors.setPlainText(comp["errors"])
            self.errors.show()
            self.table.hide()
            self.detail.hide()
            return
        passed, total = view["passed"], view["total"]
        all_ok = total > 0 and passed == total
        self.summary.setText(f"✓ Derleme başarılı.   Geçen testler: {passed} / {total}")
        self.summary.setObjectName("statusOk" if all_ok else "statusPending")
        self._repolish()
        if comp.get("warnings"):
            self.errors.setPlainText("Uyarılar:\n" + comp["warnings"])
            self.errors.setStyleSheet(f"QPlainTextEdit {{ font-size: 13px; color: {COLORS['warning']}; }}")
            self.errors.show()
        else:
            self.errors.hide()
        self.table.setRowCount(len(self._tests))
        for row, t in enumerate(self._tests):
            cells = (t["name"], "Örnek" if t["sample"] else "Gizli", t["label"],
                     f"{t['time_ms']:.0f} ms")
            for col, value in enumerate(cells):
                item = QTableWidgetItem(value)
                if col == 2:
                    item.setForeground(QColor(STATUS_COLORS.get(t["status"], COLORS["warning"])))
                self.table.setItem(row, col, item)
        self.table.show()
        self.detail.hide()
        if self._tests:
            self.table.selectRow(next((i for i, t in enumerate(self._tests)
                                       if t["status"] != "passed" and t["sample"]), 0))

    def _show_detail(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows or rows[0].row() >= len(self._tests):
            self.detail.hide()
            return
        t = self._tests[rows[0].row()]
        if not t["sample"]:
            self.detail.setPlainText(
                "Gizli test: girdi ve beklenen çıktı gösterilmez.\nSonuç: " + t["label"])
        else:
            self.detail.setPlainText(
                f"Girdi:\n{t['input']}\n\nBeklenen çıktı:\n{t['expected']}\n\n"
                f"Senin çıktın:\n{t['actual'] or '(boş)'}")
        self.detail.show()
