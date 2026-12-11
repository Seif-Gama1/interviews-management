"""Admin-only tab: create users, reset their passwords and manage accounts."""
from pathlib import Path

from PyQt6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ..admin import UsersPanel
from ..auth import Auth
from ..ui import btn, page_header


class UsersPage(QWidget):
    """Dedicated page in the main navigation, reachable only by admins."""

    def __init__(self, auth: Auth, me: dict, photos_root: Path | None = None, on_photo_changed=None, parent=None):
        super().__init__(parent)
        self.auth, self.me = auth, me
        root = QVBoxLayout(self)
        root.setContentsMargins(40, 32, 40, 24)
        root.setSpacing(20)
        self.panel = UsersPanel(auth, me, self, photos_root=Path(photos_root) if photos_root else None,
                                on_photo_changed=on_photo_changed)
        actions = QWidget()
        h = QHBoxLayout(actions)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(10)
        h.addWidget(btn("⟳  تحديث", "outline", self.panel.refresh))
        h.addWidget(btn("＋  قائد جديد", "primary", self.panel.add_user))
        root.addWidget(page_header("إدارة المستخدمين",
                                   "إنشاء قادة جدد، تغيير كلمات المرور، وإدارة الصلاحيات وحالات الحسابات.",
                                   actions))
        root.addWidget(self.panel, 1)
