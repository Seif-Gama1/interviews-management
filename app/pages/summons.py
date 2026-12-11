"""الاستدعاء — all officers / NCOs in the unit. Three tabs: available names, pending requests, all people + status."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget

from .. import sample
from ..auth import ADMIN
from ..sample import ar
from ..ui import Card, Combo, DataTable, StatCard, btn, label, page_header, pill, two_line

AVAILABLE_COLS = [("الاسم", 22), ("الرتبة", 11), ("الرقم العسكري", 12), ("الهاتف", 12),
                  ("آخر استدعاء", 16), ("إجراءات الاستدعاء", 33)]
PENDING_COLS = [("الاسم", 20), ("الرتبة", 10), ("الرقم العسكري", 11), ("الهاتف", 11), ("النوع", 11),
                ("تاريخ الطلب", 13), ("إجراءات الاستدعاء", 35)]
ALL_COLS = [("الاسم", 24), ("الرتبة", 12), ("الرقم العسكري", 13), ("الهاتف", 12), ("الحالة", 16)]


def _cell(p) -> QWidget:
    """Wrap a pill in a full-width cell so its shrunk background can't disturb column alignment."""
    cell = QWidget()
    h = QHBoxLayout(cell)
    h.setContentsMargins(0, 0, 0, 0)
    h.addWidget(p, 0, Qt.AlignmentFlag.AlignCenter)
    h.addStretch()
    return cell


def _method_pill(method) -> QWidget:
    """Type of a pending summons: شخصياً vs هاتفياً."""
    if "هاتف" in str(method):
        return _cell(pill("هاتفياً", "gray"))
    return _cell(pill("شخصياً", "navy"))


def _status_pill(o, st) -> QWidget:
    """All-people view status: قيد الانتظار / متاح / غير موجود — whether available or not."""
    if o["id"] in st.pending:
        p = pill("قيد الانتظار", "orange", small=True)         # shrunk background
    elif o["present"]:
        p = pill("متاح", "green", small=True)                  # shrunk background
    else:
        p = pill("غير موجود", "red")
    return _cell(p)


class SummonsPage(QWidget):
    def __init__(self, store, user=None):
        super().__init__()
        self.admin = (user or {}).get("role", "") == ADMIN
        self.store, self.tab = store, "pending" if self.admin else "available"
        root = QVBoxLayout(self)
        root.setContentsMargins(40, 32, 40, 24)
        root.setSpacing(20)
        root.addWidget(page_header("الاستدعاء", "إدارة استدعاءات الأفراد ومتابعة حالة الحضور بكل وضوح."))

        stats = QHBoxLayout()
        stats.setSpacing(24)
        self.s_total = StatCard("أفراد الوحدة", "👥", "navy")
        self.s_pending = StatCard("قيد الانتظار", "⏳", "orange")
        self.s_done = StatCard("تم الحضور", "✔", "green")
        for s in (self.s_total, self.s_pending, self.s_done):
            stats.addWidget(s, 1)
        root.addLayout(stats)

        card = Card()
        cv = QVBoxLayout(card)
        cv.setContentsMargins(0, 20, 0, 16)
        cv.setSpacing(14)
        top = QHBoxLayout()
        top.setContentsMargins(24, 0, 24, 0)
        self.title = label("", "CardTitle")
        self.count = label("", "Small")
        top.addWidget(self.title)
        top.addStretch()
        top.addWidget(self.count)
        cv.addLayout(top)

        tools = QHBoxLayout()
        tools.setContentsMargins(24, 0, 24, 0)
        tools.setSpacing(12)
        self.tab_a, self.tab_p, self.tab_all = QPushButton(), QPushButton(), QPushButton()
        for b, key in ((self.tab_a, "available"), (self.tab_p, "pending"), (self.tab_all, "all")):
            b.setObjectName("Tab")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setVisible(not self.admin or key == "pending")
            b.clicked.connect(lambda _c=False, k=key: self.set_tab(k))
            tools.addWidget(b)
        self.rank = Combo()
        self.rank.addItems(["جميع الرتب"] + sample.RANKS)
        self.rank.setMinimumWidth(190)
        self.rank.currentIndexChanged.connect(self._filters_changed)
        self.search = QLineEdit()
        self.search.setPlaceholderText("ابحث بالاسم أو الرقم العسكري")
        self.search.setMinimumWidth(300)
        self.search.textChanged.connect(self._filters_changed)
        tools.addWidget(self.rank)
        tools.addWidget(self.search)
        tools.addStretch()
        cv.addLayout(tools)

        self.table = DataTable()
        cv.addWidget(self.table)

        root.addWidget(card)
        root.addStretch()

        store.changed.connect(self.refresh)
        self.refresh()

    # ---- state ---------------------------------------------------------
    def set_tab(self, key):
        self.tab = key
        self.refresh()

    def _filters_changed(self, *_):
        self.refresh()

    # ---- rendering -----------------------------------------------------
    def _people(self):
        st = self.store
        if self.tab == "available":
            people = st.available()
        elif self.tab == "pending":
            people = [st.officer(i) for i in st.pending]           # only forwarded / pending users
        else:
            people = list(st.officers)                             # everyone, regardless of status
        q, rank = self.search.text().strip(), self.rank.currentText()
        people = [o for o in people
                  if (not q or q in o["name"] or q in ar(o["mil_no"]) or q in str(o["mil_no"]))
                  and (rank == "جميع الرتب" or o["rank"] == rank)]
        if self.tab == "pending":
            # acknowledged (green) requests first, then by rank
            return sorted(people, key=lambda o: (0 if st.pending[o["id"]].get("received") else 1,
                                                 sample.rank_key(o["rank"])))
        return sorted(people, key=lambda o: sample.rank_key(o["rank"]))   # الرتبة: first → last

    def refresh(self):
        st = self.store
        self.tab_a.setText(f"الأسماء المتاحة ({ar(len(st.available()))})")
        self.tab_p.setText(f"الطلبات المعلّقة ({ar(len(st.pending))})")
        self.tab_all.setText(f"الكل ({ar(len(st.officers))})")
        self.tab_a.setChecked(self.tab == "available")
        self.tab_p.setChecked(self.tab == "pending")
        self.tab_all.setChecked(self.tab == "all")
        total = len(st.officers)
        self.s_total.set(ar(total), "ضباط وصف ضباط بالوحدة")
        self.s_pending.set(ar(f"{len(st.pending):02d}"), "بانتظار تأكيد الحضور")
        self.s_done.set(ar(st.attended_today), f"نسبة حضور {ar(round(st.attended_today * 100 / total))}٪")

        pending = self.tab == "pending"
        all_view = self.tab == "all"
        if pending:
            title, count = "طلبات الاستدعاء المعلّقة", f"{ar(len(st.pending))} طلبات بانتظار الحضور"
        elif all_view:
            title, count = "جميع الأفراد وحالتهم", f"{ar(total)} فرداً بالوحدة"
        else:
            title, count = "ضباط وصف ضباط الوحدة", f"{ar(total)} فرداً بالوحدة"
        self.title.setText(title)
        self.count.setText(count)
        self.table.set_columns(PENDING_COLS if pending else (ALL_COLS if all_view else AVAILABLE_COLS))

        people = self._people()                                    # every match; the page itself scrolls
        rows, received_rows = [], set()
        for o in people:
            base = [two_line(o["name"], o["dept"]), o["rank"], ar(o["mil_no"]), o.get("phone", "")]
            if pending:
                info = st.pending[o["id"]]
                if info.get("received"):
                    received_rows.add(len(rows))                  # green row, sorted to the top
                rows.append(base + [_method_pill(info["method"]), info["date"], self._actions(o, True)])
            elif all_view:
                rows.append(base + [_status_pill(o, st)])
            else:
                rows.append(base + [st.last_summon.get(o["id"], "لا يوجد"), self._actions(o, False)])
        self.table.set_rows(rows, "لا توجد نتائج مطابقة", ongoing_rows=received_rows)

    def _actions(self, o, pending) -> QWidget:
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        oid = o["id"]
        if pending:
            info = self.store.pending[oid]
            if self.admin:
                # admin controls both steps: signal receipt, then complete with the checkmark.
                if info.get("received"):
                    h.addWidget(pill("تم الاستلام", "green", small=True), 0, Qt.AlignmentFlag.AlignVCenter)
                else:
                    h.addWidget(btn("تم الاستلام", "outline", lambda: self.store.acknowledge_summon(oid), small=True,
                                    tip="إعلام القائد بأن طلب الاستدعاء تم استلامه"))
                h.addWidget(btn("✔", "ghost", lambda: self.store.mark_attended(oid), small=True,
                                tip="إنهاء الطلب بعد الحضور"))
            else:
                # commander only sees the state — no action buttons in the pending tab.
                received = info.get("received")
                h.addWidget(pill("تم الاستلام" if received else "بانتظار الاستلام",
                                 "green" if received else "orange", small=True), 0, Qt.AlignmentFlag.AlignVCenter)
        else:
            # الأسماء المتاحة: these buttons move this entry into الطلبات المعلّقة.
            h.addWidget(btn("استدعاء شخصي", "primary", lambda: self._summon(oid, "شخصياً"), small=True))
            h.addWidget(btn("استدعاء هاتفي", "gray", lambda: self._summon(oid, "هاتفياً"), small=True))
        h.addStretch()
        return w

    def _summon(self, oid: int, method: str) -> None:
        """Move an available officer into الطلبات المعلّقة and show that list."""
        self.tab = "pending"
        self.store.summon(oid, method)
