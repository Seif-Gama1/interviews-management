"""Pending-action notifications: a popup sized to its content + sound that repeats every 5 minutes.

The rules are derived from the shared Excel data, so every PC on the LAN sees the same pending
actions. Only the side that must act receives the reminder.
"""
import logging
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
from .speech import OfficerVoicePlayer
from .store import ONGOING_INTERVIEW, ORDER_NEW, ORDER_RECEIVED, PENDING_INTERVIEW
from .ui import btn, clear_layout, label

REPEAT_SECONDS = 5 * 60          # commander: the reminder repeats after five minutes without action
ADMIN_REPEAT_SECONDS = 60        # admin (مكتب المتابعة) needs a tighter one-minute reminder
CHECK_MS = 30_000
VOICE_SILENCE_AFTER_SOUND_MS = 0
log = logging.getLogger("unit_dashboard")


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
            received = bool(info.get("received"))
            items.append({
                "source": f"summon|{oid}|{info.get('iso', '')}",
                "text": (f"استدعاء {'تم استلامه — بانتظار تأكيد الحضور' if received else 'بانتظار الاستلام'}: "
                         f"{o['rank']} {o['name']} ({info.get('method', 'شخصياً')})"),
                "page": 0,
                "tone": "#178264" if received else "#B7751B",
            })

        # An ongoing interview has been accepted by the commander. Keep it visible to the admin
        # until the interview is completed, and use its own chime when it first arrives.
        for r in store.interviews:
            if r.get("status") != ONGOING_INTERVIEW:
                continue
            name, rank = str(r.get("name") or "").strip(), str(r.get("rank") or "").strip()
            items.append({
                "source": f"interview-accepted|{name}|{rank}|{r.get('date_iso', '')}",
                "text": f"تم قبول المقابلة وبدأت: {rank} {name}",
                "page": 1,
                "tone": "#12304A",
                "sound": "interview_accepted",
            })
    else:
        # Commander: interviews scheduled by the admin wait for the commander to accept them.
        for r in store.interviews:
            if r.get("status") != PENDING_INTERVIEW:
                continue
            reason = r.get("reason", "")
            suffix = f" — {reason}" if reason and reason != "—" else ""
            name = str(r.get("name") or "").strip()
            spoken_name = " ".join(name.split()[:2])
            rank = str(r.get("rank") or "").strip()
            # Keep the names as appositions to the rank, not as a genitive chain.
            spoken_rank = " ".join(
                part if part.startswith("ال") else f"ال{part}" for part in rank.split())
            spoken_label = " ".join(part for part in (spoken_rank, spoken_name) if part)
            item = {
                "source": (f"interview|{name}|{rank}|"
                           f"{r.get('date_iso', '')}"),
                "text": (f"مقابلة بانتظار تأكيدك: {rank} {name}{suffix}"),
                "speech_text": f"{spoken_label} يريد المقابلة",
                "page": 1,
                "tone": "#B7751B",
            }
            matches = [o for o in store.officers
                       if o["name"] == name and o["rank"] == rank]
            if len(matches) == 1:
                item["officer_id"] = matches[0]["id"]
                item["officer_name"] = name
                item["officer_rank"] = rank
            items.append(item)

        # These acknowledgments are changes made by the admin and are relevant to the commander.
        for o in store.orders:
            if o.get("status") != ORDER_RECEIVED:
                continue
            order_key = f"{o.get('by', '')}|{o.get('iso', '')}|{o.get('text', '')}"
            items.append({
                "source": f"order-received|{order_key}",
                "text": f"تم استلام طلب الكافيتيريا: {o.get('text', '')}",
                "page": 3,
                "tone": "#178264",
                "sound": "interview_accepted",
            })

        for oid, info in store.pending.items():
            if not info.get("received"):
                continue
            o = store._find(oid)
            if o is None:
                continue
            items.append({
                "source": f"summon-received|{oid}|{info.get('iso', '')}",
                "text": f"تم استلام طلب الاستدعاء: {o['rank']} {o['name']}",
                "page": 0,
                "tone": "#178264",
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
    """Play the configured notification sound and distinct interview-acceptance chime."""

    def __init__(self, root: Path):
        self.path = self._prepare(root)
        self.interview_accepted_path = self._prepare(root, interview_accepted=True)

    @classmethod
    def _prepare(cls, root: Path, interview_accepted: bool = False) -> Path | None:
        filename = "interview_accepted.wav" if interview_accepted else "NotificationSound.wav"
        temp_filename = f"unit_dashboard_{filename}"
        candidates = [Path(root) / "assets" / filename,
                      Path(tempfile.gettempdir()) / temp_filename]
        for path in candidates:
            try:
                if not path.exists():
                    path.parent.mkdir(parents=True, exist_ok=True)
                    cls._write_chime(path, interview_accepted)
                return path
            except OSError:
                continue
        return None

    @staticmethod
    def _write_chime(path: Path, interview_accepted: bool = False) -> None:
        rate = 44_100
        notes = ([(523.25, 0.14), (659.25, 0.14), (880.0, 0.28)] if interview_accepted
                 else [(784.0, 0.16), (1046.5, 0.16), (1318.5, 0.30)])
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
        self._play(self.path)

    def play_interview_accepted(self) -> None:
        self._play(self.interview_accepted_path)

    def delay_before_voice_ms(self, interview_accepted: bool = False) -> int:
        path = self.interview_accepted_path if interview_accepted else self.path
        duration_ms = 0
        if path is not None:
            try:
                with wave.open(str(path), "rb") as sound_file:
                    sample_rate = sound_file.getframerate()
                    if sample_rate <= 0:
                        raise wave.Error("invalid sample rate")
                    duration_ms = round(sound_file.getnframes() * 1000 / sample_rate)
            except (OSError, wave.Error) as exc:
                log.warning("Could not read notification sound duration from %s: %s", path, exc)
        return duration_ms + VOICE_SILENCE_AFTER_SOUND_MS

    @staticmethod
    def _play(path: Path | None) -> None:
        if path and sys.platform == "win32":
            try:
                import winsound
                winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC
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
        self.setMinimumHeight(140)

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
        self.scroll.setMinimumHeight(80)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }"
                                  " QScrollArea > QWidget > QWidget { background: transparent; }")
        self.host = QWidget()
        self.host.setStyleSheet("background: transparent;")
        self.list_box = QVBoxLayout(self.host)
        self.list_box.setContentsMargins(0, 0, 0, 0)
        self.list_box.setSpacing(8)
        self.scroll.setWidget(self.host)
        v.addWidget(self.scroll)
        self._layout_timer = QTimer(self)
        self._layout_timer.setSingleShot(True)
        self._layout_timer.timeout.connect(self._resize_to_content)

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

        # Grow with the number of notifications instead of forcing the user to resize the window.
        # Cap at the screen height so a large backlog still stays usable via the scroll area.
        self._layout_timer.start(0)

    def _resize_to_content(self) -> None:
        content_h = max(80, self.list_box.sizeHint().height())
        self.host.setMinimumHeight(content_h)
        screen = QApplication.primaryScreen()
        available_h = screen.availableGeometry().height() if screen is not None else 800
        max_content_h = max(160, available_h - 220)   # room for title, header, footer and window chrome
        list_h = min(content_h, max_content_h)
        self.scroll.setMinimumHeight(list_h)
        self.scroll.setMaximumHeight(list_h)
        self.adjustSize()
        self._center_on_screen()

    def _center_on_screen(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        width = min(self.width(), area.width() - 24)
        height = min(self.height(), area.height() - 24)
        if (width, height) != (self.width(), self.height()):
            self.resize(width, height)
        self.move(area.left() + (area.width() - self.width()) // 2,
                  area.top() + (area.height() - self.height()) // 2)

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
        self.repeat_seconds = ADMIN_REPEAT_SECONDS if self.role == ADMIN else REPEAT_SECONDS
        self.popup = NotificationPopup(window)
        self.sound = NotificationSound(Path(root))
        self.officer_voice = OfficerVoicePlayer(Path(root), self) if self.role != ADMIN else None
        self._pending_voices: list[tuple[int, str, str]] = []
        self._voice_timer = QTimer(self, singleShot=True)
        self._voice_timer.timeout.connect(self._play_officer_voices)
        # TEMPORARILY DISABLED: Piper/AI speech synthesis. Keep this as None until the
        # model feature is re-enabled; notification chimes and popup UI remain active.
        # self.speech = SpeechService(Path(root), self) if self.role != ADMIN else None
        self.speech = None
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
        self._voice_timer.stop()
        self.popup.close()
        self.popup.deleteLater()
        if self.officer_voice is not None:
            self.officer_voice.stop()
        if self.speech is not None:
            self.speech.stop()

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
        new_sources = set(sources) - set(self._last_sources)
        # Only genuinely new actions re-alert. Resolving one of several pending interviews must
        # silently update the list instead of popping the remaining ones back up in the user's face.
        arrived = bool(new_sources)
        due = self._last_alert == 0 or (now - self._last_alert) >= self.repeat_seconds

        if not self.window.isVisible():
            self._last_alert = 0
            return

        if QApplication.activeModalWidget() is not None:
            return

        self._last_sources = sources
        if arrived or due:
            self.popup.set_items(items)
            self.popup.show()
            self.popup.raise_()
            self.popup.activateWindow()
            new_items = [item for item in items if item["source"] in new_sources]
            interview_accepted = any(item.get("sound") == "interview_accepted"
                                     for item in new_items)
            if interview_accepted:
                self.sound.play_interview_accepted()
            else:
                self.sound.play()
            if self.officer_voice is not None:
                self._pending_voices.extend(
                    (item["officer_id"], item["officer_name"], item["officer_rank"])
                    for item in new_items
                    if all(key in item for key in ("officer_id", "officer_name", "officer_rank")))
                if self._pending_voices:
                    self._voice_timer.start(self.sound.delay_before_voice_ms(interview_accepted))
            self._last_alert = now
        elif self.popup.isVisible():
            self.popup.set_items(items)

    def show_now(self) -> None:
        """Manual popup from the header bell — silent and without resetting the reminder timer."""
        items = self._items()
        if not items:
            self.window.show_toast("لا توجد إجراءات معلّقة حالياً")
            return
        self.popup.set_items(items)
        self.popup.show()
        self.popup.raise_()
        self.popup.activateWindow()

    def _play_officer_voices(self) -> None:
        officers, self._pending_voices = self._pending_voices, []
        if self.officer_voice is not None:
            self.officer_voice.play_interview_announcements(officers)

    # TEMPORARILY DISABLED: AI speech announcement handler.
    # def _announce(self, items) -> None:
    #     if self.speech is not None:
    #         self.speech.announce(
    #             item["speech_text"] for item in items if item.get("speech_text"))
