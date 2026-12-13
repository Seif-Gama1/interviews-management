
"""تتبع السيارات — 2×2 grid, realistic animated vehicles and fuel gauges."""

import re
from math import sin, radians
from pathlib import Path

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (
    QDialog, QGridLayout, QHBoxLayout, QLineEdit, QSizePolicy,
    QSpinBox, QVBoxLayout, QWidget, QProgressBar
)

from ..auth import ADMIN
from ..sample import ar
from ..ui import C, Card, Combo, FormDialog, btn, clear_layout, label, page_header, pill


STATUS_TONE = {
    "متاحة": "green",
    "في مهمة": "orange",
    "متوقفة": "red"
}

# Project root: app/pages/vehicles.py -> project root
ROOT = Path(__file__).resolve().parents[2]

VEHICLE_ASSETS = ROOT / "assets" / "photos" / "vehicles"
VEHICLE_ART = {
    "hilux": {
        "body": "body.png",
        "wheels": (
            ("front_wheel.png", 108, 145, 106),
            ("rear_wheel.png", 476, 145, 109),
        ),
        "profile": (0, 0, 600, 170),
        "shadow": (0, 166, 600, 32),
        "faces_left": True,
    },
    "43": {
        "body": "side_profile.png",
        "wheels": (
            ("wheel_lower.png", 100, 184, 108), # move lower to left by 8 px
            ("wheel_upper.png", 473, 187, 108), #move both down by 8 px, move upper to right by 5 px
        ),
        "profile": (0, 0, 600, 210),
        "shadow": (0, 164, 600, 58),
        "faces_left": True,
    },
    "44": {
        "body": "side_profile.png",
        "wheels": (
            ("wheel_lower.png", 160, 184, 108),
            ("wheel_upper.png", 509, 182, 108),
        ),
        "profile": (0, 15, 600, 179),
        "shadow": (0, 162, 600, 62),
        "faces_left": False,
    },
}


def _vehicle_art_key(name: str) -> str | None:
    normalized = str(name).casefold().translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    if "hilux" in normalized or "لوكس" in normalized:
        return "hilux"
    for vehicle_id in ("43", "44"):
        if re.search(rf"(?<!\d){vehicle_id}(?!\d)", normalized):
            return vehicle_id
    return None


def fuel_color(level: int) -> str:
    return (
        C["fuel_green"] if level >= 70
        else C["fuel_orange"] if level >= 30
        else C["fuel_red"]
    )



class VehicleArt(QWidget):
    """Vehicle illustration assembled from its model-specific transparent images."""

    # Composition coordinates use a 600 × 210 canvas.
    CANVAS_W = 600
    CANVAS_H = 210
    BODY_OFFSET_Y = -15
    WHEEL_OFFSET_Y = 0

    def __init__(self, name: str, level: int, moving: bool = False, stopped: bool = False):
        super().__init__()

        self.level = level
        self.moving = moving
        self.stopped = stopped
        self.phase = 0.0
        self.art_key = _vehicle_art_key(name)
        self.art_dir = VEHICLE_ASSETS / self.art_key if self.art_key else None
        self.art = VEHICLE_ART.get(self.art_key)

        self.body = self._load_asset(self.art["body"]) if self.art else QPixmap()
        self.shadow = self._load_asset("shadow.png") if self.art else QPixmap()
        self.wheels = [
            (self._load_asset(filename), x, y, size)
            for filename, x, y, size in self.art["wheels"]
        ] if self.art else []

        self.setMinimumHeight(210)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding
        )

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.animate)

    def showEvent(self, event):
        super().showEvent(event)
        if self.moving:
            self.timer.start(33)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.timer.stop()

    def _load_asset(self, filename: str) -> QPixmap:
        if self.art_dir is None:
            return QPixmap()
        return QPixmap(str(self.art_dir / filename))

    def animate(self):
        self.phase = (self.phase + 3) % 360
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)

        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(
            QPainter.RenderHint.SmoothPixmapTransform
        )

        s = min(
            self.width() / self.CANVAS_W,
            self.height() / self.CANVAS_H
        )

        p.translate(
            (self.width() - self.CANVAS_W * s) / 2,
            (self.height() - self.CANVAS_H * s) / 2
        )

        p.scale(s, s)

        # Subtle suspension movement
        bob = (
            sin(radians(self.phase * 2)) * 1.0
            if self.moving else 0
        )

        p.setOpacity(0.55 if self.stopped else 1.0)

        if self.art is None:
            self._draw_fallback(p)
        else:
            self._draw_vehicle_art(p, bob)

        if self.stopped:
            p.setOpacity(1.0)
            p.setPen(QPen(
                QColor(C["red"]),
                7,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap
            ))
            p.drawLine(QPointF(24, 24), QPointF(576, 186))

        p.end()

    def _draw_vehicle_art(self, p: QPainter, bob: float) -> None:
        x, y, width, height = self.art["profile"]

        if not self.shadow.isNull():
            sx, sy, sw, sh = self.art["shadow"]
            p.drawPixmap(QRectF(sx, sy + bob, sw, sh), self.shadow, QRectF(self.shadow.rect()))

        for image, wheel_x, wheel_y, size in self.wheels:
            if image.isNull():
                continue

            p.save()
            p.translate(wheel_x, wheel_y + bob + self.WHEEL_OFFSET_Y)
            if self.moving:
                direction = -1 if self.art["faces_left"] else 1
                p.rotate(direction * self.phase * 2)
            p.drawPixmap(QRectF(-size / 2, -size / 2, size, size), image, QRectF(image.rect()))
            p.restore()

        if not self.body.isNull():
            p.drawPixmap(
                QRectF(x, y + bob + self.BODY_OFFSET_Y, width, height),
                self.body,
                QRectF(self.body.rect())
            )

    def _draw_fallback(self, p: QPainter) -> None:
        p.setPen(QPen(QColor(C["navy"]), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(QColor(C["navy_soft"]))
        p.drawRoundedRect(QRectF(55, 70, 490, 70), 16, 16)
        p.drawRoundedRect(QRectF(175, 32, 185, 48), 12, 12)
        p.setBrush(QColor("#DCE7EF"))
        p.drawRoundedRect(QRectF(190, 40, 68, 32), 6, 6)
        p.drawRoundedRect(QRectF(270, 40, 76, 32), 6, 6)
        p.setBrush(QColor(C["navy_dark"]))
        for x in (165, 438):
            p.drawEllipse(QPointF(x, 150), 31, 31)
            p.setBrush(QColor("#C9D6E3"))
            p.drawEllipse(QPointF(x, 150), 12, 12)
            p.setBrush(QColor(C["navy_dark"]))

class VehicleCard(Card):

    def __init__(self, v: dict, on_edit=None):
        super().__init__()

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(8)

        # Header
        top = QHBoxLayout()
        top.addWidget(label(v["name"], "CardTitle"))
        top.addStretch()

        if on_edit is not None:
            top.addWidget(
                btn("تعديل", "ghost", on_edit, small=True)
            )

        lay.addLayout(top)

        # Vehicle illustration
        lay.addWidget(
            VehicleArt(
                v["name"],
                v["fuel"],
                moving=(v["status"] == "في مهمة"),
                stopped=(v["status"] == "متوقفة")
            ),
            1
        )

        # Fuel gauge header
        fuel_row = QHBoxLayout()
        fuel_row.addWidget(label("مستوى الوقود", "Small"))
        fuel_row.addStretch()

        pct = label(f"{ar(v['fuel'])}٪")
        pct.setStyleSheet(
            f"font-size:17px; font-weight:800; color:{fuel_color(v['fuel'])};"
        )

        fuel_row.addWidget(pct)
        lay.addLayout(fuel_row)

        # Sleek horizontal fuel progress bar
        fuel_bar = QProgressBar()
        fuel_bar.setRange(0, 100)
        fuel_bar.setValue(v["fuel"])
        fuel_bar.setTextVisible(False)
        fuel_bar.setFixedHeight(9)

        fuel_bar.setStyleSheet(f"""
            QProgressBar {{
                background-color: {C["border"]};
                border: none;
                border-radius: 4px;
            }}

            QProgressBar::chunk {{
                background-color: {fuel_color(v["fuel"])};
                border-radius: 4px;
            }}
        """)

        lay.addWidget(fuel_bar)

        # Vehicle information
        grid = QGridLayout()
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(8)

        for i, (k, val) in enumerate((
            ("السائق", v["driver"]),
            ("الضابط المرافق", v["officer"]),
            ("الوجهة", v["dest"]),
            ("آخر تحديث للموقع", v["updated"])
        )):
            cell = QVBoxLayout()
            cell.setSpacing(0)

            cell.addWidget(label(k, "Small"))
            value = label(val, bold=True)
            if k == "الضابط المرافق" and val == "—":
                value.setAlignment(
                    Qt.AlignmentFlag.AlignLeft
                    | Qt.AlignmentFlag.AlignVCenter
                    | Qt.AlignmentFlag.AlignAbsolute
                )
            cell.addWidget(value)

            grid.addLayout(cell, i // 2, i % 2)

        lay.addLayout(grid)

        # Status
        row = QHBoxLayout()
        row.addWidget(label("حالة السيارة", "Small"))

        row.addWidget(
            pill(
                v["status"],
                STATUS_TONE.get(v["status"], "gray")
            )
        )

        row.addStretch()
        lay.addLayout(row)


class VehiclesPage(QWidget):

    def __init__(self, store, user=None):
        super().__init__()

        self.store = store
        self.admin = (user or {}).get("role", "") == ADMIN

        root = QVBoxLayout(self)
        root.setContentsMargins(40, 32, 40, 24)
        root.setSpacing(20)

        root.addWidget(
            page_header(
                "تتبع السيارات",
                "حالة السيارات والوقود والوجهات لحظةً بلحظة.",
                btn(
                    "＋  إضافة سيارة",
                    "primary",
                    lambda: self.edit(None)
                ) if self.admin else None
            )
        )

        self.grid = QGridLayout()
        self.grid.setSpacing(24)
        self.grid.setColumnStretch(0, 1)
        self.grid.setColumnStretch(1, 1)

        root.addLayout(self.grid, 1)

    def refresh(self):
        clear_layout(self.grid)

        for i, v in enumerate(self.store.vehicles):
            on_edit = (
                lambda i=i: self.edit(i)
            ) if self.admin else None

            self.grid.addWidget(
                VehicleCard(v, on_edit),
                i // 2,
                i % 2
            )

            self.grid.setRowStretch(i // 2, 1)

    def edit(self, index):
        if not self.admin:
            return

        v = (
            self.store.vehicles[index]
            if index is not None
            else {
                "name": "",
                "driver": "",
                "officer": "—",
                "dest": "",
                "updated": "الآن",
                "fuel": 100,
                "status": "متاحة"
            }
        )

        d = FormDialog(
            "تعديل بيانات السيارة" if index is not None
            else "إضافة سيارة",
            self
        )

        name = QLineEdit(v["name"])
        driver = QLineEdit(v["driver"])
        officer = Combo()
        officer.addItem("—", "—")
        for item in self.store.officers:
            if not item["present"]:
                continue
            display = f"{item['rank']} {item['name']}".strip()
            officer.addItem(display, display)
        officer_index = officer.findData(v["officer"])
        if officer_index >= 0:
            officer.setCurrentIndex(officer_index)
        officer_changed = False

        def mark_officer_changed(_index):
            nonlocal officer_changed
            officer_changed = True

        officer.currentIndexChanged.connect(mark_officer_changed)
        dest = QLineEdit(v["dest"])

        fuel = QSpinBox()
        fuel.setRange(0, 100)
        fuel.setSuffix(" ٪")
        fuel.setValue(v["fuel"])

        status = Combo()
        status.addItems(list(STATUS_TONE))
        status.setCurrentText(v["status"])
        officer.setEnabled(status.currentText() == "في مهمة")
        status.currentTextChanged.connect(
            lambda value: officer.setEnabled(value == "في مهمة")
        )

        for lab, w in (
            ("اسم / رقم السيارة", name),
            ("السائق", driver),
            ("الضابط المرافق", officer),
            ("الوجهة", dest),
            ("مستوى الوقود", fuel),
            ("الحالة", status)
        ):
            d.form.addRow(lab, w)

        if (
            d.exec() != QDialog.DialogCode.Accepted
            or not name.text().strip()
        ):
            return

        self.store.save_vehicle(
            {
                "name": name.text().strip(),
                "driver": driver.text().strip() or "—",
                "officer": (
                    officer.currentData()
                    if status.currentText() == "في مهمة"
                    and (officer.currentData() != "—" or officer_changed)
                    else v["officer"]
                ),
                "dest": dest.text().strip() or "—",
                "updated": "الآن",
                "fuel": fuel.value(),
                "status": status.currentText()
            },
            index,
            old_name=v["name"] if index is not None else None
        )
