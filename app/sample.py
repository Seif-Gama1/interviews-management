"""Arabic formatting helpers + the sample roster used to seed a brand-new database (no Qt)."""
import datetime as dt
import re

_AR = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
          "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
WEEKDAYS = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]  # Monday=0

# الرتبة sorted from first (highest) to last (lowest). ("رائض"→رائد, "نفيب"→نقيب corrected.)
RANKS = ["لواء", "عميد", "عقيد", "مقدم", "رائد", "نقيب", "ملازم أول", "ملازم",
         "مساعد أول", "مساعد", "رقيب أول", "رقيب", "عريف"]
RANK_ORDER = {r: i for i, r in enumerate(RANKS)}


def rank_key(rank) -> int:
    """Sort key: known ranks in first→last order; unknown ranks last."""
    return RANK_ORDER.get(str(rank), len(RANK_ORDER))
DEPARTMENTS = ["شؤون الأفراد", "قسم الخدمات", "العمليات", "الاتصالات", "المخازن"]
DUTIES = ["مسؤول الأفراد", "مسؤول التدريب", "ضابط عمليات", "ضابط اتصالات", "مسؤول المخازن", "مشرف الخدمات"]

NAMES = [
    "أحمد محمد عبد الله", "محمود حسن إبراهيم", "خالد عبد الرحمن علي", "عمر مصطفى السيد",
    "يوسف عادل محمود", "حسن إبراهيم سالم", "كريم سعيد منصور", "طارق فتحي رمضان",
    "هشام عمرو فؤاد", "إسلام ياسر حسين", "مصطفى أحمد زكي", "ياسر محمود عيسى",
    "محمد علي حمدي", "إبراهيم خالد نصر", "عماد سامي الشريف", "وليد جمال الدين",
    "أيمن رضا عثمان", "سامح بدر سليمان", "شريف نبيل عامر", "هاني صلاح يونس",
    "عصام توفيق راشد", "ماجد وائل قاسم", "رامي حاتم عوض", "تامر أشرف بكر",
]
_FIRST_RANKS = ["مقدم", "رائد", "نقيب", "ملازم أول", "مساعد أول", "رقيب أول"]
_FIRST_MIL = [284015, 312087, 326142, 340216, 298053, 306729]


def ar(x) -> str:
    """Western digits -> Arabic-Indic digits."""
    return str(x).translate(_AR)


def ar_date(d: dt.date) -> str:
    return ar(f"{d.day} {MONTHS[d.month - 1]} {d.year}")


def ar_weekday(d: dt.date) -> str:
    return WEEKDAYS[d.weekday()]


def ar_time(hour: int, minute: int) -> str:
    return ar(f"{hour % 12 or 12:02d}:{minute:02d}") + (" ص" if hour < 12 else " م")


def _unit(n: int, one: str, two: str, few: str, many: str) -> str:
    if n == 1:
        return one
    if n == 2:
        return two
    return f"{ar(n)} {few if 3 <= n <= 10 else many}"


def ar_ago(ts: dt.datetime | None, now: dt.datetime | None = None) -> str:
    """'الآن' / 'منذ ٥ دقائق' / 'منذ ساعتين' ... computed from a real timestamp."""
    if ts is None:
        return "—"
    secs = int(((now or dt.datetime.now()) - ts).total_seconds())
    if secs < 60:
        return "الآن"
    m = secs // 60
    if m < 60:
        return "منذ " + _unit(m, "دقيقة", "دقيقتين", "دقائق", "دقيقة")
    h = m // 60
    if h < 24:
        return "منذ " + _unit(h, "ساعة", "ساعتين", "ساعات", "ساعة")
    return "منذ " + _unit(h // 24, "يوم", "يومين", "أيام", "يوماً")


def make_officers() -> list[dict]:
    out = []
    for i, name in enumerate(NAMES):
        out.append({
            "id": i + 1,
            "name": name,
            "rank": _FIRST_RANKS[i] if i < 6 else RANKS[(i * 5) % len(RANKS)],
            "mil_no": _FIRST_MIL[i] if i < 6 else 270000 + (i * 7919) % 80000,
            "dept": "شؤون الأفراد" if i < 4 else DEPARTMENTS[1 + (i - 4) % 4],
            "duty": DUTIES[i % len(DUTIES)],
            "present": i % 5 != 3,
            "phone": f"05{(10000000 + i * 7919) % 100000000:08d}",   # mobile number
            "return_date": "",                                     # when غير موجود
        })
    return out


# two shared pools for شاي / قهوة / نسكافيه + شاي-specific pool
POOL_A = ["سادة", "بلبن"]                                # pool A
POOL_B = ["سادة", "على الريحة", "مظبوط", "زيادة"]       # pool B
TEA_POOL = ["خفيف", "ثقيل", "عادي"]                     # شاي pool C
CAFFEINE_POOLS = [POOL_A, POOL_B]

# The Excel `services.options` cell stores pools separated by ؛ and options inside a pool by |.
POOL_SEP = "؛"


def parse_service_pools(raw) -> list[list[str]]:
    """'سادة|بلبن؛سادة|مظبوط' -> [['سادة','بلبن'], ['سادة','مظبوط']] (single pool if no ؛)."""
    text = "" if raw is None else str(raw)
    parts = re.split(r"[؛;]", text)
    pools = [[o.strip() for o in re.split(r"[|,،]", part) if o.strip()] for part in parts]
    return [p for p in pools if p] or [["عادي"]]


def encode_service_pools(pools, options=None) -> str:
    """Inverse of parse_service_pools; keeps the Excel schema unchanged."""
    groups = [[str(o).strip() for o in p if str(o).strip()] for p in (pools or [])]
    groups = [p for p in groups if p] or [[str(o).strip() for o in (options or ["عادي"]) if str(o).strip()]]
    return POOL_SEP.join("|".join(p) for p in groups if p) or "عادي"


def flatten_pools(pools) -> list[str]:
    """Unique options across pools, preserving order."""
    out = []
    for pool in pools:
        for opt in pool:
            if opt not in out:
                out.append(opt)
    return out


def make_services() -> list[dict]:
    return [
        # شاي / قهوة / نسكافيه share two pools; شاي has a third:
        #   pool A: سادة / بلبن        pool B: سادة / على الريحة / مظبوط / زيادة        شاي pool C: خفيف / ثقيل / عادي
        {"name": "شاي", "icon": "☕", "options": ["سادة", "بلبن"], "multi": False, "pools": CAFFEINE_POOLS + [TEA_POOL]},
        {"name": "قهوة", "icon": "☕", "options": ["سادة", "بلبن"], "multi": False, "pools": CAFFEINE_POOLS},
        {"name": "نسكافيه", "icon": "🥤", "options": ["سادة", "بلبن"], "multi": False, "pools": CAFFEINE_POOLS},
        {"name": "تجهيز غداء", "icon": "🍽️", "options": ["فراخ مشوية", "كفتة", "أرز وخضار", "مكرونة بشاميل"], "multi": False},
        {"name": "فاكهة وحلويات", "icon": "🍎", "options": ["فاكهة موسم", "بسبوسة", "كنافة", "عصير"], "multi": True},
    ]
