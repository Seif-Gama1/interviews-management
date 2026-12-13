"""المقابلات — views by logged-in kind.

* مكتب المتابعة (admin / مسؤول النظام): NO إضافة مقابلة button. Two buttons switch between:
    - all available officers (everyone present / on campus) — clicking استدعاء مقابلة on a person
      instantly adds them to the interviews list (scheduled, status=مجدولة); and
    - officers set to be interviewed (the interviews table: اسم الشخص / الرتبة / تاريخ المقابلة /
      وقت المقابلة / سبب المقابلة / حالة المقابلة).
* commander (non-admin): only people who have been called for مقابلات (pending, status=مجدولة)."""
from PyQt6.QtCore import QDate, QTime, Qt
from PyQt6.QtWidgets import QDateEdit, QHBoxLayout, QLineEdit, QPushButton, QTimeEdit, QVBoxLayout, QWidget

from .. import sample
from ..auth import ADMIN, COMMANDER, USER
from ..store import ONGOING_INTERVIEW, PENDING_INTERVIEW
from ..sample import ar
from ..ui import Card, Combo, DataTable, FormDialog, btn, label, page_header, pill, two_line

COLS = [("اسم الشخص", 24), ("الرتبة", 11), ("تاريخ المقابلة", 15),
        ("سبب المقابلة", 24), ("حالة المقابلة", 14)]
AVAIL_COLS = [("الاسم", 24), ("الرتبة", 11), ("الرقم العسكري", 12), ("الهاتف", 12)]
STATUS_TONE = {"pending": "orange", "ongoing": "navy"}   # exactly 2 states
PENDING_STATUS = PENDING_INTERVIEW                            # "pending"
ONGOING_STATUS = ONGOING_INTERVIEW                            # "ongoing"
STATUS_LABEL = {PENDING_STATUS: "معلّقة", ONGOING_STATUS: "جارية"}   # translated for display/filter
ALL_STATUSES = "جميع الحالات"
COMPLETE_COL = ("تم المقابلة", 12)                            # admin action column
PENDING_COL = ("طلب استدعاء", 13)                        # extra column to move to pending

VIEW_OFFICE = "مكتب المتابعة"
VIEW_COMMANDER = "commander"
TAB_AVAILABLE = "available"
TAB_INTERVIEWED = "interviewed"


def is_commander(user) -> bool:
    """commander kind = not مكتب المتابعة. admin->مكتب المتابعة; user/commander->commander."""
    return (user or {}).get("role", USER) != ADMIN


class InterviewsPage(QWidget):
    def __init__(self, store, user=None):
        super().__init__()
        self.store = store
        self.user = user
        self.commander = is_commander(user)                 # which preview, based on who logged in
        self.admin_tab = TAB_AVAILABLE                      # admin: all available officers vs officers set to be interviewed
        self._interview_statuses = self._status_snapshot()
        root = QVBoxLayout(self)
        root.setContentsMargins(40, 32, 40, 24)
        root.setSpacing(20)
        subtitle = ("معاينة الأفراد الذين تم استدعاؤهم للمقابلة." if self.commander
                    else "جدولة المقابلات ومتابعة حالتها.")
        root.addWidget(page_header("المقابلات", subtitle))   # no إضافة مقابلة button
        card = Card()
        cv = QVBoxLayout(card)
        cv.setContentsMargins(0, 20, 0, 16)
        cv.setSpacing(14)
        top = QHBoxLayout()
        top.setContentsMargins(24, 0, 24, 0)
        self.title = label("", "CardTitle")
        top.addWidget(self.title)
        top.addStretch()
        self.count = label("", "Small")
        top.addWidget(self.count)
        cv.addLayout(top)
        tools = QHBoxLayout()
        tools.setContentsMargins(24, 0, 24, 0)
        tools.setSpacing(12)

        # admin: two buttons to switch between all available officers and officers set to be interviewed
        self.tab_avail = QPushButton("الأفراد المتاحون")
        self.tab_interviewed = QPushButton("مستدعون للمقابلة")
        for b, key in ((self.tab_avail, TAB_AVAILABLE), (self.tab_interviewed, TAB_INTERVIEWED)):
            b.setObjectName("Tab")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c=False, k=key: self.set_admin_tab(k))
        self.tab_avail.setVisible(not self.commander)
        self.tab_interviewed.setVisible(not self.commander)
        tools.addWidget(self.tab_avail)
        tools.addWidget(self.tab_interviewed)

        self.search = QLineEdit()
        self.search.setPlaceholderText("ابحث بالاسم أو سبب المقابلة")
        self.search.setMinimumWidth(320)
        self.rank = Combo()
        self.rank.addItems(["جميع الرتب"] + sample.RANKS)
        self.status = Combo()
        self.status.addItem(ALL_STATUSES, None)                        # reset
        self.status.addItem(STATUS_LABEL[PENDING_STATUS], PENDING_STATUS)   # translated; only 2 states
        self.status.addItem(STATUS_LABEL[ONGOING_STATUS], ONGOING_STATUS)   # no completed ones
        for w in (self.search, self.rank, self.status):
            tools.addWidget(w)
        tools.addStretch()
        self.search.textChanged.connect(self.refresh)
        self.rank.currentIndexChanged.connect(self.refresh)
        self.status.currentIndexChanged.connect(self.refresh)
        cv.addLayout(tools)
        self.table = DataTable()
        cv.addWidget(self.table)
        root.addWidget(card)
        root.addStretch()
        if self.commander:
            # commander sees called people; can filter pending/ongoing (translated); nothing completed
            self.status.blockSignals(True)
            self.status.setCurrentText(ALL_STATUSES)         # show pending + ongoing; removed only when admin completes
            self.status.blockSignals(False)
        self._apply_columns()

    @property
    def view(self) -> str:
        return VIEW_COMMANDER if self.commander else VIEW_OFFICE

    def set_admin_tab(self, key):
        self.admin_tab = key
        self.tab_avail.setChecked(key == TAB_AVAILABLE)
        self.tab_interviewed.setChecked(key == TAB_INTERVIEWED)
        self._apply_columns()
        self.refresh()

    def _apply_columns(self):
        if self.commander:
            self.table.set_columns(COLS + [COMPLETE_COL])   # commander can confirm pending -> ongoing
        elif self.admin_tab == TAB_AVAILABLE:
            self.table.set_columns(AVAIL_COLS + [PENDING_COL])
        else:
            # admin: officers set to be interviewed + action to mark completed
            self.table.set_columns(COLS + [COMPLETE_COL])

    def refresh(self, *_):
        st = self.store
        current_statuses = self._status_snapshot()
        status_changed = any(
            self._interview_statuses.get(key) != status
            for key, status in current_statuses.items()
        )
        self._interview_statuses = current_statuses
        if not self.commander and self.admin_tab == TAB_AVAILABLE and status_changed:
            self.admin_tab = TAB_INTERVIEWED
            self._apply_columns()

        q, rank, status = self.search.text().strip(), self.rank.currentText(), self.status.currentData()
        # admin button checks
        self.tab_avail.setChecked(self.admin_tab == TAB_AVAILABLE)
        self.tab_interviewed.setChecked(self.admin_tab == TAB_INTERVIEWED)

        if self.commander:
            self.title.setText("الأفراد المستدعون للمقابلة")
            recs = [r for r in st.interviews
                    if (not q or q in r["name"] or q in r["reason"])
                    and (rank == "جميع الرتب" or r["rank"] == rank)
                    and r["status"] in (PENDING_STATUS, ONGOING_STATUS)   # keep while pending OR ongoing
                    and (not status or r["status"] == status)]   # removed only when admin marks complete
            recs.sort(key=lambda r: 0 if r["status"] == ONGOING_STATUS else 1)   # ongoing on top; re-sorted on update
            self.count.setText(f"{ar(len(recs))} مقابلة")
            self.table.set_rows([[r["name"], r["rank"], r["date"], r["reason"],
                                  pill(STATUS_LABEL.get(r["status"], r["status"]), STATUS_TONE.get(r["status"], "gray"))] + self._admin_actions(r)
                                 for r in recs],
                                "لا توجد مقابلات مطابقة",
                                ongoing_rows={i for i, r in enumerate(recs) if r["status"] == ONGOING_STATUS})
            return

        if self.admin_tab == TAB_AVAILABLE:
            self.title.setText("الأفراد المتاحون")
            called = {r["name"] for r in st.interviews}         # don't list people already scheduled for an interview
            people = [o for o in st.officers if o["present"] and o["name"] not in called   # all present officers
                      if (not q or q in o["name"] or q in ar(o["mil_no"]) or q in str(o["mil_no"]))
                      and (rank == "جميع الرتب" or o["rank"] == rank)]
            people.sort(key=lambda o: sample.rank_key(o["rank"]))
            self.count.setText(f"{ar(len(people))} فرداً")
            self.table.set_rows([[two_line(o["name"], o["dept"]), o["rank"], ar(o["mil_no"]), o.get("phone", ""),
                                  self._pending_button(o["name"], o["rank"])]
                                 for o in people],
                                "لا يوجد أفراد متاحون")
            return

        # مكتب المتابعة: officers set to be interviewed (exact current table, no إضافة مقابلة)
        self.title.setText("مستدعون للمقابلة")
        recs = [r for r in st.interviews
                if (not q or q in r["name"] or q in r["reason"])
                and (rank == "جميع الرتب" or r["rank"] == rank)
                and (not status or r["status"] == status)]
        # people who've already started the interview (ongoing) on top; then pending
        recs.sort(key=lambda r: 0 if r["status"] == ONGOING_STATUS else 1)
        self.count.setText(f"{ar(len(recs))} مقابلة")
        self.table.set_rows([[r["name"], r["rank"], r["date"], r["reason"],
                              pill(STATUS_LABEL.get(r["status"], r["status"]), STATUS_TONE.get(r["status"], "gray"))] + self._admin_actions(r)
                             for r in recs],
                            "لا توجد مقابلات مطابقة",
                            ongoing_rows={i for i, r in enumerate(recs) if r["status"] == ONGOING_STATUS})

    def _status_snapshot(self) -> dict[tuple[str, ...], str]:
        return {
            (r["name"], r["rank"], r.get("date_iso", ""), r.get("time24", ""), r["reason"]): r["status"]
            for r in self.store.interviews
        }

    def _admin_actions(self, r) -> list:
        """Actions for مستدعون للمقابلة.

        admin (مكتب المتابعة): pending->ongoing + ongoing->completed(removed).
        commander: can confirm a pending request sent by admin (pending -> ongoing)."""
        name, rank = r["name"], r["rank"]
        if r["status"] == ONGOING_STATUS:
            if self.commander:
                return []                                     # completion stays admin-only
            # mark ongoing people as completed -> removed from the interview list altogether
            return [btn("تم المقابلة", "primary",
                        lambda name=name, rank=rank: self.store.complete_interview(name, rank),
                        small=True, tip="إنهاء المقابلة وحذفها من القائمة")]
        # pending -> ongoing (admin: بدء المقابلة; commander: تأكيد المقابلة on a request sent by admin)
        return [btn("بدء المقابلة" if not self.commander else "تأكيد المقابلة", "primary" if self.commander else "gray",
                    lambda name=name, rank=rank: self.store.mark_interview_ongoing(name, rank),
                    small=True, tip="تأكيد المقابلة وتحويل الحالة إلى جارية")]

    def _pending_button(self, name, rank, reason="—") -> QWidget:
        """Instantly move this person to pending for مقابلة (scheduled, مجدولة)."""
        return btn("استدعاء مقابلة", "primary",
                   lambda name=name, rank=rank, reason=reason: self.store.schedule_interview(name, rank, reason),
                   small=True, tip="نقل هذا الشخص إلى مقابلة مجدولة")

    def add_dialog(self):
        """Kept for programmatic use; the إضافة مقابلة button is removed."""
        d = FormDialog("إضافة مقابلة", self)
        who = Combo()
        for o in self.store.officers:
            who.addItem(f"{o['rank']} {o['name']}", o["id"])
        date = QDateEdit(QDate.currentDate())
        date.setCalendarPopup(True)
        time = QTimeEdit(QTime(10, 0))
        reason = QLineEdit()
        reason.setPlaceholderText("سبب المقابلة")
        for lab, w in (("الاسم", who), ("التاريخ", date), ("الوقت", time), ("السبب", reason)):
            d.form.addRow(lab, w)
        if d.exec() != FormDialog.DialogCode.Accepted:
            return
        o = self.store.officer(who.currentData())
        t = time.time()
        self.store.add_interview({
            "name": o["name"], "rank": o["rank"], "date": date.date().toPyDate(), "hour": t.hour(),
            "minute": t.minute(), "reason": reason.text().strip() or "—", "status": PENDING_STATUS})
