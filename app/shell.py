"""Main window: right sidebar, top header, stacked pages, toast messages."""
import datetime as dt
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton,
                             QScrollArea, QStackedWidget, QStyle, QToolButton, QVBoxLayout, QWidget)

from .admin import UsersDialog, change_password
from .auth import ADMIN, ROLE_LABEL, Auth
from .lansync import LanSync
from .notifications import NotificationManager
from .pages.cafeteria import CafeteriaPage
from .pages.interviews import InterviewsPage
from .pages.personnel import PersonnelPage
from .pages.summons import SummonsPage
from .pages.vehicles import VehiclesPage
from .sample import ar, ar_date, ar_weekday
from .store import Store
from .ui import label

NAV = [("الاستدعاء", "📞", "الاستدعاء"),
       ("المقابلات", "📅", "المقابلات"),
       ("الضباط وصف الضباط\nالموجودين بالوحدة", "👥", "الضباط وصف الضباط"),
       ("الكافيتيريا", "☕", "الكافيتيريا"),
       ("تتبع السيارات", "🚗", "تتبع السيارات")]


class MainWindow(QMainWindow):
    closed = pyqtSignal(bool)          # True when the user chose "log out" (-> show the login window again)

    def __init__(self, root: Path, store: Store, auth: Auth, user: dict):
        super().__init__()
        self.setWindowTitle(f"منظومة إدارة الوحدة — {user.get('full_name', '')}")
        self.setMinimumSize(1200, 700)
        self.store, self.auth, self.user = store, auth, user
        self._logging_out = False

        central = QWidget()
        central.setObjectName("Root")
        self.setCentralWidget(central)
        outer = QHBoxLayout(central)               # RTL: first widget (sidebar) sits on the RIGHT
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._sidebar())

        main = QVBoxLayout()
        main.setSpacing(0)
        main.addWidget(self._header())
        self.stack = QStackedWidget()
        self.stack.setObjectName("PageHost")
        pages = [SummonsPage(self.store), InterviewsPage(self.store, self.user),
                 PersonnelPage(self.store, root / "assets" / "photos", self.user),
                 CafeteriaPage(self.store, self.user), VehiclesPage(self.store)]
        for p in pages:
            sa = QScrollArea()
            sa.setWidgetResizable(True)
            sa.setFrameShape(QFrame.Shape.NoFrame)
            sa.setWidget(p)
            self.stack.addWidget(sa)
        main.addWidget(self.stack, 1)
        outer.addLayout(main, 1)

        self.toast = QLabel(central)
        self.toast.setObjectName("Toast")
        self.toast.hide()
        self._toast_timer = QTimer(self, singleShot=True, interval=2800)
        self._toast_timer.timeout.connect(self.toast.hide)
        self.store.message.connect(self.show_toast)
        self.store.sync_state.connect(self.on_sync)
        QShortcut(QKeySequence("Esc"), self, self._request_close)   # own close trigger once the top bar is hidden
        self.notifications = NotificationManager(self, self.store, self.user, root)
        self.bell.clicked.connect(self.notifications.show_now)
        self.lan = LanSync(self.store, parent=self)
        self.lan.start()
        self.go(0)

    def _request_close(self) -> None:
        self.close()                                            # closeEvent -> store.stop + closed.emit
        QApplication.quit()                                     # actually close the app

    # ---- pieces --------------------------------------------------------
    def _sidebar(self) -> QWidget:
        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(280)
        v = QVBoxLayout(side)
        v.setContentsMargins(18, 26, 18, 18)
        v.setSpacing(6)
        title = QLabel("🛡  إدارة الوحدة")
        title.setStyleSheet("font-size:22px; font-weight:800;")
        v.addWidget(title)
        v.addWidget(label("منظومة الإدارة الداخلية", "SideSub"))
        v.addSpacing(18)
        v.addWidget(label("القائمة الرئيسية", "SideSection"))
        self.nav_group = QButtonGroup(self)
        for i, (text, icon, _short) in enumerate(NAV):
            b = QPushButton(f"{icon}   {text}")
            b.setObjectName("Nav")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.nav_group.addButton(b, i)
            b.clicked.connect(lambda _c=False, i=i: self.go(i))
            v.addWidget(b)
        v.addStretch()
        status = QFrame()
        status.setObjectName("SideStatus")
        sv = QVBoxLayout(status)
        self.sync_title = label("🟢  متصل بقاعدة البيانات")
        self.sync_sub = label(f"آخر مزامنة {ar(dt.datetime.now().strftime('%H:%M'))}", "SideSub")
        sv.addWidget(self.sync_title)
        sv.addWidget(self.sync_sub)
        v.addWidget(status)
        links = [("🔑   تغيير كلمة المرور", self.change_password)]
        if self.user["role"] == ADMIN:
            links.insert(0, ("👤   إدارة المستخدمين", self.manage_users))
        links.append(("⎋   تسجيل الخروج", self.logout))
        for text, slot in links:
            b = QPushButton(text)
            b.setObjectName("SideLink")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c=False, slot=slot: slot())
            v.addWidget(b)
        return side

    def _header(self) -> QWidget:
        h = QFrame()
        h.setObjectName("Header")
        h.setFixedHeight(76)
        lay = QHBoxLayout(h)
        lay.setContentsMargins(32, 0, 32, 0)
        self.crumb = label("")
        lay.addWidget(self.crumb)
        lay.addStretch()
        today = dt.date.today()
        lay.addWidget(label(f"📅  {ar_weekday(today)}، {ar_date(today)}"))
        lay.addStretch()
        bell = QPushButton("🔔")
        bell.setObjectName("IconBtn")
        bell.setToolTip("الإشعارات")
        self.bell = bell
        lay.addWidget(bell)
        name = self.user["full_name"]
        badge = QLabel(name[:1] or "؟")
        badge.setObjectName("UserBadge")
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setFixedSize(38, 38)
        lay.addWidget(badge)
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(label(name, bold=True))
        col.addWidget(label(ROLE_LABEL[self.user["role"]], "Small"))
        lay.addLayout(col)
        return h

    # ---- behaviour -----------------------------------------------------
    def go(self, i: int) -> None:
        self.stack.setCurrentIndex(i)
        self.nav_group.button(i).setChecked(True)
        self.crumb.setText(f"الإدارة الداخلية  /  {NAV[i][2]}")

    def open_notification(self, page: int) -> None:
        """Go to the page that contains a pending action and show its relevant tab."""
        self.go(page)
        host = self.stack.widget(page)
        page_widget = host.widget() if isinstance(host, QScrollArea) else host
        if page == 0 and hasattr(page_widget, "set_tab"):
            page_widget.set_tab("pending")
        elif page == 1 and hasattr(page_widget, "set_admin_tab") and not getattr(page_widget, "commander", False):
            page_widget.set_admin_tab("interviewed")

    def show_toast(self, text: str) -> None:
        self.toast.setText(text)
        self.toast.adjustSize()
        cw = self.centralWidget()
        self.toast.move((cw.width() - self.toast.width()) // 2, cw.height() - self.toast.height() - 36)
        self.toast.raise_()
        self.toast.show()
        self._toast_timer.start()

    def set_notification_count(self, count: int) -> None:
        self.bell.setText(f"🔔 {ar(count)}" if count else "🔔")
        self.bell.setToolTip(f"الإشعارات — {ar(count)} إجراء معلّق" if count else "الإشعارات")

    # ---- account / session ---------------------------------------------
    def on_sync(self, ok: bool, text: str) -> None:
        self.sync_title.setText("🟢  متصل بقاعدة البيانات" if ok else "🔴  تعذر الاتصال بقاعدة البيانات")
        self.sync_sub.setText(text)

    def change_password(self) -> None:
        change_password(self.auth, self.user, self)

    def manage_users(self) -> None:
        UsersDialog(self.auth, self.user, self).exec()

    def logout(self) -> None:
        self._logging_out = True
        self.close()

    def closeEvent(self, event) -> None:
        self.lan.stop()
        self.notifications.stop()
        self.store.stop()
        event.accept()
        self.closed.emit(self._logging_out)
