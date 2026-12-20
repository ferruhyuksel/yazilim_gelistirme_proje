"""
ui/panels.py
Eğitmen ve öğrenci panelleri.

Eğitmen paneli: sunucu adresi ve bağlı istemcilerin canlı listesi.
Sonraki aşamalarda eklenecek:
  - Eğitmen: soru bankası, sınav oluşturma, sonuçlar, loglar
  - Öğrenci: sınav listesi ve sınav çözme ekranı
"""

import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel, QMainWindow,
    QPushButton, QTabWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from common.net_utils import get_local_ip
from ui.branding import UNIVERSITY, logo_label
from ui.cyber import HudBadge
from ui.change_password_dialog import ChangePasswordDialog
from ui.formatting import format_remaining
from ui.message_box import show_error, show_info


class BasePanel(QMainWindow):
    logout_requested = Signal()

    TITLE = ""
    ROLE_LABEL = ""
    HINT = ""

    def __init__(self, service, user, server=None, exam_service=None):
        super().__init__()
        self.service = service
        self.user = user
        self.server = server
        self.exam_service = exam_service
        self.setWindowTitle(f"{self.TITLE} - {user['full_name']}")
        self.resize(1180, 760)
        self.setMinimumSize(960, 640)

        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_top_bar())
        root.addWidget(self._build_body(), stretch=1)
        self.setCentralWidget(central)

    def _role_text(self):
        text = self.ROLE_LABEL
        if self.user.get("class_name"):
            text += f" ({self.user['class_name']})"
        return text

    def _build_top_bar(self):
        bar = QFrame()
        bar.setObjectName("topBar")

        app_name = QLabel("Sınav Sistemi")
        app_name.setObjectName("appName")
        uni = QLabel(UNIVERSITY)
        uni.setObjectName("appSubName")
        brand_text = QVBoxLayout()
        brand_text.setSpacing(0)
        brand_text.addWidget(app_name)
        brand_text.addWidget(uni)

        name = QLabel(self.user["full_name"])
        name.setObjectName("userName")
        name.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        role = HudBadge(self._role_text(), "yellow")
        role.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        info = QVBoxLayout()
        info.setSpacing(0)
        info.addWidget(name)
        info.addWidget(role)

        pw_btn = QPushButton("Şifre değiştir")
        pw_btn.setCursor(Qt.PointingHandCursor)
        pw_btn.clicked.connect(self._change_password)
        logout_btn = QPushButton("Çıkış yap")
        logout_btn.setCursor(Qt.PointingHandCursor)
        logout_btn.setToolTip("Hesaptan çıkar, giriş ekranına döner")
        logout_btn.clicked.connect(self.logout_requested.emit)
        quit_btn = QPushButton("Uygulamayı kapat")
        quit_btn.setProperty("variant", "danger")
        quit_btn.setCursor(Qt.PointingHandCursor)
        quit_btn.setToolTip("Uygulamayı tamamen kapatır")
        quit_btn.clicked.connect(self._quit_app)

        layout = QHBoxLayout(bar)
        layout.setContentsMargins(28, 14, 28, 14)
        layout.setSpacing(14)
        layout.addWidget(logo_label(48))
        layout.addLayout(brand_text)
        layout.addStretch()
        layout.addLayout(info)
        layout.addSpacing(8)
        layout.addWidget(pw_btn)
        layout.addWidget(logout_btn)
        layout.addWidget(quit_btn)
        return bar

    QUIT_TEXT = "Uygulama kapanacak. Emin misin?"

    def _quit_app(self):
        """'Uygulamayı kapat': onay alınca tüm uygulamayı kapatır. Kapanırken sunucu (eğitmen)
        ya da ağ bağlantısı (öğrenci) aboutToQuit ile düzgünce kapatılır."""
        from PySide6.QtWidgets import QApplication
        from ui.message_box import ask_confirm
        if ask_confirm(self, "Uygulamayı kapat", self.QUIT_TEXT, "Kapat", danger=True):
            QApplication.quit()

    def _build_body(self):
        body = QWidget()
        card = QFrame()
        card.setObjectName("card")

        welcome = QLabel(f"Hoş geldin, {self.user['full_name']}")
        welcome.setObjectName("welcome")
        hint = QLabel(self.HINT)
        hint.setObjectName("hint")
        hint.setWordWrap(True)

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(36, 32, 36, 32)
        card_layout.setSpacing(12)
        card_layout.addWidget(welcome)
        card_layout.addWidget(hint)

        layout = QVBoxLayout(body)
        layout.setContentsMargins(40, 36, 40, 36)
        layout.setSpacing(20)
        layout.addWidget(card)
        extras = self._extra_widgets()
        for widget in extras:
            layout.addWidget(widget, stretch=1)
        if not extras:
            layout.addStretch()
        return body

    def _extra_widgets(self):
        """Alt sınıflar karşılama kartının altına eklenecek bileşenleri döner."""
        return []

    def _change_password(self):
        ChangePasswordDialog(self.service, self.user["id"], self).exec()


class InstructorPanel(BasePanel):
    TITLE = "Eğitmen paneli"
    ROLE_LABEL = "Eğitmen"
    QUIT_TEXT = ("Uygulama kapanacak ve sunucu duracak. Bağlı öğrenciler bağlantıyı kaybeder; "
                 "süren bir sınav varsa öğrenciler cevap gönderemez. Emin misin?")
    HINT = ("Sınav hazırlayıp yayınla, C kodlama sorularını otomatik derle ve karmaşıklık "
            "analiziyle puanla, Sonuçlar sekmesinde sınıf raporlarını incele.")

    def _build_body(self):
        # Soru bankası yalnızca eğitmen tarafında kullanıldığı için burada içe aktarılır
        # (öğrenci uygulaması veritabanı modüllerini hiç yüklemez).
        from ui.exam_view import ExamView
        from ui.log_view import LogView
        from ui.question_bank_view import QuestionBankView
        from ui.results_view import ResultsView

        tabs = QTabWidget()
        tabs.addTab(super()._build_body(), "Genel bakış")
        tabs.addTab(QuestionBankView(self.user["id"]), "Soru bankası")
        tabs.addTab(ExamView(self.user["id"], self.server), "Sınavlar")
        tabs.addTab(ResultsView(self.server.grader), "Sonuçlar")
        tabs.addTab(LogView(self.server.log_dir), "Loglar")
        return tabs

    def _extra_widgets(self):
        return [self._build_server_card()]

    def _build_server_card(self):
        card = QFrame()
        card.setObjectName("card")

        title = QLabel("Sunucu")
        title.setObjectName("sectionTitle")
        status = HudBadge("● Sunucu aktif", "ok")
        head = QHBoxLayout()
        head.addWidget(title)
        head.addStretch()
        head.addWidget(status)

        address = QLabel(f"{get_local_ip()}:{self.server.port}")
        address.setObjectName("serverAddress")
        address.setTextInteractionFlags(Qt.TextSelectableByMouse)
        hint = QLabel("Öğrenciler uygulamaya bu adresi girerek bağlanır. "
                      "Hepsinin aynı ağda (LAN/WiFi) olması gerekir.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)

        from judge.compiler import describe as describe_compiler
        cc = describe_compiler()
        self._compiler_name = cc
        compiler_label = QLabel(
            f"C derleyicisi: {cc}" if cc else
            "C derleyicisi bulunamadı (C kodlama soruları için gcc veya 'pip install ziglang' gerekli)"
        )
        compiler_label.setObjectName("statusOk" if cc else "errorText")
        compiler_label.setWordWrap(True)
        self.compiler_label = compiler_label

        self.clients_title = QLabel("Bağlı istemciler (0)")
        self.clients_title.setObjectName("sectionTitle")

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["IP adresi", "Kullanıcı", "Bağlanma saati"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setShowGrid(False)
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(36, 28, 36, 28)
        layout.setSpacing(10)
        layout.addLayout(head)
        layout.addWidget(address)
        layout.addWidget(hint)
        layout.addWidget(compiler_label)
        layout.addSpacing(10)
        layout.addWidget(self.clients_title)
        layout.addWidget(self.table, stretch=1)

        # Sunucu başka thread'lerde çalışır. Arayüz thread'i listeyi saniyede bir
        # güvenli kopya olarak okur, böylece thread'ler arası sinyal gerekmez.
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._refresh_clients)
        self._timer.start(1000)
        self._refresh_clients()
        return card

    def _refresh_compiler(self):
        """Derleyici önbelleği hazırlanırken bunu gösterir (ilk açılışta bir dakika sürebilir)."""
        if not self._compiler_name:
            return
        from judge.compiler import warm_up_status
        status = warm_up_status()
        if status["started"] and not status["done"]:
            text = (f"C derleyicisi: {self._compiler_name} — ilk kullanım için hazırlanıyor... "
                    "(bu sırada yapılan ilk derleme biraz uzun sürebilir)")
        elif status["done"] and status["ok"] is False:
            text = f"C derleyicisi: {self._compiler_name} — deneme derlemesi başarısız, logs/app.log'a bakın"
        else:
            text = f"C derleyicisi: {self._compiler_name} — hazır"
        if self.compiler_label.text() != text:
            self.compiler_label.setText(text)

    def _refresh_clients(self):
        self._refresh_compiler()
        clients = self.server.get_clients()
        self.clients_title.setText(f"Bağlı istemciler ({len(clients)})")
        self.table.setRowCount(len(clients))
        for row, c in enumerate(clients):
            values = (c["address"], c["username"] or "giriş yapmadı", c["connected_at"])
            for col, value in enumerate(values):
                self.table.setItem(row, col, QTableWidgetItem(value))


class StudentPanel(BasePanel):
    TITLE = "Öğrenci paneli"
    ROLE_LABEL = "Öğrenci"
    QUIT_TEXT = ("Uygulama kapanacak. Gönderilmemiş sınav cevapların varsa kaybolur. Emin misin?")
    HINT = "Eğitmenin yayınladığı sınavlar aşağıda görünür. Bir sınavı seçip \"Sınava gir\" de."

    POLL_INTERVAL_MS = 3000

    def __init__(self, service, user, exam_service=None, saved_answers=None):
        self._answers_store = saved_answers if saved_answers is not None else {}
        super().__init__(service, user, exam_service=exam_service)

    def _extra_widgets(self):
        if self.exam_service is None:
            return []
        return [self._build_exam_card()]

    def _build_exam_card(self):
        card = QFrame()
        card.setObjectName("card")

        title = QLabel("Aktif sınavlar")
        title.setObjectName("sectionTitle")
        self.error_label = QLabel()
        self.error_label.setObjectName("errorText")
        self.error_label.setWordWrap(True)
        self.error_label.hide()

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["Sınav", "Soru", "Toplam puan", "Kalan süre", "Durum"])
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(44)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setShowGrid(False)
        header = self.table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for col, width in ((1, 80), (2, 130), (3, 130), (4, 130)):
            header.setSectionResizeMode(col, QHeaderView.Fixed)
            self.table.setColumnWidth(col, width)

        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.itemSelectionChanged.connect(self._on_selection)
        self.table.itemDoubleClicked.connect(lambda _item: self._open_selected())

        self.empty_label = QLabel("Şu an aktif sınav yok.\n"
                                  "Eğitmen bir sınav yayınlayınca burada görünecek.")
        self.empty_label.setObjectName("emptyState")
        self.empty_label.setAlignment(Qt.AlignCenter)

        self.open_btn = QPushButton("Sınava gir")
        self.open_btn.setProperty("variant", "primary")
        self.open_btn.setCursor(Qt.PointingHandCursor)
        self.open_btn.setEnabled(False)
        self.open_btn.clicked.connect(self._open_selected)
        footer = QHBoxLayout()
        footer.addStretch()
        footer.addWidget(self.open_btn)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(36, 28, 36, 28)
        layout.setSpacing(12)
        layout.addWidget(title)
        layout.addWidget(self.error_label)
        layout.addWidget(self.table, stretch=1)
        layout.addWidget(self.empty_label, stretch=1)
        layout.addLayout(footer)

        self._exams = []
        self._visible_ids = []
        self._selected_exam_id = None
        self._dialog_open = False
        # sınav id -> {soru id: cevap}; pencere kapanıp açılırsa (ve uygulama açık kaldıkça
        # çıkış yapıp tekrar girilirse) korunur. Sözlüğü StudentController saklar.
        self._saved_answers = self._answers_store
        self._fetched_at = time.monotonic()
        # Sınavlar sunucudan birkaç saniyede bir sorulur (polling). Kalan süre iki
        # sorgu arasında yerel saatle geriye sayılır, her sorguda sunucu değeriyle düzeltilir.
        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._poll)
        self._poll_timer.start(self.POLL_INTERVAL_MS)
        self._tick_timer = QTimer(self)
        self._tick_timer.timeout.connect(self._render)
        self._tick_timer.start(1000)
        self._poll()
        return card

    def _poll(self):
        from client.network_exam_service import ServiceError
        if self._dialog_open:
            # Sınav penceresi açıkken sunucuya tek bağlantıdan yalnızca o pencere konuşur
            # ("Derle ve test et" uzun sürebilir, liste sorgusu arayüzü bekletmesin).
            return
        try:
            exams = self.exam_service.list_exams()
        except ServiceError as e:
            # Bağlantı koptuysa sorgulamaya devam edilir: istemci her denemede kendiliğinden
            # yeniden bağlanıp oturumu sürdürmeye çalışır, bağlantı gelince liste geri gelir.
            self.error_label.setText(
                "Sunucuyla bağlantı koptu, yeniden bağlanmaya çalışılıyor... "
                "(Uzun sürerse eğitmen bilgisayarının açık olduğunu ve aynı ağda olduğunu "
                "kontrol et.)" if e.connection_lost else str(e))
            self.error_label.show()
            if e.connection_lost:
                self._exams = []
                self._render()
            return
        self.error_label.hide()
        self._exams = exams
        self._fetched_at = time.monotonic()
        self._render()

    def _render(self):
        elapsed = time.monotonic() - self._fetched_at
        rows = [e for e in self._exams if e["remaining_seconds"] - elapsed > 0]
        self._visible_ids = [e["id"] for e in rows]
        self.table.blockSignals(True)
        self.table.setRowCount(len(rows))
        for row, e in enumerate(rows):
            left = e["remaining_seconds"] - elapsed
            cells = (e["title"], str(e["question_count"]), f"{e['total_points']:g}",
                     format_remaining(left),
                     "Gönderildi" if e["submitted"] else "Çözülmedi")
            for col, value in enumerate(cells):
                self.table.setItem(row, col, QTableWidgetItem(value))
            if e["id"] == self._selected_exam_id:
                self.table.selectRow(row)
        self.table.blockSignals(False)
        if self._selected_exam_id not in self._visible_ids:
            self._selected_exam_id = None
        self.table.setVisible(bool(rows))
        self.empty_label.setVisible(not rows)
        self._update_open_button()

    def _on_selection(self):
        rows = self.table.selectionModel().selectedRows()
        row = rows[0].row() if rows else None
        self._selected_exam_id = (self._visible_ids[row]
                                  if row is not None and row < len(self._visible_ids) else None)
        self._update_open_button()

    def _selected_exam(self):
        return next((e for e in self._exams if e["id"] == self._selected_exam_id), None)

    def _update_open_button(self):
        exam = self._selected_exam()
        self.open_btn.setEnabled(exam is not None and not exam["submitted"])

    def _open_selected(self):
        from client.network_exam_service import ServiceError
        from ui.exam_taking_dialog import ExamTakingDialog

        exam = self._selected_exam()
        if exam is None:
            return
        if exam["submitted"]:
            show_info(self, "Zaten gönderildi", "Bu sınava cevap gönderdin, tekrar girilemez.")
            return
        try:
            package = self.exam_service.get_exam(exam["id"])
        except ServiceError as e:
            show_error(self, "Sınav açılamadı", str(e))
            self._poll()
            return
        if package["already_submitted"]:
            show_info(self, "Zaten gönderildi", "Bu sınava cevap gönderdin, tekrar girilemez.")
            self._poll()
            return
        answers = self._saved_answers.setdefault(exam["id"], {})
        self._dialog_open = True
        try:
            ExamTakingDialog(package, self.exam_service, answers, self).exec()
        finally:
            self._dialog_open = False
        self._poll()
