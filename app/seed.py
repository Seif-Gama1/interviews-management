"""First-run content for a brand-new workbook. Replace the sample rows by editing the sheets in Excel
(officers / vehicles / services) — the app picks changes up automatically."""
import datetime as dt

from . import sample

_REASONS = ["مراجعة ملف الخدمة", "طلب إجازة", "متابعة الأداء", "طلب نقل", "تقييم دوري", "شكوى", "ترقية"]
_STATUSES = ["مجدولة", "تمت", "مجدولة", "تمت", "ملغاة", "مجدولة", "تمت"]
_TIMES = ["09:00", "10:30", "11:00", "12:30", "13:30", "14:00", "15:30"]
_VEHICLES = [
    ("سيارة ١٠٢", "عريف سامي حسن", "نقيب خالد عبد الرحمن", "المقر الرئيسي", 85, "في مهمة", 5),
    ("سيارة ١٠٧", "جندي أحمد فوزي", "—", "داخل الوحدة", 55, "متاحة", 12),
    ("سيارة ١١٣", "عريف محمد رجب", "رائد محمود حسن", "مركز التدريب", 22, "في مهمة", 20),
    ("سيارة ١٢١", "جندي كريم عادل", "—", "الورشة", 72, "متوقفة", 120),
]


def build() -> dict[str, list[dict]]:
    today = dt.date.today()
    now = dt.datetime.now().replace(microsecond=0)
    officers = sample.make_officers()
    summons = []
    pending_ids = {o["id"] for o in officers[-6:]}
    for i, o in enumerate(officers):
        last = (today - dt.timedelta(days=2 + i)).isoformat() if i < 12 else ""
        if last or o["id"] in pending_ids:
            summons.append({"officer_id": o["id"], "last_summon": last,
                            "pending_date": today.isoformat() if o["id"] in pending_ids else "",
                            "pending_method": "شخصياً" if o["id"] in pending_ids else ""})
    interviews = []
    for i in range(7):
        o = officers[i * 2]
        interviews.append({"date": (today + dt.timedelta(days=i - 2)).isoformat(), "time": _TIMES[i],
                           "name": o["name"], "rank": o["rank"], "reason": _REASONS[i], "status": _STATUSES[i],
                           "created_by": ""})
    return {
        "users": [],      # empty -> the login window asks for the first administrator account
        "officers": officers,
        "summons": summons,
        "interviews": interviews,
        "vehicles": [{"name": n, "driver": d, "officer": off, "dest": dest, "fuel": f, "status": st,
                      "updated_at": (now - dt.timedelta(minutes=m)).isoformat()}
                     for n, d, off, dest, f, st, m in _VEHICLES],
        "services": [{"name": s["name"], "icon": s["icon"],
                      "options": sample.encode_service_pools(s.get("pools"), s["options"]),
                      "multi": s["multi"]} for s in sample.make_services()],
        "orders": [],
        "meta": [{"key": "attended_date", "value": today.isoformat()},
                 {"key": "attended_count", "value": 14},
                 {"key": "lunch_note", "value": ""}],
    }
