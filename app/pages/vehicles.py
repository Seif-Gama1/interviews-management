"""تتبع السيارات — 2×2 grid, one card per vehicle; fuel level fills the vehicle illustration."""
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (QDialog, QGridLayout, QHBoxLayout, QLineEdit, QSizePolicy, QSpinBox,
                             QVBoxLayout, QWidget)

from ..sample import ar
from ..ui import C, Card, Combo, FormDialog, btn, clear_layout, label, page_header, pill

STATUS_TONE = {"متاحة": "green", "في مهمة": "orange", "متوقفة": "red"}


def fuel_color(level: int) -> str:
    return C["fuel_green"] if level >= 70 else C["fuel_orange"] if level >= 30 else C["fuel_red"]


class VehicleArt(QWidget):
    """Vector vehicle (drawn in a 400×180 box). Body is filled bottom-up to the fuel level."""

    def __init__(self, level: int):
        super().__init__()
        self.level = level
        self.setMinimumHeight(190)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = min(self.width() / 400, self.height() / 180)
        p.translate((self.width() - 400 * s) / 2, (self.height() - 180 * s) / 2)
        p.scale(s, s)

        body = QPainterPath()
        body.moveTo(28, 122)
        body.lineTo(28, 96)
        body.quadTo(28, 86, 44, 82)
        body.lineTo(100, 72)
        body.lineTo(132, 40)
        body.quadTo(138, 32, 150, 32)
        body.lineTo(250, 32)
        body.quadTo(264, 32, 273, 44)
        body.lineTo(308, 76)
        body.lineTo(352, 84)
        body.quadTo(374, 89, 374, 106)
        body.lineTo(374, 122)
        body.closeSubpath()

        top, bottom = 32.0, 122.0
        fill_y = bottom - (self.level / 100) * (bottom - top)
        p.save()
        p.setClipPath(body)
        p.fillRect(QRectF(0, top, 400, bottom - top), QColor(C["border"]))             # empty part
        p.fillRect(QRectF(0, fill_y, 400, bottom - fill_y), QColor(fuel_color(self.level)))  # fuel
        p.restore()

        p.setPen(QPen(QColor(C["navy"]), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(body)

        win = QPainterPath()                                   # windows
        win.moveTo(112, 70)
        win.lineTo(138, 44)
        win.lineTo(190, 44)
        win.lineTo(190, 70)
        win.closeSubpath()
        win.moveTo(202, 44)
        win.lineTo(250, 44)
        win.quadTo(258, 44, 264, 52)
        win.lineTo(288, 70)
        win.lineTo(202, 70)
        win.closeSubpath()
        p.setBrush(QColor(255, 255, 255, 215))
        p.setPen(QPen(QColor(C["navy"]), 2))
        p.drawPath(win)

        for cx in (100, 304):                                  # wheels
            p.setBrush(QColor(C["navy_dark"]))
            p.setPen(QPen(QColor("white"), 3))
            p.drawEllipse(QPointF(cx, 124), 26, 26)
            p.setBrush(QColor("#C9D6E3"))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(cx, 124), 10, 10)


class VehicleCard(Card):
    def __init__(self, v: dict, on_edit):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(8)
        top = QHBoxLayout()
        top.addWidget(label(v["name"], "CardTitle"))
        top.addStretch()
        top.addWidget(btn("تعديل", "ghost", on_edit, small=True))
        lay.addLayout(top)
        lay.addWidget(VehicleArt(v["fuel"]), 1)

        pct = label(f"{ar(v['fuel'])}٪")
        pct.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pct.setStyleSheet(f"font-size:26px; font-weight:800; color:{fuel_color(v['fuel'])};")
        lay.addWidget(pct)

        grid = QGridLayout()
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(8)
        for i, (k, val) in enumerate((("السائق", v["driver"]), ("الضابط المرافق", v["officer"]),
                                      ("الوجهة", v["dest"]), ("آخر تحديث للموقع", v["updated"]))):
            cell = QVBoxLayout()
            cell.setSpacing(0)
            cell.addWidget(label(k, "Small"))
            cell.addWidget(label(val, bold=True))
            grid.addLayout(cell, i // 2, i % 2)
        lay.addLayout(grid)
        row = QHBoxLayout()
        row.addWidget(label("حالة السيارة", "Small"))
        row.addWidget(pill(v["status"], STATUS_TONE.get(v["status"], "gray")))
        row.addStretch()
        lay.addLayout(row)


class VehiclesPage(QWidget):
    def __init__(self, store):
        super().__init__()
        self.store = store
        root = QVBoxLayout(self)
        root.setContentsMargins(40, 32, 40, 24)
        root.setSpacing(20)
        root.addWidget(page_header("تتبع السيارات", "حالة السيارات والوقود والوجهات لحظةً بلحظة.",
                                   btn("＋  إضافة سيارة", "primary", lambda: self.edit(None))))
        self.grid = QGridLayout()
        self.grid.setSpacing(24)
        self.grid.setColumnStretch(0, 1)
        self.grid.setColumnStretch(1, 1)
        root.addLayout(self.grid, 1)
        store.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        clear_layout(self.grid)
        for i, v in enumerate(self.store.vehicles):
            self.grid.addWidget(VehicleCard(v, lambda i=i: self.edit(i)), i // 2, i % 2)
            self.grid.setRowStretch(i // 2, 1)

    def edit(self, index):
        v = self.store.vehicles[index] if index is not None else \
            {"name": "", "driver": "", "officer": "—", "dest": "", "updated": "الآن", "fuel": 100, "status": "متاحة"}
        d = FormDialog("تعديل بيانات السيارة" if index is not None else "إضافة سيارة", self)
        name, driver, officer, dest = QLineEdit(v["name"]), QLineEdit(v["driver"]), QLineEdit(v["officer"]), QLineEdit(v["dest"])
        fuel = QSpinBox()
        fuel.setRange(0, 100)
        fuel.setSuffix(" ٪")
        fuel.setValue(v["fuel"])
        status = Combo()
        status.addItems(list(STATUS_TONE))
        status.setCurrentText(v["status"])
        for lab, w in (("اسم / رقم السيارة", name), ("السائق", driver), ("الضابط المرافق", officer),
                       ("الوجهة", dest), ("مستوى الوقود", fuel), ("الحالة", status)):
            d.form.addRow(lab, w)
        if d.exec() != QDialog.DialogCode.Accepted or not name.text().strip():
            return
        self.store.save_vehicle({"name": name.text().strip(), "driver": driver.text().strip() or "—",
                                 "officer": officer.text().strip() or "—", "dest": dest.text().strip() or "—",
                                 "updated": "الآن", "fuel": fuel.value(), "status": status.currentText()},
                                index, old_name=v["name"] if index is not None else None)
