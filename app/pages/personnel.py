"""الضباط وصف الضباط الموجودين بالوحدة — card grid. Put portraits in assets/photos/<id>.jpg."""
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QGridLayout, QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from .. import sample
from ..auth import ADMIN
from ..ui import Avatar, Card, Combo, btn, clear_layout, label, page_header, pill

COLUMNS = 4


class PersonnelPage(QWidget):
    def __init__(self, store, photos_dir: Path, user=None):
        super().__init__()
        self.store, self.photos = store, photos_dir
        self.admin = (user or {}).get("role", "") == ADMIN          # مسؤول النظام may change officer state
        root = QVBoxLayout(self)
        root.setContentsMargins(40, 32, 40, 24)
        root.setSpacing(20)
        root.addWidget(page_header("الضباط وصف الضباط", "الأفراد الموجودون بالوحدة وحالة التواجد الحالية."))
        tools = QHBoxLayout()
        tools.setSpacing(12)
        self.search = QLineEdit()
        self.search.setPlaceholderText("ابحث بالاسم")
        self.search.setMinimumWidth(320)
        self.rank = Combo()
        self.rank.addItems(["جميع الرتب"] + sample.RANKS)
        self.presence = Combo()
        self.presence.addItems(["الكل", "موجود", "غير موجود"])
        for w in (self.search, self.rank, self.presence):
            tools.addWidget(w)
        tools.addStretch()
        self.search.textChanged.connect(self.refresh)
        self.rank.currentIndexChanged.connect(self.refresh)
        self.presence.currentIndexChanged.connect(self.refresh)
        root.addLayout(tools)
        self.grid = QGridLayout()
        self.grid.setSpacing(20)
        for c in range(COLUMNS):
            self.grid.setColumnStretch(c, 1)
        root.addLayout(self.grid)
        root.addStretch()
        store.changed.connect(self.refresh)
        self.refresh()

    def refresh(self, *_):
        vbar = self._vertical_bar()
        saved_scroll = vbar.value() if vbar is not None else 0     # don't jump to bottom when rebuilding
        clear_layout(self.grid)
        q, rank, pres = self.search.text().strip(), self.rank.currentText(), self.presence.currentText()
        people = [o for o in self.store.officers
                  if (not q or q in o["name"]) and (rank == "جميع الرتب" or o["rank"] == rank)
                  and (pres == "الكل" or (pres == "موجود") == o["present"])]
        for i, o in enumerate(people):
            self.grid.addWidget(self._card(o), i // COLUMNS, i % COLUMNS)
        if vbar is not None:
            vbar.setValue(saved_scroll)
            QTimer.singleShot(0, lambda: vbar.setValue(saved_scroll))   # re-apply after layout settles

    def _vertical_bar(self):
        w = self
        while w is not None:
            if isinstance(w, QScrollArea):
                return w.verticalScrollBar()
            w = w.parentWidget()
        return None

    def _card(self, o) -> Card:
        card = Card()
        v = QVBoxLayout(card)
        v.setContentsMargins(16, 16, 16, 16)
        v.setSpacing(6)
        photo = next((p for ext in ("jpg", "jpeg", "png") if (p := self.photos / f"{o['id']}.{ext}").exists()), None)
        av = Avatar(o["name"], photo)
        av.setFixedHeight(170)                      # every portrait the same size
        v.addWidget(av)
        name = label(o["name"], "CardTitle")
        name.setStyleSheet("font-size:16px; font-weight:700;")
        name.setWordWrap(True)
        v.addWidget(name)
        v.addWidget(label(o["rank"], "Muted"))
        v.addWidget(label(o["duty"], "Small"))
        if o.get("phone"):
            v.addWidget(label(f"📞  {o['phone']}", "Small"))      # officer phone number
        if not o["present"] and o.get("return_date"):
            v.addWidget(label(f"تاريخ العودة:  {o['return_date']}", "Small"))   # return date for غير موجود
        row = QHBoxLayout()
        row.addWidget(pill("موجود" if o["present"] else "غير موجود", "green" if o["present"] else "red"))
        row.addStretch()
        if self.admin:
            # مسؤول النظام: toggle officer present / on-campus state from inside the app
            if o["present"]:
                row.addWidget(btn("تعيين غير موجود", "primary",
                                  lambda o=o: self._mark_away(o), small=True, tip="تحديث حالة التواجد"))
            else:
                row.addWidget(btn("تعيين موجود", "primary",
                                  lambda o=o: self.store.set_present(o["id"], True), small=True, tip="تحديث حالة التواجد"))
        v.addLayout(row)
        return card

    def _mark_away(self, o) -> None:
        """Admin marks an officer غير موجود; capture a return date."""
        from PyQt6.QtWidgets import QDateEdit, QDialog, QFormLayout, QPushButton as _QPushButton
        from PyQt6.QtCore import QDate
        d = QDialog(self); d.setWindowTitle("تعيين غير موجود"); d.setModal(True); d.setMinimumWidth(360)
        form = QFormLayout(d)
        rd = QDateEdit(QDate.currentDate()); rd.setCalendarPopup(True)
        existing = o.get("return_date") or ""
        if existing:
            try:
                y, m, dd = map(int, existing.split("-")); rd.setDate(QDate(y, m, dd))
            except (ValueError, TypeError):
                pass
        form.addRow("تاريخ العودة", rd)
        ok = _QPushButton("تأكيد"); cancel = _QPushButton("إلغاء")
        ok.clicked.connect(d.accept); cancel.clicked.connect(d.reject)
        form.addRow(ok, cancel)
        if d.exec() != QDialog.DialogCode.Accepted:
            return
        self.store.set_present(o["id"], False, rd.date().toString("yyyy-MM-dd"))
