"""Application state backed by the Excel workbook (excel_db.py). Pages only talk to this class.

Every action runs  lock -> reload latest file -> change -> save,  so people working on different PCs never
overwrite each other. A timer watches the file and refreshes every open page when someone else changes it."""
import datetime as dt
import logging
import re

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from . import sample
from .excel_db import DBError, ExcelDB
from .sample import ar, ar_ago, ar_date, ar_time

log = logging.getLogger(__name__)
POLL_MS, TICK_MS, MAX_ORDERS = 4000, 60_000, 500


# ------------------------------------------------------------ cell parsing
def _s(v) -> str:
    return "" if v is None else str(v).strip()


# interview has exactly 2 states; completed interviews are removed, not stored
PENDING_INTERVIEW = "pending"
ONGOING_INTERVIEW = "ongoing"

# cafeteria order lifecycle; delivered orders are removed, not stored
ORDER_NEW = "new"
ORDER_RECEIVED = "received"


def _norm_interview_status(v) -> str:
    """Map to pending|ongoing. Legacy مجدولة->pending; قيد التنفيذ/جارية->ongoing; تمت/ملغاة->pending (completed removed)."""
    s = _s(v).lower()
    if s in ("ongoing", "جارية", "جاري", "قيد التنفيذ", "in progress", "in_progress"):
        return ONGOING_INTERVIEW
    return PENDING_INTERVIEW


def _int(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def _bool(v, default=True) -> bool:
    if v is None or _s(v) == "":
        return default
    return v is True or _s(v).lower() in {"1", "true", "yes", "y", "نعم", "موجود", "صح", "صحيح"}


def _date(v) -> dt.date | None:
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    try:
        return dt.date.fromisoformat(_s(v)[:10])
    except ValueError:
        return None


def _norm_date(v) -> str:
    """ISO date string YYYY-MM-DD, or '' if empty/unparseable."""
    d = _date(v)
    return d.isoformat() if d else ""


def _datetime(v) -> dt.datetime | None:
    if isinstance(v, dt.datetime):
        return v
    if isinstance(v, dt.date):
        return dt.datetime.combine(v, dt.time())
    try:
        return dt.datetime.fromisoformat(_s(v))
    except ValueError:
        d = _date(v)
        return dt.datetime.combine(d, dt.time()) if d else None


def _time(v) -> tuple[int, int] | None:
    if isinstance(v, (dt.time, dt.datetime)):
        return v.hour, v.minute
    if isinstance(v, float) and 0 <= v < 1:                    # Excel stores times as day fractions
        mins = round(v * 1440)
        return mins // 60 % 24, mins % 60
    m = re.search(r"(\d{1,2}):(\d{2})", _s(v))
    if m and int(m[1]) < 24 and int(m[2]) < 60:
        return int(m[1]), int(m[2])
    return None


def _order_time(ts: dt.datetime | None, today: dt.date) -> str:
    if ts is None:
        return "—"
    hm = ts.strftime("%H:%M")
    return hm if ts.date() == today else f"{ts.day}/{ts.month} {hm}"


class Store(QObject):
    changed = pyqtSignal()               # any data changed -> pages refresh
    saved = pyqtSignal()                 # a local action was written -> notify other devices immediately
    message = pyqtSignal(str)            # short toast message for the user
    sync_state = pyqtSignal(bool, str)   # (database reachable?, text for the sidebar)

    def __init__(self, db: ExcelDB, current_user: str = ""):
        super().__init__()
        self.db = db
        self.current_user = current_user
        self.officers: list[dict] = []
        self.interviews: list[dict] = []
        self.vehicles: list[dict] = []
        self.services: list[dict] = []
        self.orders: list[dict] = []
        self.meta: dict[str, str] = {}
        self.lunch_note: str = ""
        self.pending: dict[int, dict] = {}        # officer id -> {"date","method","iso"}
        self.last_summon: dict[int, str] = {}     # officer id -> display date
        self._last_iso: dict[int, str] = {}
        self._day = dt.date.today()
        self._stamp = None
        self._load(self.db.read())                # raises DBError -> caller shows it
        self._stamp = self.db.stamp()
        self._poll = QTimer(self)
        self._poll.timeout.connect(self.poll)
        self._poll.start(POLL_MS)
        self._tick_timer = QTimer(self)
        self._tick_timer.timeout.connect(self._tick)
        self._tick_timer.start(TICK_MS)

    def stop(self) -> None:
        self._poll.stop()
        self._tick_timer.stop()

    # ================================================================ load / dump
    def _load(self, data: dict) -> None:
        today = dt.date.today()
        self.meta = {_s(r["key"]): _s(r["value"]) for r in data["meta"]
                     if _s(r["key"])}
        self.lunch_note = self.meta.get("lunch_note", "")
        rows = data["officers"]
        used = {_int(r["id"]) for r in rows} - {None}
        nxt, seen = max(used, default=0) + 1, set()
        self.officers = []
        for r in rows:
            name = _s(r["name"])
            if not name:
                continue
            oid = _int(r["id"])
            if oid is None or oid in seen:                      # missing / duplicate id typed in Excel
                oid, nxt = nxt, nxt + 1
            seen.add(oid)
            mil = _int(r["mil_no"])
            self.officers.append({"id": oid, "name": name, "rank": _s(r["rank"]),
                                  "mil_no": mil if mil is not None else _s(r["mil_no"]),
                                  "dept": _s(r["dept"]), "duty": _s(r["duty"]), "present": _bool(r["present"]),
                                  "phone": _s(r["phone"]), "return_date": _norm_date(r["return_date"])})

        ids = {o["id"] for o in self.officers}
        self.pending, self.last_summon, self._last_iso = {}, {}, {}
        for r in data["summons"]:
            oid = _int(r["officer_id"])
            if oid not in ids:
                continue
            if (d := _date(r["last_summon"])):
                self.last_summon[oid], self._last_iso[oid] = ar_date(d), d.isoformat()
            if (d := _date(r["pending_date"])):
                self.pending[oid] = {"date": ar_date(d), "method": _s(r["pending_method"]) or "شخصياً",
                                     "iso": d.isoformat(),
                                     "received": _bool(r["pending_received"], default=False)}

        self.interviews = []
        for r in data["interviews"]:
            if not _s(r["name"]):
                continue
            d, t = _date(r["date"]), _time(r["time"])
            self.interviews.append({
                "name": _s(r["name"]), "rank": _s(r["rank"]), "reason": _s(r["reason"]) or "—",
                "status": _norm_interview_status(r["status"]), "by": _s(r["created_by"]),
                "date": ar_date(d) if d else "—", "date_iso": d.isoformat() if d else _s(r["date"]),
                "time": ar_time(*t) if t else "—", "time24": f"{t[0]:02d}:{t[1]:02d}" if t else _s(r["time"])})

        self.vehicles = []
        for r in data["vehicles"]:
            if not _s(r["name"]):
                continue
            ts = _datetime(r["updated_at"])
            self.vehicles.append({"name": _s(r["name"]), "driver": _s(r["driver"]) or "—",
                                  "officer": _s(r["officer"]) or "—", "dest": _s(r["dest"]) or "—",
                                  "fuel": max(0, min(100, _int(r["fuel"]) or 0)), "status": _s(r["status"]) or "متاحة",
                                  "updated_at": ts.isoformat(timespec="seconds") if ts else "",
                                  "updated": ar_ago(ts)})

        self.services = []
        for r in data["services"]:
            if not _s(r["name"]):
                continue
            pools = sample.parse_service_pools(r["options"])
            self.services.append({"name": _s(r["name"]), "icon": _s(r["icon"]) or "🍴",
                                  "options": sample.flatten_pools(pools), "pools": pools,
                                  "multi": _bool(r["multi"], default=False)})

        self.orders = []
        for r in data["orders"]:
            if not _s(r["text"]):
                continue
            ts = _datetime(r["time"])
            self.orders.append({"text": _s(r["text"]), "time": _order_time(ts, today), "by": _s(r["by"]),
                                "iso": ts.isoformat(timespec="seconds") if ts else "",
                                "status": _s(r["status"]) or ORDER_NEW})

        self._day = today

    def _dump(self) -> dict[str, list[dict]]:
        today = dt.date.today().isoformat()
        summons = [{"officer_id": o["id"], "last_summon": self._last_iso.get(o["id"], ""),
                    "pending_date": self.pending[o["id"]]["iso"] if o["id"] in self.pending else "",
                    "pending_method": self.pending[o["id"]]["method"] if o["id"] in self.pending else "",
                    "pending_received": self.pending[o["id"]].get("received", False) if o["id"] in self.pending else False}
                   for o in self.officers if o["id"] in self.pending or o["id"] in self._last_iso]
        return {
            "officers": [dict(o) for o in self.officers],
            "summons": summons,
            "interviews": [{"date": r["date_iso"], "time": r["time24"], "name": r["name"], "rank": r["rank"],
                            "reason": r["reason"], "status": r["status"], "created_by": r.get("by", "")}
                           for r in self.interviews],
            "vehicles": [{**v, "updated_at": v["updated_at"]} for v in self.vehicles],
            "services": [{"name": s["name"], "icon": s["icon"],
                          "options": sample.encode_service_pools(s.get("pools"), s["options"]),
                          "multi": s["multi"]} for s in self.services],
            "orders": [{"time": o["iso"], "text": o["text"], "by": o["by"], "status": o.get("status", ORDER_NEW)}
                       for o in self.orders[:MAX_ORDERS]],
            "meta": [{"key": k, "value": v} for k, v in self.meta.items()],
        }

    # ================================================================ transactions
    def _run(self, mutate) -> bool:
        """lock -> reload -> mutate() -> save. mutate may return False to skip saving. Never raises."""
        try:
            with self.db.lock():
                data = self.db.read()
                self._load(data)
                if mutate() is False:
                    return False
                self.db.write({**data, **self._dump()})
                self._stamp = self.db.stamp()
        except DBError as e:
            self.message.emit(f"⚠  {e}")
            self.sync_state.emit(False, "تعذر الحفظ")
            self._revert()
            return False
        except Exception:                                       # a bug must not crash the whole app
            log.exception("store action failed")
            self.message.emit("⚠  حدث خطأ غير متوقع، لم يتم حفظ التغيير")
            self._revert()
            return False
        self.sync_state.emit(True, f"آخر مزامنة {ar(dt.datetime.now().strftime('%H:%M'))}")
        self.saved.emit()                                       # LAN interrupt: other PCs reload now
        return True

    def _revert(self) -> None:
        try:
            self._load(self.db.read())
        except DBError:
            pass

    def _commit(self, mutate, ok_msg=None) -> bool:
        ok = self._run(mutate)
        if ok and ok_msg:
            self.message.emit(ok_msg() if callable(ok_msg) else ok_msg)
        self.changed.emit()
        return ok

    # ================================================================ background sync
    def poll(self, force: bool = False) -> bool:
        """Reload the workbook if another device saved. Returns False when the file could not be read."""
        stamp = self.db.stamp()
        if stamp is None:
            self.sync_state.emit(False, "ملف البيانات غير متاح")
            return False
        if force or stamp != self._stamp:                        # somebody else saved (or the file was edited in Excel)
            try:
                self._load(self.db.read())
            except DBError as e:
                self.sync_state.emit(False, str(e))
                return False
            self._stamp = stamp
            self.changed.emit()
        self.sync_state.emit(True, f"آخر مزامنة {ar(dt.datetime.now().strftime('%H:%M'))}")
        return True

    def _tick(self) -> None:
        """Once a minute: refresh 'منذ ٥ دقائق' texts and reset the daily attendance counter at midnight."""
        dirty = False
        for v in self.vehicles:
            ts = _datetime(v["updated_at"])
            new = ar_ago(ts)
            if new != v["updated"]:
                v["updated"], dirty = new, True
        if dt.date.today() != self._day:
            self._day, dirty = dt.date.today(), True
        if dirty:
            self.changed.emit()

    # ================================================================ lookups
    def officer(self, oid: int) -> dict:
        return next(o for o in self.officers if o["id"] == oid)

    def _find(self, oid: int):
        return next((o for o in self.officers if o["id"] == oid), None)

    @property
    def attended_today(self) -> int:
        """تم الحضور = number of officers who are present (on campus), from the officers page."""
        return sum(1 for o in self.officers if o["present"])

    def set_present(self, oid: int, present: bool, return_date: str | None = None) -> None:
        """Admin (مسؤول النظام): change an officer's present/on-campus state from inside the app.
        When marking غير موجود, also record a return_date (YYYY-MM-DD)."""
        res = {}

        def m():
            o = self._find(oid)
            if o is None:
                return False
            o["present"] = bool(present)
            if return_date is not None:
                o["return_date"] = _norm_date(return_date)
            elif o["present"]:
                o["return_date"] = ""                         # back on campus -> clear return date
            res["name"] = o["name"]
        self._commit(m, lambda: f"تم تحديث حالة {res.get('name', '')}: {'موجود' if present else 'غير موجود'}")

    def available(self) -> list[dict]:
        # الأسماء المتاحة: only officers actually on campus (present) who aren't already pending —
        # not a hardcoded list; reflects each officer's real status in the data.
        return [o for o in self.officers if o["present"] and o["id"] not in self.pending]

    # ================================================================ summons
    def summon(self, oid: int, method: str) -> None:
        res = {}

        def m():
            o = self._find(oid)
            if o is None:
                return False
            today = dt.date.today()
            self.pending[oid] = {"date": ar_date(today), "method": method, "iso": today.isoformat(),
                                 "received": False}
            self.last_summon[oid], self._last_iso[oid] = ar_date(today), today.isoformat()
            res["name"] = o["name"]
        self._commit(m, lambda: f"تم استدعاء {res['name']} {method}")

    def recall(self, oid: int, method: str) -> None:
        res = {}

        def m():
            o = self._find(oid)
            if o is None or oid not in self.pending:
                return False
            self.pending[oid]["method"] = method
            self.pending[oid]["received"] = False       # a new call needs a fresh acknowledgement
            res["name"] = o["name"]
        self._commit(m, lambda: f"تمت إعادة استدعاء {res['name']} {method}")

    def acknowledge_summon(self, oid: int) -> None:
        """Admin signals to the commander that the request was received (awaiting completion)."""
        res = {}

        def m():
            info = self.pending.get(oid)
            o = self._find(oid)
            if info is None or o is None or info.get("received"):
                return False
            info["received"] = True
            res["name"] = o["name"]
        self._commit(m, lambda: f"تم استلام طلب استدعاء {res['name']}")

    def mark_attended(self, oid: int) -> None:
        res = {}

        def m():
            o = self._find(oid)
            if o is None or oid not in self.pending:           # someone else already confirmed it
                return False
            self.pending.pop(oid)
            o["present"] = True                               # confirming attendance -> on campus (تم الحضور)
            today = dt.date.today()                           # keep the last-visit field updated
            self.last_summon[oid], self._last_iso[oid] = ar_date(today), today.isoformat()
            res["name"] = o["name"]
        self._commit(m, lambda: f"تم تأكيد حضور {res['name']}")

    # ================================================================ other pages
    def schedule_interview(self, name: str, rank: str, reason: str = "—") -> None:
        """Instantly move a person to pending for مقابلة: add a pending interview."""
        self.add_interview({"name": name, "rank": rank, "reason": reason or "—", "status": PENDING_INTERVIEW,
                            "date": dt.date.today(), "hour": 10, "minute": 0})

    def mark_interview_ongoing(self, name: str, rank: str = "") -> None:
        """pending -> ongoing."""
        self._set_interview_status(name, rank, ONGOING_INTERVIEW, "بدء المقابلة")

    def complete_interview(self, name: str, rank: str = "") -> None:
        """ongoing -> completed: remove this interview from the list altogether."""
        def m():
            for i, r in enumerate(self.interviews):
                if r["name"] == name and r["status"] == ONGOING_INTERVIEW and (not rank or r["rank"] == rank):
                    self.interviews.pop(i)
                    return True
            return False
        self._commit(m, f"تمت المقابلة: {name}")

    def _set_interview_status(self, name: str, rank: str, status: str, ok_msg: str) -> None:
        def m():
            for r in self.interviews:
                if r["name"] == name and (not rank or r["rank"] == rank):
                    r["status"] = status
                    return True
            return False
        self._commit(m, ok_msg)

    def add_interview(self, rec: dict) -> None:
        """rec: name, rank, date (datetime.date), hour, minute, reason, status"""
        d, h, mi = rec["date"], rec["hour"], rec["minute"]

        def m():
            self.interviews.insert(0, {
                "name": rec["name"], "rank": rec["rank"], "reason": rec["reason"], "status": _norm_interview_status(rec["status"]),
                "by": self.current_user, "date": ar_date(d), "date_iso": d.isoformat(),
                "time": ar_time(h, mi), "time24": f"{h:02d}:{mi:02d}"})
        self._commit(m, "تمت إضافة المقابلة")

    def add_service(self, svc: dict) -> None:
        self._commit(lambda: self.services.append(dict(svc)), f"تمت إضافة خدمة «{svc['name']}»")

    def set_lunch_note(self, text: str) -> None:
        """Update the daily cafeteria lunch contents shared across all devices."""
        note = text.strip()

        def m():
            self.lunch_note = note
            self.meta["lunch_note"] = note
        self._commit(m, "تم تحديث محتويات الوجبة")

    def edit_service(self, old_name: str, svc: dict) -> None:
        """Admin: edit an existing product (name / icon / options / multi)."""
        def m():
            for i, s in enumerate(self.services):
                if s["name"] == old_name:
                    self.services[i] = dict(svc)
                    return True
            return False
        self._commit(m, f"تم تعديل الخدمة «{svc['name']}»")

    def add_order(self, svc: dict, options: list[str], qty: int) -> None:
        text = f"{svc['name']} – {' / '.join(options)} × {ar(qty)}"

        def m():
            now = dt.datetime.now().replace(microsecond=0)
            self.orders.insert(0, {"text": text, "time": _order_time(now, now.date()), "by": self.current_user,
                                   "iso": now.isoformat(), "status": ORDER_NEW})
        self._commit(m, f"تم إرسال الطلب: {text}")

    def confirm_order_received(self, order: dict) -> None:
        """Admin confirms he has seen the order -> mark it received (مُستلم)."""
        self._commit(lambda: self._find_order(order).__setitem__("status", ORDER_RECEIVED),
                     f"تم تأكيد استلام الطلب: {order['text']}")

    def deliver_order(self, order: dict) -> None:
        """Admin marks the order delivered -> remove it from the system altogether."""
        def m():
            o = self._find_order(order)
            self.orders.remove(o)
        self._commit(m, f"تم تسليم الطلب: {order['text']}")

    def _find_order(self, order: dict) -> dict:
        """Match an order by identity (no id column); fall back to text+by+iso."""
        for o in self.orders:
            if o is order:
                return o
        for o in self.orders:
            if o["text"] == order["text"] and o["by"] == order["by"] and o.get("iso", "") == order.get("iso", ""):
                return o
        return order

    def save_vehicle(self, rec: dict, index: int | None = None, old_name: str | None = None) -> None:
        def m():
            rec2 = {**rec, "updated_at": dt.datetime.now().replace(microsecond=0).isoformat(), "updated": "الآن"}
            if index is None:
                self.vehicles.append(rec2)
                return
            i = index if index < len(self.vehicles) and self.vehicles[index]["name"] == old_name else \
                next((k for k, v in enumerate(self.vehicles) if v["name"] == old_name), None)
            if i is None:
                self.message.emit("⚠  تم تغيير قائمة السيارات بواسطة مستخدم آخر — أعد المحاولة")
                return False
            self.vehicles[i] = rec2
        self._commit(m)
