"""Users + login. Users live in the `users` sheet of the same Excel workbook. Passwords are stored only as
salted PBKDF2-SHA256 hashes (never plain text)."""
import datetime as dt
import hashlib
import hmac
import secrets
from pathlib import Path

from .excel_db import ExcelDB

ITERATIONS = 200_000
ADMIN, USER, COMMANDER = "admin", "user", "commander"
ROLE_LABEL = {ADMIN: "مسؤول النظام", USER: "قائد", COMMANDER: "قائد"}


def _norm_role(role: str) -> str:
    role = _s(role).lower()
    if role == ADMIN:
        return ADMIN
    if role == COMMANDER:
        return COMMANDER
    return USER
MIN_PASSWORD = 8


class AuthError(Exception):
    """Message is Arabic and safe to show to the user."""


class AccountDisabled(AuthError):
    pass


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${salt.hex()}${h.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters, salt, digest = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        calc = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), int(iters))
        return hmac.compare_digest(calc.hex(), digest)
    except (ValueError, AttributeError):
        return False


def validate_password(pw: str) -> str | None:
    return None if len(pw) >= MIN_PASSWORD else "كلمة المرور يجب ألا تقل عن ٨ أحرف"


def _s(v) -> str:
    return "" if v is None else str(v).strip()


def _truthy(v) -> bool:
    return v is True or _s(v).lower() in {"1", "true", "yes", "نعم", "صح", "صحيح"}


_dummy_hash = None


class Auth:
    def __init__(self, db: ExcelDB):
        self.db = db

    @staticmethod
    def _pub(r: dict) -> dict:
        role = _s(r["role"]).lower()
        return {"username": _s(r["username"]).lower(), "full_name": _s(r["full_name"]) or _s(r["username"]),
                "role": _norm_role(role), "active": _truthy(r["active"]),
                "last_login": _s(r["last_login"]), "photo": _s(r.get("photo"))}

    def has_users(self) -> bool:
        return any(_s(r["username"]) for r in self.db.read()["users"])

    def list_users(self) -> list[dict]:
        return [self._pub(r) for r in self.db.read()["users"] if _s(r["username"])]

    # ---------------------------------------------------------------- login
    def authenticate(self, username: str, password: str) -> dict:
        global _dummy_hash
        username = username.strip().lower()
        row = next((r for r in self.db.read()["users"] if _s(r["username"]).lower() == username), None)
        if row is None:                                   # same work whether or not the user exists
            _dummy_hash = _dummy_hash or hash_password("dummy")
        ok = verify_password(password, _s(row["password_hash"]) if row else _dummy_hash)
        if row is None or not ok:
            raise AuthError("اسم المستخدم أو كلمة المرور غير صحيحة")
        user = self._pub(row)
        if not user["active"]:
            raise AccountDisabled("هذا الحساب معطّل — راجع مسؤول النظام")
        try:
            self.db.update(lambda d: self._find(d, username).__setitem__("last_login", dt.datetime.now().strftime("%Y-%m-%d %H:%M")))
        except Exception:
            pass                                          # a failed timestamp must never block login
        return user

    # ----------------------------------------------------------- management
    @staticmethod
    def _find(data, username):
        row = next((r for r in data["users"] if _s(r["username"]).lower() == username.lower()), None)
        if row is None:
            raise AuthError("المستخدم غير موجود")
        return row

    @staticmethod
    def _other_active_admin(data, username) -> bool:
        return any(_s(r["username"]).lower() != username.lower() and _s(r["role"]).lower() == ADMIN and _truthy(r["active"])
                   for r in data["users"])

    def create_user(self, username: str, full_name: str, role: str, password: str, photo: str = "") -> dict:
        username, full_name = username.strip().lower(), full_name.strip()
        if len(username) < 3 or any(ch.isspace() for ch in username):
            raise AuthError("اسم المستخدم 3 أحرف على الأقل وبدون مسافات")
        if not full_name:
            raise AuthError("أدخل الاسم الكامل")
        if (err := validate_password(password)):
            raise AuthError(err)

        def fn(data):
            if any(_s(r["username"]).lower() == username for r in data["users"]):
                raise AuthError("اسم المستخدم مستخدم بالفعل")
            data["users"].append({"username": username, "full_name": full_name,
                                  "role": _norm_role(role), "password_hash": hash_password(password),
                                  "active": True, "created_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
                                  "last_login": "", "photo": _s(photo)})
        self.db.update(fn)
        return {"username": username, "full_name": full_name, "role": _norm_role(role), "active": True,
                "photo": _s(photo)}

    def set_password(self, username: str, new_password: str) -> None:
        if (err := validate_password(new_password)):
            raise AuthError(err)
        self.db.update(lambda d: self._find(d, username).__setitem__("password_hash", hash_password(new_password)))

    def set_photo(self, username: str, filename: str) -> None:
        """Store the photo filename for a user (empty string clears it)."""
        filename = _s(filename)
        if filename and Path(filename).name != filename:
            raise AuthError("اسم ملف الصورة غير صالح")
        self.db.update(lambda d: self._find(d, username).__setitem__("photo", filename))

    def change_password(self, username: str, old: str, new: str) -> None:
        if (err := validate_password(new)):
            raise AuthError(err)

        def fn(data):
            row = self._find(data, username)
            if not verify_password(old, _s(row["password_hash"])):
                raise AuthError("كلمة المرور الحالية غير صحيحة")
            row["password_hash"] = hash_password(new)
        self.db.update(fn)

    def set_active(self, username: str, active: bool) -> None:
        def fn(data):
            row = self._find(data, username)
            if not active and _s(row["role"]).lower() == ADMIN and not self._other_active_admin(data, username):
                raise AuthError("لا يمكن تعطيل آخر مسؤول نشط في النظام")
            row["active"] = bool(active)
        self.db.update(fn)

    def set_role(self, username: str, role: str) -> None:
        def fn(data):
            row = self._find(data, username)
            if role != ADMIN and _s(row["role"]).lower() == ADMIN and not self._other_active_admin(data, username):
                raise AuthError("لا يمكن إزالة صلاحية آخر مسؤول نشط في النظام")
            row["role"] = _norm_role(role)
        self.db.update(fn)
