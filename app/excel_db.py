"""Excel-file database.

One .xlsx workbook, one sheet per table, first row = column names. Every write is
    lock  ->  read latest  ->  change  ->  write temp file  ->  atomic replace  ->  unlock
so several PCs on the same network share can use the file without overwriting each other.
The lock is a small `<file>.lock` file created atomically next to the workbook.
"""
import datetime as dt
import getpass
import os
import shutil
import socket
import time
from pathlib import Path
from zipfile import BadZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

SCHEMA: dict[str, list[str]] = {
    "users":      ["username", "full_name", "role", "password_hash", "active", "created_at", "last_login", "photo"],
    "officers":   ["id", "name", "rank", "mil_no", "dept", "duty", "present", "phone", "return_date"],
    "summons":    ["officer_id", "last_summon", "pending_date", "pending_method", "pending_received"],
    "interviews": ["date", "time", "name", "rank", "reason", "status", "created_by"],
    "vehicles":   ["name", "driver", "officer", "dest", "fuel", "status", "updated_at"],
    "services":   ["name", "icon", "options", "multi"],
    "orders":     ["time", "text", "by", "status"],
    "meta":       ["key", "value"],
}


class DBError(Exception):
    """Message is Arabic and safe to show to the user."""


class DBBusy(DBError):
    pass


class _FileLock:
    STALE_AFTER = 120      # seconds; a lock older than this belongs to a crashed client

    def __init__(self, path: Path, timeout: float = 15.0):
        self.path, self.timeout = path, timeout

    def __enter__(self):
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                try:
                    if time.time() - os.path.getmtime(self.path) > self.STALE_AFTER:
                        os.remove(self.path)
                        continue
                except OSError:
                    pass
                if time.monotonic() > deadline:
                    raise DBBusy("قاعدة البيانات مشغولة بواسطة مستخدم آخر، أعد المحاولة بعد لحظات") from None
                time.sleep(0.1)
                continue
            except OSError as e:
                raise DBError(f"تعذر الوصول إلى مجلد قاعدة البيانات ({self.path.parent})") from e
            try:
                who = f"{getpass.getuser()}@{socket.gethostname()}"
            except Exception:
                who = "unknown"
            os.write(fd, f"{who} {dt.datetime.now().isoformat()}".encode())
            os.close(fd)
            return self

    def __exit__(self, *exc):
        try:
            os.remove(self.path)
        except OSError:
            pass
        return False


class ExcelDB:
    def __init__(self, path: Path, backup_keep: int = 14):
        self.path = Path(path)
        self.keep = backup_keep
        self._lock_path = self.path.with_name(self.path.name + ".lock")

    # ------------------------------------------------------------- basics
    def lock(self) -> _FileLock:
        return _FileLock(self._lock_path)

    def stamp(self):
        """Cheap change detector (mtime, size); None if the file can't be reached."""
        try:
            st = os.stat(self.path)
            return (st.st_mtime_ns, st.st_size)
        except OSError:
            return None

    def ensure(self, seed) -> bool:
        """Create the workbook from seed() on first run. Returns True if it was created."""
        if self.path.exists():
            return False
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            raise DBError(f"تعذر إنشاء مجلد البيانات: {self.path.parent}") from e
        with self.lock():
            if self.path.exists():
                return False
            self.write(seed())
        return True

    def update(self, fn):
        """Locked read-modify-write of the whole workbook. fn(data) mutates `data` in place."""
        with self.lock():
            data = self.read()
            result = fn(data)
            self.write(data)
            return result

    # --------------------------------------------------------------- read
    def read(self) -> dict[str, list[dict]]:
        if not self.path.exists():
            raise DBError(f"ملف البيانات غير موجود: {self.path}")
        wb, err = None, None
        for _ in range(6):           # the file may be mid-replace by another client
            try:
                wb = load_workbook(self.path, read_only=True, data_only=True)
                break
            except (OSError, BadZipFile, KeyError, ValueError) as e:
                err = e
                time.sleep(0.25)
        if wb is None:
            raise DBError("تعذر قراءة ملف البيانات (قد يكون غير متاح على الشبكة)") from err
        out: dict[str, list[dict]] = {}
        try:
            for name, cols in SCHEMA.items():
                rows: list[dict] = []
                if name in wb.sheetnames:
                    it = wb[name].iter_rows(values_only=True)
                    header = next(it, None)
                    if header:
                        idx = {str(h).strip(): i for i, h in enumerate(header) if h is not None}
                        for r in it:
                            if all(v is None or v == "" for v in r):
                                continue
                            rows.append({c: (r[idx[c]] if c in idx and idx[c] < len(r) else None) for c in cols})
                out[name] = rows
        finally:
            wb.close()
        return out

    # -------------------------------------------------------------- write
    def write(self, data: dict[str, list[dict]]) -> None:
        self._backup_daily()
        wb = Workbook()
        wb.remove(wb.active)
        head_fill = PatternFill("solid", fgColor="12304A")
        for name, cols in SCHEMA.items():
            ws = wb.create_sheet(name)
            ws.sheet_view.rightToLeft = True
            ws.append(cols)
            for c in ws[1]:
                c.font = Font(bold=True, color="FFFFFF")
                c.fill = head_fill
                c.alignment = Alignment(horizontal="center")
            widths = [len(c) + 4 for c in cols]
            for row in data.get(name, []):
                ws.append([row.get(c) for c in cols])
                for i, cell in enumerate(ws[ws.max_row]):
                    if cell.data_type == "f":        # never let user text turn into an Excel formula
                        cell.data_type = "s"
                    widths[i] = max(widths[i], min(len(str(cell.value or "")) + 2, 45))
            for i, w in enumerate(widths, 1):
                ws.column_dimensions[get_column_letter(i)].width = w
            ws.freeze_panes = "A2"
        tmp = self.path.with_name(f".{self.path.stem}.{os.getpid()}.tmp")
        try:
            wb.save(tmp)
            for attempt in range(10):
                try:
                    os.replace(tmp, self.path)
                    return
                except PermissionError:
                    time.sleep(0.5)
            raise DBError("تعذر حفظ الملف — إذا كان مفتوحاً في Excel فأغلقه ثم أعد المحاولة")
        except OSError as e:
            raise DBError(f"تعذر حفظ ملف البيانات: {e.strerror or e}") from e
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass

    def _backup_daily(self) -> None:
        if not self.path.exists():
            return
        try:
            bdir = self.path.parent / "backups"
            bdir.mkdir(exist_ok=True)
            dest = bdir / f"{self.path.stem}_{dt.date.today().isoformat()}{self.path.suffix}"
            if not dest.exists():
                shutil.copy2(self.path, dest)
            for old in sorted(bdir.glob(f"{self.path.stem}_*{self.path.suffix}"))[:-self.keep]:
                old.unlink(missing_ok=True)
        except OSError:
            pass
