"""Administrator tools (user management) and the change-my-password dialog."""
from PyQt6.QtWidgets import QDialog, QFrame, QLineEdit, QMessageBox, QScrollArea, QHBoxLayout, QVBoxLayout, QWidget

from .auth import ADMIN, ROLE_LABEL, USER, Auth, AuthError, validate_password
from .excel_db import DBError
from .ui import Combo, DataTable, FormDialog, btn, label, pill


def _pw_edit(placeholder="") -> QLineEdit:
    e = QLineEdit()
    e.setEchoMode(QLineEdit.EchoMode.Password)
    e.setPlaceholderText(placeholder)
    return e


def run_form(dlg: QDialog, validate=None) -> bool:
    """Show dlg until it validates or is cancelled. validate() returns an error text or None."""
    while dlg.exec() == QDialog.DialogCode.Accepted:
        err = validate() if validate else None
        if not err:
            return True
        QMessageBox.warning(dlg.parent(), "تنبيه", err)
    return False


def change_password(auth: Auth, user: dict, parent=None) -> None:
    d = FormDialog("تغيير كلمة المرور", parent)
    old, new, new2 = _pw_edit(), _pw_edit("٨ أحرف على الأقل"), _pw_edit()
    for lab, w in (("كلمة المرور الحالية", old), ("كلمة المرور الجديدة", new), ("تأكيد كلمة المرور الجديدة", new2)):
        d.form.addRow(lab, w)

    def check():
        if not old.text():
            return "أدخل كلمة المرور الحالية"
        if new.text() != new2.text():
            return "كلمتا المرور الجديدتان غير متطابقتين"
        return validate_password(new.text())

    if run_form(d, check):
        try:
            auth.change_password(user["username"], old.text(), new.text())
            QMessageBox.information(parent, "تم", "تم تغيير كلمة المرور بنجاح")
        except (AuthError, DBError) as e:
            QMessageBox.warning(parent, "تنبيه", str(e))


class UsersDialog(QDialog):
    """Admin only: add users, reset passwords, enable / disable, change role."""

    def __init__(self, auth: Auth, me: dict, parent=None):
        super().__init__(parent)
        self.auth, self.me = auth, me
        self.setWindowTitle("إدارة المستخدمين")
        self.setModal(True)
        self.resize(1040, 560)
        v = QVBoxLayout(self)
        v.setContentsMargins(28, 24, 28, 24)
        v.setSpacing(16)
        top = QHBoxLayout()
        top.addWidget(label("إدارة المستخدمين", "DialogTitle"))
        top.addStretch()
        top.addWidget(btn("＋  مستخدم جديد", "primary", self.add_user))
        v.addLayout(top)
        self.table = DataTable()
        self.table.set_columns([("الاسم", 22), ("اسم المستخدم", 14), ("الصلاحية", 12), ("الحالة", 10),
                                ("آخر دخول", 14), ("إجراءات", 40)])
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(self.table)
        v.addWidget(scroll, 1)
        row = QHBoxLayout()
        row.addWidget(btn("إغلاق", "outline", self.accept))
        row.addStretch()
        v.addLayout(row)
        self.refresh()

    def _guard(self, fn, *args) -> None:
        try:
            fn(*args)
        except (AuthError, DBError) as e:
            QMessageBox.warning(self, "تنبيه", str(e))
        self.refresh()

    def refresh(self) -> None:
        try:
            users = self.auth.list_users()
        except DBError as e:
            QMessageBox.warning(self, "تنبيه", str(e))
            return
        rows = []
        for u in users:
            mine = u["username"] == self.me["username"]
            acts = QWidget()
            h = QHBoxLayout(acts)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(8)
            h.addWidget(btn("إعادة تعيين كلمة المرور", "outline", lambda u=u: self.reset_password(u), small=True))
            if not mine:                                   # you can't lock yourself out from here
                h.addWidget(btn("تعطيل" if u["active"] else "تفعيل", "ghost",
                                lambda u=u: self._guard(self.auth.set_active, u["username"], not u["active"]), small=True))
                h.addWidget(btn("جعله مستخدماً" if u["role"] == ADMIN else "جعله مسؤولاً", "ghost",
                                lambda u=u: self._guard(self.auth.set_role, u["username"], USER if u["role"] == ADMIN else ADMIN),
                                small=True))
            h.addStretch()
            rows.append([u["full_name"] + ("  (أنت)" if mine else ""), u["username"], ROLE_LABEL[u["role"]],
                         pill("نشط", "green") if u["active"] else pill("معطّل", "red"), u["last_login"] or "—", acts])
        self.table.set_rows(rows, "لا يوجد مستخدمون")

    def add_user(self) -> None:
        d = FormDialog("مستخدم جديد", self)
        full, username = QLineEdit(), QLineEdit()
        username.setPlaceholderText("بالإنجليزية أو الأرقام، بدون مسافات")
        role = Combo()
        role.addItem(ROLE_LABEL[USER], USER)
        role.addItem(ROLE_LABEL[ADMIN], ADMIN)
        pw = _pw_edit("٨ أحرف على الأقل")
        for lab, w in (("الاسم الكامل", full), ("اسم المستخدم", username), ("الصلاحية", role), ("كلمة المرور المؤقتة", pw)):
            d.form.addRow(lab, w)
        if run_form(d, lambda: validate_password(pw.text()) or (None if full.text().strip() and username.text().strip()
                                                               else "أكمل جميع الحقول")):
            self._guard(self.auth.create_user, username.text(), full.text(), role.currentData(), pw.text())

    def reset_password(self, u: dict) -> None:
        d = FormDialog(f"إعادة تعيين كلمة المرور — {u['full_name']}", self)
        pw = _pw_edit("٨ أحرف على الأقل")
        d.form.addRow("كلمة المرور الجديدة", pw)
        if run_form(d, lambda: validate_password(pw.text())):
            self._guard(self.auth.set_password, u["username"], pw.text())
