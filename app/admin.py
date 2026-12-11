"""Administrator tools (user management) and the change-my-password dialog."""
from pathlib import Path

from PyQt6.QtWidgets import QDialog, QLineEdit, QMessageBox, QHBoxLayout, QVBoxLayout, QWidget

from .auth import ADMIN, COMMANDER, ROLE_LABEL, Auth, AuthError, validate_password
from .excel_db import DBError
from .ui import Card, Combo, DataTable, FormDialog, btn, label, pill
from .user_photos import choose_and_save_photo, choose_photo, save_photo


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


class UsersPanel(QWidget):
    """Reusable user management UI: list users, add users, reset passwords, enable/disable, change role.

    Embedded in the dedicated admin tab (UsersPage) and in the modal UsersDialog.
    """

    def __init__(self, auth: Auth, me: dict, parent=None, photos_root: Path | None = None, on_photo_changed=None):
        super().__init__(parent)
        self.auth, self.me = auth, me
        self.photos_root = Path(photos_root) if photos_root else None
        self.on_photo_changed = on_photo_changed
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        card = Card()
        cv = QVBoxLayout(card)
        cv.setContentsMargins(0, 0, 0, 0)
        self.table = DataTable()
        self.table.set_columns([("الاسم", 22), ("اسم المستخدم", 14), ("الصلاحية", 12), ("الحالة", 10),
                                ("آخر دخول", 14), ("إجراءات", 40)])
        cv.addWidget(self.table)
        v.addWidget(card, 1)
        self.refresh()

    def _guard(self, fn, *args) -> bool:
        ok = True
        try:
            fn(*args)
        except (AuthError, DBError) as e:
            QMessageBox.warning(self, "تنبيه", str(e))
            ok = False
        self.refresh()
        return ok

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
            h.addWidget(btn("🖼  صورة", "ghost", lambda u=u: self.set_photo(u), small=True))
            h.addWidget(btn("إعادة تعيين كلمة المرور", "outline", lambda u=u: self.reset_password(u), small=True))
            if not mine:                                   # you can't lock yourself out from here
                h.addWidget(btn("تعطيل" if u["active"] else "تفعيل", "ghost",
                                lambda u=u: self._guard(self.auth.set_active, u["username"], not u["active"]), small=True))
                h.addWidget(btn("جعله قائداً" if u["role"] == ADMIN else "جعله مسؤولاً", "ghost",
                                lambda u=u: self._guard(self.auth.set_role, u["username"], COMMANDER if u["role"] == ADMIN else ADMIN),
                                small=True))
            h.addStretch()
            rows.append([u["full_name"] + ("  (أنت)" if mine else ""), u["username"], ROLE_LABEL[u["role"]],
                         pill("نشط", "green") if u["active"] else pill("معطّل", "red"), u["last_login"] or "—", acts])
        self.table.set_rows(rows, "لا يوجد مستخدمون")

    def _pick_photo(self, holder: dict, button) -> None:
        path = choose_photo(self)
        if path:
            holder["value"] = path
            button.setText(Path(path).name)

    def set_photo(self, u: dict) -> None:
        if not self.photos_root:
            QMessageBox.warning(self, "تنبيه", "مجلد الصور غير محدد")
            return
        try:
            filename = choose_and_save_photo(self.photos_root, u["username"], self)
            if filename:
                self.auth.set_photo(u["username"], filename)
        except (ValueError, AuthError, DBError) as e:
            QMessageBox.warning(self, "تنبيه", str(e))
            return
        if filename:
            if u["username"] == self.me["username"]:
                self.me["photo"] = filename
                if self.on_photo_changed:
                    self.on_photo_changed()
            self.refresh()

    def add_user(self) -> None:
        d = FormDialog("قائد جديد", self)
        full, username = QLineEdit(), QLineEdit()
        username.setPlaceholderText("بالإنجليزية أو الأرقام، بدون مسافات")
        role = Combo()
        role.addItem(ROLE_LABEL[COMMANDER], COMMANDER)
        role.addItem(ROLE_LABEL[ADMIN], ADMIN)
        pw = _pw_edit("٨ أحرف على الأقل")
        photo = {"value": ""}
        photo_btn = btn("اختيار صورة (اختياري)", "outline", lambda: self._pick_photo(photo, photo_btn))
        for lab, w in (("الاسم الكامل", full), ("اسم المستخدم", username), ("الصلاحية", role),
                       ("كلمة المرور المؤقتة", pw), ("الصورة", photo_btn)):
            d.form.addRow(lab, w)

        def create():
            created = self.auth.create_user(username.text(), full.text(), role.currentData(), pw.text())
            if photo["value"] and self.photos_root:
                filename = save_photo(self.photos_root, created["username"], photo["value"])
                self.auth.set_photo(created["username"], filename)

        if run_form(d, lambda: validate_password(pw.text()) or (None if full.text().strip() and username.text().strip()
                                                               else "أكمل جميع الحقول")):
            self._guard(create)

    def reset_password(self, u: dict) -> None:
        d = FormDialog(f"إعادة تعيين كلمة المرور — {u['full_name']}", self)
        pw, confirm = _pw_edit("٨ أحرف على الأقل"), _pw_edit()
        d.form.addRow("كلمة المرور الجديدة", pw)
        d.form.addRow("تأكيد كلمة المرور الجديدة", confirm)

        def check():
            if pw.text() != confirm.text():
                return "كلمتا المرور الجديدتان غير متطابقتين"
            return validate_password(pw.text())

        if run_form(d, check) and self._guard(self.auth.set_password, u["username"], pw.text()):
            QMessageBox.information(self, "تم", f"تم تغيير كلمة مرور {u['full_name']} بنجاح")


class UsersDialog(QDialog):
    """Modal variant of the admin user manager (the main window uses the UsersPage tab instead)."""

    def __init__(self, auth: Auth, me: dict, parent=None, photos_root: Path | None = None, on_photo_changed=None):
        super().__init__(parent)
        self.setWindowTitle("إدارة المستخدمين")
        self.setModal(True)
        self.resize(1040, 560)
        v = QVBoxLayout(self)
        v.setContentsMargins(28, 24, 28, 24)
        v.setSpacing(16)
        self.panel = UsersPanel(auth, me, self, photos_root=photos_root, on_photo_changed=on_photo_changed)
        top = QHBoxLayout()
        top.addWidget(label("إدارة المستخدمين", "DialogTitle"))
        top.addStretch()
        top.addWidget(btn("＋  قائد جديد", "primary", self.panel.add_user))
        v.addLayout(top)
        v.addWidget(self.panel, 1)
        row = QHBoxLayout()
        row.addWidget(btn("إغلاق", "outline", self.accept))
        row.addStretch()
        v.addLayout(row)
