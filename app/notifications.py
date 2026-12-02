"""Pending-action notifications: a small popup + sound that repeats every 5 minutes.

The rules are derived from the shared Excel data, so every PC on the LAN sees the same pending
actions. Only the side that must act receives the reminder.
"""
import math
import struct
import sys
import tempfile
import time
import wave
from pathlib import Path

from PyQt6.QtCore import QObject, Qt, QTimer
from PyQt6.QtWidgets import (QApplication, QDialog, QFrame, QHBoxLayout, QLabel, QScrollArea,
                             QVBoxLayout, QWidget)

from .auth import ADMIN
from .sample import ar
from .store import ORDER_NEW, ORDER_RECEIVED, PENDING_INTERVIEW
from .ui import btn, clear_layout, label

REPEAT_SECONDS = 5 * 60          # the reminder repeats after five minutes without action
CHECK_MS = 30_000


def pending_items(store, role: str) -> list[dict]:
    """Return the actions currently waiting for this role.

    Each item has a stable `source` key (used to decide whether something is truly new), the
    Arabic text shown in the popup, the page to open, and a tone for the coloured dot.
    """
    items: list[dict] = []

    if role == ADMIN:
        # Cafeteria: a new order waits for the admin to confirm receiving it.
        # After "تم استلام الطلب", it waits for the admin to mark it delivered.
        for o in store.orders:
            order_key = f"{o.get('by', '')}|{o.get('iso', '')}|{o.get('text', '')}"
            if o.get("status") == ORDER_NEW:
                items.append({
                    "source": f"order|{order_key}",
                    "text": f"طلب كافيتيريا جديد من {o.get('by', '—')}: {o.get('text', '')}",
                    "page": 3,
                    "tone": "#B7751B",
                })
            elif o.get("status") == ORDER_RECEIVED:
                items.append({
                    "source": f"order|{order_key}",
                    "text": f"طلب كافيتيريا تم استلامه ولم يُسلّم بعد: {o.get('text', '')}",
                    "page": 3,
                    "tone": "#12304A",
                })

        # Summons: the commander sent the request; the admin confirms the person attended.
        for oid, info in store.pending.items():
            o = store._find(oid)
            if o is None:
                continue
            items.append({
                "source": f"summon|{oid}|{info.get('iso', '')}",
                "text": (f"استدعاء بانتظار تأكيد الحضور: {o['rank']} {o['name']} "
                         f"({info.get('method', 'شخصياً')})"),
                "page": 0,
                "tone": "#B7751B",
            })
    else:
        # Commander: interviews scheduled by the admin wait for the commander to accept them.
        for r in store.interviews:
            if r.get("status") != PENDING_INTERVIEW:
                continue
            reason = r.get("reason", "")
            suffix = f" — {reason}" if reason and reason != "—" else ""
            items.append({
                "source": (f"interview|{r.get('name', '')}|{r.get('rank', '')}|"
                           f"{r.get('date_iso', '')}"),
                "text": (f"مقابلة بانتظار تأكيدك: {r.get('rank', '')} {r.get('name', '')}{suffix}"),
                "page": 1,
                "tone": "#B7751B",
            })

    # A duplicate sheet row should not produce a duplicate popup line.
    unique, seen = [], set()
    for item in items:
        if item["source"] in seen:
            continue
        seen.add(item["source"])
        unique.append(item)
    return unique


class NotificationSound:
    """Play a short generated chime without adding an audio dependency."""

    def __init__(self, root: Path):
        self.path = self._prepare(root)

    @classmethod
    def _prepare(cls, root: Path) -> Path | None:
        candidates = [Path(root) / "assets" / "notify.wav",
                      Path(tempfile.gettempdir()) / "unit_dashboard_notify.wav"]
        for path in candidates:
            try:
                if not path.exists():
                    path.parent.mkdir(parents=True, exist_ok=True)
                    cls._write_chime(path)
                return path
            except OSError:
                continue
        return None

    @staticmethod
    def _write_chime(path: Path) -> None:
        rate = 44_100
        notes = [(784.0, 0.16), (1046.5, 0.16), (1318.5, 0.30)]
        frames = bytearray()
        for freq, duration in notes:
            count = int(rate * duration)
            for i in range(count):
                t = i / rate
                attack = min(1.0, i / (0.012 * rate))
                release = min(1.0, (count - i) / (0.055 * rate))
                envelope = max(0.0, min(attack, release))
                sample = math.sin(2 * math.pi * freq * t) * 0.32 * envelope
                frames += struct.pack("<h", int(sample * 32767))
            frames += b"\x00\x00" * int(rate * 0.035)
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(bytes(frames))

    def play(self) -> None:
        if self.path and sys.platform == "win32":
            try:
                import winsound
                winsound.PlaySound(str(self.path), winsound.SND_FILENAME | winsound.SND_ASYNC
                                   | winsound.SND_NODEFAULT)
                return
            except Exception:
                pass
        QApplication.beep()


class NotificationPopup(QDialog):
    """Non-modal popup listing every action that is still waiting for this user."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.setWindowTitle("إشعارات مطلوبة")
        self.setModal(False)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setMinimumWidth(620)
        self.setMaximumWidth(760)

        v = QVBoxLayout(self)
        v.setContentsMargins(24, 22, 24, 18)
        v.setSpacing(12)

        head = QHBoxLayout()
        head.addWidget(label("🔔  إجراءات لم تُنجز بعد", "DialogTitle"))
        head.addStretch()
        self.count = label("", "Small")
        head.addWidget(self.count)
        v.addLayout(head)
        v.addWidget(label("سيتكرر التنبيه كل ٥ دقائق حتى يتم إنجاز الإجراء.", "Muted"))

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setMaximumHeight(380)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }"
                                  " QScrollArea > QWidget > QWidget { background: transparent; }")
        self.host = QWidget()
        self.host.setStyleSheet("background: transparent;")
        self.list_box = QVBoxLayout(self.host)
        self.list_box.setContentsMargins(0, 0, 0, 0)
        self.list_box.setSpacing(8)
        self.scroll.setWidget(self.host)
        v.addWidget(self.scroll)

        foot = QHBoxLayout()
        foot.addWidget(label("يمكنك إغلاق النافذة، وسيعود التنبيه تلقائياً.", "Small"))
        foot.addStretch()
        foot.addWidget(btn("إغلاق", "outline", self.hide))
        v.addLayout(foot)

    def set_items(self, items: list[dict]) -> None:
        clear_layout(self.list_box)
        self.count.setText(f"{ar(len(items))} إجراء معلّق")
        for item in items:
            row = QFrame()
            row.setObjectName("NotifyItem")
            h = QHBoxLayout(row)
            h.setContentsMargins(12, 10, 12, 10)
            h.setSpacing(10)
            dot = QLabel("●")
            dot.setStyleSheet(f"color:{item.get('tone', '#B7751B')}; font-size:16px;")
            dot.setAlignment(Qt.AlignmentFlag.AlignTop)
            h.addWidget(dot, 0, Qt.AlignmentFlag.AlignTop)
            text = QLabel(item["text"])
            text.setWordWrap(True)
            text.setStyleSheet("font-size:14px;")
            h.addWidget(text, 1)
            h.addWidget(btn("فتح", "ghost", lambda i=item: self._open(i), small=True), 0,
                        Qt.AlignmentFlag.AlignVCenter)
            self.list_box.addWidget(row)
        self.list_box.addStretch()
        self.adjustSize()

    def _open(self, item: dict) -> None:
        self.window.open_notification(item["page"])
        self.hide()


class NotificationManager(QObject):
    """Watches the shared store and re-alerts while anything remains unresolved."""

    def __init__(self, window, store, user, root: Path):
        super().__init__(window)
        self.window = window
        self.store = store
        self.role = (user or {}).get("role", "")
        self.popup = NotificationPopup(window)
        self.sound = NotificationSound(Path(root))
        self._last_sources: tuple[str, ...] = ()
        self._last_alert = 0.0

        self._timer = QTimer(self)
        self._timer.setInterval(CHECK_MS)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()
        self._start = QTimer(self)
        self._start.setSingleShot(True)
        self._start.setInterval(1500)
        self._start.timeout.connect(self.refresh)
        self._start.start()
        store.changed.connect(self.refresh)

    def stop(self) -> None:
        self._timer.stop()
        self._start.stop()
        self.popup.close()
        self.popup.deleteLater()

    def _items(self) -> list[dict]:
        return pending_items(self.store, self.role)

    def refresh(self, *_) -> None:
        items = self._items()
        self.window.set_notification_count(len(items))
        if not items:
            self.popup.hide()
            self._last_sources = ()
            return

        sources = tuple(sorted({item["source"] for item in items}))
        now = time.monotonic()
        changed = sources != self._last_sources
        due = self._last_alert == 0 or (now - self._last_alert) >= REPEAT_SECONDS

        if not self.window.isVisible():
            self._last_alert = 0
            return

        if QApplication.activeModalWidget() is not None:
            return

        self._last_sources = sources
        if changed or due:
            self.popup.set_items(items)
            self.popup.show()
            self.popup.raise_()
            self.popup.activateWindow()
            self.sound.play()
            self._last_alert = now
        elif self.popup.isVisible():
            self.popup.set_items(items)

    def show_now(self) -> None:
        """Manual popup from the header bell — no sound, no reset of the 5-minute timer."""
        items = self._items()
        if not items:
            self.window.show_toast("لا توجد إجراءات معلّقة حالياً")
            return
        self.popup.set_items(items)
        self.popup.show()
        self.popup.raise_()
        self.popup.activateWindow()
