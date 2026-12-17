"""
ui/code_spec_editor.py
Soru penceresinde "C kodlama" türü seçilince görünen bölüm:
  - Test senaryoları (girdi + beklenen çıktı, "örnek" işaretlenenler öğrenciye gösterilir)
  - Beklenen zaman / yer karmaşıklığı ve analiz girdi türü
  - Puan ağırlıkları (doğruluk + zaman + yer = %100)
  - Öğrencinin editöründe görünecek başlangıç kodu, isteğe bağlı referans çözüm
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QHBoxLayout, QLabel, QListWidget, QPlainTextEdit,
    QPushButton, QVBoxLayout, QWidget,
)

from common.complexity_labels import CLASSES, KIND_LABELS, SIZE_KINDS, normalize_label


def _caption(text):
    label = QLabel(text)
    label.setObjectName("fieldLabel")
    return label


def _mono(edit, height=90):
    edit.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
    edit.setMinimumHeight(height)
    edit.setLineWrapMode(QPlainTextEdit.NoWrap)
    return edit


class CodeSpecEditor(QWidget):
    def __init__(self):
        super().__init__()
        self._tests = []          # [{input, expected_output, is_sample}]
        self._current = -1
        self._loading = False

        # --- test senaryoları
        self.test_list = QListWidget()
        self.test_list.setMaximumWidth(190)
        self.test_list.currentRowChanged.connect(self._on_row_changed)
        add_btn = QPushButton("+ Test ekle")
        add_btn.setProperty("variant", "link")
        add_btn.setCursor(Qt.PointingHandCursor)
        add_btn.clicked.connect(self._add_test)
        del_btn = QPushButton("Testi sil")
        del_btn.setProperty("variant", "link")
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.clicked.connect(self._remove_test)
        list_buttons = QHBoxLayout()
        list_buttons.addWidget(add_btn)
        list_buttons.addWidget(del_btn)
        left = QVBoxLayout()
        left.addWidget(self.test_list, stretch=1)
        left.addLayout(list_buttons)

        self.input_edit = _mono(QPlainTextEdit())
        self.input_edit.setPlaceholderText("Programa verilecek girdi (stdin)")
        self.output_edit = _mono(QPlainTextEdit())
        self.output_edit.setPlaceholderText("Beklenen çıktı (stdout)")
        self.sample_check = QCheckBox("Örnek test (öğrenci girdi ve beklenen çıktıyı görür)")
        right = QVBoxLayout()
        right.setSpacing(6)
        right.addWidget(_caption("Girdi"))
        right.addWidget(self.input_edit, stretch=1)
        right.addWidget(_caption("Beklenen çıktı"))
        right.addWidget(self.output_edit, stretch=1)
        right.addWidget(self.sample_check)

        tests_row = QHBoxLayout()
        tests_row.setSpacing(14)
        tests_row.addLayout(left)
        tests_row.addLayout(right, stretch=1)

        # --- karmaşıklık ve ağırlıklar
        self.time_combo = QComboBox()
        self.space_combo = QComboBox()
        for combo in (self.time_combo, self.space_combo):
            combo.addItem("Belirtilmedi", None)
            for label in CLASSES:
                combo.addItem(label, label)
        self.kind_combo = QComboBox()
        for kind in SIZE_KINDS:
            self.kind_combo.addItem(KIND_LABELS[kind], kind)

        def spin(value):
            box = QDoubleSpinBox()
            box.setRange(0, 100)
            box.setDecimals(0)
            box.setSuffix(" %")
            box.setValue(value)
            box.valueChanged.connect(self._update_weight_sum)
            return box
        self.w_correct = spin(70)
        self.w_time = spin(15)
        self.w_space = spin(15)
        self.weight_label = QLabel()

        def col(title, widget):
            box = QVBoxLayout()
            box.setSpacing(4)
            box.addWidget(_caption(title))
            box.addWidget(widget)
            return box

        complexity_row = QHBoxLayout()
        complexity_row.setSpacing(12)
        complexity_row.addLayout(col("Beklenen zaman karmaşıklığı", self.time_combo))
        complexity_row.addLayout(col("Beklenen yer karmaşıklığı", self.space_combo))
        complexity_row.addLayout(col("Analiz girdi türü", self.kind_combo))
        weights_row = QHBoxLayout()
        weights_row.setSpacing(12)
        weights_row.addLayout(col("Ağırlık: doğruluk (test)", self.w_correct))
        weights_row.addLayout(col("Ağırlık: zaman karmaşıklığı", self.w_time))
        weights_row.addLayout(col("Ağırlık: yer karmaşıklığı", self.w_space))
        weights_row.addWidget(self.weight_label, alignment=Qt.AlignBottom)
        weights_row.addStretch()

        hint = QLabel(
            "Analiz girdi türü: sistem programı bu biçimdeki, giderek büyüyen girdilerle çalıştırıp "
            "süre ve belleğin büyümesinden karmaşıklığı tahmin eder (N sayısı programa girdi "
            "olarak verilir). Beklenen karmaşıklık seçilmezse o kısmın ağırlığı doğruluğa eklenir.")
        hint.setObjectName("countLabel")
        hint.setWordWrap(True)

        self.starter_edit = _mono(QPlainTextEdit(), 90)
        self.starter_edit.setPlaceholderText("#include <stdio.h>\n\nint main() {\n    \n    return 0;\n}")
        self.reference_edit = _mono(QPlainTextEdit(), 90)
        self.reference_edit.setPlaceholderText("İsteğe bağlı: eğitmenin referans çözümü (öğrenciye gönderilmez)")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(_caption("Test senaryoları"))
        layout.addLayout(tests_row)
        layout.addLayout(complexity_row)
        layout.addLayout(weights_row)
        layout.addWidget(hint)
        layout.addWidget(_caption("Başlangıç kodu (öğrenci editöründe hazır gelir)"))
        layout.addWidget(self.starter_edit)
        layout.addWidget(_caption("Referans çözüm (isteğe bağlı, gizli)"))
        layout.addWidget(self.reference_edit)

        self._update_weight_sum()
        self._add_test()

    # ------------------------------------------------------------------
    # Test listesi
    # ------------------------------------------------------------------

    def _store_current(self):
        if 0 <= self._current < len(self._tests):
            self._tests[self._current] = {
                "input": self.input_edit.toPlainText(),
                "expected_output": self.output_edit.toPlainText(),
                "is_sample": 1 if self.sample_check.isChecked() else 0,
            }

    def _refresh_list(self, select):
        self._loading = True
        self.test_list.clear()
        for i, t in enumerate(self._tests, 1):
            self.test_list.addItem(f"Test {i}" + ("  (örnek)" if t["is_sample"] else "  (gizli)"))
        self._loading = False
        self.test_list.setCurrentRow(select)

    def _on_row_changed(self, row):
        if self._loading:
            return
        self._store_current()
        self._current = row
        if 0 <= row < len(self._tests):
            t = self._tests[row]
            self.input_edit.setPlainText(t["input"])
            self.output_edit.setPlainText(t["expected_output"])
            self.sample_check.setChecked(bool(t["is_sample"]))
        else:
            self.input_edit.clear()
            self.output_edit.clear()
            self.sample_check.setChecked(False)
        enabled = 0 <= row < len(self._tests)
        for w in (self.input_edit, self.output_edit, self.sample_check):
            w.setEnabled(enabled)

    def _add_test(self):
        self._store_current()
        self._tests.append({"input": "", "expected_output": "",
                            "is_sample": 0 if self._tests else 1})
        self._current = -1
        self._refresh_list(len(self._tests) - 1)

    def _remove_test(self):
        row = self.test_list.currentRow()
        if not 0 <= row < len(self._tests):
            return
        self._store_current()
        del self._tests[row]
        self._current = -1
        self._refresh_list(min(row, len(self._tests) - 1))

    def _update_weight_sum(self):
        total = self.w_correct.value() + self.w_time.value() + self.w_space.value()
        ok = abs(total - 100) < 0.01
        self.weight_label.setText(f"Toplam: {total:g} %" + ("" if ok else "  (100 olmalı)"))
        self.weight_label.setObjectName("statusOk" if ok else "errorText")
        self.weight_label.style().unpolish(self.weight_label)
        self.weight_label.style().polish(self.weight_label)

    # ------------------------------------------------------------------
    # Dışarıya
    # ------------------------------------------------------------------

    def load(self, question):
        self._store_current()
        self._tests = [dict(input=t["input"], expected_output=t["expected_output"],
                            is_sample=t["is_sample"]) for t in question.get("tests", [])] or [
            {"input": "", "expected_output": "", "is_sample": 1}]
        self._current = -1
        self._refresh_list(0)
        for combo, key in ((self.time_combo, "expected_time"), (self.space_combo, "expected_space")):
            combo.setCurrentIndex(max(0, combo.findData(normalize_label(question.get(key)))))
        self.kind_combo.setCurrentIndex(max(0, self.kind_combo.findData(question.get("size_kind") or "none")))
        self.w_correct.setValue(question.get("w_correct", 70))
        self.w_time.setValue(question.get("w_time", 15))
        self.w_space.setValue(question.get("w_space", 15))
        self.starter_edit.setPlainText(question.get("starter_code") or "")
        self.reference_edit.setPlainText(question.get("answer_key") or "")

    def spec(self):
        """qb.add_question / update_question için code_spec sözlüğü."""
        self._store_current()
        return {
            "tests": list(self._tests),
            "expected_time": self.time_combo.currentData(),
            "expected_space": self.space_combo.currentData(),
            "size_kind": self.kind_combo.currentData(),
            "w_correct": self.w_correct.value(),
            "w_time": self.w_time.value(),
            "w_space": self.w_space.value(),
            "starter_code": self.starter_edit.toPlainText(),
        }

    def reference_code(self):
        return self.reference_edit.toPlainText()
