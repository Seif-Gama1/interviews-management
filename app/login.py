"""Login window. On the very first run (no users yet) the same window creates the first administrator."""
import math
import time

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QCheckBox, QDialog, QFrame, QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout

from .auth import ADMIN, AccountDisabled, Auth, AuthError, validate_password
from .excel_db import DBError
from .sample import ar
from .ui import label


class LoginDialog(QDialog):
    MAX_FAILS, LOCK_SECONDS = 5, 30

    def __init__(self, auth: Auth, prefill_user: str = ""):
        super().__init__()
        self.auth = auth
        self.user: dict | None = None
        self.setup_mode = not auth.has_users()           # may raise DBError -> caller handles
        self._fails, self._locked_until = 0, 0.0
        self.setWindowTitle("تسجيل الدخول — منظومة إدارة الوحدة")
        self.setFixedSize(880, 580 if self.setup_mode else 520)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)

        outer = QHBoxLayout(self)                        # RTL: first widget sits on the right
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._brand(), 4)
        outer.addWidget(self._form(), 5)

        if prefill_user and not self.setup_mode:         # dev helper: python main.py --user commander
            self.user_in.setText(prefill_user)
            self.pass_in.setFocus()

        self._countdown = QTimer(self)
        self._countdown.setInterval(1000)
        self._countdown.timeout.connect(self._tick)

    # ------------------------------------------------------------------ layout
    def _brand(self) -> QFrame:
        f = QFrame()
        f.setObjectName("LoginBrand")
        v = QVBoxLayout(f)
        v.setContentsMargins(36, 36, 36, 36)
        v.addStretch()
        icon = label("🛡")
        icon.setStyleSheet("font-size: 72px;")
        v.addWidget(icon)
        title = label("منظومة إدارة الوحدة")
        title.setStyleSheet("font-size: 28px; font-weight: 800;")
        v.addWidget(title)
        v.addWidget(label("نظام الإدارة الداخلية — للشبكة المحلية فقط", "LoginBrandSub", wrap=True))
        v.addStretch()
        v.addWidget(label("الدخول مقصور على المصرّح لهم", "LoginBrandSub"))
        return f

    def _field(self, lay, caption, edit) -> None:
        lay.addWidget(label(caption, "FieldLabel"))
        lay.addWidget(edit)
        lay.addSpacing(4)

    def _form(self) -> QFrame:
        f = QFrame()
        f.setObjectName("LoginForm")
        v = QVBoxLayout(f)
        v.setContentsMargins(56, 40, 56, 32)
        v.setSpacing(8)
        v.addStretch()
        v.addWidget(label("إنشاء حساب المسؤول" if self.setup_mode else "تسجيل الدخول", "LoginTitle"))
        v.addWidget(label("هذه أول مرة تُشغَّل فيها المنظومة. أنشئ حساب المسؤول الأول للمتابعة."
                          if self.setup_mode else "أدخل بيانات حسابك للمتابعة.", "PageSub", wrap=True))
        v.addSpacing(12)

        self.name_in = QLineEdit()
        self.name_in.setPlaceholderText("الاسم الكامل")
        self.user_in = QLineEdit()
        self.user_in.setPlaceholderText("اسم المستخدم")
        self.pass_in = QLineEdit()
        self.pass_in.setEchoMode(QLineEdit.EchoMode.Password)
        self.pass_in.setPlaceholderText("كلمة المرور" + (" (٨ أحرف على الأقل)" if self.setup_mode else ""))
        self.confirm_in = QLineEdit()
        self.confirm_in.setEchoMode(QLineEdit.EchoMode.Password)
        self.confirm_in.setPlaceholderText("أعد كتابة كلمة المرور")

        if self.setup_mode:
            self._field(v, "الاسم الكامل", self.name_in)
        self._field(v, "اسم المستخدم", self.user_in)
        self._field(v, "كلمة المرور", self.pass_in)
        if self.setup_mode:
            self._field(v, "تأكيد كلمة المرور", self.confirm_in)

        self.show_pw = QCheckBox("إظهار كلمة المرور")
        self.show_pw.setCursor(Qt.CursorShape.PointingHandCursor)
        self.show_pw.toggled.connect(self._toggle_pw)
        v.addWidget(self.show_pw)

        self.error = label("", "ErrorText", wrap=True)
        self.error.hide()
        v.addWidget(self.error)
        v.addSpacing(6)
        self.button = QPushButton("إنشاء الحساب والدخول" if self.setup_mode else "دخول")
        self.button.setObjectName("Login")
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.setDefault(True)
        self.button.clicked.connect(self._submit)
        v.addWidget(self.button)
        v.addStretch()
        for e in (self.name_in, self.user_in, self.pass_in, self.confirm_in):
            e.returnPressed.connect(self._submit)
        (self.name_in if self.setup_mode else self.user_in).setFocus()
        return f

    # ---------------------------------------------------------------- behaviour
    def _toggle_pw(self, on: bool) -> None:
        mode = QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password
        self.pass_in.setEchoMode(mode)
        self.confirm_in.setEchoMode(mode)

    def _error(self, text: str) -> None:
        self.error.setText(text)
        self.error.setVisible(bool(text))

    def _submit(self) -> None:
        if not self.button.isEnabled():
            return
        self._create_admin() if self.setup_mode else self._login()

    def _login(self) -> None:
        username, password = self.user_in.text().strip(), self.pass_in.text()
        if not username or not password:
            self._error("أدخل اسم المستخدم وكلمة المرور")
            return
        try:
            self.user = self.auth.authenticate(username, password)
        except AccountDisabled as e:
            self._error(str(e))
            return
        except AuthError as e:
            self._fails += 1
            self.pass_in.clear()
            self.pass_in.setFocus()
            if self._fails >= self.MAX_FAILS:
                self._fails = 0
                self._locked_until = time.monotonic() + self.LOCK_SECONDS
                self.button.setEnabled(False)
                self._countdown.start()
                self._tick()
            else:
                self._error(f"{e} — متبقي {ar(self.MAX_FAILS - self._fails)} محاولات")
            return
        except DBError as e:
            self._error(str(e))
            return
        self.accept()

    def _tick(self) -> None:
        left = math.ceil(self._locked_until - time.monotonic())
        if left <= 0:
            self._countdown.stop()
            self.button.setEnabled(True)
            self._error("")
        else:
            self._error(f"محاولات كثيرة خاطئة. حاول مرة أخرى بعد {ar(left)} ثانية")

    def _create_admin(self) -> None:
        full, username, pw, pw2 = (self.name_in.text().strip(), self.user_in.text().strip(),
                                   self.pass_in.text(), self.confirm_in.text())
        if not (full and username and pw):
            self._error("أكمل جميع الحقول")
        elif pw != pw2:
            self._error("كلمتا المرور غير متطابقتين")
        elif (err := validate_password(pw)):
            self._error(err)
        else:
            try:
                self.user = self.auth.create_user(username, full, ADMIN, pw)
            except (AuthError, DBError) as e:
                self._error(str(e))
                return
            self.accept()
